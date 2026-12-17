from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

import os
import asyncio
import logging
import secrets
from datetime import datetime, timezone, timedelta, date
from zoneinfo import ZoneInfo
from typing import List, Optional, Annotated, Literal, Any
import re
import httpx
from html import escape as _html_escape
from urllib.parse import quote
from emailer import send_email

import bcrypt
import jwt
from bson import ObjectId
from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response, Query
from fastapi.responses import StreamingResponse, JSONResponse, HTMLResponse
import io
import json
import base64
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr, BeforeValidator, ConfigDict, field_validator

from pdf_legal import generate_agreement_pdf

# ---------- Config ----------
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
JWT_SECRET = os.environ["JWT_SECRET"]
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")
# CORS_ORIGINS: comma-separated list from env. Use "*" (default) to allow all origins.
_raw_cors = os.environ.get("CORS_ORIGINS", "*").strip()
if _raw_cors == "*" or not _raw_cors:
    CORS_ORIGINS = ["*"]
else:
    CORS_ORIGINS = [o.strip() for o in _raw_cors.split(",") if o.strip()]
JWT_ALGO = "HS256"

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

app = FastAPI(title="Property Hub Group API")
api = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# ---------- Types ----------
def _validate_object_id(v):
    if isinstance(v, ObjectId):
        return str(v)
    if isinstance(v, str):
        return v
    raise ValueError("Invalid ObjectId")

PyObjectId = Annotated[str, BeforeValidator(_validate_object_id)]


def _normalize_mobile(v, required: bool):
    """Indian mobile: exactly 10 digits. Accepts +91 / 0 prefixes and separators, rejects anything else."""
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise ValueError("Mobile number is required (10 digits)")
        return None if v is None else ""
    digits = re.sub(r"\D", "", str(v))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        raise ValueError("Mobile number must be exactly 10 digits (starting 6-9)")
    return digits


Mobile = Annotated[str, BeforeValidator(lambda v: _normalize_mobile(v, True))]
OptionalMobile = Annotated[Optional[str], BeforeValidator(lambda v: _normalize_mobile(v, False))]


# ---------- Auth helpers ----------
def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except Exception:
        return False


def create_access_token(uid: str, email: str, role: str, sid: str = "") -> str:
    payload = {
        "sub": uid, "email": email, "role": role, "type": "access", "sid": sid,
        "exp": datetime.now(timezone.utc) + timedelta(hours=8),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)


def create_refresh_token(uid: str, sid: str = "") -> str:
    payload = {
        "sub": uid, "type": "refresh", "sid": sid,
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)


SESSION_REPLACED_MSG = "Your account has been logged in on another device. Your previous session has been terminated."
GPS_REQUIRED_MSG = "GPS Location Permission is Mandatory. Please Enable Location Access to Continue."


async def _require_active_session(sid: str) -> dict:
    """Single-device rule: the JWT's session id must still be the active one in MongoDB."""
    if not sid:
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    sess = await db.auth_sessions.find_one({"sid": sid})
    if not sess:
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    if not sess.get("active"):
        reason = sess.get("ended_reason", "")
        raise HTTPException(status_code=401, detail=SESSION_REPLACED_MSG if reason == "replaced" else "Your session has ended. Please sign in again.")
    return sess


def set_auth_cookies(response: Response, access: str, refresh: str):
    response.set_cookie("access_token", access, httponly=True, secure=True, samesite="none", max_age=28800, path="/")
    response.set_cookie("refresh_token", refresh, httponly=True, secure=True, samesite="none", max_age=604800, path="/")


async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        h = request.headers.get("Authorization", "")
        if h.startswith("Bearer "):
            token = h[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token type")
        sess = await _require_active_session(payload.get("sid", ""))
        user = await db.users.find_one({"_id": ObjectId(payload["sub"])})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        user["id"] = str(user["_id"])
        user.pop("_id", None)
        user.pop("password_hash", None)
        user["sid"] = sess["sid"]
        request.state.sid = sess["sid"]
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


def require_role(*roles: str):
    async def _dep(user: dict = Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Forbidden")
        return user
    return _dep


# ---------- Models ----------
ROLES = [
    "super_admin", "admin", "senior_manager", "manager", "team_leader", "sales_executive",
    "telecaller", "reception", "hr", "accountant", "legal",
    "document_executive", "customer",
]


class UserOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    email: EmailStr
    name: str
    role: str
    phone: Optional[str] = None
    branch: Optional[str] = None
    permissions_override: Optional[dict] = None  # {module: {action: bool}} — overrides role default
    employee_id: Optional[str] = None
    designation: Optional[str] = None
    department: Optional[str] = None
    reports_to: Optional[str] = None
    team_id: Optional[str] = None
    voice_access: Optional[bool] = False
    voice_permissions: Optional[dict] = None
    created_at: Optional[str] = None


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    name: str
    role: str = "customer"
    phone: Optional[str] = None
    branch: Optional[str] = None


class GeoPoint(BaseModel):
    lat: float
    lng: float
    accuracy: Optional[float] = None
    address: Optional[str] = ""

    @field_validator("lat")
    @classmethod
    def _lat(cls, v):
        if not (-90 <= v <= 90):
            raise ValueError("Invalid latitude")
        return v

    @field_validator("lng")
    @classmethod
    def _lng(cls, v):
        if not (-180 <= v <= 180):
            raise ValueError("Invalid longitude")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    location: Optional[GeoPoint] = None   # mandatory GPS fix captured by the browser
    device: Optional[str] = ""


async def _reverse_geocode(lat: float, lng: float) -> str:
    """Best-effort address via OpenStreetMap Nominatim, cached by ~100 m grid."""
    key = f"{round(lat, 3)},{round(lng, 3)}"
    cached = await db.geocode_cache.find_one({"_id": key})
    if cached:
        return cached.get("address", "")
    address = ""
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get("https://nominatim.openstreetmap.org/reverse", params={"lat": lat, "lon": lng, "format": "jsonv2", "zoom": 17},
                                 headers={"User-Agent": "PropertyHubGroup-CRM/1.0 (location tracking)"})
            if r.status_code == 200:
                address = r.json().get("display_name", "") or ""
    except Exception as e:
        logger.warning(f"Reverse geocode failed: {e}")
    if address:
        await db.geocode_cache.update_one({"_id": key}, {"$set": {"address": address, "at": now_iso()}}, upsert=True)
    return address


def _client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    return xff.split(",")[0].strip() if xff else (request.client.host if request.client else "unknown")


def _device_label(ua: str) -> str:
    ua_l = (ua or "").lower()
    os_ = "Android" if "android" in ua_l else "iPhone/iPad" if ("iphone" in ua_l or "ipad" in ua_l) else "Windows" if "windows" in ua_l else "macOS" if "mac os" in ua_l else "Linux" if "linux" in ua_l else "Unknown OS"
    br = "Edge" if "edg/" in ua_l else "Chrome" if "chrome" in ua_l else "Safari" if "safari" in ua_l else "Firefox" if "firefox" in ua_l else "Browser"
    kind = "Mobile" if ("mobile" in ua_l or "android" in ua_l or "iphone" in ua_l) else "Desktop"
    return f"{kind} · {os_} · {br}"


async def _record_location(user: dict, sid: str, loc: GeoPoint, kind: str) -> dict:
    """Store a GPS point (login or periodic ping) and refresh the session's last-known location."""
    address = (loc.address or "").strip()[:300] or await _reverse_geocode(loc.lat, loc.lng) or f"{loc.lat:.5f}, {loc.lng:.5f}"
    now = _ist_now()
    doc = {"user_id": user["id"], "user_name": user.get("name", ""), "employee_id": user.get("employee_id", ""), "role": user.get("role", ""), "sid": sid,
           "lat": loc.lat, "lng": loc.lng, "accuracy": loc.accuracy, "address": address, "kind": kind,
           "at": now_iso(), "date_ist": now.date().isoformat(), "time_ist": now.strftime("%H:%M:%S")}
    await db.location_logs.insert_one(doc)
    await db.auth_sessions.update_one({"sid": sid}, {"$set": {"last_seen": now_iso(), "last_lat": loc.lat, "last_lng": loc.lng, "last_address": address, "last_location_at": now_iso()}})
    doc.pop("_id", None)
    return doc


async def _end_sessions(user_id: str, reason: str, keep_sid: Optional[str] = None):
    q: dict = {"user_id": user_id, "active": True}
    if keep_sid:
        q["sid"] = {"$ne": keep_sid}
    await db.auth_sessions.update_many(q, {"$set": {"active": False, "ended_at": now_iso(), "ended_reason": reason}})


class PropertyIn(BaseModel):
    title: str
    description: Optional[str] = ""
    property_type: str  # residential/commercial/plot/flat/villa/shop/office/warehouse/agricultural
    listing_type: str = "sale"  # sale/rent/lease
    price: float
    area_sqft: Optional[float] = None
    bedrooms: Optional[int] = 0
    bathrooms: Optional[int] = 0
    address: str
    city: str
    state: Optional[str] = ""
    pincode: Optional[str] = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    amenities: List[str] = []
    nearby: List[str] = []
    images: List[str] = []
    videos: List[str] = []
    floor_plans: List[str] = []
    status: str = "available"  # available/sold/rented/pending
    featured: bool = False
    # Sourcing / ownership contact
    owner_name: Optional[str] = ""
    owner_mobile: Optional[str] = ""
    sourcing_manager_name: Optional[str] = ""
    sourcing_manager_mobile: Optional[str] = ""


class PropertyOut(PropertyIn):
    id: str
    created_at: str
    updated_at: Optional[str] = None
    created_by: Optional[str] = None


class LeadIn(BaseModel):
    name: str
    email: Optional[EmailStr] = None
    phone: Mobile
    source: str = "website"  # website/manual/facebook/whatsapp/meta/email/instagram
    property_id: Optional[str] = None
    interest: Optional[str] = ""
    deal_type: Literal["sale", "rent", "lease"] = "sale"
    property_nature: Literal["new", "resale", ""] = ""  # only meaningful when deal_type == "sale"
    budget_min: Optional[float] = None
    budget_max: Optional[float] = None
    stage: str = "new"  # 10-stage journey: new/contacted/follow_up/site_visit/booking/sale_agreement/loan_documentation/loan_sanction/loan_disbursement/key_handover/lost
    temperature: Literal["cold", "warm", "hot"] = "warm"
    notes: Optional[str] = ""
    assigned_to: Optional[str] = None  # user id (staff)
    assigned_to_name: Optional[str] = None
    follow_up_date: Optional[str] = None  # ISO date "YYYY-MM-DD"
    dob: Optional[str] = None  # YYYY-MM-DD
    anniversary_date: Optional[str] = None  # YYYY-MM-DD
    city: Optional[str] = ""
    property_type: Optional[str] = ""


class LeadOut(LeadIn):
    id: str
    created_at: str
    updated_at: Optional[str] = None
    lead_code: Optional[str] = None
    created_by: Optional[str] = None
    created_by_name: Optional[str] = None
    lead_owner_id: Optional[str] = None
    assignment_type: Optional[str] = None       # self | manager_assigned
    assigned_by: Optional[str] = None
    assigned_by_name: Optional[str] = None
    reporting_manager_id: Optional[str] = None
    reporting_manager_name: Optional[str] = None
    team_id: Optional[str] = None
    team_name: Optional[str] = None
    reassignment_history: Optional[List[dict]] = None


class CustomerIn(BaseModel):
    name: str
    email: Optional[EmailStr] = None
    phone: Mobile
    customer_type: str = "buyer"  # buyer/seller/tenant/investor/owner
    address: Optional[str] = ""
    city: Optional[str] = ""
    notes: Optional[str] = ""


class CustomerOut(CustomerIn):
    id: str
    created_at: str


class StaffIn(BaseModel):
    name: str
    email: EmailStr
    phone: Mobile
    role: str
    designation: Optional[str] = ""
    department: Optional[str] = ""
    branch: Optional[str] = ""
    salary: Optional[float] = 0
    joining_date: Optional[str] = None
    status: str = "active"


class StaffOut(StaffIn):
    id: str
    created_at: str


class InquiryIn(BaseModel):
    name: str
    email: Annotated[Optional[EmailStr], BeforeValidator(lambda v: v.strip() if isinstance(v, str) and v.strip() else None)] = None
    phone: Mobile
    property_id: Optional[str] = None
    property_title: Optional[str] = ""
    message: Optional[str] = ""
    visit_date: Optional[str] = None


# ---------- Helpers ----------
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def doc_to_out(doc: dict) -> dict:
    doc["id"] = str(doc.pop("_id"))
    return doc


# ---------- Lead code & timeline helpers ----------
async def _next_lead_code() -> str:
    """Auto-assign human-friendly lead code like LD-1001, LD-1002…"""
    counter = await db.counters.find_one_and_update(
        {"_id": "lead_code"},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=True,
    )
    seq = (counter or {}).get("seq", 1)
    # Start at 1001 for prettier codes
    return f"LD-{1000 + seq}"


async def _log_timeline(lead_id: str, event_type: str, title: str, detail: str = "", user: dict = None):
    """Append an activity to lead_timeline."""
    entry = {
        "lead_id": lead_id,
        "event_type": event_type,  # created / status / assigned / followup / site_visit / comm / note / bulk
        "title": title,
        "detail": detail,
        "by": (user or {}).get("id", ""),
        "by_name": (user or {}).get("name", ""),
        "at": now_iso(),
    }
    await db.lead_timeline.insert_one(entry)


# ---------- Reporting hierarchy & lead visibility (backend RBAC) ----------
LEAD_ADMIN_ROLES = ("super_admin", "admin")                                        # see every lead
LEAD_ASSIGNER_ROLES = ("super_admin", "admin", "senior_manager", "manager", "team_leader")  # may assign to their reporting tree


def _oid_or_none(v):
    try:
        return ObjectId(v)
    except Exception:
        return None


async def _subtree_ids(uid: str) -> set:
    """uid + everyone who (transitively) reports to uid."""
    ids, frontier = {uid}, [uid]
    for _ in range(12):
        if not frontier:
            break
        docs = await db.users.find({"reports_to": {"$in": frontier}}, {"_id": 1}).to_list(5000)
        frontier = [str(d["_id"]) for d in docs if str(d["_id"]) not in ids]
        ids.update(frontier)
    return ids


async def _lead_scope(user: dict) -> Optional[dict]:
    """Mongo filter restricting leads to the user's reporting chain. None = unrestricted (admins)."""
    if user["role"] in LEAD_ADMIN_ROLES:
        return None
    ids = list(await _subtree_ids(user["id"]))
    return {"$or": [{"assigned_to": {"$in": ids}}, {"assigned_by": {"$in": ids}}, {"reporting_manager_id": {"$in": ids}}]}


def _and_q(q: Optional[dict], scope: Optional[dict]) -> dict:
    if scope is None:
        return q or {}
    return {"$and": [q, scope]} if q else dict(scope)


class _Scoped:
    """Thin wrapper that applies a visibility filter to every read on a collection."""
    def __init__(self, coll, scope: Optional[dict]):
        self.c, self.s = coll, scope

    def find(self, q=None, *a, **k):
        return self.c.find(_and_q(q, self.s), *a, **k)

    async def find_one(self, q, *a, **k):
        return await self.c.find_one(_and_q(q, self.s), *a, **k)

    async def count_documents(self, q=None):
        return await self.c.count_documents(_and_q(q, self.s))

    def aggregate(self, pipeline):
        return self.c.aggregate(([{"$match": self.s}] if self.s else []) + pipeline)

    async def distinct(self, key, q=None):
        return await self.c.distinct(key, _and_q(q, self.s))


async def _leads_for(user: dict) -> _Scoped:
    return _Scoped(db.leads, await _lead_scope(user))


async def _visible_lead_ids(user: dict) -> Optional[list]:
    scope = await _lead_scope(user)
    if scope is None:
        return None
    return [str(d["_id"]) for d in await db.leads.find(scope, {"_id": 1}).to_list(50000)]


async def _lead_child_scope(user: dict, owner_field: Optional[str] = None) -> Optional[dict]:
    """Filter for follow_ups / site_visits / timeline / comms: rows of visible leads (or owned by my tree)."""
    ids = await _visible_lead_ids(user)
    if ids is None:
        return None
    q = {"lead_id": {"$in": ids}}
    if owner_field:
        q = {"$or": [q, {owner_field: {"$in": list(await _subtree_ids(user["id"]))}}]}
    return q


async def _can_access_lead(user: dict, lead: dict) -> bool:
    if user["role"] in LEAD_ADMIN_ROLES:
        return True
    ids = await _subtree_ids(user["id"])
    return any((lead.get(f) or "") in ids for f in ("assigned_to", "assigned_by", "reporting_manager_id"))


async def _get_lead_or_403(lid: str, user: dict, include_deleted: bool = False) -> dict:
    oid = _oid_or_none(lid)
    doc = await db.leads.find_one({"_id": oid}) if oid else None
    if not doc or (doc.get("deleted_at") and not include_deleted):
        raise HTTPException(404, "Not found")
    if not await _can_access_lead(user, doc):
        raise HTTPException(403, "You are not authorised to access this lead")
    return doc


async def _owner_context(owner_id: str) -> dict:
    """Ownership fields derived from the owner's user record (reporting manager, team)."""
    oid = _oid_or_none(owner_id)
    u = (await db.users.find_one({"_id": oid}) if oid else None) or {}
    rm_oid, team_oid = _oid_or_none(u.get("reports_to")), _oid_or_none(u.get("team_id"))
    rm = await db.users.find_one({"_id": rm_oid}, {"name": 1}) if rm_oid else None
    team = await db.teams.find_one({"_id": team_oid}, {"name": 1}) if team_oid else None
    return {
        "lead_owner_id": owner_id or "", "assigned_to_name": u.get("name") or u.get("email") or "",
        "reporting_manager_id": u.get("reports_to") or "", "reporting_manager_name": (rm or {}).get("name", ""),
        "team_id": u.get("team_id") or "", "team_name": (team or {}).get("name", ""),
    }


async def _assert_can_assign(user: dict, target_id: str):
    if user["role"] in LEAD_ADMIN_ROLES or target_id == user["id"]:
        return
    if user["role"] not in LEAD_ASSIGNER_ROLES:
        raise HTTPException(403, "Only managers can assign leads to other staff")
    if target_id not in await _subtree_ids(user["id"]):
        raise HTTPException(403, "You can only assign leads to staff in your reporting team")


async def _assignment_fields(user: dict, owner_id: str, prev: Optional[dict] = None, reason: str = "") -> dict:
    """Fields to $set when a lead is (re)assigned; also returns a `_history` entry when prev is given."""
    ctx = await _owner_context(owner_id)
    self_gen = owner_id == user["id"]
    fields = {**ctx, "assigned_to": owner_id, "assigned_at": now_iso(), "assignment_type": "self" if self_gen else "manager_assigned",
              "assigned_by": "" if self_gen else user["id"], "assigned_by_name": "" if self_gen else user.get("name", "")}
    if prev is not None:
        fields["_history"] = {"from": prev.get("assigned_to") or "", "from_name": prev.get("assigned_to_name") or "", "to": owner_id,
                              "to_name": ctx["assigned_to_name"], "by": user["id"], "by_name": user.get("name", ""), "at": now_iso(), "reason": reason}
    return fields


async def _migrate_lead_ownership():
    """Back-fill ownership fields on existing leads (idempotent)."""
    async for d in db.leads.find({"assigned_to": {"$nin": [None, ""]}, "lead_owner_id": {"$exists": False}}):
        ctx = await _owner_context(d["assigned_to"])
        self_gen = d.get("created_by") == d["assigned_to"]
        await db.leads.update_one({"_id": d["_id"]}, {"$set": {
            **ctx, "assigned_to_name": d.get("assigned_to_name") or ctx["assigned_to_name"],
            "assignment_type": "self" if self_gen else "manager_assigned",
            "assigned_by": "" if self_gen else (d.get("created_by") or ""), "assigned_by_name": "" if self_gen else (d.get("created_by_name") or ""),
            "reassignment_history": d.get("reassignment_history") or [],
        }})


# ---------- Auth Routes ----------
@api.post("/auth/register", response_model=UserOut)
async def register(payload: RegisterIn, response: Response):
    email = payload.email.lower()
    # Public self-registration can only ever create a customer account; staff are created by admins in Users
    if payload.role != "customer":
        raise HTTPException(403, "Staff accounts are created by the administrator")
    if await db.users.find_one({"email": email}):
        raise HTTPException(400, "Email already registered")
    doc = {
        "email": email,
        "password_hash": hash_password(payload.password),
        "name": payload.name,
        "role": payload.role,
        "phone": payload.phone,
        "branch": payload.branch,
        "created_at": now_iso(),
    }
    res = await db.users.insert_one(doc)
    uid = str(res.inserted_id)
    return {"id": uid, "email": email, "name": payload.name, "role": payload.role, "phone": payload.phone, "branch": payload.branch, "created_at": doc["created_at"]}


@api.post("/auth/login", response_model=UserOut)
async def login(payload: LoginIn, response: Response, request: Request):
    email = payload.email.lower()
    xff = request.headers.get("x-forwarded-for", "")
    client_ip = xff.split(",")[0].strip() if xff else (request.client.host if request.client else "unknown")
    ident = f"{client_ip}:{email}"
    attempt = await db.login_attempts.find_one({"identifier": ident})
    if attempt and attempt.get("locked_until") and datetime.fromisoformat(attempt["locked_until"]) > datetime.now(timezone.utc):
        raise HTTPException(429, "Too many failed attempts. Try again later.")
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user["password_hash"]):
        count = (attempt.get("count", 0) if attempt else 0) + 1
        update = {"identifier": ident, "count": count, "updated_at": now_iso()}
        if count >= 5:
            update["locked_until"] = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
        await db.login_attempts.update_one({"identifier": ident}, {"$set": update}, upsert=True)
        raise HTTPException(401, "Invalid credentials")
    if user.get("active") is False:
        raise HTTPException(403, "This account is disabled")
    # Mandatory GPS: no session is issued without a browser location fix (IP geolocation is not accepted)
    if payload.location is None:
        raise HTTPException(428, GPS_REQUIRED_MSG)
    await db.login_attempts.delete_one({"identifier": ident})
    uid = str(user["_id"])
    now_utc = datetime.now(timezone.utc)
    # Convert to IST for time-of-day check (IST = UTC+5:30)
    now_ist = now_utc + timedelta(hours=5, minutes=30)
    # Read late-cutoff from settings (default 10:00)
    settings = await db.settings.find_one({"_id": "system"}) or {}
    cutoff_str = settings.get("late_cutoff_time", "10:00")
    try:
        ch, cm = [int(x) for x in cutoff_str.split(":")]
    except Exception:
        ch, cm = 10, 0
    is_late = (now_ist.hour, now_ist.minute) > (ch, cm)
    today = now_ist.date().isoformat()
    # Auto-mark attendance (only if no existing manual/auto entry for today)
    try:
        existing = await db.attendance.find_one({"staff_id": uid, "date": today})
        if not existing:
            await db.attendance.insert_one({
                "staff_id": uid,
                "staff_name": user.get("name", ""),
                "staff_email": email,
                "staff_role": user.get("role", ""),
                "staff_branch": user.get("branch", ""),
                "date": today,
                "status": "late" if is_late else "present",
                "reason": f"Logged in at {now_ist.strftime('%H:%M')} IST (cutoff {cutoff_str})" if is_late else "",
                "marked_by": uid,
                "marked_by_name": user.get("name", ""),
                "source": "auto_login",
                "created_at": now_iso(),
                "updated_at": now_iso(),
            })
    except Exception as e:
        logger.warning(f"Auto-attendance failed: {e}")
    # Open a session record for login-hours tracking
    session_id = None
    try:
        sess = await db.login_sessions.insert_one({
            "user_id": uid,
            "user_name": user.get("name", ""),
            "user_email": email,
            "date": today,
            "login_at": now_iso(),
            "logout_at": None,
            "duration_minutes": 0,
        })
        session_id = str(sess.inserted_id)
    except Exception as e:
        logger.warning(f"Login session record failed: {e}")
    # Single active session: terminate every other device, then open this one
    sid = secrets.token_urlsafe(24)
    await _end_sessions(uid, "replaced")
    ua = request.headers.get("user-agent", "")
    await db.auth_sessions.insert_one({
        "sid": sid, "user_id": uid, "user_name": user.get("name", ""), "user_email": email, "role": user["role"], "employee_id": user.get("employee_id", ""),
        "ip": client_ip, "user_agent": ua[:300], "device": payload.device or _device_label(ua), "login_at": now_iso(), "login_date_ist": today, "login_time_ist": now_ist.strftime("%H:%M:%S"),
        "last_seen": now_iso(), "active": True, "ended_at": None, "ended_reason": "", "hours_session_id": session_id,
    })
    user["id"] = uid
    loc = await _record_location(user, sid, payload.location, "login")
    await db.auth_sessions.update_one({"sid": sid}, {"$set": {"login_lat": loc["lat"], "login_lng": loc["lng"], "login_address": loc["address"]}})
    set_auth_cookies(response, create_access_token(uid, email, user["role"], sid), create_refresh_token(uid, sid))
    if session_id:
        response.set_cookie(
            "session_id",
            session_id,
            httponly=False,
            samesite="none",
            secure=True,
            max_age=60 * 60 * 24,
            path="/",
        )
    return {"id": uid, "email": email, "name": user["name"], "role": user["role"], "phone": user.get("phone"), "branch": user.get("branch"), "created_at": user.get("created_at"),
            "employee_id": user.get("employee_id"), "designation": user.get("designation"), "department": user.get("department"), "reports_to": user.get("reports_to"), "team_id": user.get("team_id")}


@api.post("/auth/logout")
async def logout(request: Request, response: Response, reason: str = "logout"):
    # End the auth session (single-device record) if the token is still readable
    tok = request.cookies.get("access_token") or (request.headers.get("Authorization", "")[7:] if request.headers.get("Authorization", "").startswith("Bearer ") else "")
    if tok:
        try:
            pl = jwt.decode(tok, JWT_SECRET, algorithms=[JWT_ALGO], options={"verify_exp": False})
            if pl.get("sid"):
                await db.auth_sessions.update_one({"sid": pl["sid"], "active": True}, {"$set": {"active": False, "ended_at": now_iso(), "ended_reason": reason if reason in ("logout", "gps_revoked") else "logout"}})
        except jwt.InvalidTokenError:
            pass
    # Close session if we know its id
    sid = request.cookies.get("session_id")
    if sid:
        try:
            sess = await db.login_sessions.find_one({"_id": ObjectId(sid)})
            if sess and not sess.get("logout_at"):
                login_at = datetime.fromisoformat(sess["login_at"].replace("Z", "+00:00"))
                now_utc = datetime.now(timezone.utc)
                mins = int((now_utc - login_at).total_seconds() / 60)
                await db.login_sessions.update_one(
                    {"_id": sess["_id"]},
                    {"$set": {"logout_at": now_iso(), "duration_minutes": max(0, mins)}},
                )
        except Exception as e:
            logger.warning(f"Session close failed: {e}")
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")
    response.delete_cookie("session_id", path="/")
    return {"ok": True}


@api.get("/auth/me", response_model=UserOut)
async def me(user: dict = Depends(get_current_user)):
    return user


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


@api.post("/auth/change-password")
async def change_password(payload: ChangePasswordIn, user: dict = Depends(get_current_user)):
    """Any authenticated user can change their own password."""
    if len(payload.new_password) < 8:
        raise HTTPException(400, "New password must be at least 8 characters")
    if payload.new_password == payload.current_password:
        raise HTTPException(400, "New password must be different from current password")
    db_user = await db.users.find_one({"_id": ObjectId(user["id"])})
    if not db_user:
        raise HTTPException(404, "User not found")
    if not verify_password(payload.current_password, db_user["password_hash"]):
        raise HTTPException(401, "Current password is incorrect")
    await db.users.update_one(
        {"_id": db_user["_id"]},
        {"$set": {"password_hash": hash_password(payload.new_password)}},
    )
    await _end_sessions(user["id"], "password_changed")
    logger.info(f"Password changed for user: {db_user['email']}")
    return {"ok": True, "message": "Password changed. Please sign in again on this device.", "relogin": True}


@api.post("/auth/refresh")
async def refresh(request: Request, response: Response):
    token = request.cookies.get("refresh_token")
    if not token:
        raise HTTPException(401, "No refresh token")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
        if payload.get("type") != "refresh":
            raise HTTPException(401, "Invalid token type")
        sess = await _require_active_session(payload.get("sid", ""))
        user = await db.users.find_one({"_id": ObjectId(payload["sub"])})
        if not user:
            raise HTTPException(401, "User not found")
        access = create_access_token(str(user["_id"]), user["email"], user["role"], sess["sid"])
        response.set_cookie("access_token", access, httponly=True, secure=True, samesite="none", max_age=28800, path="/")
        return {"ok": True}
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid token")


# ---------- Properties (public read, admin write) ----------
@api.get("/properties")
async def list_properties(
    listing_type: Optional[str] = None,
    property_type: Optional[str] = None,
    city: Optional[str] = None,
    featured: Optional[bool] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    bedrooms: Optional[str] = None,      # "0" = 1 RK/studio, "1".."3", "4" = 4+
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    limit: int = 60,
    skip: int = 0,
):
    q = {}
    if listing_type:
        q["listing_type"] = listing_type
    if property_type:
        q["property_type"] = property_type
    if city:
        q["city"] = {"$regex": f"^{re.escape(city.strip())}$", "$options": "i"}
    if featured is not None:
        q["featured"] = featured
    if status:
        q["status"] = status
    if bedrooms not in (None, "", "all"):
        try:
            b = int(bedrooms)
            q["bedrooms"] = {"$gte": 4} if b >= 4 else b
        except ValueError:
            pass
    price_q: dict = {}
    if min_price is not None:
        price_q["$gte"] = min_price
    if max_price is not None:
        price_q["$lte"] = max_price
    if price_q:
        q["price"] = price_q
    if search:
        q["$or"] = [
            {"title": {"$regex": search, "$options": "i"}},
            {"description": {"$regex": search, "$options": "i"}},
            {"address": {"$regex": search, "$options": "i"}},
            {"city": {"$regex": search, "$options": "i"}},
        ]
    total = await db.properties.count_documents(q)
    docs = await db.properties.find(q).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    cities = sorted({(c or "").strip().title() for c in await db.properties.distinct("city") if c and c.strip()})
    return {"total": total, "items": [doc_to_out(d) for d in docs], "cities": cities}


@api.get("/properties/{pid}")
async def get_property(pid: str):
    try:
        doc = await db.properties.find_one({"_id": ObjectId(pid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not doc:
        raise HTTPException(404, "Not found")
    return doc_to_out(doc)


@api.post("/properties", response_model=PropertyOut)
async def create_property(p: PropertyIn, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "sales_executive"))):
    doc = p.model_dump()
    doc["created_at"] = now_iso()
    doc["created_by"] = user["id"]
    res = await db.properties.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    return doc


@api.put("/properties/{pid}", response_model=PropertyOut)
async def update_property(pid: str, p: PropertyIn, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "sales_executive"))):
    update = p.model_dump()
    update["updated_at"] = now_iso()
    r = await db.properties.update_one({"_id": ObjectId(pid)}, {"$set": update})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    doc = await db.properties.find_one({"_id": ObjectId(pid)})
    return doc_to_out(doc)


@api.delete("/properties/{pid}")
async def delete_property(pid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    r = await db.properties.delete_one({"_id": ObjectId(pid)})
    if r.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


# ---------- Leads ----------
@api.get("/leads")
async def list_leads(stage: Optional[str] = None, source: Optional[str] = None, search: Optional[str] = None, user: dict = Depends(get_current_user)):
    asyncio.create_task(_auto_transfer_sweep())
    q = {"deleted_at": {"$exists": False}}
    if stage:
        q["stage"] = stage
    if source:
        q["source"] = source
    if search:
        q["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"phone": {"$regex": search, "$options": "i"}},
            {"email": {"$regex": search, "$options": "i"}},
            {"lead_code": {"$regex": search, "$options": "i"}},
        ]
    # Visibility follows the reporting hierarchy (admins: all)
    q = _and_q(q, await _lead_scope(user))
    docs = await db.leads.find(q).sort("created_at", -1).limit(500).to_list(500)
    now = datetime.now(timezone.utc)
    out = []
    for d in docs:
        d = doc_to_out(d)
        # aging_days from created_at
        try:
            created = datetime.fromisoformat(d["created_at"].replace("Z", "+00:00"))
            d["aging_days"] = max(0, (now - created).days)
        except Exception:
            d["aging_days"] = 0
        out.append(d)
    return out


@api.post("/leads", response_model=LeadOut)
async def create_lead(p: LeadIn, request: Request, user: dict = Depends(get_current_user)):
    # Duplicate detection by mobile (10-digit match)
    dup_q = {"phone": p.phone, "deleted_at": {"$exists": False}}
    existing = await db.leads.find_one(dup_q)
    force = (request.query_params.get("force") or "").lower() in ("1", "true", "yes")
    if existing and not force:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "DUPLICATE_PHONE",
                "message": f"A lead with phone {p.phone} already exists.",
                "existing_lead_id": str(existing["_id"]),
                "existing_lead_name": existing.get("name", ""),
                "existing_lead_code": existing.get("lead_code", ""),
            },
        )

    doc = p.model_dump()
    owner = p.assigned_to or user["id"]
    await _assert_can_assign(user, owner)
    doc.update(await _assignment_fields(user, owner))
    doc["reassignment_history"] = []
    doc["created_at"] = now_iso()
    doc["created_by"] = user["id"]
    doc["created_by_name"] = user.get("name", "")
    doc["lead_code"] = await _next_lead_code()
    res = await db.leads.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)

    await _log_timeline(
        lead_id=doc["id"],
        event_type="created",
        title=f"Lead created ({doc['lead_code']})",
        detail=f"Source: {doc.get('source','')} · Stage: {doc.get('stage','new')} · {'Self generated' if doc['assignment_type'] == 'self' else 'Manager assigned'}",
        user=user,
    )
    await _log_timeline(
        lead_id=doc["id"],
        event_type="assigned",
        title=f"Owner: {doc.get('assigned_to_name','—')}" + ("" if doc["assignment_type"] == "self" else f" (assigned by {user.get('name','')})"),
        user=user,
    )
    asyncio.create_task(_lead_ai_auto(doc.get("id") or str(doc.get("_id", "")), user))
    return doc


# Public inquiry endpoint (creates a lead)
@api.post("/inquiries")
async def create_inquiry(inq: InquiryIn):
    doc = {
        "name": inq.name,
        "email": inq.email,
        "phone": inq.phone,
        "source": "website",
        "property_id": inq.property_id,
        "interest": inq.property_title or "",
        "stage": "new",
        "temperature": "warm",
        "notes": (inq.message or "") + (f" | Visit: {inq.visit_date}" if inq.visit_date else ""),
        "created_at": now_iso(), "created_by": "system", "created_by_name": "Website", "reassignment_history": [], "lead_code": await _next_lead_code(),
    }
    sys_user = {"id": "system", "name": "Website"}
    existing = await db.leads.find_one({"phone": inq.phone, "deleted_at": {"$exists": False}})
    if existing:
        await db.leads.update_one({"_id": existing["_id"]}, {"$set": {"updated_at": now_iso(), "last_website_inquiry_at": now_iso()}, "$push": {"website_inquiries": {"property_id": inq.property_id, "property_title": inq.property_title, "message": inq.message, "visit_date": inq.visit_date, "at": now_iso()}}})
        await _log_timeline(str(existing["_id"]), "comm", "New website enquiry (existing lead)", f"{inq.property_title or ''} · {inq.message or ''}".strip(" ·"), sys_user)
        await _lead_alert_create(existing, "website", {"property_title": inq.property_title or ""}, repeat=True)
        asyncio.create_task(_send_inquiry_receipt(str(existing["_id"]), inq, existing.get("lead_code", ""), existing.get("assigned_to_name", "")))
        return {"ok": True}
    doc = await _apply_routing(doc, "website", "Website")
    res = await db.leads.insert_one(doc)
    lid = str(res.inserted_id)
    await _log_timeline(lid, "created", f"Lead created from website enquiry ({doc['lead_code']})", inq.property_title or "", sys_user)
    if doc.get("assigned_to"):
        await _log_timeline(lid, "transfer", f"Auto-assigned to {doc.get('assigned_to_name', '')}", "Round robin · on-duty staff" if doc.get("assignment_type") == "round_robin" else "Fallback assignee (nobody on duty)", sys_user)
    await _lead_alert_create({**doc, "_id": res.inserted_id}, "website", {"property_title": inq.property_title or ""})
    asyncio.create_task(_send_inquiry_receipt(lid, inq, doc["lead_code"], doc.get("assigned_to_name", "")))
    return {"ok": True}


# ---------- External Lead Webhooks (Meta/Facebook/Instagram/Email) ----------
WEBHOOK_TOKEN = os.environ.get("WEBHOOK_TOKEN", "")


def _check_webhook_token(request: Request):
    """Optional shared-secret check. If WEBHOOK_TOKEN env is set, incoming
    webhooks must provide it via ?token=... or X-Webhook-Token header."""
    if not WEBHOOK_TOKEN:
        return
    provided = request.query_params.get("token") or request.headers.get("x-webhook-token")
    if provided != WEBHOOK_TOKEN:
        raise HTTPException(401, "Invalid webhook token")


async def _create_lead_from_external(source: str, payload: dict) -> dict:
    """Normalise arbitrary external payload keys into a Lead document."""
    def pick(*keys):
        for k in keys:
            if k in payload and payload[k]:
                return payload[k]
        return ""

    name = pick("name", "full_name", "full name", "first_name", "sender_name") or "Unknown Lead"
    phone = pick("phone", "phone_number", "mobile", "whatsapp", "contact_number", "phone number")
    email = pick("email", "email_address", "from_email", "sender_email") or None
    interest = pick("interest", "property", "property_type", "message", "subject", "campaign", "ad_name") or ""
    budget_raw = pick("budget", "budget_range", "price_range")
    notes_bits = [f"[{source}]"]
    if payload.get("form_name"):
        notes_bits.append(f"form={payload['form_name']}")
    if payload.get("campaign_name"):
        notes_bits.append(f"campaign={payload['campaign_name']}")
    if payload.get("ad_name"):
        notes_bits.append(f"ad={payload['ad_name']}")
    if payload.get("message"):
        notes_bits.append(str(payload["message"])[:800])
    if budget_raw:
        notes_bits.append(f"budget={budget_raw}")

    doc = {
        "name": str(name).strip(),
        "email": email,
        "phone": str(phone).strip(),
        "source": source,
        "interest": str(interest)[:500],
        "stage": "new",
        "temperature": "warm",
        "notes": " · ".join(notes_bits),
        "external_id": pick("id", "leadgen_id", "lead_id"),
        "external_payload": payload,
        "created_at": now_iso(),
    }
    res = await db.leads.insert_one(doc)
    return {"ok": True, "lead_id": str(res.inserted_id), "source": source}


@api.get("/webhooks/{provider}")
async def webhook_verify(provider: str, request: Request):
    """Facebook / Meta webhook subscription verification handshake.
    Returns hub.challenge if hub.verify_token matches WEBHOOK_TOKEN (or accepts any if unset)."""
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    expected = (os.environ.get("META_VERIFY_TOKEN") or "").strip() or WEBHOOK_TOKEN
    if provider == "meta-leads" and not (os.environ.get("META_VERIFY_TOKEN") or "").strip():
        raise HTTPException(503, "META_VERIFY_TOKEN is not configured")
    if mode == "subscribe" and challenge and (not expected or token == expected):
        return int(challenge) if challenge.isdigit() else challenge
    raise HTTPException(403, "Verification failed")


@api.post("/webhooks/facebook")
async def webhook_facebook(request: Request):
    _check_webhook_token(request)
    body = await request.json()
    created = []

    # Handle Facebook Lead Ads Webhook shape: { entry: [{changes: [{value: {field_data: [...]}}]}]}
    if isinstance(body, dict) and "entry" in body:
        for entry in body.get("entry", []):
            for change in entry.get("changes", []):
                val = change.get("value", {})
                flat = {}
                for f in val.get("field_data", []) or []:
                    key = f.get("name") or ""
                    vals = f.get("values") or []
                    flat[key] = vals[0] if vals else ""
                # extra context
                for k in ("form_id", "leadgen_id", "campaign_name", "ad_name", "form_name"):
                    if k in val:
                        flat[k] = val[k]
                result = await _create_lead_from_external("facebook", flat)
                created.append(result["lead_id"])
    else:
        # Assume Zapier/Meta-flat shape
        result = await _create_lead_from_external("facebook", body if isinstance(body, dict) else {"raw": body})
        created.append(result["lead_id"])

    return {"ok": True, "leads_created": len(created), "ids": created}


@api.post("/webhooks/meta")
async def webhook_meta(request: Request):
    """Alias for Facebook — Meta business platform lead ads."""
    return await webhook_facebook(request)


@api.post("/webhooks/instagram")
async def webhook_instagram(request: Request):
    _check_webhook_token(request)
    body = await request.json()
    return await _create_lead_from_external("instagram", body if isinstance(body, dict) else {"raw": body})


@api.post("/webhooks/email")
async def webhook_email(request: Request):
    """Generic email-parsed webhook. Accepts JSON with keys: from_name, from_email,
    subject, body, phone. Compatible with Zapier, Make, Cloudflare Email Workers etc."""
    _check_webhook_token(request)
    body = await request.json()
    if not isinstance(body, dict):
        body = {"raw": str(body)}
    body.setdefault("name", body.get("from_name") or body.get("from") or "")
    body.setdefault("email", body.get("from_email") or body.get("from"))
    return await _create_lead_from_external("email", body)


@api.post("/webhooks/generic")
async def webhook_generic(request: Request):
    _check_webhook_token(request)
    body = await request.json()
    return await _create_lead_from_external("generic", body if isinstance(body, dict) else {"raw": body})


@api.put("/leads/{lid}", response_model=LeadOut)
async def update_lead(lid: str, p: LeadIn, user: dict = Depends(get_current_user)):
    old = await _get_lead_or_403(lid, user)
    oid = old["_id"]
    update = p.model_dump()
    update["updated_at"] = now_iso()
    new_owner = update.get("assigned_to") or old.get("assigned_to") or ""
    reassigned = bool(new_owner) and new_owner != (old.get("assigned_to") or "")
    hist = None
    if reassigned:
        await _assert_can_assign(user, new_owner)
        fields = await _assignment_fields(user, new_owner, prev=old)
        hist = fields.pop("_history")
        update.update(fields)
    else:
        # ownership fields are managed server-side; never let a plain edit alter them
        for k in ("assigned_to", "assigned_to_name"):
            update[k] = old.get(k)
    await db.leads.update_one({"_id": oid}, {"$set": update, **({"$push": {"reassignment_history": hist}} if hist else {})})
    # Timeline diffs
    if old.get("stage") != update.get("stage"):
        await _log_timeline(lid, "status", f"Stage: {old.get('stage','—')} → {update.get('stage')}", user=user)
        await db.leads.update_one({"_id": oid}, {"$push": {"journey_history": {"from": old.get("stage"), "to": update.get("stage"), "note": "", "at": now_iso(), "by": user["id"], "by_name": user.get("name", "")}}})
    if update.get("assigned_to") and update.get("assigned_to") != old.get("assigned_to"):
        await db.leads.update_one({"_id": oid}, {"$set": {"assigned_at": now_iso(), "auto_transfer_checked_for": None}})
    if reassigned:
        await _log_timeline(lid, "assigned", f"Reassigned: {hist['from_name'] or '—'} → {hist['to_name']}", f"by {user.get('name','')}", user=user)
        await _fu_reassign_for_lead(lid, new_owner, hist["to_name"], user)
    doc = await db.leads.find_one({"_id": oid})
    asyncio.create_task(_lead_ai_auto(lid, user))
    return doc_to_out(doc)


@api.delete("/leads/{lid}")
async def delete_lead(lid: str, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "team_leader", "sales_executive", "telecaller"))):
    """Soft-delete: move to recycle bin (super_admin can restore)."""
    await _get_lead_or_403(lid, user)
    oid = ObjectId(lid)
    r = await db.leads.update_one(
        {"_id": oid, "deleted_at": {"$exists": False}},
        {"$set": {
            "deleted_at": now_iso(),
            "deleted_by": user["id"],
            "deleted_by_name": user.get("name", ""),
            "deleted_by_role": user.get("role", ""),
        }},
    )
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True, "moved_to": "recycle_bin"}


@api.get("/leads/trash/list")
async def list_deleted_leads(user: dict = Depends(require_role("super_admin"))):
    docs = await db.leads.find({"deleted_at": {"$exists": True}}).sort("deleted_at", -1).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


class RestoreLeadIn(BaseModel):
    assigned_to: Optional[str] = None
    assigned_to_name: Optional[str] = None


@api.post("/leads/trash/{lid}/restore")
async def restore_lead(lid: str, payload: RestoreLeadIn, user: dict = Depends(require_role("super_admin"))):
    try:
        oid = ObjectId(lid)
    except Exception:
        raise HTTPException(404, "Not found")
    unset = {"deleted_at": "", "deleted_by": "", "deleted_by_name": "", "deleted_by_role": ""}
    set_ = {"restored_at": now_iso(), "restored_by": user["id"]}
    if payload.assigned_to is not None and payload.assigned_to:
        set_.update({k: v for k, v in (await _assignment_fields(user, payload.assigned_to)).items()})
    r = await db.leads.update_one({"_id": oid, "deleted_at": {"$exists": True}}, {"$set": set_, "$unset": unset})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found or not in bin")
    doc = await db.leads.find_one({"_id": oid})
    return doc_to_out(doc)


@api.delete("/leads/trash/{lid}/purge")
async def purge_lead(lid: str, user: dict = Depends(require_role("super_admin"))):
    """Permanent deletion — only super_admin."""
    try:
        oid = ObjectId(lid)
    except Exception:
        raise HTTPException(404, "Not found")
    r = await db.leads.delete_one({"_id": oid, "deleted_at": {"$exists": True}})
    if r.deleted_count == 0:
        raise HTTPException(404, "Not found in bin")
    for coll in (db.follow_ups, db.site_visits, db.lead_timeline, db.lead_communications):
        await coll.delete_many({"lead_id": lid})
    await db.call_logs.delete_many({"entity_type": "lead", "entity_id": lid})
    await db.comm_logs.delete_many({"lead_id": lid})
    rooms = [str(r["_id"]) for r in await db.chat_rooms.find({"type": "lead", "lead_id": lid}, {"_id": 1}).to_list(10)]
    if rooms:
        await db.chat_messages.delete_many({"room_id": {"$in": rooms}})
        await db.chat_rooms.delete_many({"type": "lead", "lead_id": lid})
    return {"ok": True, "purged": True}


@api.post("/leads/trash/empty")
async def empty_trash(user: dict = Depends(require_role("super_admin"))):
    ids = [str(d["_id"]) for d in await db.leads.find({"deleted_at": {"$exists": True}}, {"_id": 1}).to_list(100000)]
    r = await db.leads.delete_many({"deleted_at": {"$exists": True}})
    if ids:
        for coll in (db.follow_ups, db.site_visits, db.lead_timeline, db.lead_communications):
            await coll.delete_many({"lead_id": {"$in": ids}})
        await db.call_logs.delete_many({"entity_type": "lead", "entity_id": {"$in": ids}})
        await db.comm_logs.delete_many({"lead_id": {"$in": ids}})
        rooms = [str(x["_id"]) for x in await db.chat_rooms.find({"type": "lead", "lead_id": {"$in": ids}}, {"_id": 1}).to_list(100000)]
        if rooms:
            await db.chat_messages.delete_many({"room_id": {"$in": rooms}})
            await db.chat_rooms.delete_many({"_id": {"$in": [ObjectId(x) for x in rooms]}})
    return {"ok": True, "purged": r.deleted_count}


# ---------- User Management (role hierarchy) ----------
# Super Admin → creates anyone (including Admins).
# Admin       → creates Manager, Team Leader, Sales Executive, Telecaller, Reception, HR, Accountant, Legal, Document Executive, Customer.
# Anyone else → cannot create users.

USER_HIERARCHY_ALLOWED = {
    "super_admin": {"admin", "senior_manager", "manager", "team_leader", "sales_executive", "telecaller", "reception", "hr", "accountant", "legal", "document_executive", "customer", "super_admin"},
    "admin": {"senior_manager", "manager", "team_leader", "sales_executive", "telecaller", "reception", "hr", "accountant", "legal", "document_executive", "customer"},
}


def _can_create_role(creator_role: str, target_role: str) -> bool:
    allowed = USER_HIERARCHY_ALLOWED.get(creator_role, set())
    return target_role in allowed


class UserAdminCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    name: str
    role: str
    phone: OptionalMobile = ""
    branch: Optional[str] = ""
    employee_id: Optional[str] = ""
    designation: Optional[str] = ""
    department: Optional[str] = ""
    reports_to: Optional[str] = ""     # user id of reporting manager
    team_id: Optional[str] = ""


class UserAdminUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    phone: Optional[str] = None
    branch: Optional[str] = None
    password: Optional[str] = None
    active: Optional[bool] = None
    employee_id: Optional[str] = None
    designation: Optional[str] = None
    department: Optional[str] = None
    reports_to: Optional[str] = None
    team_id: Optional[str] = None


HIER_FIELDS = ("employee_id", "designation", "department", "reports_to", "team_id")


async def _validate_reports_to(uid: Optional[str], reports_to: str):
    """Reporting manager must exist, must not be self, and must not create a cycle."""
    if not reports_to:
        return
    if uid and reports_to == uid:
        raise HTTPException(400, "A user cannot report to themselves")
    mgr_oid = _oid_or_none(reports_to)
    mgr = await db.users.find_one({"_id": mgr_oid}, {"role": 1}) if mgr_oid else None
    if not mgr:
        raise HTTPException(400, "Reporting manager not found")
    if uid and reports_to in await _subtree_ids(uid):
        raise HTTPException(400, "Invalid hierarchy: that person already reports to this user")


async def _validate_team_id(team_id: str):
    if team_id and not (_oid_or_none(team_id) and await db.teams.find_one({"_id": ObjectId(team_id)}, {"_id": 1})):
        raise HTTPException(400, "Team not found")


async def _next_employee_id() -> str:
    c = await db.counters.find_one_and_update({"_id": "employee_id"}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
    return f"PHG-{100 + (c or {}).get('seq', 1):04d}"


@api.get("/users")
async def list_users(user: dict = Depends(require_role("super_admin", "admin"))):
    docs = await db.users.find({}).sort("created_at", -1).limit(500).to_list(500)
    out = []
    for d in docs:
        d["id"] = str(d.pop("_id"))
        d.pop("password_hash", None)
        out.append(d)
    return out


@api.post("/users")
async def admin_create_user(payload: UserAdminCreate, user: dict = Depends(require_role("super_admin", "admin"))):
    if payload.role not in ROLES:
        raise HTTPException(400, "Invalid role")
    if not _can_create_role(user["role"], payload.role):
        raise HTTPException(403, f"{user['role']} cannot create users with role '{payload.role}'")
    email = payload.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(400, "Email already registered")
    await _validate_reports_to(None, payload.reports_to or "")
    await _validate_team_id(payload.team_id or "")
    doc = {
        "email": email,
        "password_hash": hash_password(payload.password),
        "name": payload.name,
        "role": payload.role,
        "phone": payload.phone,
        "branch": payload.branch,
        "employee_id": (payload.employee_id or "").strip() or await _next_employee_id(),
        "designation": payload.designation or "",
        "department": payload.department or "",
        "reports_to": payload.reports_to or "",
        "team_id": payload.team_id or "",
        "active": True,
        "created_at": now_iso(),
        "created_by": user["id"],
        "created_by_name": user.get("name", ""),
    }
    res = await db.users.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    doc.pop("password_hash", None)
    return doc


@api.put("/users/{uid}")
async def admin_update_user(uid: str, payload: UserAdminUpdate, user: dict = Depends(require_role("super_admin", "admin"))):
    try:
        oid = ObjectId(uid)
    except Exception:
        raise HTTPException(404, "Not found")
    target = await db.users.find_one({"_id": oid})
    if not target:
        raise HTTPException(404, "Not found")
    # An Admin cannot edit a Super Admin or another Admin (only Super Admin can).
    if user["role"] == "admin" and target.get("role") in ("super_admin", "admin"):
        raise HTTPException(403, "Admins cannot modify Admin or Super Admin accounts")
    upd = {}
    if payload.name is not None:
        upd["name"] = payload.name
    if payload.phone is not None:
        upd["phone"] = payload.phone
    if payload.branch is not None:
        upd["branch"] = payload.branch
    if payload.active is not None:
        upd["active"] = payload.active
    for f in HIER_FIELDS:
        v = getattr(payload, f)
        if v is not None:
            upd[f] = v.strip() if isinstance(v, str) else v
    if "reports_to" in upd:
        await _validate_reports_to(uid, upd["reports_to"])
    if "team_id" in upd:
        await _validate_team_id(upd["team_id"])
    if payload.role is not None:
        if payload.role not in ROLES:
            raise HTTPException(400, "Invalid role")
        if not _can_create_role(user["role"], payload.role):
            raise HTTPException(403, f"{user['role']} cannot assign role '{payload.role}'")
        upd["role"] = payload.role
    if payload.password:
        upd["password_hash"] = hash_password(payload.password)
    upd["updated_at"] = now_iso()
    upd["updated_by"] = user["id"]
    await db.users.update_one({"_id": oid}, {"$set": upd})
    if payload.password or payload.active is False:
        await _end_sessions(uid, "password_changed" if payload.password else "disabled")
    if any(k in upd for k in ("reports_to", "team_id", "name")):
        ctx = await _owner_context(uid)
        await db.leads.update_many({"assigned_to": uid}, {"$set": {k: ctx[k] for k in ("reporting_manager_id", "reporting_manager_name", "team_id", "team_name", "assigned_to_name")}})
    doc = await db.users.find_one({"_id": oid})
    doc["id"] = str(doc.pop("_id"))
    doc.pop("password_hash", None)
    return doc


# ---------- Teams & reporting hierarchy ----------
class TeamIn(BaseModel):
    name: str
    manager_id: Optional[str] = ""
    department: Optional[str] = ""


@api.get("/teams")
async def list_teams(user: dict = Depends(get_current_user)):
    docs = await db.teams.find({}).sort("name", 1).to_list(500)
    counts = {r["_id"]: r["n"] for r in await db.users.aggregate([{"$match": {"team_id": {"$nin": [None, ""]}}}, {"$group": {"_id": "$team_id", "n": {"$sum": 1}}}]).to_list(500)}
    return [{"members": counts.get(str(d["_id"]), 0), **doc_to_out(d)} for d in docs]


@api.post("/teams")
async def create_team(p: TeamIn, user: dict = Depends(require_role("super_admin", "admin"))):
    if not p.name.strip():
        raise HTTPException(400, "Team name required")
    mgr_oid = _oid_or_none(p.manager_id)
    mgr = await db.users.find_one({"_id": mgr_oid}, {"name": 1}) if mgr_oid else None
    doc = {"name": p.name.strip(), "manager_id": p.manager_id if mgr else "", "manager_name": (mgr or {}).get("name", ""),
           "department": p.department or "", "created_at": now_iso(), "created_by": user["id"]}
    res = await db.teams.insert_one(doc)
    return doc_to_out({**doc, "_id": res.inserted_id})


@api.put("/teams/{tid}")
async def update_team(tid: str, p: TeamIn, user: dict = Depends(require_role("super_admin", "admin"))):
    oid = _oid_or_none(tid)
    if not oid or not await db.teams.find_one({"_id": oid}):
        raise HTTPException(404, "Not found")
    mgr_oid = _oid_or_none(p.manager_id)
    mgr = await db.users.find_one({"_id": mgr_oid}, {"name": 1}) if mgr_oid else None
    upd = {"name": p.name.strip(), "manager_id": p.manager_id if mgr else "", "manager_name": (mgr or {}).get("name", ""), "department": p.department or "", "updated_at": now_iso()}
    await db.teams.update_one({"_id": oid}, {"$set": upd})
    await db.leads.update_many({"team_id": tid}, {"$set": {"team_name": upd["name"]}})
    return doc_to_out(await db.teams.find_one({"_id": oid}))


@api.delete("/teams/{tid}")
async def delete_team(tid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    oid = _oid_or_none(tid)
    if not oid:
        raise HTTPException(404, "Not found")
    if await db.users.count_documents({"team_id": tid}):
        raise HTTPException(400, "Move the team's members to another team first")
    await db.teams.delete_one({"_id": oid})
    return {"ok": True}


@api.get("/hierarchy")
async def hierarchy_tree(user: dict = Depends(get_current_user)):
    """Reporting tree. Admins see the whole company; others see their own subtree."""
    users = await db.users.find({"role": {"$ne": "customer"}}, {"password_hash": 0}).to_list(5000)
    teams = {str(t["_id"]): t.get("name", "") for t in await db.teams.find({}, {"name": 1}).to_list(500)}
    nodes = {}
    for u in users:
        uid = str(u["_id"])
        nodes[uid] = {"id": uid, "name": u.get("name") or u.get("email", ""), "email": u.get("email", ""), "role": u.get("role", ""), "designation": u.get("designation", ""),
                      "employee_id": u.get("employee_id", ""), "department": u.get("department", ""), "team_id": u.get("team_id", ""), "team_name": teams.get(u.get("team_id") or "", ""),
                      "reports_to": u.get("reports_to") or "", "active": u.get("active", True) is not False, "children": []}
    for n in nodes.values():
        parent = nodes.get(n["reports_to"])
        if parent and parent["id"] != n["id"]:
            parent["children"].append(n)
    allowed = None if user["role"] in LEAD_ADMIN_ROLES else await _subtree_ids(user["id"])
    if allowed is None:
        roots = [n for n in nodes.values() if not nodes.get(n["reports_to"])]
    else:
        roots = [nodes[user["id"]]] if user["id"] in nodes else []
    order = {r: i for i, r in enumerate(ROLES)}
    def sort_tree(lst):
        lst.sort(key=lambda n: (order.get(n["role"], 99), n["name"].lower()))
        for n in lst:
            sort_tree(n["children"])
    sort_tree(roots)
    return {"roots": roots, "teams": [{"id": k, "name": v} for k, v in teams.items()], "my_tree_ids": sorted(allowed) if allowed else None}


@api.delete("/users/{uid}")
async def admin_delete_user(uid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    try:
        oid = ObjectId(uid)
    except Exception:
        raise HTTPException(404, "Not found")
    if uid == user["id"]:
        raise HTTPException(400, "Cannot delete your own account")
    target = await db.users.find_one({"_id": oid})
    if not target:
        raise HTTPException(404, "Not found")
    if user["role"] == "admin" and target.get("role") in ("super_admin", "admin"):
        raise HTTPException(403, "Admins cannot delete Admin or Super Admin accounts")
    if target.get("role") == "super_admin":
        # count how many super admins exist — refuse to delete the last one
        remaining = await db.users.count_documents({"role": "super_admin"})
        if remaining <= 1:
            raise HTTPException(400, "Cannot delete the last Super Admin")
    await db.users.delete_one({"_id": oid})
    return {"ok": True}


@api.get("/users/allowed-roles")
async def users_allowed_roles(user: dict = Depends(require_role("super_admin", "admin"))):
    return {"allowed_roles": sorted(list(USER_HIERARCHY_ALLOWED.get(user["role"], set())))}


class UserPermissionsUpdate(BaseModel):
    permissions_override: Optional[dict] = None  # {module: {action: bool}}; None or {} clears override


@api.get("/users/{uid}/permissions")
async def get_user_permissions(uid: str, user: dict = Depends(require_role("super_admin"))):
    """Fetch a specific user's effective permissions: role-default + per-user override."""
    try:
        oid = ObjectId(uid)
    except Exception:
        raise HTTPException(404, "Not found")
    target = await db.users.find_one({"_id": oid})
    if not target:
        raise HTTPException(404, "User not found")
    matrix_doc = await db.permissions.find_one({"_id": "matrix"}) or {"roles": DEFAULT_PERMISSIONS}
    role_default = matrix_doc.get("roles", DEFAULT_PERMISSIONS).get(target["role"], {})
    return {
        "user_id": str(target["_id"]),
        "user_name": target.get("name"),
        "user_email": target.get("email"),
        "role": target.get("role"),
        "modules": MODULES,
        "actions": ACTIONS,
        "role_default": role_default,
        "override": target.get("permissions_override") or {},
    }


@api.put("/users/{uid}/permissions")
async def update_user_permissions(uid: str, payload: UserPermissionsUpdate, user: dict = Depends(require_role("super_admin"))):
    """Super Admin sets a per-user permission override. Pass empty dict or None to clear."""
    try:
        oid = ObjectId(uid)
    except Exception:
        raise HTTPException(404, "Not found")
    target = await db.users.find_one({"_id": oid})
    if not target:
        raise HTTPException(404, "User not found")
    override = payload.permissions_override or {}
    # Sanitize: only allow known modules + actions with boolean values
    clean = {}
    for m, actions in override.items():
        if m not in MODULES or not isinstance(actions, dict):
            continue
        clean[m] = {a: bool(actions.get(a)) for a in ACTIONS if a in actions}
    await db.users.update_one(
        {"_id": oid},
        {"$set": {"permissions_override": clean, "permissions_override_updated_at": now_iso()}},
    )
    logger.info(f"Super Admin {user['email']} updated permissions for {target['email']}")
    return {"ok": True, "override": clean}





@api.get("/leads/reminders/upcoming")
async def upcoming_reminders(days: int = 1, user: dict = Depends(get_current_user)):
    """Return leads whose follow_up_date is within the next `days` days (default 1 = tomorrow window)."""
    from datetime import date
    today = date.today().isoformat()
    end_date = (date.today() + timedelta(days=days)).isoformat()
    q = {
        "follow_up_date": {"$gte": today, "$lte": end_date},
        "stage": {"$nin": ["converted", "key_handover", "lost"]},
    }
    q = _and_q(q, await _lead_scope(user))
    docs = await db.leads.find(q).sort("follow_up_date", 1).limit(100).to_list(100)
    return [doc_to_out(d) for d in docs]


# ---------- Permissions (Super Admin only) ----------
MODULES = ["habits", "properties", "leads", "customers", "staff", "reports", "legal", "finance", "settings", "website", "tasks", "listings"]
ACTIONS = ["view", "create", "edit", "delete", "assign", "export"]
DELETE_ROLES = {"super_admin", "admin"}          # hard rule: nobody else can ever delete
DELETE_DENIED_MSG = "Delete permission is restricted to Admin and Super Admin."

_TASKS_OWN = {"view": True, "create": True, "edit": False, "delete": False}  # own tasks only; no assign/reassign
_LISTINGS_DRAFT = {"view": True, "create": True, "edit": False, "delete": False}  # can add drafts; cannot publish/archive

DEFAULT_PERMISSIONS = {
    "super_admin":       {m: {a: True for a in ACTIONS} for m in MODULES},
    "admin":             {m: {a: True for a in ACTIONS} for m in MODULES},
    "senior_manager":    {m: {a: (a != "delete") for a in ACTIONS} for m in MODULES},
    "manager":           {m: {a: (a != "delete") for a in ACTIONS} for m in MODULES},
    "team_leader":       {m: {"view": True, "create": True, "edit": True, "delete": False, "assign": True, "export": True} for m in MODULES},
    "sales_executive":   {**{m: {"view": True, "create": False, "edit": False, "delete": False} for m in MODULES},
                          "leads": {"view": True, "create": True, "edit": True, "delete": False},
                          "customers": {"view": True, "create": True, "edit": True, "delete": False},
                          "properties": {"view": True, "create": True, "edit": True, "delete": False},
                          "tasks": _TASKS_OWN, "listings": _LISTINGS_DRAFT},
    "telecaller":        {**{m: {a: False for a in ACTIONS} for m in MODULES},
                          "leads": {"view": True, "create": True, "edit": True, "delete": False},
                          "tasks": _TASKS_OWN},
    "reception":         {**{m: {a: False for a in ACTIONS} for m in MODULES},
                          "leads": {"view": True, "create": True, "edit": False, "delete": False},
                          "customers": {"view": True, "create": True, "edit": False, "delete": False},
                          "tasks": _TASKS_OWN},
    "hr":                {**{m: {a: False for a in ACTIONS} for m in MODULES},
                          "staff": {a: (a != "delete") for a in ACTIONS},
                          "tasks": _TASKS_OWN},
    "accountant":        {**{m: {a: False for a in ACTIONS} for m in MODULES},
                          "finance": {a: (a != "delete") for a in ACTIONS},
                          "reports": {"view": True, "create": False, "edit": False, "delete": False},
                          "legal":   {"view": True, "create": False, "edit": False, "delete": False},
                          "tasks": _TASKS_OWN},
    "legal":             {**{m: {a: False for a in ACTIONS} for m in MODULES},
                          "legal": {a: (a != "delete") for a in ACTIONS},
                          "tasks": _TASKS_OWN},
    "document_executive":{**{m: {a: False for a in ACTIONS} for m in MODULES},
                          "legal": {"view": True, "create": True, "edit": True, "delete": False},
                          "properties": {"view": True, "create": False, "edit": True, "delete": False},
                          "tasks": _TASKS_OWN},
    "customer":          {m: {a: False for a in ACTIONS} for m in MODULES},
}

def _effective_matrix(stored: Optional[dict]) -> dict:
    """Stored matrix layered over code defaults (per action), with the hard delete rule applied."""
    out: dict = {}
    for role in ROLES:
        out[role] = {}
        for m in MODULES:
            base = dict(DEFAULT_PERMISSIONS.get(role, {}).get(m, {a: False for a in ACTIONS}))
            base.update({k: bool(v) for k, v in (((stored or {}).get(role) or {}).get(m) or {}).items() if k in ACTIONS})
            for a in ACTIONS:
                base.setdefault(a, False)
            if role not in DELETE_ROLES:
                base["delete"] = False
            out[role][m] = base
    return out



@api.get("/permissions")
async def get_permissions(user: dict = Depends(require_role("super_admin", "admin"))):
    doc = await db.permissions.find_one({"_id": "matrix"})
    if not doc:
        await db.permissions.insert_one({"_id": "matrix", "roles": DEFAULT_PERMISSIONS, "updated_at": now_iso()})
        doc = {"roles": DEFAULT_PERMISSIONS, "updated_at": now_iso()}
    return {"modules": MODULES, "actions": ACTIONS, "roles": ROLES, "matrix": _effective_matrix(doc.get("roles")), "updated_at": doc.get("updated_at")}


class PermissionsUpdate(BaseModel):
    matrix: dict


@api.put("/permissions")
async def update_permissions(payload: PermissionsUpdate, user: dict = Depends(require_role("super_admin", "admin"))):
    current = _effective_matrix(((await db.permissions.find_one({"_id": "matrix"})) or {}).get("roles"))
    matrix = _effective_matrix({r: v for r, v in payload.matrix.items() if r in ROLES})
    if user["role"] != "super_admin":
        for locked in ("super_admin", "admin"):
            if matrix.get(locked) != current.get(locked):
                raise HTTPException(403, f"Only the Super Admin can change {locked.replace('_', ' ').title()} privileges")
    for role, mods in payload.matrix.items():
        if role in DELETE_ROLES or role not in ROLES:
            continue
        for m, acts in (mods or {}).items():
            if isinstance(acts, dict) and acts.get("delete") and not current.get(role, {}).get(m, {}).get("delete"):
                raise HTTPException(400, f"Delete cannot be granted to {role.replace('_', ' ').title()} — only Admin and Super Admin may delete records")
    await db.permission_history.insert_one({"admin_id": user["id"], "admin_name": user.get("name", ""), "before": current, "after": matrix, "at": now_iso()})
    await db.permissions.update_one(
        {"_id": "matrix"},
        {"$set": {"roles": matrix, "updated_at": now_iso(), "updated_by": user["id"]}},
        upsert=True,
    )
    return {"ok": True, "updated_at": now_iso()}


@api.post("/permissions/reset")
async def reset_permissions(user: dict = Depends(require_role("super_admin"))):
    await db.permissions.update_one(
        {"_id": "matrix"},
        {"$set": {"roles": DEFAULT_PERMISSIONS, "updated_at": now_iso(), "updated_by": user["id"]}},
        upsert=True,
    )
    return {"ok": True, "matrix": DEFAULT_PERMISSIONS}





# ---------- Customers ----------
@api.get("/customers")
async def list_customers(customer_type: Optional[str] = None, search: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = {}
    if customer_type:
        q["customer_type"] = customer_type
    if search:
        q["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"phone": {"$regex": search, "$options": "i"}},
            {"email": {"$regex": search, "$options": "i"}},
        ]
    docs = await db.customers.find(q).sort("created_at", -1).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


@api.post("/customers", response_model=CustomerOut)
async def create_customer(p: CustomerIn, user: dict = Depends(get_current_user)):
    doc = p.model_dump()
    doc["created_at"] = now_iso()
    res = await db.customers.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    return doc


@api.put("/customers/{cid}", response_model=CustomerOut)
async def update_customer(cid: str, p: CustomerIn, user: dict = Depends(get_current_user)):
    update = p.model_dump()
    r = await db.customers.update_one({"_id": ObjectId(cid)}, {"$set": update})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    doc = await db.customers.find_one({"_id": ObjectId(cid)})
    return doc_to_out(doc)


@api.delete("/customers/{cid}")
async def delete_customer(cid: str, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager"))):
    r = await db.customers.delete_one({"_id": ObjectId(cid)})
    if r.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


# ---------- Call History (for Leads and Customers) ----------
class CallLogIn(BaseModel):
    entity_type: Literal["lead", "customer"]
    entity_id: str
    call_date: str  # ISO date (YYYY-MM-DD) or ISO datetime
    notes: str      # what the customer/lead said
    duration_minutes: Optional[int] = 0
    outcome: Optional[Literal["interested", "not_interested", "follow_up", "no_answer", "converted", "other"]] = "other"


async def _entity_exists(entity_type: str, entity_id: str) -> bool:
    try:
        oid = ObjectId(entity_id)
    except Exception:
        return False
    coll = db.leads if entity_type == "lead" else db.customers
    doc = await coll.find_one({"_id": oid}, {"_id": 1})
    return bool(doc)


# ---------- Task Tracker (unified Tasks + To-Do) ----------
IST = ZoneInfo("Asia/Kolkata")
TASK_PRIORITIES = ["low", "medium", "high", "very_high", "now"]
TASK_STATUSES = ["not_started", "in_progress", "delegated", "completed"]
TASK_OPEN_STATUSES = ["not_started", "in_progress", "delegated"]
TODO_DEFAULT_CATEGORIES = ["Personal", "Office Work", "Sales", "Legal", "Finance", "Other"]
PRIORITY_SORT_KEY = {"now": 0, "very_high": 1, "high": 2, "medium": 3, "low": 4}
TASK_MANAGE_ROLES = ("super_admin", "admin", "senior_manager", "manager")


def _ist_now() -> datetime:
    return datetime.now(IST)


def _ist_today() -> str:
    return _ist_now().date().isoformat()


async def _has_perm(user: dict, module: str, action: str) -> bool:
    """Effective permission = per-user override > stored role matrix > code defaults. Delete is never available outside DELETE_ROLES."""
    if action == "delete" and user["role"] not in DELETE_ROLES:
        return False
    if user["role"] == "super_admin":
        return True
    ov = (user.get("permissions_override") or {}).get(module) or {}
    if action in ov:
        return bool(ov[action])
    doc = await db.permissions.find_one({"_id": "matrix"})
    return bool(_effective_matrix((doc or {}).get("roles")).get(user["role"], {}).get(module, {}).get(action))


async def _task_caps(user: dict) -> dict:
    return {
        "can_view": await _has_perm(user, "tasks", "view"),
        "can_create": await _has_perm(user, "tasks", "create"),
        "can_manage": await _has_perm(user, "tasks", "edit"),   # see all, assign, reassign, reopen
        "can_delete": await _has_perm(user, "tasks", "delete"),
    }


def _task_is_overdue(t: dict, now: datetime) -> bool:
    if t.get("status") == "completed" or not t.get("due_date"):
        return False
    due = f"{t['due_date']}T{t.get('due_time') or '23:59'}"
    try:
        return datetime.fromisoformat(due).replace(tzinfo=IST) < now
    except ValueError:
        return False


def _task_out(d: dict, now: datetime) -> dict:
    t = doc_to_out(dict(d))
    t["is_overdue"] = _task_is_overdue(t, now)
    t["is_due_today"] = t.get("status") != "completed" and t.get("due_date") == now.date().isoformat()
    t["display_status"] = "overdue" if t["is_overdue"] else t.get("status", "not_started")
    return t


def _hist(user: dict, action: str, details: str = "") -> dict:
    return {"at": now_iso(), "by": user["id"], "by_name": user.get("name", ""), "action": action, "details": details}


def _task_oid(tid: str) -> ObjectId:
    try:
        return ObjectId(tid)
    except Exception:
        raise HTTPException(404, "Not found")


async def _load_task(tid: str, user: dict, caps: dict) -> dict:
    d = await db.tasks.find_one({"_id": _task_oid(tid)})
    if not d:
        raise HTTPException(404, "Not found")
    if not caps["can_manage"] and user["id"] not in (d.get("assigned_to"), d.get("created_by")):
        raise HTTPException(403, "Forbidden")
    return d


class TaskIn(BaseModel):
    title: str
    description: Optional[str] = ""
    category: Optional[str] = "Office Work"
    related_type: Literal["none", "lead", "customer", "property"] = "none"
    related_id: Optional[str] = ""
    related_name: Optional[str] = ""
    due_date: Optional[str] = ""   # YYYY-MM-DD (IST)
    due_time: Optional[str] = ""   # HH:MM (IST)
    priority: Literal["low", "medium", "high", "very_high", "now"] = "medium"
    status: Literal["not_started", "in_progress", "delegated", "completed"] = "not_started"
    assigned_to: Optional[str] = ""
    assigned_to_name: Optional[str] = ""


class TaskStatusIn(BaseModel):
    status: Literal["not_started", "in_progress", "delegated"]


async def _resolve_assignee(payload: TaskIn, user: dict, caps: dict) -> tuple:
    if not payload.assigned_to or payload.assigned_to == user["id"]:
        return user["id"], user.get("name", "")
    if not caps["can_manage"]:
        raise HTTPException(403, "You are not allowed to assign tasks to other staff")
    u = await db.users.find_one({"_id": _task_oid(payload.assigned_to)}, {"name": 1, "email": 1})
    if not u:
        raise HTTPException(400, "Assigned staff not found")
    return payload.assigned_to, u.get("name") or u.get("email", "")


@api.get("/tasks/meta")
async def tasks_meta(user: dict = Depends(get_current_user)):
    caps = await _task_caps(user)
    staff = await db.users.find({"role": {"$nin": ["customer"]}}, {"name": 1, "email": 1, "role": 1}).to_list(1000)
    staff_out = sorted(
        [{"id": str(u["_id"]), "name": u.get("name") or u.get("email", ""), "role": u.get("role", "")} for u in staff],
        key=lambda x: x["name"].lower(),
    )
    cats = await db.todo_categories.find({}).sort("name", 1).to_list(200)
    categories = list(dict.fromkeys(TODO_DEFAULT_CATEGORIES + [c["name"] for c in cats if c.get("name")]))
    now = _ist_now()
    return {
        **caps,
        "me": {"id": user["id"], "name": user.get("name", ""), "role": user["role"]},
        "staff": staff_out,
        "categories": categories,
        "priorities": TASK_PRIORITIES,
        "statuses": TASK_STATUSES,
        "today_ist": now.date().isoformat(),
        "now_ist": now.isoformat(),
    }


@api.get("/tasks/related-search")
async def tasks_related_search(type: str, q: str = "", user: dict = Depends(get_current_user)):
    coll = {"lead": db.leads, "customer": db.customers, "property": db.properties}.get(type)
    if coll is None:
        return {"items": []}
    if type == "lead":
        coll = await _leads_for(user)
    query: dict = {"deleted_at": {"$exists": False}}
    if q:
        query["$or"] = [{"name": {"$regex": q, "$options": "i"}}, {"title": {"$regex": q, "$options": "i"}},
                        {"phone": {"$regex": q, "$options": "i"}}, {"lead_code": {"$regex": q, "$options": "i"}}]
    docs = await coll.find(query, {"name": 1, "title": 1, "phone": 1, "city": 1, "lead_code": 1}).sort("created_at", -1).limit(10).to_list(10)
    items = []
    for d in docs:
        label = d.get("name") or d.get("title") or ""
        extra = d.get("lead_code") or d.get("phone") or d.get("city") or ""
        items.append({"id": str(d["_id"]), "name": f"{label} ({extra})" if extra else label})
    return {"items": items}


@api.get("/tasks")
async def list_tasks(
    tab: Literal["in_progress", "completed", "all"] = "in_progress",
    q: Optional[str] = None,
    priority: Optional[str] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    assigned_to: Optional[str] = None,
    due_from: Optional[str] = None,
    due_to: Optional[str] = None,
    sort: Literal["due_date", "priority", "created_at", "title", "completed_at"] = "due_date",
    order: Literal["asc", "desc"] = "asc",
    user: dict = Depends(get_current_user),
):
    caps = await _task_caps(user)
    if not caps["can_view"]:
        raise HTTPException(403, "Forbidden")
    base: dict = {}
    if not caps["can_manage"]:
        base["$or"] = [{"assigned_to": user["id"]}, {"created_by": user["id"]}]
    now = _ist_now()
    all_docs = await db.tasks.find(base).limit(5000).to_list(5000)
    all_items = [_task_out(d, now) for d in all_docs]
    counts = {
        "in_progress": sum(1 for t in all_items if t["status"] != "completed"),
        "overdue": sum(1 for t in all_items if t["is_overdue"]),
        "due_today": sum(1 for t in all_items if t["is_due_today"]),
        "completed": sum(1 for t in all_items if t["status"] == "completed"),
    }
    items = all_items
    if tab == "in_progress":
        items = [t for t in items if t["status"] != "completed"]
    elif tab == "completed":
        items = [t for t in items if t["status"] == "completed"]
    if q:
        ql = q.lower()
        items = [t for t in items if ql in (t.get("title") or "").lower() or ql in (t.get("description") or "").lower()
                 or ql in (t.get("related_name") or "").lower() or ql in (t.get("assigned_to_name") or "").lower()]
    if priority and priority != "all":
        items = [t for t in items if t.get("priority") == priority]
    if status and status != "all":
        items = [t for t in items if t["display_status"] == status]
    if category and category != "all":
        items = [t for t in items if t.get("category") == category]
    if assigned_to and assigned_to != "all":
        items = [t for t in items if t.get("assigned_to") == assigned_to]
    if due_from:
        items = [t for t in items if (t.get("due_date") or "") >= due_from]
    if due_to:
        items = [t for t in items if t.get("due_date") and t["due_date"] <= due_to]
    rev = order == "desc"
    if sort == "priority":
        items.sort(key=lambda t: (PRIORITY_SORT_KEY.get(t.get("priority"), 3), t.get("due_date") or "9999"), reverse=rev)
    elif sort == "due_date":
        items.sort(key=lambda t: (t.get("due_date") or "9999-12-31", t.get("due_time") or "23:59"), reverse=rev)
    elif sort == "title":
        items.sort(key=lambda t: (t.get("title") or "").lower(), reverse=rev)
    else:
        items.sort(key=lambda t: t.get(sort) or "", reverse=rev)
    return {"items": items, "counts": counts, "today_ist": now.date().isoformat()}


@api.get("/tasks/export.xlsx")
async def export_tasks_xlsx(tab: str = "all", user: dict = Depends(get_current_user)):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    data = await list_tasks(tab=tab if tab in ("in_progress", "completed", "all") else "all", user=user)
    wb = Workbook(); ws = wb.active; ws.title = "Tasks"
    ws.append(["Task", "Description", "Category", "Related", "Due date", "Due time", "Priority", "Status", "Assigned to", "Created by", "Created", "Completed", "Completed by"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0F4C81")
    for t in data["items"]:
        ws.append([t.get("title", ""), t.get("description", ""), t.get("category", ""), t.get("related_name", ""),
                   _fmt_in_date(t.get("due_date")), t.get("due_time", ""), (t.get("priority") or "").replace("_", " ").title(),
                   t["display_status"].replace("_", " ").title(), t.get("assigned_to_name", ""), t.get("created_by_name", ""),
                   _fmt_in_date((t.get("created_at") or "")[:10]), _fmt_in_date((t.get("completed_at") or "")[:10]), t.get("completed_by_name", "")])
    for i, w in enumerate([40, 40, 16, 24, 12, 8, 10, 12, 20, 20, 12, 12, 20], start=1):
        ws.column_dimensions[chr(64 + i)].width = w
    stream = io.BytesIO(); wb.save(stream); stream.seek(0)
    return StreamingResponse(stream, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="tasks_{tab}.xlsx"'})


def _fmt_in_date(d: Optional[str]) -> str:
    if not d:
        return ""
    try:
        return datetime.strptime(d[:10], "%Y-%m-%d").strftime("%d-%m-%Y")
    except ValueError:
        return d


@api.get("/tasks/{tid}")
async def get_task(tid: str, user: dict = Depends(get_current_user)):
    caps = await _task_caps(user)
    d = await _load_task(tid, user, caps)
    return _task_out(d, _ist_now())


@api.post("/tasks")
async def create_task(payload: TaskIn, user: dict = Depends(get_current_user)):
    caps = await _task_caps(user)
    if not caps["can_create"]:
        raise HTTPException(403, "Forbidden")
    if not payload.title.strip():
        raise HTTPException(400, "Title required")
    aid, aname = await _resolve_assignee(payload, user, caps)
    doc = payload.model_dump()
    doc.update({"title": payload.title.strip(), "assigned_to": aid, "assigned_to_name": aname,
                "created_at": now_iso(), "created_by": user["id"], "created_by_name": user.get("name", ""),
                "completed_at": None, "completed_by": "", "completed_by_name": ""})
    if doc["status"] == "completed":
        doc.update({"completed_at": now_iso(), "completed_by": user["id"], "completed_by_name": user.get("name", "")})
    elif aid != user["id"] and doc["status"] == "not_started":
        doc["status"] = "delegated"
    doc["history"] = [_hist(user, "created", f"Assigned to {aname}")]
    res = await db.tasks.insert_one(doc)
    return _task_out({**doc, "_id": res.inserted_id}, _ist_now())


@api.put("/tasks/{tid}")
async def update_task(tid: str, payload: TaskIn, user: dict = Depends(get_current_user)):
    caps = await _task_caps(user)
    d = await _load_task(tid, user, caps)
    if d.get("status") == "completed" and not caps["can_manage"]:
        raise HTTPException(403, "Completed tasks can only be edited by a manager")
    update = payload.model_dump()
    update["title"] = payload.title.strip()
    hist = []
    if payload.assigned_to and payload.assigned_to != d.get("assigned_to"):
        if not caps["can_manage"]:
            raise HTTPException(403, "You are not allowed to reassign tasks")
        aid, aname = await _resolve_assignee(payload, user, caps)
        update["assigned_to"], update["assigned_to_name"] = aid, aname
        hist.append(_hist(user, "reassigned", f"{d.get('assigned_to_name') or '—'} → {aname}"))
    else:
        update["assigned_to"], update["assigned_to_name"] = d.get("assigned_to"), d.get("assigned_to_name")
    if update["status"] != d.get("status"):
        if update["status"] == "completed":
            update.update({"completed_at": now_iso(), "completed_by": user["id"], "completed_by_name": user.get("name", "")})
            hist.append(_hist(user, "completed"))
        elif d.get("status") == "completed":
            if not caps["can_manage"]:
                raise HTTPException(403, "Only a manager can reopen a completed task")
            update.update({"completed_at": None, "completed_by": "", "completed_by_name": ""})
            hist.append(_hist(user, "reopened"))
        else:
            hist.append(_hist(user, "status_changed", f"{d.get('status')} → {update['status']}"))
    changed = [k for k in ("title", "description", "category", "due_date", "due_time", "priority", "related_name") if (d.get(k) or "") != (update.get(k) or "")]
    if changed:
        hist.append(_hist(user, "edited", ", ".join(changed)))
    update["updated_at"] = now_iso()
    await db.tasks.update_one({"_id": d["_id"]}, {"$set": update, "$push": {"history": {"$each": hist}}})
    return _task_out(await db.tasks.find_one({"_id": d["_id"]}), _ist_now())


@api.patch("/tasks/{tid}/status")
async def set_task_status(tid: str, payload: TaskStatusIn, user: dict = Depends(get_current_user)):
    caps = await _task_caps(user)
    d = await _load_task(tid, user, caps)
    if d.get("status") == "completed":
        raise HTTPException(400, "Reopen the task first")
    await db.tasks.update_one({"_id": d["_id"]}, {
        "$set": {"status": payload.status, "updated_at": now_iso()},
        "$push": {"history": _hist(user, "status_changed", f"{d.get('status')} → {payload.status}")},
    })
    return _task_out(await db.tasks.find_one({"_id": d["_id"]}), _ist_now())


@api.patch("/tasks/{tid}/complete")
async def complete_task(tid: str, user: dict = Depends(get_current_user)):
    caps = await _task_caps(user)
    d = await _load_task(tid, user, caps)
    if d.get("status") == "completed":
        return _task_out(d, _ist_now())
    await db.tasks.update_one({"_id": d["_id"]}, {
        "$set": {"status": "completed", "completed_at": now_iso(), "completed_by": user["id"],
                 "completed_by_name": user.get("name", ""), "updated_at": now_iso()},
        "$push": {"history": _hist(user, "completed")},
    })
    return _task_out(await db.tasks.find_one({"_id": d["_id"]}), _ist_now())


@api.patch("/tasks/{tid}/reopen")
async def reopen_task(tid: str, user: dict = Depends(get_current_user)):
    caps = await _task_caps(user)
    if not caps["can_manage"]:
        raise HTTPException(403, "Only Super Admin / Admin / Manager can reopen a task")
    d = await _load_task(tid, user, caps)
    if d.get("status") != "completed":
        return _task_out(d, _ist_now())
    new_status = "delegated" if d.get("assigned_to") != d.get("created_by") else "not_started"
    await db.tasks.update_one({"_id": d["_id"]}, {
        "$set": {"status": new_status, "completed_at": None, "completed_by": "", "completed_by_name": "", "updated_at": now_iso()},
        "$push": {"history": _hist(user, "reopened")},
    })
    return _task_out(await db.tasks.find_one({"_id": d["_id"]}), _ist_now())


@api.delete("/tasks/{tid}")
async def delete_task(tid: str, user: dict = Depends(get_current_user)):
    caps = await _task_caps(user)
    d = await _load_task(tid, user, caps)
    if not caps["can_delete"] and d.get("created_by") != user["id"]:
        raise HTTPException(403, "Forbidden")
    await db.tasks.delete_one({"_id": d["_id"]})
    return {"ok": True}


async def _migrate_todos_to_tasks():
    """One-time: fold legacy `todos` into `tasks` and normalise legacy task statuses."""
    await db.tasks.update_many({"status": "open"}, {"$set": {"status": "not_started"}})
    await db.tasks.update_many({"status": "done"}, {"$set": {"status": "completed"}})
    await db.tasks.update_many({"history": {"$exists": False}}, {"$set": {"history": [], "category": "Office Work"}})
    async for t in db.todos.find({"migrated_task_id": {"$exists": False}}):
        status = "completed" if t.get("done") or t.get("status") == "done" else (t.get("status") or "not_started")
        assigned = t.get("delegate_to") or t.get("user_id")
        assigned_name = t.get("delegate_to_name") or t.get("user_name", "")
        if status == "not_started" and assigned != t.get("user_id"):
            status = "delegated"
        doc = {
            "title": t.get("text", ""), "description": t.get("description", ""), "category": t.get("category") or "Personal",
            "related_type": "none", "related_id": "", "related_name": "",
            "due_date": t.get("due_date", ""), "due_time": "", "priority": t.get("priority", "medium"), "status": status,
            "assigned_to": assigned, "assigned_to_name": assigned_name,
            "created_by": t.get("user_id"), "created_by_name": t.get("user_name", ""), "created_at": t.get("created_at", now_iso()),
            "completed_at": t.get("completed_at") if status == "completed" else None,
            "completed_by": assigned if status == "completed" else "", "completed_by_name": assigned_name if status == "completed" else "",
            "history": [{"at": t.get("created_at", now_iso()), "by": t.get("user_id"), "by_name": t.get("user_name", ""), "action": "created", "details": "Migrated from To-Do"}],
        }
        res = await db.tasks.insert_one(doc)
        await db.todos.update_one({"_id": t["_id"]}, {"$set": {"migrated_task_id": str(res.inserted_id)}})


class CategoryIn(BaseModel):
    name: str


@api.get("/todo-categories")
async def list_todo_categories(user: dict = Depends(get_current_user)):
    docs = await db.todo_categories.find({}).sort("name", 1).to_list(200)
    custom = [d.get("name") for d in docs if d.get("name")]
    merged = list(dict.fromkeys([c.strip() for c in TODO_DEFAULT_CATEGORIES + custom if c.strip()]))
    return {"items": merged, "custom": custom, "defaults": TODO_DEFAULT_CATEGORIES}


@api.post("/todo-categories")
async def create_todo_category(payload: CategoryIn, user: dict = Depends(get_current_user)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(400, "Category name required")
    if len(name) > 40:
        raise HTTPException(400, "Category name too long")
    if any(name.lower() == c.lower() for c in TODO_DEFAULT_CATEGORIES):
        return {"ok": True, "name": name, "existing": True}
    existing = await db.todo_categories.find_one({"name_lower": name.lower()})
    if existing:
        return {"ok": True, "name": name, "existing": True}
    await db.todo_categories.insert_one({
        "name": name, "name_lower": name.lower(), "created_by": user["id"],
        "created_by_name": user.get("name", ""), "created_at": now_iso(),
    })
    return {"ok": True, "name": name}


@api.delete("/todo-categories/{name}")
async def delete_todo_category(name: str, user: dict = Depends(require_role("super_admin", "admin"))):
    if any(name.lower() == c.lower() for c in TODO_DEFAULT_CATEGORIES):
        raise HTTPException(400, "Cannot delete a built-in category")
    r = await db.todo_categories.delete_one({"name_lower": name.lower()})
    if r.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}



class MeetingIn(BaseModel):
    title: str
    meeting_date: str  # ISO date
    meeting_time: Optional[str] = ""  # HH:MM
    duration_min: Optional[int] = 30
    location: Optional[str] = ""
    online_link: Optional[str] = ""
    participants: Optional[List[str]] = []
    participants_names: Optional[List[str]] = []
    agenda: Optional[str] = ""
    notes: Optional[str] = ""
    status: Literal["scheduled", "completed", "cancelled"] = "scheduled"
    related_lead: Optional[str] = ""
    related_customer: Optional[str] = ""


@api.get("/meetings")
async def list_meetings(
    start: Optional[str] = None,
    end: Optional[str] = None,
    status: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    query: dict = {}
    if status and status != "all":
        query["status"] = status
    if start or end:
        rng = {}
        if start: rng["$gte"] = start
        if end: rng["$lte"] = end
        query["meeting_date"] = rng
    if user["role"] in ("sales_executive", "telecaller", "reception", "document_executive"):
        query["$or"] = [{"participants": user["id"]}, {"created_by": user["id"]}]
    docs = await db.meetings.find(query).sort([("meeting_date", 1), ("meeting_time", 1)]).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


@api.post("/meetings")
async def create_meeting(payload: MeetingIn, user: dict = Depends(get_current_user)):
    doc = payload.model_dump()
    doc["created_at"] = now_iso()
    doc["created_by"] = user["id"]
    doc["created_by_name"] = user.get("name", "")
    res = await db.meetings.insert_one(doc)
    return {**doc_to_out(doc), "id": str(res.inserted_id)}


@api.put("/meetings/{mid}")
async def update_meeting(mid: str, payload: MeetingIn, user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(mid)
    except Exception:
        raise HTTPException(404, "Not found")
    doc = payload.model_dump()
    doc["updated_at"] = now_iso()
    r = await db.meetings.update_one({"_id": oid}, {"$set": doc})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@api.delete("/meetings/{mid}")
async def delete_meeting(mid: str, user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(mid)
    except Exception:
        raise HTTPException(404, "Not found")
    await db.meetings.delete_one({"_id": oid})
    return {"ok": True}


class NoteIn(BaseModel):
    title: str
    body: str
    color: Optional[str] = "yellow"
    tags: Optional[List[str]] = []
    pinned: Optional[bool] = False


@api.get("/notes")
async def list_notes(q: Optional[str] = None, user: dict = Depends(get_current_user)):
    query = {"created_by": user["id"]}
    if q:
        query["$or"] = [{"title": {"$regex": q, "$options": "i"}}, {"body": {"$regex": q, "$options": "i"}}]
    docs = await db.notes.find(query).sort([("pinned", -1), ("updated_at", -1), ("created_at", -1)]).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


@api.post("/notes")
async def create_note(payload: NoteIn, user: dict = Depends(get_current_user)):
    doc = payload.model_dump()
    doc["created_at"] = now_iso()
    doc["updated_at"] = now_iso()
    doc["created_by"] = user["id"]
    doc["created_by_name"] = user.get("name", "")
    res = await db.notes.insert_one(doc)
    return {**doc_to_out(doc), "id": str(res.inserted_id)}


@api.put("/notes/{nid}")
async def update_note(nid: str, payload: NoteIn, user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(nid)
    except Exception:
        raise HTTPException(404, "Not found")
    doc = payload.model_dump()
    doc["updated_at"] = now_iso()
    r = await db.notes.update_one({"_id": oid, "created_by": user["id"]}, {"$set": doc})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found or forbidden")
    return {"ok": True}


@api.delete("/notes/{nid}")
async def delete_note(nid: str, user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(nid)
    except Exception:
        raise HTTPException(404, "Not found")
    await db.notes.delete_one({"_id": oid, "created_by": user["id"]})
    return {"ok": True}


@api.get("/productivity/summary")
async def productivity_summary(user: dict = Depends(get_current_user)):
    today = datetime.now(timezone.utc).date().isoformat()
    tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    L = await _leads_for(user)
    lead_q = {"deleted_at": {"$exists": False}, "created_at": {"$gte": today}}
    todays_leads = await L.count_documents(lead_q)
    yest_q = {"deleted_at": {"$exists": False},
              "created_at": {"$gte": (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat(), "$lt": today}}
    yesterday_leads = await L.count_documents(yest_q)
    delta_pct = round(((todays_leads - yesterday_leads) / yesterday_leads) * 100, 2) if yesterday_leads else 0.0
    fu_q = {"deleted_at": {"$exists": False}, "follow_up_date": today, "stage": {"$nin": ["converted", "key_handover", "lost"]}}
    todays_followups = await L.count_documents(fu_q)
    fu_done = await L.count_documents({**fu_q, "stage": {"$in": ["converted", "key_handover"]}})
    task_q = {"due_date": today}
    if user["role"] in ("sales_executive", "telecaller", "reception", "document_executive"):
        task_q["assigned_to"] = user["id"]
    todays_tasks = await db.tasks.count_documents(task_q)
    tasks_done = await db.tasks.count_documents({**task_q, "status": "completed"})
    todo_q = {"assigned_to": user["id"], "created_at": {"$gte": today, "$lt": tomorrow}}
    todays_todos = await db.tasks.count_documents(todo_q)
    todos_done = await db.tasks.count_documents({**todo_q, "status": "completed"})
    def pct(done, total): return 100.0 if not total else round((done / total) * 100, 2)
    return {
        "todays_leads": {"count": todays_leads, "yesterday": yesterday_leads, "delta_pct": delta_pct, "completed_pct": 100.0},
        "todays_followups": {"count": todays_followups, "completed": fu_done, "completed_pct": pct(fu_done, todays_followups)},
        "todays_tasks": {"count": todays_tasks, "completed": tasks_done, "completed_pct": pct(tasks_done, todays_tasks)},
        "todays_todos": {"count": todays_todos, "completed": todos_done, "completed_pct": pct(todos_done, todays_todos)},
    }


@api.get("/leads/by-status")
async def leads_by_status(user: dict = Depends(get_current_user)):
    base = {"deleted_at": {"$exists": False}}
    L = await _leads_for(user)
    async def q(stages):
        return await L.find({**base, "stage": {"$in": stages}}).sort("created_at", -1).limit(10).to_list(10)
    new = [doc_to_out(d) for d in await q(["new"])]
    processing = [doc_to_out(d) for d in await q(["contacted", "qualified", "site_visit", "negotiation"])]
    close_by = [doc_to_out(d) for d in await q(["converted"])]
    return {"new": new, "processing": processing, "close_by": close_by}


@api.get("/schedules")
async def schedules(user: dict = Depends(get_current_user)):
    today = datetime.now(timezone.utc).date().isoformat()
    fu_q = {"deleted_at": {"$exists": False}, "follow_up_date": {"$gte": today}, "stage": {"$nin": ["converted", "key_handover", "lost"]}}
    reminders_docs = await (await _leads_for(user)).find(fu_q).sort("follow_up_date", 1).limit(15).to_list(15)
    reminders = [{"id": str(d["_id"]), "name": d.get("name"), "date": d.get("follow_up_date"), "phone": d.get("phone"), "temperature": d.get("temperature", "warm")} for d in reminders_docs]
    m_q = {"meeting_date": {"$gte": today}, "status": {"$ne": "cancelled"}}
    if user["role"] in ("sales_executive", "telecaller", "reception", "document_executive"):
        m_q["$or"] = [{"participants": user["id"]}, {"created_by": user["id"]}]
    meetings_docs = await db.meetings.find(m_q).sort([("meeting_date", 1), ("meeting_time", 1)]).limit(15).to_list(15)
    meetings = [{"id": str(d["_id"]), "title": d.get("title"), "date": d.get("meeting_date"), "time": d.get("meeting_time"), "location": d.get("location")} for d in meetings_docs]
    return {"reminders": reminders, "meetings": meetings, "events": []}


# ---------- End Productivity Suite ----------


@api.get("/call-logs")
async def list_call_logs(
    entity_type: Literal["lead", "customer"],
    entity_id: str,
    user: dict = Depends(get_current_user),
):
    """Return call history for a given lead or customer, newest first."""
    if entity_type == "lead":
        await _get_lead_or_403(entity_id, user)
    q = {"entity_type": entity_type, "entity_id": entity_id}
    docs = await db.call_logs.find(q).sort("call_date", -1).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


@api.post("/call-logs")
async def create_call_log(payload: CallLogIn, user: dict = Depends(get_current_user)):
    if not await _entity_exists(payload.entity_type, payload.entity_id):
        raise HTTPException(404, f"{payload.entity_type.capitalize()} not found")
    if payload.entity_type == "lead":
        await _get_lead_or_403(payload.entity_id, user)
    doc = payload.model_dump()
    doc["created_at"] = now_iso()
    doc["created_by"] = user["id"]
    doc["created_by_name"] = user.get("name", "")
    res = await db.call_logs.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    return doc


@api.delete("/call-logs/{log_id}")
async def delete_call_log(log_id: str, user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(log_id)
    except Exception:
        raise HTTPException(404, "Not found")
    # Owner (creator) OR admin/super_admin/manager can delete
    doc = await db.call_logs.find_one({"_id": oid})
    if not doc:
        raise HTTPException(404, "Not found")
    if doc.get("entity_type") == "lead":
        await _get_lead_or_403(doc.get("entity_id", ""), user, include_deleted=True)
    if doc.get("created_by") != user["id"] and user["role"] not in LEAD_ASSIGNER_ROLES:
        raise HTTPException(403, "Cannot delete another user's call log")
    await db.call_logs.delete_one({"_id": oid})
    return {"ok": True}


# ---------- Customer Import (Excel / CSV / Google Sheet) ----------
import csv
from fastapi import UploadFile, File, Form

CUSTOMER_TYPES = {"buyer", "seller", "tenant", "investor", "owner"}


def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(h or "").strip().lower()).strip("_")


HEADER_ALIASES = {
    "name": ["name", "full_name", "fullname", "contact_name", "customer_name", "first_name"],
    "phone": ["phone", "phone_number", "mobile", "mobile_number", "contact", "contact_number", "whatsapp", "cell"],
    "email": ["email", "email_address", "mail", "e_mail"],
    "customer_type": ["type", "customer_type", "category", "role"],
    "address": ["address", "location", "street"],
    "city": ["city", "town"],
    "notes": ["notes", "remarks", "comment", "comments", "description"],
}


def _map_row(headers_norm, row_vals):
    """Return dict with canonical customer keys from a raw row."""
    idx = {h: i for i, h in enumerate(headers_norm)}
    out = {}
    for canonical, aliases in HEADER_ALIASES.items():
        for a in aliases:
            if a in idx and idx[a] < len(row_vals):
                v = row_vals[idx[a]]
                if v is not None and str(v).strip() != "":
                    out[canonical] = str(v).strip()
                    break
    return out


def _parse_csv_bytes(data: bytes):
    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        return [], []
    return rows[0], rows[1:]


def _parse_xlsx_bytes(data: bytes):
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.active
    it = ws.iter_rows(values_only=True)
    try:
        headers = list(next(it))
    except StopIteration:
        return [], []
    rows = [list(r) for r in it]
    return headers, rows


def _gsheet_csv_url(url: str) -> Optional[str]:
    """Convert Google Sheet share URL to CSV export URL."""
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", url)
    if not m:
        return None
    sheet_id = m.group(1)
    gid_m = re.search(r"[#&?]gid=(\d+)", url)
    gid = gid_m.group(1) if gid_m else "0"
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"


async def _fetch_url(url: str) -> bytes:
    async with httpx.AsyncClient(follow_redirects=True, timeout=20.0) as c:
        r = await c.get(url)
        r.raise_for_status()
        return r.content


class ImportPreviewIn(BaseModel):
    source_url: Optional[str] = None
    csv_text: Optional[str] = None


async def _load_rows_from_upload(file: Optional[UploadFile], source_url: Optional[str]):
    """Return (headers_normalised, data_rows, format_name)."""
    if file is not None:
        data = await file.read()
        fname = (file.filename or "").lower()
        if fname.endswith(".xlsx") or fname.endswith(".xlsm"):
            h, rows = _parse_xlsx_bytes(data)
            return [_norm_header(x) for x in h], rows, "xlsx"
        # default csv
        h, rows = _parse_csv_bytes(data)
        return [_norm_header(x) for x in h], rows, "csv"
    if source_url:
        # Google Sheet -> CSV
        gs = _gsheet_csv_url(source_url) or source_url
        try:
            data = await _fetch_url(gs)
        except Exception as e:
            raise HTTPException(400, f"Could not fetch sheet: {e}")
        h, rows = _parse_csv_bytes(data)
        return [_norm_header(x) for x in h], rows, "google_sheet"
    raise HTTPException(400, "Provide either a file upload or source_url")


@api.post("/customers/import/preview")
async def customer_import_preview(
    file: Optional[UploadFile] = File(None),
    source_url: Optional[str] = Form(None),
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "hr")),
):
    headers_norm, rows, fmt = await _load_rows_from_upload(file, source_url)
    sample_mapped = []
    for r in rows[:10]:
        mapped = _map_row(headers_norm, r)
        sample_mapped.append(mapped)
    return {
        "format": fmt,
        "raw_headers": headers_norm,
        "total_rows": len(rows),
        "sample": sample_mapped,
        "recognised_columns": [h for h in headers_norm if any(h in aliases for aliases in HEADER_ALIASES.values())],
    }


@api.post("/customers/import")
async def customer_import(
    file: Optional[UploadFile] = File(None),
    source_url: Optional[str] = Form(None),
    default_customer_type: str = Form("buyer"),
    skip_duplicates: bool = Form(True),
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "hr")),
):
    headers_norm, rows, fmt = await _load_rows_from_upload(file, source_url)

    imported, skipped, errors = 0, 0, []
    now = now_iso()
    for i, r in enumerate(rows, start=2):  # header is row 1
        try:
            mapped = _map_row(headers_norm, r)
            name = mapped.get("name")
            phone = mapped.get("phone")
            if not name or not phone:
                skipped += 1
                errors.append({"row": i, "reason": "missing name or phone", "data": mapped})
                continue
            ctype = (mapped.get("customer_type") or default_customer_type or "buyer").lower()
            if ctype not in CUSTOMER_TYPES:
                ctype = "buyer"
            phone_clean = re.sub(r"\D", "", phone)
            if skip_duplicates and phone_clean:
                dup = await db.customers.find_one({"phone": {"$regex": phone_clean + "$"}})
                if dup:
                    skipped += 1
                    continue
            doc = {
                "name": name,
                "email": mapped.get("email"),
                "phone": phone,
                "customer_type": ctype,
                "address": mapped.get("address", ""),
                "city": mapped.get("city", ""),
                "notes": mapped.get("notes", "") + (f" [imported from {fmt}]" if mapped.get("notes") else f"[imported from {fmt}]"),
                "created_at": now,
                "imported_by": user["id"],
            }
            await db.customers.insert_one(doc)
            imported += 1
        except Exception as e:
            skipped += 1
            errors.append({"row": i, "reason": str(e)})

    return {
        "ok": True,
        "format": fmt,
        "imported": imported,
        "skipped": skipped,
        "total_rows": len(rows),
        "errors": errors[:20],
        "headers_detected": headers_norm,
    }


@api.get("/customers/import/template.csv")
async def customer_import_template(user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "hr"))):
    csv_body = "name,phone,email,customer_type,city,address,notes\nRakesh Kadam,9876543210,rakesh@example.com,buyer,Vasai,Ramdev Park,Prefers 2BHK\nPriya Shah,9998877665,priya@example.com,seller,Naigaon,Sunshine Apts,Ready to move\n"
    return StreamingResponse(
        iter([csv_body.encode("utf-8")]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="customers_template.csv"'},
    )


# ---------- Leads Bulk Import ----------
LEAD_HEADER_ALIASES = {
    "name": {"name", "full name", "customer name", "lead name"},
    "phone": {"phone", "mobile", "contact", "phone number", "mobile number", "whatsapp"},
    "email": {"email", "e-mail", "email id"},
    "source": {"source", "lead source", "channel"},
    "interest": {"interest", "requirement", "looking for", "property interest"},
    "notes": {"notes", "remarks", "comments"},
    "budget": {"budget", "price"},
    "city": {"city", "location", "area"},
    "stage": {"stage", "status"},
    "temperature": {"temperature", "temp", "priority"},
}


def _map_lead_row(headers_norm, row):
    out = {}
    for key, aliases in LEAD_HEADER_ALIASES.items():
        for i, h in enumerate(headers_norm):
            if h in aliases and i < len(row) and str(row[i] or "").strip():
                out[key] = str(row[i]).strip()
                break
    return out


@api.post("/leads/import")
async def import_leads(
    file: UploadFile = File(...),
    skip_duplicates: bool = Form(True),
    default_source: str = Form("import"),
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager")),
):
    """Bulk-import leads from Excel (.xlsx) or CSV (.csv)."""
    content = await file.read()
    fname = (file.filename or "").lower()
    rows, headers = [], []
    try:
        if fname.endswith(".csv"):
            text = content.decode("utf-8", errors="ignore")
            reader = csv.reader(io.StringIO(text))
            all_rows = [r for r in reader]
            if not all_rows:
                raise HTTPException(400, "Empty CSV")
            headers = all_rows[0]
            rows = all_rows[1:]
        else:
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(content), read_only=True)
            ws = wb.active
            data_iter = ws.iter_rows(values_only=True)
            headers_row = next(data_iter, [])
            headers = [str(h) if h is not None else "" for h in headers_row]
            for r in data_iter:
                if any(c is not None and str(c).strip() for c in r):
                    rows.append([str(c) if c is not None else "" for c in r])
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"Failed to parse file: {e}")

    headers_norm = [h.strip().lower() for h in headers]
    imported, skipped, errors = 0, 0, []
    now = now_iso()
    valid_temps = {"cold", "warm", "hot"}
    valid_stages = {"new", "contacted", "follow_up", "site_visit", "booking", "sale_agreement", "loan_documentation", "loan_sanction", "loan_disbursement", "key_handover", "lost", "qualified", "negotiation", "converted"}
    for i, r in enumerate(rows, start=2):
        try:
            mapped = _map_lead_row(headers_norm, r)
            name = mapped.get("name")
            phone = mapped.get("phone")
            if not name or not phone:
                skipped += 1
                errors.append({"row": i, "reason": "missing name or phone"})
                continue
            phone_clean = re.sub(r"\D", "", phone)
            if skip_duplicates and phone_clean:
                dup = await db.leads.find_one({"phone": {"$regex": phone_clean[-10:] + "$"}})
                if dup:
                    skipped += 1
                    continue
            temperature = (mapped.get("temperature") or "warm").lower()
            if temperature not in valid_temps:
                temperature = "warm"
            stage = (mapped.get("stage") or "new").lower().replace(" ", "_")
            if stage not in valid_stages:
                stage = "new"
            doc = {
                "name": name,
                "phone": phone_clean or phone,
                "email": mapped.get("email", ""),
                "source": mapped.get("source") or default_source,
                "interest": mapped.get("interest", ""),
                "notes": mapped.get("notes", ""),
                "budget": mapped.get("budget", ""),
                "city": mapped.get("city", ""),
                "stage": stage,
                "temperature": temperature,
                "created_at": now,
                "created_by": user["id"],
                "created_by_name": user.get("name", ""),
                "reassignment_history": [],
                **(await _assignment_fields(user, user["id"])),
            }
            await db.leads.insert_one(doc)
            imported += 1
        except Exception as ex:
            skipped += 1
            errors.append({"row": i, "reason": str(ex)})
    return {"imported": imported, "skipped": skipped, "errors": errors[:20]}


@api.get("/leads/import/template.csv")
async def lead_import_template(user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager"))):
    csv_body = (
        "name,phone,email,source,interest,budget,city,stage,temperature,notes\n"
        "Rakesh Kadam,9876543210,rakesh@example.com,facebook,2BHK Vasai,55L,Vasai,new,warm,Prefers north-facing\n"
        "Priya Shah,9998877665,priya@example.com,website,Villa investment,1.5Cr,Naigaon,contacted,hot,Ready to buy Q3\n"
    )
    return StreamingResponse(
        iter([csv_body.encode("utf-8")]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="leads_template.csv"'},
    )


# ---------- Full data export (multi-sheet Excel backup) ----------
@api.get("/reports/export-all")
async def export_all_data(
    user: dict = Depends(require_role("super_admin", "admin")),
):
    """Download a multi-sheet Excel file containing all core datasets."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="0F4C81")
    center = Alignment(horizontal="left", vertical="center")

    def sheet(name: str, headers: list[str], rows: list[list]):
        ws = wb.create_sheet(name)
        for c, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=c, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center
        for ri, row in enumerate(rows, start=2):
            for ci, val in enumerate(row, start=1):
                if isinstance(val, (list, dict)):
                    val = str(val)
                ws.cell(row=ri, column=ci, value=val)
        # basic column width
        for c in range(1, len(headers) + 1):
            ws.column_dimensions[chr(64 + c) if c <= 26 else "A" + chr(64 + c - 26)].width = 22

    # Leads
    leads = await db.leads.find({"deleted_at": {"$exists": False}}).to_list(5000)
    sheet(
        "Leads",
        ["Name", "Phone", "Email", "Source", "Interest", "Budget", "City", "Stage", "Temperature", "Assigned To", "Follow-up Date", "Notes", "Created At"],
        [[l.get("name"), l.get("phone"), l.get("email"), l.get("source"), l.get("interest"),
          l.get("budget"), l.get("city"), l.get("stage"), l.get("temperature"),
          l.get("assigned_to_name"), l.get("follow_up_date"), l.get("notes"), l.get("created_at")] for l in leads],
    )
    # Customers
    customers = await db.customers.find({}).to_list(5000)
    sheet(
        "Customers",
        ["Name", "Phone", "Email", "Customer Type", "City", "Address", "Notes", "Created At"],
        [[c.get("name"), c.get("phone"), c.get("email"), c.get("customer_type"),
          c.get("city"), c.get("address"), c.get("notes"), c.get("created_at")] for c in customers],
    )
    # Properties
    properties = await db.properties.find({}).to_list(5000)
    sheet(
        "Properties",
        ["Title", "Type", "Listing", "Price", "Area (sqft)", "BHK", "Address", "City", "Status", "Owner Name", "Owner Mobile", "Sourcing Manager", "Sourcing Mobile"],
        [[p.get("title"), p.get("property_type"), p.get("listing_type"), p.get("price"),
          p.get("area_sqft"), p.get("bedrooms"), p.get("address"), p.get("city"),
          p.get("status"), p.get("owner_name"), p.get("owner_mobile"),
          p.get("sourcing_manager_name"), p.get("sourcing_manager_mobile")] for p in properties],
    )
    # Staff
    staff = await db.staff.find({}).to_list(1000)
    sheet(
        "Staff",
        ["Name", "Email", "Phone", "Role", "Branch", "Joined"],
        [[s.get("name"), s.get("email"), s.get("phone"), s.get("role"), s.get("branch"), s.get("created_at")] for s in staff],
    )
    # Legal agreements
    agreements = await db.legal_agreements.find({}).to_list(5000)
    sheet(
        "Legal Agreements",
        ["Agreement No", "Type", "Party 1 Name", "Party 1 Mobile", "Party 2 Name", "Party 2 Mobile", "Property Address", "Consideration", "Renewal Date", "Agreement Date"],
        [[a.get("agreement_no"), a.get("agreement_type"), a.get("party_first_name"), a.get("party_first_mobile"),
          a.get("party_second_name"), a.get("party_second_mobile"), a.get("property_address"),
          a.get("consideration"), a.get("renewal_date"), a.get("agreement_date")] for a in agreements],
    )
    # Call logs
    call_logs = await db.call_logs.find({}).sort("call_date", -1).to_list(10000)
    sheet(
        "Call History",
        ["Date", "Entity Type", "Entity ID", "Outcome", "Duration (min)", "Notes", "Agent", "Logged At"],
        [[l.get("call_date"), l.get("entity_type"), l.get("entity_id"), l.get("outcome"),
          l.get("duration_minutes"), l.get("notes"), l.get("created_by_name"), l.get("created_at")] for l in call_logs],
    )

    # Remove the default first sheet
    default_ws = wb["Sheet"]
    wb.remove(default_ws)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"propertyhubs-backup-{datetime.now(timezone.utc).date().isoformat()}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )





# ---------- Staff ----------
@api.get("/staff")
async def list_staff(search: Optional[str] = None, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "hr"))):
    q = {}
    if search:
        q["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"email": {"$regex": search, "$options": "i"}},
            {"phone": {"$regex": search, "$options": "i"}},
        ]
    docs = await db.staff.find(q).sort("created_at", -1).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


LEAD_ELIGIBLE_ROLES = ["sales_executive", "telecaller", "team_leader", "manager", "senior_manager", "reception"]


@api.get("/staff/all-delegatable")
async def staff_all_delegatable(user: dict = Depends(get_current_user)):
    """Every user with a login (any role except customer). Used for task delegation."""
    docs = await db.users.find({"role": {"$nin": ["customer"]}}).to_list(1000)
    out = []
    for u in docs:
        out.append({
            "id": str(u["_id"]),
            "name": u.get("name") or u.get("email", "—"),
            "role": u.get("role", ""),
            "branch": u.get("branch") or "",
            "email": u.get("email", ""),
        })
    out.sort(key=lambda x: x["name"].lower())
    return {"items": out}



@api.get("/staff/eligible-for-leads")
async def staff_eligible_for_leads(user: dict = Depends(get_current_user)):
    """Return the pool of users who can be assigned leads. Sourced from both
    the users collection (login accounts) and the staff HR collection."""
    uq: dict = {"role": {"$in": LEAD_ELIGIBLE_ROLES}, "active": {"$ne": False}}
    scoped = user["role"] not in LEAD_ADMIN_ROLES
    if scoped:
        uq["_id"] = {"$in": [ObjectId(i) for i in await _subtree_ids(user["id"])]}
    users_docs = await db.users.find(uq).to_list(500)
    staff_docs = [] if scoped else await db.staff.find({"role": {"$in": LEAD_ELIGIBLE_ROLES}, "status": "active"}).to_list(500)

    pool = {}
    for u in users_docs:
        pool[str(u["_id"])] = {
            "id": str(u["_id"]),
            "name": u.get("name", u.get("email", "—")),
            "role": u.get("role"),
            "branch": u.get("branch"),
            "email": u.get("email"),
            "source": "user",
        }
    for s in staff_docs:
        sid = str(s["_id"])
        # user account has priority if same email exists
        if any(v.get("email") == s.get("email") for v in pool.values()):
            continue
        pool[sid] = {
            "id": sid,
            "name": s.get("name", "—"),
            "role": s.get("role"),
            "branch": s.get("branch"),
            "email": s.get("email"),
            "source": "staff",
        }
    return {"eligible_roles": LEAD_ELIGIBLE_ROLES, "items": sorted(pool.values(), key=lambda x: x["name"].lower())}





@api.post("/staff", response_model=StaffOut)
async def create_staff(p: StaffIn, user: dict = Depends(require_role("super_admin", "admin", "hr"))):
    doc = p.model_dump()
    doc["created_at"] = now_iso()
    res = await db.staff.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    return doc


@api.put("/staff/{sid}", response_model=StaffOut)
async def update_staff(sid: str, p: StaffIn, user: dict = Depends(require_role("super_admin", "admin", "hr"))):
    update = p.model_dump()
    r = await db.staff.update_one({"_id": ObjectId(sid)}, {"$set": update})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    doc = await db.staff.find_one({"_id": ObjectId(sid)})
    return doc_to_out(doc)


@api.delete("/staff/{sid}")
async def delete_staff(sid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    r = await db.staff.delete_one({"_id": ObjectId(sid)})
    if r.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@api.get("/dashboard/stats")
async def dashboard_stats(user: dict = Depends(get_current_user)):
    L = await _leads_for(user)
    total_properties = await db.properties.count_documents({})
    active_listings = await db.properties.count_documents({"status": "available"})
    total_leads = await L.count_documents({})
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    today_leads = await L.count_documents({"created_at": {"$gte": today_start}})
    total_customers = await db.customers.count_documents({})
    total_staff = await db.staff.count_documents({})
    converted = await L.count_documents({"stage": {"$in": ["converted", "key_handover"]}})

    # Lead pipeline breakdown
    pipeline = {}
    for stage in ["new", "contacted", "follow_up", "site_visit", "booking", "sale_agreement", "loan_documentation", "loan_sanction", "loan_disbursement", "key_handover", "lost"]:
        pipeline[stage] = await L.count_documents({"stage": stage})

    # Property type breakdown
    types = {}
    for t in ["residential", "commercial", "plot", "villa", "flat", "shop", "office", "warehouse", "agricultural"]:
        c = await db.properties.count_documents({"property_type": t})
        if c > 0:
            types[t] = c

    # Revenue: simple estimate = sum(price of sold + rented*12)
    sold_agg = await db.properties.aggregate([
        {"$match": {"status": "sold"}},
        {"$group": {"_id": None, "total": {"$sum": "$price"}}}
    ]).to_list(1)
    revenue = float(sold_agg[0]["total"]) if sold_agg else 0.0

    # Follow-ups due within 24h
    from datetime import date
    today_d = date.today().isoformat()
    tomorrow_d = (date.today() + timedelta(days=1)).isoformat()
    followups_upcoming = await L.count_documents({
        "follow_up_date": {"$gte": today_d, "$lte": tomorrow_d},
        "stage": {"$nin": ["converted", "key_handover", "lost"]},
    })

    # Rent / Leave-License agreements expiring in the next 30 days
    horizon_30 = (date.today() + timedelta(days=30)).isoformat()
    upcoming_renewals = await db.legal_agreements.count_documents({
        "agreement_type": {"$in": ["rent", "leave_license"]},
        "renewal_date": {"$ne": "", "$exists": True, "$lte": horizon_30},
    })

    # Recent leads
    recent = await L.find({}).sort("created_at", -1).limit(8).to_list(8)
    recent_leads = [doc_to_out(d) for d in recent]

    return {
        "total_properties": total_properties,
        "active_listings": active_listings,
        "total_leads": total_leads,
        "today_leads": today_leads,
        "total_customers": total_customers,
        "total_staff": total_staff,
        "converted_leads": converted,
        "monthly_revenue": revenue,
        "followups_upcoming": followups_upcoming,
        "upcoming_renewals": upcoming_renewals,
        "pipeline": pipeline,
        "property_types": types,
        "recent_leads": recent_leads,
    }


@api.get("/")
async def root():
    return {"service": "Property Hub Group", "status": "ok"}


# ---------- Reports ----------
def _month_start(dt: datetime) -> datetime:
    return dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


@api.get("/reports/summary")
async def reports_summary(user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "hr", "accountant"))):
    now = datetime.now(timezone.utc)
    # Build 6-month buckets
    months = []
    cursor = _month_start(now)
    for _ in range(6):
        months.append(cursor)
        # step back one month
        y, m = cursor.year, cursor.month - 1
        if m == 0:
            y, m = y - 1, 12
        cursor = cursor.replace(year=y, month=m)
    months = list(reversed(months))
    labels = [d.strftime("%b %Y") for d in months]

    # Leads per month
    L = await _leads_for(user)
    leads_series = []
    for i, start in enumerate(months):
        end = months[i + 1] if i + 1 < len(months) else now
        count = await L.count_documents({
            "created_at": {"$gte": start.isoformat(), "$lt": end.isoformat()}
        })
        leads_series.append(count)

    # Revenue per month (sum of sold property prices in that month)
    revenue_series = []
    for i, start in enumerate(months):
        end = months[i + 1] if i + 1 < len(months) else now
        agg = await db.properties.aggregate([
            {"$match": {"status": "sold", "created_at": {"$gte": start.isoformat(), "$lt": end.isoformat()}}},
            {"$group": {"_id": None, "total": {"$sum": "$price"}}}
        ]).to_list(1)
        revenue_series.append(float(agg[0]["total"]) if agg else 0.0)

    # Lead source breakdown
    sources = {}
    for src in ["website", "manual", "facebook", "whatsapp"]:
        sources[src] = await L.count_documents({"source": src})

    # Sales report: property listings by listing_type & status
    sales = {}
    for lt in ["sale", "rent", "lease"]:
        sales[lt] = {
            "available": await db.properties.count_documents({"listing_type": lt, "status": "available"}),
            "sold": await db.properties.count_documents({"listing_type": lt, "status": "sold"}),
            "pending": await db.properties.count_documents({"listing_type": lt, "status": "pending"}),
            "rented": await db.properties.count_documents({"listing_type": lt, "status": "rented"}),
        }

    # Branch report: staff by branch
    branch_pipeline = await db.staff.aggregate([
        {"$group": {"_id": "$branch", "count": {"$sum": 1}}}
    ]).to_list(100)
    branches = [{"branch": b["_id"] or "Unassigned", "count": b["count"]} for b in branch_pipeline]

    # Attendance report: staff by status
    attendance = {}
    for st in ["active", "onboarding", "on_leave", "terminated"]:
        attendance[st] = await db.staff.count_documents({"status": st})

    # Totals
    conversion = 0
    total_leads = await L.count_documents({})
    converted = await L.count_documents({"stage": {"$in": ["converted", "key_handover"]}})
    if total_leads:
        conversion = round((converted / total_leads) * 100, 1)

    revenue_total = sum(revenue_series)

    return {
        "generated_at": now.isoformat(),
        "labels": labels,
        "leads_series": leads_series,
        "revenue_series": revenue_series,
        "sources": sources,
        "sales": sales,
        "branches": branches,
        "attendance": attendance,
        "totals": {
            "total_leads": total_leads,
            "converted": converted,
            "conversion_rate": conversion,
            "revenue_6mo": revenue_total,
            "total_properties": await db.properties.count_documents({}),
            "total_customers": await db.customers.count_documents({}),
            "total_staff": await db.staff.count_documents({}),
        },
    }


@api.get("/reports/staff")
async def staff_reports(
    role: Optional[str] = None,
    branch: Optional[str] = None,
    start_date: Optional[str] = None,  # ISO date YYYY-MM-DD
    end_date: Optional[str] = None,    # ISO date YYYY-MM-DD (inclusive)
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "team_leader", "hr", "accountant")),
):
    """Per-staff performance across leads. Groups by assigned_to.

    Filters:
      role       — restrict to a single role
      branch     — restrict to a single branch
      start_date — only leads created_at >= start_date
      end_date   — only leads created_at <= end_date (inclusive)
    """
    # 1) Build a pool of staff (users + staff HR records) so we can show rows
    #    even for staff who don't have any leads assigned yet.
    #    Exclude 'customer' role by default — this is a staff performance report.
    role_query = {"$in": [r for r in ROLES if r != "customer"]} if not role else role
    user_q = {"role": role_query}
    if branch:
        user_q["branch"] = branch
    lead_scope = await _lead_scope(user)
    if lead_scope is not None:
        user_q["_id"] = {"$in": [ObjectId(i) for i in await _subtree_ids(user["id"])]}
    pool = {}
    for u in await db.users.find(user_q).to_list(1000):
        pool[str(u["_id"])] = {
            "id": str(u["_id"]),
            "name": u.get("name") or u.get("email", "—"),
            "email": u.get("email"),
            "role": u.get("role"),
            "branch": u.get("branch") or "",
            "kind": "user",
        }
    for s in (await db.staff.find({k: v for k, v in user_q.items() if k != "_id"}).to_list(1000) if lead_scope is None else []):
        sid = str(s["_id"])
        if any(p.get("email") == s.get("email") for p in pool.values()):
            continue
        pool[sid] = {
            "id": sid,
            "name": s.get("name", "—"),
            "email": s.get("email"),
            "role": s.get("role"),
            "branch": s.get("branch") or "",
            "kind": "staff",
        }

    # 2) Build a match filter for the leads aggregation
    stages = ["new", "contacted", "qualified", "site_visit", "negotiation", "converted", "lost"]
    temps = ["cold", "warm", "hot"]

    lead_match = {"deleted_at": {"$exists": False}}
    if start_date or end_date:
        rng = {}
        if start_date:
            rng["$gte"] = start_date  # ISO date compares lexicographically OK
        if end_date:
            # inclusive: use next day boundary
            rng["$lte"] = end_date + "T23:59:59.999Z"
        lead_match["created_at"] = rng

    pipeline = [
        {"$match": lead_match},
        {"$group": {
            "_id": "$assigned_to",
            "total": {"$sum": 1},
            **{f"stage_{s}": {"$sum": {"$cond": [{"$eq": ["$stage", s]}, 1, 0]}} for s in stages},
            **{f"temp_{t}": {"$sum": {"$cond": [{"$eq": ["$temperature", t]}, 1, 0]}} for t in temps},
            "assigned_name_any": {"$first": "$assigned_to_name"},
        }},
    ]
    agg = await _Scoped(db.leads, lead_scope).aggregate(pipeline).to_list(1000)
    stats = {row["_id"]: row for row in agg if row["_id"]}

    unassigned_row = next(
        (row for row in agg if not row["_id"]),
        None,
    )

    today_iso_d = datetime.now(timezone.utc).date().isoformat()

    # Distinct branches for the filter dropdown (users + staff)
    branches_set = set()
    for u in await db.users.find({"branch": {"$nin": [None, ""]}}, {"branch": 1}).to_list(1000):
        if u.get("branch"):
            branches_set.add(u["branch"])
    for s in await db.staff.find({"branch": {"$nin": [None, ""]}}, {"branch": 1}).to_list(1000):
        if s.get("branch"):
            branches_set.add(s["branch"])
    branches_available = sorted(branches_set)

    rows = []
    for uid, info in pool.items():
        st = stats.get(uid, {})
        total = st.get("total", 0)
        converted = st.get("stage_converted", 0)
        # follow-ups still due for this staff (today or future, active pipeline)
        followups = await db.leads.count_documents({
            "assigned_to": uid,
            "follow_up_date": {"$gte": today_iso_d},
            "stage": {"$nin": ["converted", "key_handover", "lost"]},
            "deleted_at": {"$exists": False},
        })
        # site visits (an activity metric)
        site_visits = st.get("stage_site_visit", 0)
        # revenue from converted-property-related leads — approximate using property price
        # For a simple metric we compute average performance:
        active_pipeline = total - converted - st.get("stage_lost", 0)
        rows.append({
            **info,
            "total_leads": total,
            "stages": {s: st.get(f"stage_{s}", 0) for s in stages},
            "temps": {t: st.get(f"temp_{t}", 0) for t in temps},
            "converted": converted,
            "lost": st.get("stage_lost", 0),
            "conversion_rate": round(converted / total * 100, 1) if total else 0.0,
            "hot_leads": st.get("temp_hot", 0),
            "site_visits": site_visits,
            "active_pipeline": active_pipeline,
            "followups_upcoming": followups,
        })

    rows.sort(key=lambda r: r["total_leads"], reverse=True)

    total_active = sum(r["total_leads"] for r in rows)
    total_converted = sum(r["converted"] for r in rows)

    return {
        "generated_at": now_iso(),
        "role_filter": role,
        "branch_filter": branch,
        "start_date": start_date,
        "end_date": end_date,
        "roles_available": ROLES,
        "branches_available": branches_available,
        "totals": {
            "staff": len(rows),
            "active_leads": total_active,
            "converted": total_converted,
            "overall_conversion": round(total_converted / total_active * 100, 1) if total_active else 0.0,
            "unassigned_leads": unassigned_row.get("total", 0) if unassigned_row else 0,
        },
        "rows": rows,
    }


@api.get("/reports/staff/export")
async def staff_reports_export(
    role: Optional[str] = None,
    branch: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "hr", "accountant")),
):
    """Excel (.xlsx) export of the staff performance report."""
    data = await staff_reports(
        role=role, branch=branch, start_date=start_date, end_date=end_date, user=user
    )
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = Workbook()
    ws = wb.active
    ws.title = "Staff Report"

    # Header block
    title_font = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="0F4C81")
    center = Alignment(horizontal="center", vertical="center")

    ws["A1"] = "Property Hub Group — Staff Performance Report"
    ws["A1"].font = title_font
    ws["A1"].fill = header_fill
    ws["A1"].alignment = center
    ws.merge_cells("A1:K1")
    ws.row_dimensions[1].height = 28

    ws["A2"] = f"Generated: {data['generated_at']}"
    ws["A3"] = (
        f"Filters — Role: {role or 'All'} | Branch: {branch or 'All'} | "
        f"From: {start_date or '—'} | To: {end_date or '—'}"
    )
    ws.merge_cells("A2:K2")
    ws.merge_cells("A3:K3")

    # Summary
    ws["A5"] = "Total staff"
    ws["B5"] = data["totals"]["staff"]
    ws["C5"] = "Assigned leads"
    ws["D5"] = data["totals"]["active_leads"]
    ws["E5"] = "Converted"
    ws["F5"] = data["totals"]["converted"]
    ws["G5"] = "Overall conversion %"
    ws["H5"] = data["totals"]["overall_conversion"]
    ws["I5"] = "Unassigned"
    ws["J5"] = data["totals"]["unassigned_leads"]
    for c in ["A5", "C5", "E5", "G5", "I5"]:
        ws[c].font = Font(bold=True, color="0F4C81")

    # Table header
    headers = ["Name", "Email", "Role", "Branch", "Leads", "Hot", "Site Visits",
               "Active Pipeline", "Converted", "Lost", "Conv %", "Follow-ups Due"]
    header_row = 7
    for idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=idx, value=h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = center

    # Body
    for r_idx, row in enumerate(data["rows"], start=header_row + 1):
        ws.cell(row=r_idx, column=1, value=row.get("name"))
        ws.cell(row=r_idx, column=2, value=row.get("email"))
        ws.cell(row=r_idx, column=3, value=(row.get("role") or "").replace("_", " "))
        ws.cell(row=r_idx, column=4, value=row.get("branch") or "—")
        ws.cell(row=r_idx, column=5, value=row.get("total_leads"))
        ws.cell(row=r_idx, column=6, value=row.get("hot_leads"))
        ws.cell(row=r_idx, column=7, value=row.get("site_visits"))
        ws.cell(row=r_idx, column=8, value=row.get("active_pipeline"))
        ws.cell(row=r_idx, column=9, value=row.get("converted"))
        ws.cell(row=r_idx, column=10, value=row.get("lost"))
        ws.cell(row=r_idx, column=11, value=row.get("conversion_rate"))
        ws.cell(row=r_idx, column=12, value=row.get("followups_upcoming"))

    # Column widths
    widths = [24, 30, 16, 18, 8, 8, 12, 16, 12, 8, 10, 16]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"staff-report-{datetime.now(timezone.utc).date().isoformat()}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@api.get("/calendar/followups")
async def calendar_followups(
    start: Optional[str] = None,  # ISO date YYYY-MM-DD
    end: Optional[str] = None,    # ISO date YYYY-MM-DD (inclusive)
    assigned_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """Return follow-ups (from leads) within [start, end] inclusive, grouped by date.

    Sales executives are automatically scoped to their own leads.
    """
    q = {"deleted_at": {"$exists": False}, "follow_up_date": {"$exists": True, "$ne": ""}}
    if start or end:
        rng = {}
        if start:
            rng["$gte"] = start
        if end:
            rng["$lte"] = end
        q["follow_up_date"] = {**q["follow_up_date"], **rng}
    if assigned_to:
        q["assigned_to"] = assigned_to
    q = _and_q(q, await _lead_scope(user))

    docs = await db.leads.find(q).sort("follow_up_date", 1).limit(1000).to_list(1000)
    today = datetime.now(timezone.utc).date().isoformat()
    events = []
    for d in docs:
        events.append({
            "id": str(d["_id"]),
            "date": d.get("follow_up_date"),
            "name": d.get("name"),
            "phone": d.get("phone"),
            "email": d.get("email"),
            "stage": d.get("stage"),
            "temperature": d.get("temperature", "warm"),
            "interest": d.get("interest"),
            "assigned_to": d.get("assigned_to"),
            "assigned_to_name": d.get("assigned_to_name"),
            "is_overdue": bool(d.get("follow_up_date") and d.get("follow_up_date") < today
                               and d.get("stage") not in ("converted", "lost")),
        })

    # Group by date
    by_date = {}
    for e in events:
        by_date.setdefault(e["date"], []).append(e)

    return {
        "start": start,
        "end": end,
        "today": today,
        "events": events,
        "by_date": by_date,
        "total": len(events),
    }




# ---------- Legal (Sale / Rent / Leave & License Agreements) ----------
BRAND_LOGO_PATH = str(ROOT_DIR / "brand_logo.png")
BRAND_LOGO_URL = "https://customer-assets-jai6qajn.emergentagent.net/job_hub-real-estate/artifacts/dd0a086414cf7708_Property_Hub_Group_Logo%20%281%29.png"
_brand_logo_cache: dict = {}


def _brand_logo_bytes() -> Optional[bytes]:
    """Official Property Hub Group logo for PDFs (fetched once, cached; falls back to the bundled file)."""
    if "b" not in _brand_logo_cache:
        data = None
        try:
            r = httpx.get(BRAND_LOGO_URL, timeout=8, follow_redirects=True)
            data = r.content if r.status_code == 200 and r.content[:4] == b"\x89PNG" else None
        except Exception:  # noqa: BLE001
            data = None
        if not data and os.path.exists(BRAND_LOGO_PATH):
            data = open(BRAND_LOGO_PATH, "rb").read()
        _brand_logo_cache["b"] = data
    return _brand_logo_cache["b"]
COMPANY_INFO = {
    "name": "Property Hub Group",
    "phone": "+91 92094 63396",
    "email": "info.propertyhubgroup@gmail.com",
    "address": "Office No. 03, Woodland Complex Bldg, W-1 Wing, Opp. Don Bosco School, Naigaon East, Maharashtra - 401208",
    "address_palghar": "Office No. 09, Park View Bldg, Near ISKCON Temple, Palghar East, Maharashtra - 401404 · Mobile +91 92253 90911",
    "rera": "MahaRERA A031242502842",
}


class AgreementIn(BaseModel):
    agreement_type: str = Field(..., min_length=1)
    party_first_name: str
    party_first_address: Optional[str] = ""
    party_first_pan: Optional[str] = ""
    party_first_mobile: Optional[str] = ""
    party_second_name: str
    party_second_address: Optional[str] = ""
    party_second_pan: Optional[str] = ""
    party_second_mobile: Optional[str] = ""
    property_address: str
    property_type: str = "flat"
    property_area_sqft: float = 0  # NOTE: stores sq. meters now (labelled sq mtr in UI/PDF)
    property_description: Optional[str] = ""
    ready_reckoner_value: Optional[float] = 0
    consideration: Optional[float] = 0
    token_amount: Optional[float] = 0
    security_deposit: Optional[float] = 0
    duration_months: Optional[int] = 11
    possession_date: Optional[str] = ""
    renewal_date: Optional[str] = ""
    place: str = "Vasai"
    agreement_date: str
    witness_1: Optional[str] = ""
    witness_2: Optional[str] = ""
    custom_terms: Optional[str] = ""
    workflow_status: Literal["new", "in_progress", "completed", "delivered"] = "new"
    # Quotation fields
    agreement_value: Optional[float] = 0
    downpayment: Optional[float] = 0
    government_value: Optional[float] = 0
    stamp_duty: Optional[float] = 0
    regn_fee: Optional[float] = 0
    dhc: Optional[float] = 0
    society_trf_set: Optional[float] = 0
    other_service_chg: Optional[float] = 0
    documents_required: Optional[str] = ""
    quotation_base: Optional[Literal["agreement_value", "government_value", "higher"]] = "higher"
    stamp_duty_pct: Optional[float] = 0
    regn_fee_pct: Optional[float] = 0
    bank_account_id: Optional[str] = ""
    show_bank_details: Optional[bool] = True
    show_payment_qr: Optional[bool] = True


WORKFLOW_ORDER = ["new", "in_progress", "completed", "delivered"]


class WorkflowStatusIn(BaseModel):
    workflow_status: Literal["new", "in_progress", "completed", "delivered"]


async def _next_agreement_no(a_type: str) -> str:
    BUILTIN_PREFIX = {"sale": "SA", "rent": "RA", "leave_license": "LL", "manual": "MN"}
    key = (a_type or "").lower().strip()
    prefix = BUILTIN_PREFIX.get(key)
    if not prefix:
        # derive a 2-3 letter prefix from the custom type name, e.g. "gift_deed" -> "GD"
        words = [w for w in re.split(r"[^A-Za-z]+", a_type or "") if w]
        if len(words) >= 2:
            prefix = (words[0][0] + words[1][0]).upper()
        elif words:
            prefix = words[0][:2].upper()
        else:
            prefix = "CT"
    year = datetime.now(timezone.utc).year
    count = await db.legal_agreements.count_documents({"agreement_type": a_type}) + 1
    return f"PHG/{prefix}/{year}/{count:04d}"


# ---------- Custom agreement types (Gift Deed, Release Deed, etc.) ----------
class CustomAgreementTypeIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)


@api.get("/legal/custom-types")
async def list_custom_types(user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive", "accountant"))):
    docs = await db.custom_agreement_types.find().sort("name", 1).to_list(500)
    return [{
        "id": str(d.get("_id")),
        "name": d.get("name"),
        "slug": d.get("slug"),
        "created_at": d.get("created_at").isoformat() if d.get("created_at") else None,
    } for d in docs]


@api.post("/legal/custom-types")
async def create_custom_type(
    payload: CustomAgreementTypeIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    name = payload.name.strip()
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    if not slug:
        raise HTTPException(400, "Invalid name")
    existing = await db.custom_agreement_types.find_one({"slug": slug})
    if existing:
        return {"id": str(existing["_id"]), "name": existing["name"], "slug": existing["slug"], "existed": True}
    now = datetime.now(timezone.utc)
    doc = {
        "name": name,
        "slug": slug,
        "created_at": now,
        "created_by_id": user.get("id"),
        "created_by_name": user.get("full_name") or user.get("email"),
    }
    res = await db.custom_agreement_types.insert_one(doc)
    return {"id": str(res.inserted_id), "name": name, "slug": slug, "existed": False}


@api.delete("/legal/custom-types/{cid}")
async def delete_custom_type(cid: str, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal"))):
    try:
        await db.custom_agreement_types.delete_one({"_id": ObjectId(cid)})
    except Exception:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@api.post("/legal/agreements")
async def create_agreement(
    payload: AgreementIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    doc = payload.model_dump()
    doc["agreement_no"] = await _next_agreement_no(payload.agreement_type)
    doc["created_at"] = now_iso()
    doc["created_by"] = user["id"]
    doc["created_by_name"] = user.get("name", "")
    res = await db.legal_agreements.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    return doc


@api.get("/legal/agreements")
async def list_agreements(
    agreement_type: Optional[str] = None,
    search: Optional[str] = None,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive", "accountant")),
):
    q = {}
    if agreement_type:
        q["agreement_type"] = agreement_type
    if search:
        q["$or"] = [
            {"agreement_no": {"$regex": search, "$options": "i"}},
            {"party_first_name": {"$regex": search, "$options": "i"}},
            {"party_second_name": {"$regex": search, "$options": "i"}},
            {"property_address": {"$regex": search, "$options": "i"}},
        ]
    docs = await db.legal_agreements.find(q).sort("created_at", -1).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


@api.get("/legal/agreements/upcoming-renewals")
async def upcoming_renewals(
    days: int = 30,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive", "accountant")),
):
    """Rent + Leave & License agreements whose renewal_date falls within the
    next `days` days (inclusive of today). Used by the dashboard reminder tile.
    Overdue renewals (renewal_date already past) are also returned and flagged.
    """
    today = datetime.now(timezone.utc).date()
    horizon = (today + timedelta(days=days)).isoformat()
    q = {
        "agreement_type": {"$in": ["rent", "leave_license"]},
        "renewal_date": {"$ne": "", "$exists": True, "$lte": horizon},
    }
    docs = await db.legal_agreements.find(q).sort("renewal_date", 1).limit(500).to_list(500)
    today_s = today.isoformat()
    out = []
    for d in docs:
        rd = d.get("renewal_date") or ""
        if not rd:
            continue
        try:
            days_left = (datetime.strptime(rd, "%Y-%m-%d").date() - today).days
        except Exception:
            days_left = None
        out.append({
            **doc_to_out(d),
            "days_left": days_left,
            "is_overdue": bool(rd < today_s),
        })
    return {"count": len(out), "days_horizon": days, "items": out}


@api.get("/legal/agreements/{aid}")
async def get_agreement(
    aid: str,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive", "accountant")),
):
    try:
        doc = await db.legal_agreements.find_one({"_id": ObjectId(aid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not doc:
        raise HTTPException(404, "Not found")
    return doc_to_out(doc)


@api.delete("/legal/agreements/{aid}")
async def delete_agreement(aid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    r = await db.legal_agreements.delete_one({"_id": ObjectId(aid)})
    if r.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@api.patch("/legal/agreements/{aid}/workflow-status")
async def advance_agreement_status(
    aid: str,
    payload: WorkflowStatusIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    try:
        oid = ObjectId(aid)
    except Exception:
        raise HTTPException(404, "Not found")
    doc = await db.legal_agreements.find_one({"_id": oid})
    if not doc:
        raise HTTPException(404, "Not found")
    current = doc.get("workflow_status", "new")
    try:
        cur_idx = WORKFLOW_ORDER.index(current)
        new_idx = WORKFLOW_ORDER.index(payload.workflow_status)
    except ValueError:
        raise HTTPException(400, "Invalid status")
    if new_idx < cur_idx:
        raise HTTPException(400, f"Status cannot be reverted from '{current}' to '{payload.workflow_status}'")
    if new_idx == cur_idx:
        return {"ok": True, "workflow_status": current}
    history = doc.get("workflow_history", []) or []
    history.append({
        "from": current,
        "to": payload.workflow_status,
        "by": user["id"],
        "by_name": user.get("name", ""),
        "at": now_iso(),
    })
    await db.legal_agreements.update_one(
        {"_id": oid},
        {"$set": {"workflow_status": payload.workflow_status, "workflow_history": history, "workflow_updated_at": now_iso()}},
    )
    return {"ok": True, "workflow_status": payload.workflow_status}


@api.get("/legal/agreements/{aid}/pdf")
async def download_agreement_pdf(
    aid: str,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive", "accountant")),
):
    try:
        doc = await db.legal_agreements.find_one({"_id": ObjectId(aid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not doc:
        raise HTTPException(404, "Not found")
    doc["id"] = str(doc.pop("_id"))
    pdf_bytes = generate_agreement_pdf(doc, COMPANY_INFO)
    filename = f"{doc.get('agreement_no','agreement').replace('/', '_')}.pdf"
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@api.post("/legal/preview")
async def preview_agreement(
    payload: AgreementIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    doc = payload.model_dump()
    doc["agreement_no"] = "PREVIEW"
    pdf_bytes = generate_agreement_pdf(doc, COMPANY_INFO)
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="preview.pdf"'},
    )


DEFAULT_QUOTATION_DOCS = (
    "PAN CARD / ADHAR CARD COPY\n"
    "PHOTO\n"
    "SHARE CERTIFICATE\n"
    "SOC. MAINTENANCE BILL & SOC CERTIFICATE\n"
    "ELECTRICITY BILL\n"
    "PROPERTY TAX\n"
    "ASSESSMENT CERTIFICATE\n"
    "LOAN OUTSTANDING STATEMENT"
)


def _quotation_base_value(payload: dict) -> float:
    def num(k):
        v = payload.get(k, 0) or 0
        try: return float(v)
        except Exception: return 0.0
    av = num("agreement_value")
    gv = num("government_value")
    mode = (payload.get("quotation_base") or "higher").lower()
    if mode == "agreement_value":
        return av
    if mode == "government_value":
        return gv
    return max(av, gv)


def _quotation_rows(payload: dict):
    def num(k):
        v = payload.get(k, 0) or 0
        try: return float(v)
        except Exception: return 0.0
    base = _quotation_base_value(payload)
    sd_pct = num("stamp_duty_pct")
    rg_pct = num("regn_fee_pct")
    stamp_duty = round(base * sd_pct / 100.0, 2) if sd_pct > 0 else num("stamp_duty")
    regn_fee = round(base * rg_pct / 100.0, 2) if rg_pct > 0 else num("regn_fee")
    rows = [
        ("AGREEMENT VALUE", num("agreement_value")),
        ("DOWNPAYMENT", num("downpayment")),
        ("GOVERMENT VALUE", num("government_value")),
        ("STAMP DUTY" + (f"  ({sd_pct:g}% of base)" if sd_pct > 0 else ""), stamp_duty),
        ("REGN. FEE" + (f"  ({rg_pct:g}% of base)" if rg_pct > 0 else ""), regn_fee),
        ("DHC", num("dhc")),
        ("SOCIETY TRF. SET", num("society_trf_set")),
        ("OTHER & SERVICE CHG", num("other_service_chg")),
    ]
    total = sum(v for _, v in rows[3:])  # Stamp duty + reg fee + DHC + soc trf + other + service
    # Client-facing "total" as shown in the image is sum of gov charges + service charges
    return rows, total


def _pretty_type_label(t: str) -> str:
    m = {"sale": "Sale Agreement", "rent": "Rental Agreement", "leave_license": "Leave & License", "manual": "Manual / Custom"}
    if t in m:
        return m[t]
    return (t or "Agreement").replace("_", " ").title()


def _split_addr_lines(name: str, addr: str) -> list:
    """Return up to 3 lines like the source PDF ('1) …', '2) …', '3) …')."""
    lines = []
    if name:
        lines.append(name)
    if addr:
        # split on commas / newlines and pack up to 2 more entries
        parts = [p.strip() for p in re.split(r"[\n,]+", addr) if p.strip()]
        lines.extend(parts)
    lines = lines[:3]
    return [f"{i+1}) {ln}" for i, ln in enumerate(lines)] or ["1) —"]


QUOTATION_COMPANY = "SHREE SAMARTH CONSULTANCY"
QUOTATION_BANK_FIELDS = ["account_holder", "bank_name", "account_number", "ifsc", "branch_name", "account_type", "upi_id"]
QUOTATION_BANK_LABELS = {"account_holder": "Account Holder Name", "bank_name": "Bank Name", "account_number": "Account Number", "ifsc": "IFSC Code", "branch_name": "Branch Name", "account_type": "Account Type", "upi_id": "UPI ID"}


def _inr(v) -> str:
    """Indian grouping: 3660000 -> ₹36,60,000.00"""
    try:
        n = float(v or 0)
    except (TypeError, ValueError):
        n = 0.0
    neg = n < 0
    n = abs(n)
    whole, frac = f"{n:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts) + "," + tail
    return f"{'-' if neg else ''}₹{whole}.{frac}"


async def _attach_quotation_bank(payload: dict) -> dict:
    """Resolve the selected (or default active) quotation bank account into payload['_bank'] for the PDF/DOCX builders."""
    payload["_bank"] = None
    if payload.get("show_bank_details") is False:
        return payload
    acc = None
    oid = _oid_or_none(payload.get("bank_account_id") or "")
    if oid:
        acc = await db.quotation_bank_accounts.find_one({"_id": oid, "is_active": {"$ne": False}})
    if not acc:
        acc = await db.quotation_bank_accounts.find_one({"is_default": True, "is_active": {"$ne": False}})
    if acc:
        payload["_bank"] = {**{k: acc.get(k, "") for k in QUOTATION_BANK_FIELDS}, "qr_url": acc.get("qr_url", ""), "id": str(acc["_id"])}
        if payload["_bank"]["qr_url"] and payload.get("show_payment_qr") is not False:
            payload["_bank"]["qr_bytes"] = await _bill_image_bytes(payload["_bank"]["qr_url"])
    return payload


def _generate_quotation_pdf(payload: dict) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image as _RLImg, PageBreak
    from reportlab.lib.units import mm
    from reportlab.lib.enums import TA_CENTER
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    _FONT, _FONT_BOLD = "PHGQ", "PHGQ-Bold"  # DejaVu Sans has the ₹ glyph
    try:
        pdfmetrics.getFont(_FONT)
    except Exception:
        try:
            pdfmetrics.registerFont(TTFont(_FONT, "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
            pdfmetrics.registerFont(TTFont(_FONT_BOLD, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))
            from reportlab.pdfbase.pdfmetrics import registerFontFamily
            registerFontFamily(_FONT, normal=_FONT, bold=_FONT_BOLD, italic=_FONT, boldItalic=_FONT_BOLD)
        except Exception:
            _FONT, _FONT_BOLD = "Helvetica", "Helvetica-Bold"

    NAVY = colors.HexColor("#062750"); GOLD = colors.HexColor("#F4C542"); DGOLD = colors.HexColor("#D4A017")
    LBLUE = colors.HexColor("#EAF3FC"); TEXT = colors.HexColor("#111827"); WHITE = colors.white
    W, H = A4

    def _decor(canvas, _doc):
        """Elegant golden curves top-right and bottom-left + navy footer with golden border."""
        canvas.saveState()
        for i, wdt in ((0, 2.2), (6, 1.2), (11, 0.6)):
            canvas.setStrokeColor(DGOLD if i == 0 else GOLD); canvas.setLineWidth(wdt)
            p = canvas.beginPath(); p.moveTo(W * 0.55 + i, H); p.curveTo(W * 0.75 + i, H - 14 * mm, W * 0.9 + i, H - 4 * mm, W, H - 22 * mm - i); canvas.drawPath(p, stroke=1, fill=0)
            p2 = canvas.beginPath(); p2.moveTo(0, 30 * mm + i); p2.curveTo(W * 0.12, 18 * mm + i, W * 0.3, 26 * mm + i, W * 0.48 - i, 12 * mm); canvas.drawPath(p2, stroke=1, fill=0)
        canvas.setFillColor(NAVY); canvas.rect(0, 0, W, 9 * mm, stroke=0, fill=1)
        canvas.setFillColor(GOLD); canvas.rect(0, 9 * mm, W, 1.2 * mm, stroke=0, fill=1)
        canvas.setFillColor(WHITE); canvas.setFont(_FONT, 7.5)
        canvas.drawCentredString(W / 2, 3.4 * mm, f"{QUOTATION_COMPANY}  ·  MahaRERA A031242502842  ·  www.sconsultancy.in  ·  Page {_doc.page}")
        canvas.restoreState()

    stream = io.BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=A4, leftMargin=14*mm, rightMargin=14*mm, topMargin=10*mm, bottomMargin=16*mm)
    styles = getSampleStyleSheet()
    label = ParagraphStyle("lbl", parent=styles["Normal"], fontName=_FONT_BOLD, fontSize=9.5, textColor=WHITE, leading=12)
    value = ParagraphStyle("val", parent=styles["Normal"], fontName=_FONT, fontSize=9.5, textColor=TEXT, leading=12.5)
    value_bold = ParagraphStyle("valb", parent=value, fontName=_FONT_BOLD)
    small = ParagraphStyle("sm", parent=styles["Normal"], fontName=_FONT, fontSize=8, textColor=colors.HexColor("#475569"), leading=10)
    title_style = ParagraphStyle("t", parent=styles["Normal"], fontName=_FONT_BOLD, fontSize=12, textColor=WHITE, alignment=TA_CENTER, leading=15)
    company_style = ParagraphStyle("co", parent=styles["Normal"], fontName=_FONT_BOLD, fontSize=22, textColor=WHITE, alignment=TA_CENTER, leading=26)
    sub_title = ParagraphStyle("st", parent=styles["Normal"], fontName=_FONT_BOLD, fontSize=9.5, textColor=GOLD, alignment=TA_CENTER, leading=12)
    branch_lbl = ParagraphStyle("bl", parent=styles["Normal"], fontName=_FONT_BOLD, fontSize=9.5, textColor=NAVY, alignment=TA_CENTER, leading=12)
    footer = ParagraphStyle("ft", parent=styles["Normal"], fontName=_FONT, fontSize=8, textColor=colors.HexColor("#475569"), alignment=TA_CENTER)

    def box(t, bg=None, pad=8, border=NAVY, bw=0.6, extra=None):
        st = [("BOX", (0, 0), (-1, -1), bw, border), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), pad), ("RIGHTPADDING", (0, 0), (-1, -1), pad), ("TOPPADDING", (0, 0), (-1, -1), pad), ("BOTTOMPADDING", (0, 0), (-1, -1), pad)]
        if bg is not None:
            st.append(("BACKGROUND", (0, 0), (-1, -1), bg))
        t.setStyle(TableStyle(st + (extra or [])))
        return t

    # ---------- HEADER ----------
    _lb = _brand_logo_bytes()
    logo_cell = _RLImg(io.BytesIO(_lb), width=42*mm, height=17*mm, kind="proportional") if _lb else Paragraph("", small)
    head_inner = Table([[Paragraph(f"<font color='#FFFFFF'>SHREE</font> <font color='#F4C542'>SAMARTH</font> <font color='#FFFFFF'>CONSULTANCY</font>", company_style)], [Paragraph("MahaRERA Registration No. A031242502842", sub_title)], [Paragraph("LEGAL QUOTATION  ·  PARTY DETAILS", title_style)]], colWidths=[134*mm])
    head_inner.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    header_tbl = Table([[logo_cell, head_inner]], colWidths=[48*mm, 134*mm])
    header_tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LINEABOVE", (0, 0), (-1, 0), 3, GOLD), ("LINEBELOW", (0, -1), (-1, -1), 3, GOLD)]))

    def _branch_cell(lbl, mobile, email):
        return Paragraph(f"<font color='#062750'><b>{lbl}</b></font><br/><font size=12 color='#111827'><b>Mobile: {mobile}</b></font><br/><font size=9.5 color='#111827'>Email: {email}</font>", branch_lbl)
    contact_tbl = Table([[_branch_cell("NAIGAON EAST BRANCH", "9209463396", "shreesamarthnaigaon@gmail.com"), _branch_cell("PALGHAR EAST BRANCH", "9225390911", "shreesamarthpalghar@gmail.com")]], colWidths=[91*mm, 91*mm])
    box(contact_tbl, LBLUE, 8, extra=[("LINEBETWEEN", (0, 0), (-1, -1), 0.8, NAVY), ("LINEBELOW", (0, 0), (-1, -1), 2, GOLD), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")])

    a_type = _pretty_type_label(payload.get("agreement_type") or "")
    a_date = payload.get("agreement_date") or datetime.now(timezone.utc).strftime('%Y-%m-%d')
    meta_tbl = Table([[Paragraph(f"<b>TYPE OF WORK</b><br/><font size=10.5 color='#062750'><b>{a_type}</b></font>", value), Paragraph(f"<b>DATE</b><br/><font size=10.5>{a_date}</font>", value), Paragraph(f"<b>PLACE</b><br/><font size=10.5>{payload.get('place') or ''}</font>", value), Paragraph(f"<b>QUOTATION NO.</b><br/><font size=10.5>{payload.get('quotation_no') or payload.get('agreement_no') or '—'}</font>", value)]], colWidths=[62*mm, 36*mm, 40*mm, 44*mm])
    box(meta_tbl, WHITE, 7, extra=[("INNERGRID", (0, 0), (-1, -1), 0.4, NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")])

    def party_block(role_title, name, addr, mobile, pan):
        content = "<br/>".join(_split_addr_lines(name, addr))
        contact = "   ·   ".join([x for x in ([f"Phone: {mobile}"] if mobile else []) + ([f"PAN: {pan}"] if pan else [])])
        t = Table([[Paragraph(f"<b>{role_title}</b><br/><font size=8 color='#F4C542'>NAME &amp; ADDRESS</font>", label), Paragraph(content + (f"<br/><font size=8 color='#475569'>{contact}</font>" if contact else ""), value)]], colWidths=[46*mm, 136*mm])
        return box(t, WHITE, 8, extra=[("BACKGROUND", (0, 0), (0, 0), NAVY)])

    prop_lines = []
    if payload.get("property_address"):
        prop_lines.append(f"<b>Address:</b> {payload['property_address']}")
    if payload.get("property_area_sqft"):
        prop_lines.append(f"<b>Built-up Area:</b> {float(payload['property_area_sqft']):g} sq. mtr")
    if payload.get("ready_reckoner_value"):
        prop_lines.append(f"<b>Ready Reckoner Value:</b> {_inr(payload['ready_reckoner_value'])} / sq. mtr")
    property_tbl = box(Table([[Paragraph("<b>DETAILS OF PREMISES</b>", label), Paragraph("<br/>".join(prop_lines) or "—", value)]], colWidths=[46*mm, 136*mm]), LBLUE, 8, extra=[("BACKGROUND", (0, 0), (0, 0), NAVY)])

    rows, total = _quotation_rows(payload)
    q_data = [["#", "PARTICULARS", "AMOUNT"]] + [[str(i), lbl, _inr(amt)] for i, (lbl, amt) in enumerate(rows, start=1)] + [["", "TOTAL", _inr(total)]]
    q_tbl = Table(q_data, colWidths=[12*mm, 118*mm, 52*mm])
    q_tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), WHITE), ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD), ("FONTNAME", (0, 1), (-1, -2), _FONT), ("TEXTCOLOR", (0, 1), (-1, -2), TEXT), ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                               ("ALIGN", (0, 0), (0, -1), "CENTER"), ("ALIGN", (2, 0), (2, -1), "RIGHT"), ("GRID", (0, 0), (-1, -1), 0.5, NAVY), ("ROWBACKGROUNDS", (0, 1), (-1, -2), [WHITE, LBLUE]),
                               ("BACKGROUND", (0, -1), (-1, -1), GOLD), ("FONTNAME", (0, -1), (-1, -1), _FONT_BOLD), ("TEXTCOLOR", (0, -1), (-1, -1), colors.black), ("FONTSIZE", (0, -1), (-1, -1), 11.5), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    total_hint = Paragraph("Total = Stamp Duty + Regn. Fee + DHC + Society Trf. Set + Other &amp; Service Chg", small)

    # ---------- BANK ACCOUNT DETAILS (page 1, below total) ----------
    bank_tbl = None
    bank = payload.get("_bank")
    if bank and payload.get("show_bank_details") is not False:
        pairs = [(QUOTATION_BANK_LABELS[k], bank.get(k)) for k in QUOTATION_BANK_FIELDS if bank.get(k)]
        if pairs:
            body = Paragraph("<br/>".join(f"<font color='#062750'><b>{k}:</b></font> {v}" for k, v in pairs), value)
            qr_cell = Paragraph("", small)
            if payload.get("show_payment_qr") is not False and bank.get("qr_bytes"):
                try:
                    qr_cell = Table([[_RLImg(io.BytesIO(bank["qr_bytes"]), width=30*mm, height=30*mm, kind="proportional")], [Paragraph("<font color='#062750'><b>Scan to pay</b></font>", ParagraphStyle("qrl", parent=small, alignment=TA_CENTER))]])
                    qr_cell.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("BOX", (0, 0), (-1, -1), 0.8, DGOLD), ("BACKGROUND", (0, 0), (-1, -1), WHITE)]))
                except Exception:  # noqa: BLE001
                    qr_cell = Paragraph("", small)
            bank_tbl = Table([[Paragraph("<b>BANK ACCOUNT DETAILS</b>", label), ""], [body, qr_cell]], colWidths=[138*mm, 44*mm])
            bank_tbl.setStyle(TableStyle([("SPAN", (0, 0), (1, 0)), ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("BACKGROUND", (0, 1), (-1, 1), LBLUE), ("ROUNDEDCORNERS", [6, 6, 6, 6]), ("BOX", (0, 0), (-1, -1), 1.2, DGOLD), ("VALIGN", (0, 1), (-1, 1), "MIDDLE"),
                                          ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))

    # ---------- PAGE 2 ----------
    docs_text = payload.get("documents_required") or DEFAULT_QUOTATION_DOCS
    docs_tbl = box(Table([[Paragraph("<b>DOCUMENTS REQ.</b>", label), Paragraph("<br/>".join(f"•  {ln.strip()}" for ln in docs_text.split("\n") if ln.strip()), value)]], colWidths=[46*mm, 136*mm]), LBLUE, 8, extra=[("BACKGROUND", (0, 0), (0, 0), NAVY)])
    LEGAL_SERVICES = ["Stamp Duty Registration", "Deed of Documents", "Sale Agreement", "Registered Rent Agreement", "Online Leave & License Agreement", "Partnership Deed", "Gift Deed", "Release Deed", "Will Deed", "Power of Attorney", "N.O.I. (Notice of Intimation)", "Newspaper Notification", "Gumasta License", "Udyam Aadhaar", "Food License",
                      "MSEB Meter Transfer", "Property Tax Transfer", "Passport", "PAN Card", "Income Tax Return (ITR) Filing", "Trust Registration", "Society Registration", "P.C.C. (Police Clearance Certificate)", "Gazette (For Name Change)", "Domicile Certificate", "Income Certificate", "Non-Creamy Layer Certificate", "Senior Citizen Certificate", "Home Visit Service Available"]
    ls_header = Table([[Paragraph("OUR LEGAL SERVICES", title_style)], [Paragraph("ALL TYPES OF STAMP DUTY &amp; REGISTRATION WORK DONE", sub_title)]], colWidths=[182*mm])
    ls_header.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("TOPPADDING", (0, 0), (-1, 0), 7), ("BOTTOMPADDING", (0, 0), (-1, 0), 1), ("TOPPADDING", (0, 1), (-1, 1), 0), ("BOTTOMPADDING", (0, 1), (-1, 1), 7), ("LINEABOVE", (0, 0), (-1, 0), 2, GOLD)]))
    per_col = (len(LEGAL_SERVICES) + 2) // 3
    ls_item = ParagraphStyle("lsi", parent=value, leading=13)
    cols = [Paragraph("<br/>".join(f"<font color='#D4A017'><b>»</b></font>  {x}" for x in LEGAL_SERVICES[i*per_col:(i+1)*per_col]), ls_item) for i in range(3)]
    ls_grid = box(Table([cols], colWidths=[60.66*mm]*3), WHITE, 9, extra=[("INNERGRID", (0, 0), (-1, -1), 0.4, NAVY)])
    ls_website = Table([[Paragraph("<b>Website:  www.sconsultancy.in</b>", ParagraphStyle("lsw", parent=value_bold, fontSize=10.5, textColor=colors.black, alignment=TA_CENTER))]], colWidths=[182*mm])
    ls_website.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GOLD), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LINEBELOW", (0, 0), (-1, 0), 2, NAVY)]))
    terms_src = payload.get("custom_terms") or "All figures are indicative and subject to final agreement. Government charges may vary at time of registration."
    terms_tbl = box(Table([[Paragraph("<b>TERMS &amp; CONDITIONS</b>", label), Paragraph(str(terms_src).replace("\n", "<br/>"), value)]], colWidths=[46*mm, 136*mm]), WHITE, 8, extra=[("BACKGROUND", (0, 0), (0, 0), NAVY)])

    elements = [header_tbl, contact_tbl, Spacer(1, 6), meta_tbl, Spacer(1, 6),
                party_block("PURCHASER", payload.get("party_second_name") or "—", payload.get("party_second_address", ""), payload.get("party_second_mobile", ""), payload.get("party_second_pan", "")), Spacer(1, 5),
                party_block("SELLER", payload.get("party_first_name") or "—", payload.get("party_first_address", ""), payload.get("party_first_mobile", ""), payload.get("party_first_pan", "")), Spacer(1, 6),
                property_tbl, Spacer(1, 8), q_tbl, Spacer(1, 3), total_hint]
    if bank_tbl is not None:
        elements += [Spacer(1, 8), bank_tbl]
    elements += [PageBreak(), docs_tbl, Spacer(1, 10), ls_header, ls_grid, ls_website, Spacer(1, 10), terms_tbl, Spacer(1, 8)]
    if payload.get("custom_terms"):
        elements += [Paragraph("All figures are indicative and subject to final agreement. Government charges may vary at time of registration.", footer)]
    elements += [Spacer(1, 18),
                 Paragraph(f"_______________________________<br/><b>Authorised Signatory</b><br/>{QUOTATION_COMPANY.title()}", value_bold)]
    doc.build(elements, onFirstPage=_decor, onLaterPages=_decor)
    stream.seek(0)
    return stream.getvalue()


def _generate_quotation_docx(payload: dict) -> bytes:
    from docx import Document
    from docx.shared import Pt, RGBColor, Cm, Inches, Mm
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_ALIGN_VERTICAL
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    BRAND_RGB = RGBColor(0x06, 0x27, 0x50)
    GOLD_RGB = RGBColor(0xF4, 0xC5, 0x42)
    DEEP_TEXT_RGB = RGBColor(0x11, 0x18, 0x27)
    BRAND_HEX = "062750"
    GOLD_HEX = "F4C542"
    ACCENT_HEX = "EAF3FC"
    ROW_ALT_HEX = "EAF3FC"

    def _shade(cell, hex_color):
        tc_pr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), hex_color)
        tc_pr.append(shd)

    d = Document()
    section = d.sections[0]
    section.left_margin = Cm(1.6); section.right_margin = Cm(1.6)
    section.top_margin = Cm(1.2); section.bottom_margin = Cm(1.2)

    # Header band
    hdr_tbl = d.add_table(rows=1, cols=1)
    hdr_cell = hdr_tbl.rows[0].cells[0]
    _shade(hdr_cell, BRAND_HEX)
    # Company name (big, first)
    p1 = hdr_cell.paragraphs[0]; p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = p1.add_run("SHREE SAMARTH CONSULTANCY"); r1.bold = True; r1.font.size = Pt(22); r1.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    # MahaRERA in gold
    p2 = hdr_cell.add_paragraph(); p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run("MahaRERA A031242502842"); r2.font.size = Pt(10); r2.font.color.rgb = RGBColor(0xF4, 0xC5, 0x42)
    # "Party Details" smaller, below
    p3 = hdr_cell.add_paragraph(); p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r3 = p3.add_run("Party Details"); r3.bold = True; r3.font.size = Pt(13); r3.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    # Contact strip (2 branches — big bold mobile + email each)
    contact_tbl = d.add_table(rows=1, cols=2)
    for ci, (label, mobile, email) in enumerate([
        ("NAIGAON EAST BRANCH", "9209463396", "shreesamarthnaigaon@gmail.com"),
        ("PALGHAR EAST BRANCH", "9225390911", "shreesamarthpalghar@gmail.com"),
    ]):
        cell = contact_tbl.rows[0].cells[ci]
        _shade(cell, "EAF3FC")
        pl = cell.paragraphs[0]; pl.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rl = pl.add_run(label); rl.bold = True; rl.font.size = Pt(10); rl.font.color.rgb = BRAND_RGB
        pm = cell.add_paragraph(); pm.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rm = pm.add_run(f"Mobile:  {mobile}"); rm.bold = True; rm.font.size = Pt(15); rm.font.color.rgb = DEEP_TEXT_RGB
        pe = cell.add_paragraph(); pe.alignment = WD_ALIGN_PARAGRAPH.CENTER
        re_ = pe.add_run(f"Email:  {email}"); re_.bold = True; re_.font.size = Pt(11); re_.font.color.rgb = DEEP_TEXT_RGB
    d.add_paragraph()

    # Meta strip
    a_type = _pretty_type_label(payload.get("agreement_type") or "")
    a_date = payload.get("agreement_date") or datetime.now(timezone.utc).strftime('%Y-%m-%d')
    place = payload.get("place") or ""
    meta_tbl = d.add_table(rows=1, cols=3)
    for cell, (heading, val) in zip(meta_tbl.rows[0].cells, [("TYPE OF WORK", a_type), ("DATE", a_date), ("PLACE", place)]):
        _shade(cell, ACCENT_HEX)
        hp = cell.paragraphs[0]; hr = hp.add_run(heading); hr.bold = True; hr.font.size = Pt(9); hr.font.color.rgb = BRAND_RGB
        vp = cell.add_paragraph(); vr = vp.add_run(val); vr.font.size = Pt(11); vr.font.color.rgb = BRAND_RGB
    d.add_paragraph()

    # Party blocks
    def add_party(role, name, addr, mobile, pan):
        t = d.add_table(rows=1, cols=2)
        t.columns[0].width = Cm(4); t.columns[1].width = Cm(13)
        left = t.rows[0].cells[0]; right = t.rows[0].cells[1]
        _shade(left, BRAND_HEX); _shade(right, "FFFFFF")
        lp = left.paragraphs[0]
        r = lp.add_run("NAME & ADDRESS"); r.bold = True; r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF); r.font.size = Pt(10)
        rp = left.add_paragraph(); rr = rp.add_run(role); rr.font.color.rgb = RGBColor(0xF4, 0xC5, 0x42); rr.font.size = Pt(9)
        addr_lines = _split_addr_lines(name, addr)
        for line in addr_lines:
            p = right.paragraphs[0] if line == addr_lines[0] else right.add_paragraph()
            r = p.add_run(line); r.font.size = Pt(10)
        contact = []
        if mobile: contact.append(f"Phone: {mobile}")
        if pan: contact.append(f"PAN: {pan}")
        if contact:
            cp = right.add_paragraph()
            cr = cp.add_run("  ·  ".join(contact)); cr.font.size = Pt(9); cr.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
        d.add_paragraph()

    add_party("PURCHASER", payload.get("party_second_name") or "—", payload.get("party_second_address", ""), payload.get("party_second_mobile", ""), payload.get("party_second_pan", ""))
    add_party("SELLER", payload.get("party_first_name") or "—", payload.get("party_first_address", ""), payload.get("party_first_mobile", ""), payload.get("party_first_pan", ""))

    # Property block
    prop_tbl = d.add_table(rows=1, cols=2)
    lc = prop_tbl.rows[0].cells[0]; rc = prop_tbl.rows[0].cells[1]
    _shade(lc, BRAND_HEX); _shade(rc, ACCENT_HEX)
    lp = lc.paragraphs[0]; r = lp.add_run("DETAILS OF PREMISES"); r.bold = True; r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF); r.font.size = Pt(10)
    prop_lines = []
    if payload.get("property_address"): prop_lines.append(("Address", payload["property_address"]))
    if payload.get("property_area_sqft"): prop_lines.append(("Built-up Area", f"{float(payload['property_area_sqft']):g} sq. mtr"))
    if payload.get("ready_reckoner_value"): prop_lines.append(("Ready Reckoner Value", f"Rs. {float(payload['ready_reckoner_value']):,.2f} / sq. mtr"))
    for i, (k, v) in enumerate(prop_lines):
        p = rc.paragraphs[0] if i == 0 else rc.add_paragraph()
        kr = p.add_run(f"{k}: "); kr.bold = True; kr.font.size = Pt(10)
        vr = p.add_run(v); vr.font.size = Pt(10)
    d.add_paragraph()

    # Quotation table
    rows, total = _quotation_rows(payload)
    table = d.add_table(rows=len(rows) + 2, cols=3)
    hdr = table.rows[0].cells
    for i, txt in enumerate(["#", "PARTICULARS", "AMOUNT (Rs.)"]):
        _shade(hdr[i], BRAND_HEX)
        p = hdr[i].paragraphs[0]
        r = p.add_run(txt); r.bold = True; r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF); r.font.size = Pt(10)
    for i, (label, amt) in enumerate(rows, start=1):
        row = table.rows[i]
        if i % 2 == 0:
            for c in row.cells: _shade(c, ROW_ALT_HEX)
        row.cells[0].text = str(i)
        row.cells[1].text = label
        row.cells[2].text = f"{amt:,.2f}"
    # Total row (gold)
    total_cells = table.rows[-1].cells
    for c in total_cells: _shade(c, GOLD_HEX)
    tc0 = total_cells[0].paragraphs[0]; tc0.add_run("").bold = True
    tc1 = total_cells[1].paragraphs[0]; r1 = tc1.add_run("TOTAL"); r1.bold = True; r1.font.color.rgb = BRAND_RGB; r1.font.size = Pt(12)
    tc2 = total_cells[2].paragraphs[0]; r2 = tc2.add_run(_inr(total)); r2.bold = True; r2.font.color.rgb = RGBColor(0, 0, 0); r2.font.size = Pt(12)
    r1.font.color.rgb = RGBColor(0, 0, 0)
    hint = d.add_paragraph()
    hr = hint.add_run("Total = Stamp Duty + Regn. Fee + DHC + Society Trf. Set + Other & Service Chg")
    hr.italic = True; hr.font.size = Pt(8); hr.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
    bank = payload.get("_bank")
    if bank and payload.get("show_bank_details") is not False:
        pairs = [(QUOTATION_BANK_LABELS[k], bank.get(k)) for k in QUOTATION_BANK_FIELDS if bank.get(k)]
        if pairs:
            bt = d.add_table(rows=2, cols=2); bt.style = "Table Grid"
            hc = bt.cell(0, 0).merge(bt.cell(0, 1)); _shade(hc, BRAND_HEX)
            hr2 = hc.paragraphs[0].add_run("BANK ACCOUNT DETAILS"); hr2.bold = True; hr2.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            left, right = bt.cell(1, 0), bt.cell(1, 1); _shade(left, ACCENT_HEX); _shade(right, ACCENT_HEX)
            for k, v in pairs:
                pp = left.add_paragraph(); kr = pp.add_run(f"{k}: "); kr.bold = True; kr.font.color.rgb = BRAND_RGB; pp.add_run(str(v))
            if payload.get("show_payment_qr") is not False and bank.get("qr_bytes"):
                try:
                    right.paragraphs[0].add_run().add_picture(io.BytesIO(bank["qr_bytes"]), width=Mm(30))
                    right.add_paragraph("Scan to pay")
                except Exception:  # noqa: BLE001
                    pass
    d.add_page_break()

    # Documents block
    docs_tbl = d.add_table(rows=1, cols=2)
    dlc = docs_tbl.rows[0].cells[0]; drc = docs_tbl.rows[0].cells[1]
    _shade(dlc, BRAND_HEX); _shade(drc, "FFFFFF")
    dp = dlc.paragraphs[0]; r = dp.add_run("DOCUMENTS REQ."); r.bold = True; r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF); r.font.size = Pt(10)
    docs_text = payload.get("documents_required") or DEFAULT_QUOTATION_DOCS
    doc_lines = [ln.strip() for ln in docs_text.split("\n") if ln.strip()]
    for i, ln in enumerate(doc_lines):
        p = drc.paragraphs[0] if i == 0 else drc.add_paragraph()
        r = p.add_run(f"• {ln}"); r.font.size = Pt(10)
    d.add_paragraph()

    # OUR LEGAL SERVICES block
    LEGAL_SERVICES = [
        "Stamp Duty Registration", "Deed of Documents", "Sale Agreement",
        "Registered Rent Agreement", "Online Leave & License Agreement", "Partnership Deed",
        "Gift Deed", "Release Deed", "Will Deed", "Power of Attorney",
        "N.O.I. (Notice of Intimation)", "Newspaper Notification",
        "Gumasta License", "Udyam Aadhaar", "Food License",
        "MSEB Meter Transfer", "Property Tax Transfer",
        "Passport", "PAN Card",
        "Income Tax Return (ITR) Filing", "Trust Registration", "Society Registration",
        "P.C.C. (Police Clearance Certificate)", "Gazette (For Name Change)",
        "Domicile Certificate", "Income Certificate",
        "Non-Creamy Layer Certificate", "Senior Citizen Certificate",
        "Home Visit Service Available",
    ]
    ls_head_tbl = d.add_table(rows=2, cols=1)
    for c in [ls_head_tbl.rows[0].cells[0], ls_head_tbl.rows[1].cells[0]]:
        _shade(c, BRAND_HEX)
    p_h = ls_head_tbl.rows[0].cells[0].paragraphs[0]; p_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_h = p_h.add_run("OUR LEGAL SERVICES"); r_h.bold = True; r_h.font.size = Pt(12); r_h.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    p_s = ls_head_tbl.rows[1].cells[0].paragraphs[0]; p_s.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_s = p_s.add_run("ALL TYPES OF STAMP DUTY & REGISTRATION WORK DONE"); r_s.bold = True; r_s.font.size = Pt(9); r_s.font.color.rgb = GOLD_RGB
    ls_grid_tbl = d.add_table(rows=1, cols=3)
    per_col = (len(LEGAL_SERVICES) + 2) // 3
    cols_data = [LEGAL_SERVICES[0:per_col], LEGAL_SERVICES[per_col:2*per_col], LEGAL_SERVICES[2*per_col:]]
    for ci, items in enumerate(cols_data):
        cell = ls_grid_tbl.rows[0].cells[ci]
        _shade(cell, ACCENT_HEX)
        for i, s in enumerate(items):
            p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
            r1 = p.add_run("»  "); r1.bold = True; r1.font.color.rgb = BRAND_RGB; r1.font.size = Pt(10)
            r2 = p.add_run(s); r2.font.size = Pt(9.5); r2.font.color.rgb = DEEP_TEXT_RGB
    ls_web_tbl = d.add_table(rows=1, cols=1)
    _shade(ls_web_tbl.rows[0].cells[0], GOLD_HEX)
    p_w = ls_web_tbl.rows[0].cells[0].paragraphs[0]; p_w.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_w = p_w.add_run("Website:  www.sconsultancy.in"); r_w.bold = True; r_w.font.size = Pt(10); r_w.font.color.rgb = DEEP_TEXT_RGB
    d.add_paragraph()

    fp = d.add_paragraph(); fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = fp.add_run("All figures are indicative and subject to final agreement. Government charges may vary at time of registration.")
    fr.italic = True; fr.font.size = Pt(9); fr.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
    d.add_paragraph(); d.add_paragraph()
    sig = d.add_paragraph()
    sr = sig.add_run("_______________________________"); sr.font.size = Pt(10)
    sig2 = d.add_paragraph(); sr2 = sig2.add_run("Authorised Signatory"); sr2.bold = True; sr2.font.size = Pt(10)
    sig3 = d.add_paragraph(); sr3 = sig3.add_run("Shree Samarth Consultancy"); sr3.font.size = Pt(10)

    stream = io.BytesIO(); d.save(stream); stream.seek(0)
    return stream.getvalue()


# ---------- Saved Quotations (persist quotation with quotation_no + status) ----------
QUOTATION_STATUSES = ["draft", "sent", "accepted", "rejected", "converted"]


async def _next_quotation_no() -> str:
    year = datetime.now(timezone.utc).year
    count = await db.quotations.count_documents({}) + 1
    return f"PHG/QT/{year}/{count:04d}"


class QuotationStatusIn(BaseModel):
    status: Literal["draft", "sent", "accepted", "rejected", "converted"]


class QuotationPayEntry(BaseModel):
    amount: float = 0
    date: Optional[str] = ""
    mode: Optional[str] = ""
    reference: Optional[str] = ""

    @field_validator("amount")
    @classmethod
    def _non_negative(cls, v):
        if v is None or v < 0:
            raise ValueError("Amount cannot be negative")
        return round(float(v), 2)


class QuotationPaymentIn(BaseModel):
    payment_due_date: Optional[str] = ""
    advance: QuotationPayEntry = QuotationPayEntry()
    balance: QuotationPayEntry = QuotationPayEntry()
    payment_notes: Optional[str] = ""


QUOTATION_PAY_ROLES = ("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive", "accountant")


def _quotation_payment_summary(d: dict) -> dict:
    """Derived payment state: paid / partially_paid / pending / overdue (IST date vs payment_due_date)."""
    total = round(float(d.get("quotation_total") or 0), 2)
    adv = float(((d.get("advance") or {}).get("amount")) or 0)
    bal = float(((d.get("balance") or {}).get("amount")) or 0)
    received = round(adv + bal, 2)
    due_amt = round(max(total - received, 0), 2)
    due_date = (d.get("payment_due_date") or "")[:10]
    try:
        date.fromisoformat(due_date) if due_date else None
    except ValueError:
        due_date = ""
    today = _ist_now().date().isoformat()
    if total > 0 and received >= total:
        status = "paid"
    elif due_amt > 0 and due_date and due_date < today:
        status = "overdue"
    elif received > 0:
        status = "partially_paid"
    else:
        status = "pending"
    return {"total": total, "received": received, "balance_due": due_amt, "status": status, "payment_due_date": due_date,
            "days_overdue": max((date.fromisoformat(today) - date.fromisoformat(due_date)).days, 0) if status == "overdue" else 0}


def _quotation_out(d: dict) -> dict:
    d["id"] = str(d.pop("_id"))
    for k in ("created_at", "updated_at", "deleted_at", "payment_updated_at"):
        if isinstance(d.get(k), datetime):
            d[k] = d[k].isoformat()
    d["payment"] = _quotation_payment_summary(d)
    return d


@api.post("/legal/quotations")
async def create_quotation(
    payload: AgreementIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    body = payload.model_dump()
    qn = await _next_quotation_no()
    now = datetime.now(timezone.utc)
    # Compute stored total (matches PDF total logic)
    _rows, total = _quotation_rows(body)
    doc = {
        **body,
        "quotation_no": qn,
        "status": "draft",
        "quotation_total": total,
        "created_at": now,
        "updated_at": now,
        "created_by_id": user.get("id"),
        "created_by_name": user.get("full_name") or user.get("email"),
    }
    res = await db.quotations.insert_one(doc)
    doc["id"] = str(res.inserted_id); doc.pop("_id", None)
    for k in ("created_at", "updated_at"):
        if isinstance(doc.get(k), datetime):
            doc[k] = doc[k].isoformat()
    return doc


@api.get("/legal/quotations")
async def list_quotations(
    status: Optional[str] = None,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive", "accountant")),
):
    q = {"deleted_at": None}
    if status and status in QUOTATION_STATUSES:
        q["status"] = status
    docs = await db.quotations.find(q).sort("created_at", -1).to_list(500)
    return [_quotation_out(d) for d in docs]


@api.get("/legal/quotations/trash")
async def list_trashed_quotations(user: dict = Depends(require_role("super_admin"))):
    docs = await db.quotations.find({"deleted_at": {"$ne": None}}).sort("deleted_at", -1).to_list(500)
    out = []
    for d in docs:
        d["id"] = str(d.pop("_id"))
        for k in ("created_at", "updated_at", "deleted_at"):
            if isinstance(d.get(k), datetime):
                d[k] = d[k].isoformat()
        out.append(d)
    return out


@api.post("/legal/quotations/{qid}/restore")
async def restore_quotation(qid: str, user: dict = Depends(require_role("super_admin"))):
    try:
        r = await db.quotations.update_one(
            {"_id": ObjectId(qid)},
            {"$set": {"deleted_at": None, "restored_at": datetime.now(timezone.utc),
                      "restored_by_id": user.get("id"), "restored_by_name": user.get("full_name") or user.get("email")}},
        )
    except Exception:
        raise HTTPException(404, "Not found")
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True, "restored": True}


@api.get("/legal/quotations/{qid}")
async def get_quotation(qid: str, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive", "accountant"))):
    try:
        d = await db.quotations.find_one({"_id": ObjectId(qid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not d:
        raise HTTPException(404, "Not found")
    return _quotation_out(d)


@api.patch("/legal/quotations/{qid}")
async def update_quotation(
    qid: str,
    payload: AgreementIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    body = payload.model_dump()
    _rows, total = _quotation_rows(body)
    body["quotation_total"] = total
    body["updated_at"] = datetime.now(timezone.utc)
    body["updated_by_id"] = user.get("id")
    body["updated_by_name"] = user.get("full_name") or user.get("email")
    try:
        r = await db.quotations.update_one({"_id": ObjectId(qid)}, {"$set": body})
    except Exception:
        raise HTTPException(404, "Not found")
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return _quotation_out(await db.quotations.find_one({"_id": ObjectId(qid)}))


@api.patch("/legal/quotations/{qid}/payment")
async def update_quotation_payment(qid: str, payload: QuotationPaymentIn, user: dict = Depends(require_role(*QUOTATION_PAY_ROLES))):
    """Single advance + single balance payment per quotation; status derived server-side."""
    oid = _oid_or_none(qid)
    d = await db.quotations.find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not d:
        raise HTTPException(404, "Not found")
    total = round(float(d.get("quotation_total") or 0), 2)
    body = payload.model_dump()

    def _day(v: str, what: str) -> str:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:[T ].*)?", v or ""):
            raise HTTPException(400, f"Invalid {what} (use YYYY-MM-DD)")
        try:
            return date.fromisoformat(v[:10]).isoformat()
        except ValueError:
            raise HTTPException(400, f"Invalid {what} (use YYYY-MM-DD)")
    for key in ("advance", "balance"):
        e = body[key]
        if e["amount"] > 0 and not e.get("date"):
            raise HTTPException(400, f"{key.title()} payment date is required when an amount is entered")
        e["date"] = _day(e["date"], f"{key} payment date") if e.get("date") else ""
    body["payment_due_date"] = _day(body["payment_due_date"], "payment due date") if body["payment_due_date"] else ""
    received = round(body["advance"]["amount"] + body["balance"]["amount"], 2)
    if total <= 0 and received > 0:
        raise HTTPException(400, "Quotation total is ₹0 — add charges to the quotation before recording payments")
    if total > 0 and received > total + 0.009:
        raise HTTPException(400, f"Received amount ({_inr(received)}) exceeds the quotation total ({_inr(total)})")
    hist = list(d.get("payment_history") or [])
    hist.append({"by": user.get("id"), "by_name": user.get("name") or user.get("full_name") or user.get("email"), "at": now_iso(), "advance": body["advance"]["amount"], "balance": body["balance"]["amount"], "payment_due_date": body["payment_due_date"]})
    await db.quotations.update_one({"_id": oid}, {"$set": {**body, "payment_history": hist[-50:], "payment_updated_at": datetime.now(timezone.utc), "payment_updated_by": user.get("name") or user.get("email")}})
    return _quotation_out(await db.quotations.find_one({"_id": oid}))


@api.patch("/legal/quotations/{qid}/status")
async def update_quotation_status(
    qid: str,
    payload: QuotationStatusIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    try:
        r = await db.quotations.update_one(
            {"_id": ObjectId(qid)},
            {"$set": {"status": payload.status, "updated_at": datetime.now(timezone.utc)}},
        )
    except Exception:
        raise HTTPException(404, "Not found")
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True, "status": payload.status}


@api.delete("/legal/quotations/{qid}")
async def delete_quotation(
    qid: str,
    permanent: bool = False,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal")),
):
    """Soft-delete for regular staff (goes to Super Admin trash).
    Super Admin can pass ?permanent=true to hard-delete."""
    role = user.get("role")
    if permanent and role == "super_admin":
        try:
            r = await db.quotations.delete_one({"_id": ObjectId(qid)})
        except Exception:
            raise HTTPException(404, "Not found")
        if r.deleted_count == 0:
            raise HTTPException(404, "Not found")
        return {"ok": True, "permanent": True}
    # Soft delete — moves to trash (Super Admin can restore/permanently delete later)
    try:
        r = await db.quotations.update_one(
            {"_id": ObjectId(qid)},
            {"$set": {
                "deleted_at": datetime.now(timezone.utc),
                "deleted_by_id": user.get("id"),
                "deleted_by_name": user.get("full_name") or user.get("email"),
            }},
        )
    except Exception:
        raise HTTPException(404, "Not found")
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True, "soft": True}


@api.get("/legal/quotations/{qid}/pdf")
async def download_saved_quotation_pdf(qid: str, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive"))):
    try:
        d = await db.quotations.find_one({"_id": ObjectId(qid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not d:
        raise HTTPException(404, "Not found")
    d = await _attach_quotation_bank(d)
    pdf = _generate_quotation_pdf(d)
    filename = f"quotation_{d.get('quotation_no', qid).replace('/', '_')}.pdf"
    return StreamingResponse(iter([pdf]), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@api.get("/legal/quotations/{qid}/docx")
async def download_saved_quotation_docx(qid: str, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive"))):
    try:
        d = await db.quotations.find_one({"_id": ObjectId(qid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not d:
        raise HTTPException(404, "Not found")
    d = await _attach_quotation_bank(d)
    docx = _generate_quotation_docx(d)
    filename = f"quotation_{d.get('quotation_no', qid).replace('/', '_')}.docx"
    return StreamingResponse(iter([docx]),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'})


class SavedQuotationShareIn(BaseModel):
    kind: Literal["quotation_pdf", "quotation_docx"] = "quotation_pdf"


@api.post("/legal/quotations/{qid}/share")
async def share_saved_quotation(
    qid: str,
    payload: SavedQuotationShareIn,
    request: Request,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    try:
        d = await db.quotations.find_one({"_id": ObjectId(qid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not d:
        raise HTTPException(404, "Not found")
    if payload.kind == "quotation_docx":
        d = await _attach_quotation_bank(d)
        data = _generate_quotation_docx(d)
    else:
        d = await _attach_quotation_bank(d)
        data = _generate_quotation_pdf(d)
    hint = f"quotation_{d.get('quotation_no', qid).replace('/', '_')}"
    stored = await _store_shared_file(data=data, kind=payload.kind, filename_hint=hint, user=user)
    base = _public_base_url(request)
    return {
        "share_url": f"{base}/api/legal/shared/{stored['token']}",
        "token": stored["token"],
        "filename": stored["filename"],
        "kind": payload.kind,
        "expires_at": stored["expires_at"].isoformat(),
    }


@api.post("/legal/quotation/preview.pdf")
async def quotation_preview_pdf(
    payload: AgreementIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    _qp = await _attach_quotation_bank(payload.model_dump())
    pdf = _generate_quotation_pdf(_qp)
    return StreamingResponse(
        iter([pdf]),
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="quotation.pdf"'},
    )


@api.post("/legal/quotation/preview.docx")
async def quotation_preview_docx(
    payload: AgreementIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    _qp = await _attach_quotation_bank(payload.model_dump())
    docx_bytes = _generate_quotation_docx(_qp)
    return StreamingResponse(
        iter([docx_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": 'attachment; filename="quotation.docx"'},
    )


@api.get("/legal/agreements/{aid}/quotation.pdf")
async def saved_agreement_quotation_pdf(aid: str, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive"))):
    try:
        doc = await db.legal_agreements.find_one({"_id": ObjectId(aid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not doc:
        raise HTTPException(404, "Not found")
    doc = await _attach_quotation_bank(doc)
    pdf = _generate_quotation_pdf(doc)
    filename = f"quotation_{doc.get('agreement_no', aid)}.pdf"
    return StreamingResponse(
        iter([pdf]), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@api.get("/legal/agreements/{aid}/quotation.docx")
async def saved_agreement_quotation_docx(aid: str, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive"))):
    try:
        doc = await db.legal_agreements.find_one({"_id": ObjectId(aid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not doc:
        raise HTTPException(404, "Not found")
    doc = await _attach_quotation_bank(doc)
    docx_bytes = _generate_quotation_docx(doc)
    filename = f"quotation_{doc.get('agreement_no', aid)}.docx"
    return StreamingResponse(
        iter([docx_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------- Legal share (WhatsApp / public download links) ----------
# Files live in Emergent Object Storage (no pod-local disk), backed by `shared_files` mongo docs.
SHARED_DIR = ROOT_DIR / "shared_files"
SHARE_TTL_DAYS = 7

# --- Emergent Object Storage client (session-scoped key, init once) ---
import requests as _requests

_STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
_STORAGE_URL = _STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
_STORAGE_APP = "hub-real-estate"
_storage_key = None


def _init_storage(force: bool = False) -> str:
    global _storage_key
    if _storage_key and not force:
        return _storage_key
    resp = _requests.post(f"{_STORAGE_URL}/init", json={"emergent_key": os.environ.get("EMERGENT_LLM_KEY")}, timeout=30)
    resp.raise_for_status()
    _storage_key = resp.json()["storage_key"]
    return _storage_key


def _put_object(path: str, data: bytes, content_type: str) -> dict:
    key = _init_storage()
    resp = _requests.put(
        f"{_STORAGE_URL}/objects/{path}",
        headers={"X-Storage-Key": key, "Content-Type": content_type},
        data=data, timeout=120,
    )
    if resp.status_code == 404:
        # storage key may have gone inactive mid-session — re-init once and retry
        key = _init_storage(force=True)
        resp = _requests.put(
            f"{_STORAGE_URL}/objects/{path}",
            headers={"X-Storage-Key": key, "Content-Type": content_type},
            data=data, timeout=120,
        )
    resp.raise_for_status()
    return resp.json()


def _get_object(path: str) -> tuple:
    key = _init_storage()
    resp = _requests.get(f"{_STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=60)
    if resp.status_code == 404:
        key = _init_storage(force=True)
        resp = _requests.get(f"{_STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=60)
    resp.raise_for_status()
    return resp.content, resp.headers.get("Content-Type", "application/octet-stream")


_KIND_MEDIA = {
    "quotation_pdf": ("application/pdf", ".pdf"),
    "quotation_docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
    "agreement_pdf": ("application/pdf", ".pdf"),
}


def _public_base_url(request: Request) -> str:
    # Prefer forwarded host/proto (K8s ingress) so the URL is accessible outside the cluster
    fwd_proto = request.headers.get("x-forwarded-proto")
    fwd_host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if fwd_host:
        proto = fwd_proto or ("https" if request.url.scheme in ("https",) else "http")
        return f"{proto}://{fwd_host}".rstrip("/")
    return str(request.base_url).rstrip("/")


async def _store_shared_file(*, data: bytes, kind: str, filename_hint: str, user: dict) -> dict:
    if kind not in _KIND_MEDIA:
        raise HTTPException(400, "Invalid share kind")
    media_type, ext = _KIND_MEDIA[kind]
    token = secrets.token_urlsafe(24)
    safe_hint = re.sub(r"[^A-Za-z0-9._-]+", "_", (filename_hint or "document").strip()) or "document"
    storage_path = f"{_STORAGE_APP}/shared/{token}{ext}"
    result = _put_object(storage_path, data, media_type)
    now = datetime.now(timezone.utc)
    doc = {
        "token": token,
        "kind": kind,
        "filename": f"{safe_hint}{ext}",
        "storage_path": result["path"],
        "size": result.get("size", len(data)),
        "is_deleted": False,
        "created_at": now,
        "expires_at": now + timedelta(days=SHARE_TTL_DAYS),
        "created_by_id": user.get("id"),
        "created_by_name": user.get("full_name") or user.get("email"),
    }
    await db.shared_files.insert_one(doc)
    return doc


class QuotationShareIn(AgreementIn):
    share_format: Literal["pdf", "docx"] = "pdf"


@api.post("/legal/quotation/share")
async def share_quotation(
    payload: QuotationShareIn,
    request: Request,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    body = payload.model_dump()
    fmt = body.pop("share_format", "pdf")
    if fmt == "docx":
        body = await _attach_quotation_bank(body)
        data = _generate_quotation_docx(body)
        kind = "quotation_docx"
    else:
        body = await _attach_quotation_bank(body)
        data = _generate_quotation_pdf(body)
        kind = "quotation_pdf"
    hint = f"quotation_{(body.get('party_second_name') or body.get('party_first_name') or 'client')}"
    stored = await _store_shared_file(data=data, kind=kind, filename_hint=hint, user=user)
    base = _public_base_url(request)
    return {
        "share_url": f"{base}/api/legal/shared/{stored['token']}",
        "token": stored["token"],
        "filename": stored["filename"],
        "kind": kind,
        "expires_at": stored["expires_at"].isoformat(),
    }


class AgreementShareIn(BaseModel):
    kind: Literal["agreement_pdf", "quotation_pdf", "quotation_docx"] = "agreement_pdf"


@api.post("/legal/agreements/{aid}/share")
async def share_saved_agreement(
    aid: str,
    payload: AgreementShareIn,
    request: Request,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive")),
):
    try:
        doc = await db.legal_agreements.find_one({"_id": ObjectId(aid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not doc:
        raise HTTPException(404, "Not found")
    doc["id"] = str(doc.pop("_id"))
    kind = payload.kind
    if kind == "agreement_pdf":
        data = generate_agreement_pdf(doc, COMPANY_INFO)
        hint = f"agreement_{doc.get('agreement_no', aid)}"
    elif kind == "quotation_pdf":
        doc = await _attach_quotation_bank(doc)
        data = _generate_quotation_pdf(doc)
        hint = f"quotation_{doc.get('agreement_no', aid)}"
    else:
        doc = await _attach_quotation_bank(doc)
        data = _generate_quotation_docx(doc)
        hint = f"quotation_{doc.get('agreement_no', aid)}"
    stored = await _store_shared_file(data=data, kind=kind, filename_hint=hint, user=user)
    base = _public_base_url(request)
    return {
        "share_url": f"{base}/api/legal/shared/{stored['token']}",
        "token": stored["token"],
        "filename": stored["filename"],
        "kind": kind,
        "expires_at": stored["expires_at"].isoformat(),
    }


@api.get("/legal/shared/{token}")
async def download_shared_file(token: str):
    """Public download link — no auth. Used for WhatsApp click-to-chat share."""
    doc = await db.shared_files.find_one({"token": token})
    if not doc or doc.get("is_deleted"):
        raise HTTPException(404, "Link expired or not found")
    exp = doc.get("expires_at")
    if exp and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp and exp < datetime.now(timezone.utc):
        raise HTTPException(410, "This share link has expired")
    media_type, _ = _KIND_MEDIA.get(doc.get("kind"), ("application/octet-stream", ""))
    if doc.get("storage_path"):
        data, _ = _get_object(doc["storage_path"])
    else:
        # legacy local-disk file fallback (pre-migration shares)
        path = Path(doc.get("path", ""))
        if not path.exists():
            raise HTTPException(404, "File no longer available")
        data = path.read_bytes()
    return StreamingResponse(
        iter([data]),
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{doc.get("filename", "document")}"'},
    )






# ---------- WhatsApp Templates ----------
WA_CATEGORIES = ["follow_up", "welcome", "site_visit", "offer", "feedback", "custom"]

DEFAULT_WA_TEMPLATES = [
    {
        "name": "Follow-up call reminder",
        "category": "follow_up",
        "message": (
            "Hi {name}, this is {agent_name} from Property Hub Group. "
            "Just following up on our earlier conversation regarding {interest}. "
            "Do you have a couple of minutes now to discuss? "
            "If not, please suggest a convenient time.\n\n— Property Hub Group"
        ),
    },
    {
        "name": "Welcome — new enquiry",
        "category": "welcome",
        "message": (
            "Hello {name}, thank you for your enquiry with Property Hub Group. "
            "Our senior advisor will connect with you within one business hour "
            "to understand your requirements around {interest}. Meanwhile, "
            "you can browse our latest listings at propertyhubs.com.\n\n— Property Hub Group"
        ),
    },
    {
        "name": "Site visit confirmation",
        "category": "site_visit",
        "message": (
            "Hi {name}, your site visit is confirmed for {follow_up_date}. "
            "Property: {interest}. Our advisor {agent_name} will meet you at the location. "
            "Please carry a valid photo ID. For directions or any change, WhatsApp us back on this number.\n\n"
            "— Property Hub Group"
        ),
    },
    {
        "name": "New matching listing",
        "category": "offer",
        "message": (
            "Hi {name}, a new property just came onto our shortlist that matches what you're looking for "
            "({interest}). Budget: {budget}. Would you like the details and a visit slot this week?\n\n"
            "— {agent_name}, Property Hub Group"
        ),
    },
    {
        "name": "Post-visit feedback",
        "category": "feedback",
        "message": (
            "Hi {name}, thank you for visiting the property today. "
            "Could you share a quick word on what you liked and any concerns? "
            "We'll shortlist the next options accordingly.\n\n— {agent_name}, Property Hub Group"
        ),
    },
]


class WATemplateIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    category: Literal["follow_up", "welcome", "site_visit", "offer", "feedback", "custom"] = "custom"
    message: str = Field(min_length=5, max_length=4000)


@api.get("/whatsapp/templates")
async def list_wa_templates(user: dict = Depends(get_current_user)):
    docs = await db.wa_templates.find({}).sort("created_at", 1).limit(200).to_list(200)
    return [doc_to_out(d) for d in docs]


@api.post("/whatsapp/templates")
async def create_wa_template(
    payload: WATemplateIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "team_leader", "sales_executive", "telecaller")),
):
    doc = payload.model_dump()
    doc["created_at"] = now_iso()
    doc["created_by"] = user["id"]
    res = await db.wa_templates.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    return doc


@api.put("/whatsapp/templates/{tid}")
async def update_wa_template(
    tid: str,
    payload: WATemplateIn,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "team_leader", "sales_executive", "telecaller")),
):
    try:
        oid = ObjectId(tid)
    except Exception:
        raise HTTPException(404, "Not found")
    update = payload.model_dump()
    update["updated_at"] = now_iso()
    r = await db.wa_templates.update_one({"_id": oid}, {"$set": update})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    doc = await db.wa_templates.find_one({"_id": oid})
    return doc_to_out(doc)


@api.delete("/whatsapp/templates/{tid}")
async def delete_wa_template(
    tid: str,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager")),
):
    try:
        oid = ObjectId(tid)
    except Exception:
        raise HTTPException(404, "Not found")
    r = await db.wa_templates.delete_one({"_id": oid})
    if r.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


async def seed_wa_templates():
    if await db.wa_templates.count_documents({}) > 0:
        return
    now = now_iso()
    for t in DEFAULT_WA_TEMPLATES:
        await db.wa_templates.insert_one({**t, "created_at": now, "seeded": True})
    logger.info(f"Seeded {len(DEFAULT_WA_TEMPLATES)} WhatsApp templates")




# ---------- Register router and middleware ----------

# (router registration moved to end-of-file after all endpoint definitions)

# CORS — reflect origin when wildcard requested (required when using credentials/httpOnly cookies)
if CORS_ORIGINS == ["*"]:
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=".*",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


# ---------- Seed & Startup ----------
async def seed_admin():
    email = os.environ.get("ADMIN_EMAIL", "superadmin@propertyhubs.com").lower()
    pw = os.environ.get("ADMIN_PASSWORD", "Admin@123")
    existing = await db.users.find_one({"email": email})
    if not existing:
        await db.users.insert_one({
            "email": email,
            "password_hash": hash_password(pw),
            "name": "Super Admin",
            "role": "super_admin",
            "phone": "+91 9999999999",
            "branch": "HQ Mumbai",
            "created_at": now_iso(),
        })
        logger.info(f"Seeded super admin: {email}")
    elif not verify_password(pw, existing["password_hash"]):
        await db.users.update_one({"email": email}, {"$set": {"password_hash": hash_password(pw)}})
        logger.info("Super admin password updated")


async def seed_demo_properties():
    if await db.properties.count_documents({}) > 0:
        return
    demo_images = [
        "https://images.pexels.com/photos/29334668/pexels-photo-29334668.png?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940",
        "https://images.unsplash.com/photo-1534655610770-dd69616f05ff?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA1OTV8MHwxfHNlYXJjaHwzfHxsdXh1cnklMjBoaWdocmlzZSUyMGFwYXJ0bWVudCUyMGJ1aWxkaW5nJTIwZXh0ZXJpb3J8ZW58MHx8fHwxNzgxODU2NzQ4fDA&ixlib=rb-4.1.0&q=85",
        "https://images.unsplash.com/photo-1624204386084-dd8c05e32226?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA1OTV8MHwxfHNlYXJjaHwxfHxsdXh1cnklMjBoaWdocmlzZSUyMGFwYXJ0bWVudCUyMGJ1aWxkaW5nJTIwZXh0ZXJpb3J8ZW58MHx8fHwxNzgxODU2NzQ4fDA&ixlib=rb-4.1.0&q=85",
        "https://images.unsplash.com/photo-1565953522043-baea26b83b7e?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA1OTV8MHwxfHNlYXJjaHw0fHxsdXh1cnklMjBoaWdocmlzZSUyMGFwYXJ0bWVudCUyMGJ1aWxkaW5nJTIwZXh0ZXJpb3J8ZW58MHx8fHwxNzgxODU2NzQ4fDA&ixlib=rb-4.1.0&q=85",
        "https://images.pexels.com/photos/13203179/pexels-photo-13203179.jpeg?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940",
    ]
    demo = [
        {"title": "Skyline Residences — 4BHK Signature Penthouse", "description": "Sky-touching 4BHK penthouse with private terrace, panoramic sea views, marble flooring, imported fittings and access to a rooftop infinity pool.", "property_type": "flat", "listing_type": "sale", "price": 68500000, "area_sqft": 3200, "bedrooms": 4, "bathrooms": 5, "address": "Worli Sea Face, Dr. Annie Besant Road", "city": "Mumbai", "state": "Maharashtra", "pincode": "400018", "amenities": ["Infinity Pool", "Concierge", "Private Elevator", "Smart Home", "Valet Parking"], "nearby": ["Worli Sea Link 1km", "Palladium Mall 3km", "Airport 12km"], "images": [demo_images[1], demo_images[2]], "featured": True, "status": "available"},
        {"title": "Coral Bay Villa — Ocean-front 5BHK", "description": "A minimalist coastal villa carved into a private beachfront, with open-plan living, an infinity pool that meets the horizon and a private jetty.", "property_type": "villa", "listing_type": "sale", "price": 125000000, "area_sqft": 6500, "bedrooms": 5, "bathrooms": 6, "address": "North Anjuna Beach", "city": "Goa", "state": "Goa", "pincode": "403509", "amenities": ["Private Beach", "Infinity Pool", "Home Theater", "Gym", "Sauna"], "nearby": ["Anjuna Market 2km", "Airport 45km"], "images": [demo_images[0], demo_images[4]], "featured": True, "status": "available"},
        {"title": "Bandra West — 2BHK Modern Apartment", "description": "Contemporary apartment in the heart of Bandra with floor-to-ceiling windows and modular kitchen.", "property_type": "flat", "listing_type": "rent", "price": 175000, "area_sqft": 1150, "bedrooms": 2, "bathrooms": 2, "address": "Turner Road, Bandra West", "city": "Mumbai", "state": "Maharashtra", "pincode": "400050", "amenities": ["Gym", "Clubhouse", "24x7 Security"], "images": [demo_images[3]], "featured": False, "status": "available"},
        {"title": "BKC Corporate Tower — Grade A Office Space", "description": "12,000 sqft of pristine Grade-A office floor plate with 12-ft ceilings, uninterrupted power and world-class end-of-trip facilities.", "property_type": "office", "listing_type": "lease", "price": 4800000, "area_sqft": 12000, "bedrooms": 0, "bathrooms": 4, "address": "Bandra Kurla Complex", "city": "Mumbai", "state": "Maharashtra", "pincode": "400051", "amenities": ["Central AC", "Fibre", "Cafeteria", "Parking"], "images": [demo_images[2]], "featured": True, "status": "available"},
        {"title": "Green Meadows Plot — 5 Acre Development Land", "description": "A rare 5-acre parcel with clear title, road-facing frontage and NA conversion — ideal for boutique villa community.", "property_type": "plot", "listing_type": "sale", "price": 85000000, "area_sqft": 217800, "bedrooms": 0, "bathrooms": 0, "address": "Karjat-Chowk Highway", "city": "Karjat", "state": "Maharashtra", "pincode": "410201", "amenities": ["Clear Title", "NA Approved"], "images": [demo_images[4]], "featured": False, "status": "available"},
        {"title": "Linking Road — Premium Retail Shop", "description": "180 sqft retail frontage on Linking Road with high daily footfall — ideal for luxury boutique.", "property_type": "shop", "listing_type": "rent", "price": 285000, "area_sqft": 180, "bedrooms": 0, "bathrooms": 1, "address": "Linking Road, Khar West", "city": "Mumbai", "state": "Maharashtra", "pincode": "400052", "amenities": ["Corner Shop", "Signage"], "images": [demo_images[1]], "featured": False, "status": "available"},
    ]
    now = now_iso()
    for d in demo:
        d["created_at"] = now
        d.setdefault("videos", [])
        d.setdefault("floor_plans", [])
    await db.properties.insert_many(demo)
    logger.info(f"Seeded {len(demo)} demo properties")


@app.on_event("startup")
async def startup():
    await db.users.create_index("email", unique=True)
    await db.login_attempts.create_index("identifier")
    await db.bills.create_index("bill_no", unique=True)
    await db.bills.create_index([("bill_date", -1)])
    await db.bills.create_index("customer_name")
    await db.tasks.create_index([("assigned_to", 1), ("status", 1)])
    try:
        await _migrate_todos_to_tasks()
    except Exception as e:
        logging.warning(f"Todo→Task migration failed: {e}")
    await db.follow_ups.create_index([("assigned_to", 1), ("status", 1), ("follow_up_date", 1)])
    try:
        await _migrate_followups_v2()
    except Exception as e:
        logging.warning(f"Follow-up v2 migration failed: {e}")
    try:
        _init_storage()
    except Exception as e:
        logging.warning(f"Object storage init failed (will retry on first use): {e}")
    await db.properties.create_index("city")
    await db.properties.create_index("listing_type")
    await db.leads.create_index("stage")
    await db.leads.create_index("phone")
    await db.leads.create_index("lead_code")
    await db.follow_ups.create_index([("lead_id", 1), ("due_date", 1)])
    await db.site_visits.create_index([("lead_id", 1), ("visit_date", 1)])
    await db.lead_communications.create_index([("lead_id", 1), ("at", -1)])
    await db.lead_timeline.create_index([("lead_id", 1), ("at", -1)])
    await db.attendance.create_index([("staff_id", 1), ("date", -1)])
    await db.attendance.create_index("date")
    await db.users.create_index("reports_to")
    await db.leads.create_index("assigned_by")
    await db.leads.create_index("reporting_manager_id")
    await db.chat_messages.create_index([("room_id", 1), ("created_at", 1)])
    await db.chat_rooms.create_index("member_ids")
    await db.chat_rooms.create_index("lead_id")
    await db.auth_sessions.create_index("sid", unique=True)
    await db.auth_sessions.create_index([("user_id", 1), ("active", 1)])
    await db.location_logs.create_index([("user_id", 1), ("date_ist", 1), ("at", 1)])
    await _migrate_lead_ownership()
    await seed_admin()
    await seed_demo_properties()
    await seed_wa_templates()


# ==========================================================================
# LEAD FOLLOW-UP CRM MODULE (Feb 2026)
# ==========================================================================

class FollowUpIn(BaseModel):
    lead_id: str
    stage: str = "follow_up"
    assigned_to: Optional[str] = ""
    assigned_to_name: Optional[str] = ""
    follow_up_date: str                       # YYYY-MM-DD (IST)
    follow_up_time: Optional[str] = ""        # HH:MM
    priority: Literal["High", "Medium", "Low"] = "Medium"
    type: Literal["Phone Call", "WhatsApp", "SMS", "Email", "Office Visit", "Site Visit"] = "Phone Call"
    conversation: Optional[str] = ""
    next_action: Optional[str] = ""
    next_follow_up_date: Optional[str] = ""
    next_follow_up_time: Optional[str] = ""
    status: Literal["pending", "in_progress", "completed", "missed"] = "pending"
    phone: OptionalMobile = ""
    contact_method: Optional[Literal["Normal Call", "WhatsApp Call", "WhatsApp Message", "Meeting", ""]] = ""
    outcome: Optional[str] = ""              # answered | not_answered | busy | switched_off | callback_requested | interested | not_interested | meeting_done | message_sent | replied
    contact_at: Optional[str] = ""           # ISO datetime (IST) of the actual contact
    site_visit: Optional[dict] = None        # required when stage == site_visit and no scheduled visit exists
    site_visit_id: Optional[str] = ""


class FollowUpStatusIn(BaseModel):
    status: Literal["pending", "in_progress", "completed", "missed"]


FU_MANAGE_ROLES = ("super_admin", "admin", "senior_manager", "manager", "team_leader")
FU_OPEN = ("pending", "in_progress")


def _fu_can_manage(user: dict) -> bool:
    return user["role"] in FU_MANAGE_ROLES


def _fu_oid(fid: str) -> ObjectId:
    try:
        return ObjectId(fid)
    except Exception:
        raise HTTPException(404, "Not found")


def _fu_out(d: dict, now: datetime) -> dict:
    f = doc_to_out(dict(d))
    today = now.date().isoformat()
    due = f.get("follow_up_date") or ""
    f["is_overdue"] = bool(due and f.get("status") in FU_OPEN and (due < today or (due == today and (f.get("follow_up_time") or "23:59") < now.strftime("%H:%M"))))
    f["is_today"] = due == today and f.get("status") in FU_OPEN
    return f


async def _fu_load(fid: str, user: dict) -> dict:
    d = await db.follow_ups.find_one({"_id": _fu_oid(fid)})
    if not d:
        raise HTTPException(404, "Not found")
    lead_oid = _oid_or_none(d.get("lead_id"))
    lead = await db.leads.find_one({"_id": lead_oid}) if lead_oid else None
    if lead is None:
        if user["role"] not in LEAD_ADMIN_ROLES and user["id"] not in (d.get("assigned_to"), d.get("created_by")):
            raise HTTPException(403, "Forbidden")
    elif not await _can_access_lead(user, lead):
        raise HTTPException(403, "Forbidden")
    return d


async def _fu_resolve_assignee(assigned_to: str, user: dict) -> tuple:
    if not assigned_to:
        return user["id"], user.get("name", "")
    if assigned_to != user["id"]:
        await _assert_can_assign(user, assigned_to)
    u = await db.users.find_one({"_id": _fu_oid(assigned_to)}, {"name": 1, "email": 1})
    if not u:
        raise HTTPException(400, "Assigned staff not found")
    return assigned_to, u.get("name") or u.get("email", "")


async def _fu_sync_lead(lead: dict, stage: str, assigned_to: str, assigned_to_name: str, next_date: str, user: dict, outcome: str = ""):
    """Keep the Lead Pipeline in step with the follow-up (stage + next follow-up date). Ownership is NEVER changed here."""
    upd = {}
    if stage and stage != lead.get("stage") and (stage in JOURNEY_LABEL or stage == "lost"):
        upd["stage"] = stage
        await _log_timeline(str(lead["_id"]), "status", f"Stage: {JOURNEY_LABEL.get(lead.get('stage'), lead.get('stage', '—'))} → {JOURNEY_LABEL.get(stage, 'Lost / Not Interested')} (via follow-up)", user=user)
        await db.leads.update_one({"_id": lead["_id"]}, {"$push": {"journey_history": {"from": lead.get("stage"), "to": stage, "note": "via follow-up", "at": now_iso(), "by": user["id"], "by_name": user.get("name", "")}}})
    if next_date and next_date != lead.get("follow_up_date"):
        upd["follow_up_date"] = next_date
    if outcome in QUALIFYING_OUTCOMES:
        upd["last_qualifying_contact_at"] = now_iso()
        upd["last_qualifying_contact_by"] = user.get("name", "")
    if upd:
        upd["updated_at"] = now_iso()
        await db.leads.update_one({"_id": lead["_id"]}, {"$set": upd})


async def _fu_reassign_for_lead(lead_id: str, assigned_to: str, assigned_to_name: str, user: dict):
    """Pipeline → follow-ups: move open follow-ups of a lead to its new assignee."""
    await db.follow_ups.update_many(
        {"lead_id": lead_id, "status": {"$in": list(FU_OPEN)}, "assigned_to": {"$ne": assigned_to}},
        {"$set": {"assigned_to": assigned_to, "assigned_to_name": assigned_to_name, "updated_at": now_iso()},
         "$push": {"history": _hist(user, "reassigned", f"→ {assigned_to_name} (from Lead Pipeline)")}},
    )


@api.get("/follow-ups/meta")
async def followups_meta(user: dict = Depends(get_current_user)):
    staff = await db.users.find({"role": {"$nin": ["customer"]}, "active": {"$ne": False}}, {"name": 1, "email": 1, "role": 1}).to_list(1000)
    return {
        "can_manage": _fu_can_manage(user),
        "can_export": user["role"] == "super_admin",
        "me": {"id": user["id"], "name": user.get("name", ""), "role": user["role"]},
        "staff": sorted([{"id": str(u["_id"]), "name": u.get("name") or u.get("email", ""), "role": u.get("role", "")} for u in staff], key=lambda x: x["name"].lower()),
        "stages": [{"value": k, "label": v} for k, v in JOURNEY_LABEL.items()],
        "statuses": ["pending", "in_progress", "completed", "missed"],
        "today_ist": _ist_today(),
    }


@api.get("/follow-ups/reminders")
async def followup_reminders(user: dict = Depends(get_current_user)):
    """Bell feed: my open follow-ups that are overdue, due today or due tomorrow (IST)."""
    now = _ist_now()
    today = now.date().isoformat()
    tomorrow = (now.date() + timedelta(days=1)).isoformat()
    q: dict = {"status": {"$in": list(FU_OPEN)}, "follow_up_date": {"$lte": tomorrow, "$ne": ""}}
    if user["role"] not in LEAD_ADMIN_ROLES:
        q["assigned_to"] = user["id"]
    docs = await db.follow_ups.find(q).sort([("follow_up_date", 1), ("follow_up_time", 1)]).limit(50).to_list(50)
    items = []
    for d in docs:
        f = _fu_out(d, now)
        f["bucket"] = "overdue" if f["is_overdue"] else ("today" if f["follow_up_date"] == today else "tomorrow")
        items.append(f)
    return {"items": items, "count": len(items), "today_ist": today}


def _streak_days(fus: List[dict], today: date, now_hhmm: str) -> dict:
    """Consecutive days (ending yesterday, +today if clear so far) on which this staff member had ZERO overdue follow-ups at end of day."""
    if not fus:
        return {"current": 0, "best": 0, "today_clear": True, "overdue_now": 0, "days_tracked": 0, "since": ""}
    def done_day(f):
        c = f.get("completed_at") or ""
        if not c or f.get("status") in FU_OPEN or f.get("status") == "missed":
            return None
        try:
            return datetime.fromisoformat(c.replace("Z", "+00:00")).astimezone(IST).date()
        except ValueError:
            return None
    items = []
    for f in fus:
        try:
            due = date.fromisoformat((f.get("follow_up_date") or "")[:10])
        except ValueError:
            continue
        items.append((due, done_day(f), f))
    first = min(d for d, _, _ in items)
    start = max(first, today - timedelta(days=365))
    def overdue_end_of(day: date) -> bool:
        return any(due <= day and (dd is None or dd > day) for due, dd, _ in items)
    overdue_now = sum(1 for due, dd, f in items if f.get("status") in FU_OPEN and (due < today or (due == today and (f.get("follow_up_time") or "23:59") < now_hhmm)))
    today_clear = overdue_now == 0
    current, best, run = 0, 0, 0
    day, days = start, 0
    while day < today:
        days += 1
        if overdue_end_of(day):
            run = 0
        else:
            run += 1
            best = max(best, run)
        day += timedelta(days=1)
    current = run + (1 if today_clear else 0)
    best = max(best, current)
    return {"current": current, "best": best, "today_clear": today_clear, "overdue_now": overdue_now, "days_tracked": days, "since": start.isoformat()}


async def _streak_for(uid: str) -> dict:
    now = _ist_now()
    fus = await db.follow_ups.find({"assigned_to": uid}, {"follow_up_date": 1, "follow_up_time": 1, "status": 1, "completed_at": 1}).to_list(20000)
    return _streak_days(fus, now.date(), now.strftime("%H:%M"))


@api.get("/follow-ups/streak")
async def followup_streak(staff_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    """Zero-overdue-days streak for me (or, for managers/admins, a team member)."""
    uid = staff_id or user["id"]
    if uid != user["id"] and user["role"] not in LEAD_ADMIN_ROLES and uid not in await _subtree_ids(user["id"]):
        raise HTTPException(403, "Not in your team")
    u = await db.users.find_one({"_id": _oid_or_none(uid)}, {"name": 1}) if _oid_or_none(uid) else None
    return {"staff_id": uid, "staff_name": (u or {}).get("name", ""), **(await _streak_for(uid))}


@api.get("/follow-ups/streaks")
async def followup_streaks(user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "team_leader"))):
    """Team streak leaderboard: admins see every staff member in the lead pool + managers; managers see their reporting tree."""
    r = await _lead_routing()
    roles = list(set(r["pool_roles"]) | {"manager", "senior_manager", "team_leader"})
    q: dict = {"role": {"$in": roles}, "active": {"$ne": False}}
    if user["role"] not in LEAD_ADMIN_ROLES:
        q["_id"] = {"$in": [o for o in map(_oid_or_none, await _subtree_ids(user["id"])) if o]}
    users = await db.users.find(q, {"name": 1, "role": 1}).to_list(300)
    out = []
    for u in users:
        st = await _streak_for(str(u["_id"]))
        if st["days_tracked"] == 0 and st["overdue_now"] == 0:
            continue
        out.append({"staff_id": str(u["_id"]), "staff_name": u.get("name", ""), "role": u.get("role", ""), **st})
    out.sort(key=lambda x: (-x["current"], x["overdue_now"], x["staff_name"]))
    return {"items": out}


@api.get("/follow-ups")
async def list_followups(
    scope: Optional[str] = "all",          # today | upcoming | overdue | completed | all
    lead_id: Optional[str] = None,
    stage: Optional[str] = None,
    assigned_to: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    overdue: Optional[bool] = None,
    q: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    query: dict = {}
    if lead_id:
        query["lead_id"] = lead_id
    query = _and_q(query, await _lead_child_scope(user))
    now = _ist_now()
    today = now.date().isoformat()
    all_items = [_fu_out(d, now) for d in await db.follow_ups.find(query).limit(5000).to_list(5000)]
    counts = {
        "today": sum(1 for f in all_items if f["is_today"]),
        "upcoming": sum(1 for f in all_items if f.get("status") in FU_OPEN and (f.get("follow_up_date") or "") > today),
        "overdue": sum(1 for f in all_items if f["is_overdue"]),
        "completed": sum(1 for f in all_items if f.get("status") == "completed"),
        "all": len(all_items),
    }
    items = all_items
    if scope == "today":
        items = [f for f in items if f["is_today"]]
    elif scope == "upcoming":
        items = [f for f in items if f.get("status") in FU_OPEN and (f.get("follow_up_date") or "") > today]
    elif scope == "overdue":
        items = [f for f in items if f["is_overdue"]]
    elif scope == "completed":
        items = [f for f in items if f.get("status") == "completed"]
    if stage and stage != "all":
        items = [f for f in items if f.get("stage") == stage]
    if assigned_to and assigned_to != "all":
        items = [f for f in items if f.get("assigned_to") == assigned_to]
    if status and status != "all":
        items = [f for f in items if f.get("status") == status]
    if overdue:
        items = [f for f in items if f["is_overdue"]]
    if date_from:
        items = [f for f in items if (f.get("follow_up_date") or "") >= date_from]
    if date_to:
        items = [f for f in items if (f.get("follow_up_date") or "") and f["follow_up_date"] <= date_to]
    if q:
        ql = q.lower().strip()
        items = [f for f in items if ql in (f.get("lead_name") or "").lower() or ql in (f.get("phone") or "") or ql in (f.get("lead_code") or "").lower()]
    rev = scope == "completed"
    items.sort(key=lambda f: ((f.get("completed_at") or "") if rev else ((f.get("follow_up_date") or "9999"), f.get("follow_up_time") or "")), reverse=rev)
    return {"items": items, "counts": counts, "today_ist": today}


@api.get("/follow-ups/export.xlsx")
async def export_followups(
    period: Literal["month", "quarter", "year", "custom"] = "month",
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(require_role("super_admin")),
):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    today = _ist_now().date()
    if period == "month":
        start, end = today.replace(day=1), today
    elif period == "quarter":
        qm = 3 * ((today.month - 1) // 3) + 1
        start, end = today.replace(month=qm, day=1), today
    elif period == "year":
        start, end = today.replace(month=1, day=1), today
    else:
        if not (date_from and date_to):
            raise HTTPException(400, "date_from and date_to are required for a custom range")
        start, end = date_from, date_to
    start, end = str(start), str(end)
    docs = await db.follow_ups.find({"follow_up_date": {"$gte": start, "$lte": end}}).sort([("follow_up_date", 1), ("follow_up_time", 1)]).to_list(20000)
    wb = Workbook(); ws = wb.active; ws.title = "Follow-ups"
    ws.append(["Lead code", "Customer", "Phone", "Stage", "Assigned to", "Follow-up date", "Time", "Priority", "Type", "Conversation", "Next action", "Next follow-up date", "Next time", "Status", "Created by", "Created at", "Completed at", "Completed by"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0F4C81")
    for d in docs:
        ws.append([d.get("lead_code", ""), d.get("lead_name", ""), d.get("phone", ""), JOURNEY_LABEL.get(d.get("stage", ""), d.get("stage", "")), d.get("assigned_to_name", ""),
                   _fmt_in_date(d.get("follow_up_date")), d.get("follow_up_time", ""), d.get("priority", ""), d.get("type", ""), d.get("conversation", ""), d.get("next_action", ""),
                   _fmt_in_date(d.get("next_follow_up_date")), d.get("next_follow_up_time", ""), (d.get("status") or "").replace("_", " ").title(), d.get("created_by_name", ""),
                   _fmt_in_date((d.get("created_at") or "")[:10]), _fmt_in_date((d.get("completed_at") or "")[:10]), d.get("completed_by_name", "")])
    for i, w in enumerate([10, 24, 14, 18, 20, 14, 8, 10, 12, 40, 30, 14, 8, 12, 18, 12, 12, 18], start=1):
        ws.column_dimensions[chr(64 + i)].width = w
    stream = io.BytesIO(); wb.save(stream); stream.seek(0)
    return StreamingResponse(stream, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="followups_{period}_{start}_{end}.xlsx"'})


@api.post("/follow-ups/import")
async def import_followups(file: UploadFile = File(...), user: dict = Depends(require_role("super_admin"))):
    """Import follow-ups from XLSX/CSV. Columns: Lead code | Phone | Stage | Assigned to | Follow-up date | Time | Priority | Type | Conversation | Next action | Next follow-up date | Next time | Status."""
    from openpyxl import load_workbook
    raw = await file.read()
    rows: list = []
    if (file.filename or "").lower().endswith(".csv"):
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    else:
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        rows = [[("" if c is None else str(c)) for c in r] for r in wb.active.iter_rows(values_only=True)]
    if not rows:
        raise HTTPException(400, "Empty file")
    header = [h.strip().lower() for h in rows[0]]
    def col(r, *names):
        for n in names:
            if n in header:
                v = r[header.index(n)] if header.index(n) < len(r) else ""
                return (str(v).strip() if v is not None else "")
        return ""
    stage_by_label = {v.lower(): k for k, v in JOURNEY_LABEL.items()}
    staff = {u.get("name", "").lower(): (str(u["_id"]), u.get("name", "")) async for u in db.users.find({"role": {"$nin": ["customer"]}}, {"name": 1})}
    created, errors = 0, []
    for i, r in enumerate(rows[1:], start=2):
        if not any(str(c).strip() for c in r):
            continue
        code, phone = col(r, "lead code", "lead_code"), re.sub(r"\D", "", col(r, "phone", "phone number"))
        lead = None
        if code:
            lead = await db.leads.find_one({"lead_code": code, "deleted_at": {"$exists": False}})
        if not lead and phone:
            lead = await db.leads.find_one({"phone": {"$regex": phone[-10:] + "$"}, "deleted_at": {"$exists": False}})
        if not lead:
            errors.append(f"Row {i}: lead not found (code '{code}', phone '{phone}')"); continue
        date_raw = col(r, "follow-up date", "follow up date", "follow_up_date", "date")
        date_iso = ""
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S"):
            try:
                date_iso = datetime.strptime(date_raw[:19], fmt).date().isoformat(); break
            except ValueError:
                continue
        if not date_iso:
            errors.append(f"Row {i}: invalid date '{date_raw}'"); continue
        stage_raw = col(r, "stage").lower().replace("-", " ").replace("_", " ")
        stage = stage_by_label.get(stage_raw) or stage_raw.replace(" ", "_") or lead.get("stage", "follow_up")
        if stage not in JOURNEY_LABEL:
            stage = lead.get("stage", "follow_up")
        aname = col(r, "assigned to", "assigned_to", "assignee").lower()
        aid, aname_final = staff.get(aname) or (lead.get("assigned_to") or user["id"], lead.get("assigned_to_name") or user.get("name", ""))
        status = col(r, "status").lower().replace(" ", "_") or "pending"
        if status not in ("pending", "in_progress", "completed", "missed"):
            status = "pending"
        prio = col(r, "priority").title() or "Medium"
        doc = {
            "lead_id": str(lead["_id"]), "lead_name": lead.get("name", ""), "lead_code": lead.get("lead_code", ""), "phone": lead.get("phone", ""),
            "stage": stage, "assigned_to": aid, "assigned_to_name": aname_final, "follow_up_date": date_iso, "follow_up_time": col(r, "time", "follow-up time")[:5],
            "priority": prio if prio in ("High", "Medium", "Low") else "Medium", "type": col(r, "type") or "Phone Call", "conversation": col(r, "conversation", "notes", "details"),
            "next_action": col(r, "next action", "next_action"), "next_follow_up_date": col(r, "next follow-up date", "next follow up date", "next_follow_up_date"), "next_follow_up_time": col(r, "next time")[:5],
            "status": status, "schema_v": 2, "created_at": now_iso(), "created_by": user["id"], "created_by_name": user.get("name", ""),
            "completed_at": now_iso() if status == "completed" else None, "completed_by": user["id"] if status == "completed" else "", "completed_by_name": user.get("name", "") if status == "completed" else "",
            "history": [_hist(user, "created", "Imported from file")],
        }
        await db.follow_ups.insert_one(doc)
        created += 1
    return {"ok": True, "created": created, "errors": errors[:50], "error_count": len(errors)}


@api.get("/follow-ups/{fid}")
async def get_followup(fid: str, user: dict = Depends(get_current_user)):
    return _fu_out(await _fu_load(fid, user), _ist_now())


@api.post("/follow-ups")
async def create_followup(p: FollowUpIn, user: dict = Depends(get_current_user)):
    lead = await _get_lead_or_403(p.lead_id, user)
    if p.stage not in JOURNEY_LABEL and p.stage != "lost":
        raise HTTPException(400, "Invalid stage")
    aid, aname = await _fu_resolve_assignee(p.assigned_to or lead.get("assigned_to") or "", user)
    sv_doc = await _fu_prepare_site_visit(p, lead, user)
    doc = p.model_dump()
    doc.pop("site_visit", None)
    doc.update({"previous_stage": lead.get("stage"), "new_stage": p.stage if p.stage != lead.get("stage") else None, "qualifying": p.outcome in QUALIFYING_OUTCOMES})
    doc.update({"assigned_to": aid, "assigned_to_name": aname, "lead_name": lead.get("name", ""), "lead_code": lead.get("lead_code", ""),
                "phone": p.phone or lead.get("phone", ""), "schema_v": 2, "created_at": now_iso(), "created_by": user["id"], "created_by_name": user.get("name", ""),
                "completed_at": None, "completed_by": "", "completed_by_name": "", "history": [_hist(user, "created", f"{JOURNEY_LABEL[p.stage]} · assigned to {aname}")]})
    if doc["status"] == "completed":
        doc.update({"completed_at": now_iso(), "completed_by": user["id"], "completed_by_name": user.get("name", "")})
    res = await db.follow_ups.insert_one(doc)
    try:
        if sv_doc:
            sv_doc["follow_up_id"] = str(res.inserted_id)
            svr = await db.site_visits.insert_one(sv_doc)
            doc["site_visit_id"] = str(svr.inserted_id)
            await db.follow_ups.update_one({"_id": res.inserted_id}, {"$set": {"site_visit_id": doc["site_visit_id"]}})
            await _log_timeline(p.lead_id, "site_visit", f"Site visit scheduled: {sv_doc['property_address']}", f"{sv_doc['visit_date']} {sv_doc.get('visit_time') or ''} · {len(sv_doc.get('properties') or [])} propert(y/ies)", user=user)
        await _fu_sync_lead(lead, p.stage, aid, aname, p.next_follow_up_date or p.follow_up_date, user, outcome=p.outcome)
    except Exception:
        await db.follow_ups.delete_one({"_id": res.inserted_id})
        if doc.get("site_visit_id"):
            await db.site_visits.delete_one({"_id": ObjectId(doc["site_visit_id"])})
        raise
    asyncio.create_task(_lead_ai_auto(p.lead_id, user))
    label = JOURNEY_LABEL.get(p.stage, "Lost / Not Interested")
    await _log_timeline(p.lead_id, "followup", f"Follow-up ({label}) on {_fmt_in_date(p.follow_up_date)} {p.follow_up_time or ''}".strip(), (f"{p.contact_method or p.type} · {p.outcome or ''} · " if (p.contact_method or p.outcome) else "") + (p.conversation or "")[:200], user=user)
    return _fu_out({**doc, "_id": res.inserted_id}, _ist_now())


@api.put("/follow-ups/{fid}")
async def update_followup(fid: str, p: FollowUpIn, user: dict = Depends(get_current_user)):
    d = await _fu_load(fid, user)
    lead = await db.leads.find_one({"_id": _fu_oid(d["lead_id"])})
    if p.stage not in JOURNEY_LABEL:
        raise HTTPException(400, "Invalid stage")
    if p.stage == "site_visit" and d.get("stage") != "site_visit" and lead:
        sv_doc = await _fu_prepare_site_visit(p, lead, user)
        if sv_doc:
            sv_doc["follow_up_id"] = fid
            svr = await db.site_visits.insert_one(sv_doc)
            p.site_visit_id = str(svr.inserted_id)
            await _log_timeline(d["lead_id"], "site_visit", f"Site visit scheduled: {sv_doc['property_address']}", f"{sv_doc['visit_date']} {sv_doc.get('visit_time') or ''}", user=user)
    upd = p.model_dump()
    upd.pop("site_visit", None)
    upd["site_visit_id"] = p.site_visit_id or d.get("site_visit_id") or ""
    upd["lead_id"] = d["lead_id"]
    if p.stage != d.get("stage") and lead:
        upd["previous_stage"], upd["new_stage"] = lead.get("stage"), p.stage
    upd["qualifying"] = p.outcome in QUALIFYING_OUTCOMES
    hist = []
    if p.assigned_to and p.assigned_to != d.get("assigned_to"):
        aid, aname = await _fu_resolve_assignee(p.assigned_to, user)
        upd["assigned_to"], upd["assigned_to_name"] = aid, aname
        hist.append(_hist(user, "reassigned", f"{d.get('assigned_to_name') or '—'} → {aname}"))
    else:
        upd["assigned_to"], upd["assigned_to_name"] = d.get("assigned_to"), d.get("assigned_to_name")
    if p.stage != d.get("stage"):
        hist.append(_hist(user, "stage_changed", f"{JOURNEY_LABEL.get(d.get('stage'), d.get('stage'))} → {JOURNEY_LABEL[p.stage]}"))
    if p.status != d.get("status"):
        hist.append(_hist(user, "status_changed", f"{d.get('status')} → {p.status}"))
        if p.status == "completed":
            upd.update({"completed_at": now_iso(), "completed_by": user["id"], "completed_by_name": user.get("name", "")})
        elif d.get("status") == "completed":
            upd.update({"completed_at": None, "completed_by": "", "completed_by_name": ""})
    changed = [k for k in ("follow_up_date", "follow_up_time", "priority", "type", "conversation", "next_action", "next_follow_up_date", "next_follow_up_time") if (d.get(k) or "") != (upd.get(k) or "")]
    if changed:
        hist.append(_hist(user, "edited", ", ".join(k.replace("_", " ") for k in changed)))
    upd["phone"] = p.phone or d.get("phone") or (lead or {}).get("phone", "")
    upd["updated_at"] = now_iso()
    await db.follow_ups.update_one({"_id": d["_id"]}, {"$set": upd, "$push": {"history": {"$each": hist}}})
    if lead:
        await _fu_sync_lead(lead, p.stage, upd["assigned_to"], upd["assigned_to_name"], p.next_follow_up_date or "", user, outcome=p.outcome or "")
        if hist:
            await _log_timeline(d["lead_id"], "followup", "Follow-up updated: " + "; ".join(h["action"].replace("_", " ") for h in hist), user=user)
    return _fu_out(await db.follow_ups.find_one({"_id": d["_id"]}), _ist_now())


@api.patch("/follow-ups/{fid}/status")
async def set_followup_status(fid: str, p: FollowUpStatusIn, user: dict = Depends(get_current_user)):
    d = await _fu_load(fid, user)
    upd = {"status": p.status, "updated_at": now_iso()}
    if p.status == "completed":
        upd.update({"completed_at": now_iso(), "completed_by": user["id"], "completed_by_name": user.get("name", "")})
    elif d.get("status") == "completed":
        upd.update({"completed_at": None, "completed_by": "", "completed_by_name": ""})
    await db.follow_ups.update_one({"_id": d["_id"]}, {"$set": upd, "$push": {"history": _hist(user, "status_changed", f"{d.get('status')} → {p.status}")}})
    await _log_timeline(d["lead_id"], "followup", f"Follow-up marked {p.status.replace('_', ' ')}", user=user)
    return _fu_out(await db.follow_ups.find_one({"_id": d["_id"]}), _ist_now())


@api.patch("/follow-ups/{fid}/complete")
async def complete_followup(fid: str, user: dict = Depends(get_current_user)):
    return await set_followup_status(fid, FollowUpStatusIn(status="completed"), user)


@api.delete("/follow-ups/{fid}")
async def delete_followup(fid: str, user: dict = Depends(get_current_user)):
    d = await _fu_load(fid, user)
    if not _fu_can_manage(user) and d.get("created_by") != user["id"]:
        raise HTTPException(403, "Forbidden")
    await db.follow_ups.delete_one({"_id": d["_id"]})
    return {"ok": True}


async def _migrate_followups_v2():
    """Legacy follow-ups → v2 shape (stage/assignee from lead, IST date fields, history). Idempotent."""
    async for d in db.follow_ups.find({"schema_v": {"$ne": 2}}):
        lead = None
        try:
            lead = await db.leads.find_one({"_id": ObjectId(d.get("lead_id", ""))})
        except Exception:
            pass
        lead = lead or {}
        status = "completed" if d.get("status") == "done" else ("pending" if d.get("status") in (None, "pending") else d.get("status"))
        aid = lead.get("assigned_to") or d.get("created_by") or ""
        upd = {
            "schema_v": 2, "status": status, "stage": lead.get("stage") or "follow_up",
            "assigned_to": aid, "assigned_to_name": lead.get("assigned_to_name") if lead.get("assigned_to") else d.get("created_by_name", ""),
            "lead_name": lead.get("name", ""), "lead_code": lead.get("lead_code", ""), "phone": lead.get("phone", ""),
            "follow_up_date": d.get("due_date", ""), "follow_up_time": d.get("due_time", ""),
            "conversation": d.get("notes", "") or d.get("title", ""), "next_action": "", "next_follow_up_date": "", "next_follow_up_time": "",
            "history": d.get("history") or [{"at": d.get("created_at", now_iso()), "by": d.get("created_by", ""), "by_name": d.get("created_by_name", ""), "action": "created", "details": d.get("title", "")}],
        }
        await db.follow_ups.update_one({"_id": d["_id"]}, {"$set": upd})


class SiteVisitIn(BaseModel):
    lead_id: str
    visit_date: str
    visit_time: Optional[str] = ""
    property_address: Optional[str] = ""
    google_maps_url: Optional[str] = ""
    notes: Optional[str] = ""
    status: Literal["scheduled", "completed", "cancelled", "no_show"] = "scheduled"
    field_executive_id: Optional[str] = ""
    field_executive_name: Optional[str] = ""
    property_ids: List[str] = []
    meeting_location: Optional[str] = ""
    follow_up_id: Optional[str] = ""


class CommIn(BaseModel):
    lead_id: str
    channel: Literal["call", "whatsapp", "sms", "email", "note"] = "call"
    direction: Literal["in", "out"] = "out"
    subject: Optional[str] = ""
    body: str


async def _touch_lead_first_contact(lid: str, user: dict):
    lead = await db.leads.find_one({"_id": ObjectId(lid)})
    if lead and lead.get("stage") == "new":
        await db.leads.update_one({"_id": ObjectId(lid)}, {"$set": {"stage": "contacted", "updated_at": now_iso()}})
        await _log_timeline(lid, "status", "Stage: new → contacted (auto on first comm)", user=user)


@api.get("/site-visits")
async def list_site_visits(lead_id: Optional[str] = None, status: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = {}
    if lead_id:
        q["lead_id"] = lead_id
    if status and status != "all":
        q["status"] = status
    q = _and_q(q, await _lead_child_scope(user))
    docs = await db.site_visits.find(q).sort([("visit_date", 1), ("visit_time", 1)]).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


@api.post("/site-visits")
async def create_site_visit(p: SiteVisitIn, user: dict = Depends(get_current_user)):
    lead = await _get_lead_or_403(p.lead_id, user)
    doc = p.model_dump()
    doc["properties"] = await _sv_property_snapshots(p.property_ids)
    if not doc["properties"] and not (p.property_address or "").strip():
        raise HTTPException(400, "Select at least one property to be shown")
    if not doc.get("property_address"):
        doc["property_address"] = "; ".join(x["title"] for x in doc["properties"])
    if p.field_executive_id:
        fe = await db.users.find_one({"_id": _oid_or_none(p.field_executive_id)}, {"name": 1})
        doc["field_executive_name"] = (fe or {}).get("name", "")
    doc["history"] = [_hist(user, "scheduled", f"{p.visit_date} {p.visit_time or ''}".strip())]
    doc["feedback"] = []
    if not doc.get("google_maps_url") and doc.get("property_address"):
        from urllib.parse import quote_plus
        doc["google_maps_url"] = f"https://www.google.com/maps/search/?api=1&query={quote_plus(doc['property_address'])}"
    doc["created_at"] = now_iso()
    doc["created_by"] = user["id"]
    doc["created_by_name"] = user.get("name", "")
    res = await db.site_visits.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    await _log_timeline(p.lead_id, "site_visit", f"Site visit scheduled: {p.property_address}", f"{p.visit_date} {p.visit_time or ''}", user=user)
    return doc


@api.patch("/site-visits/{sid}/complete")
async def complete_site_visit(sid: str, user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(sid)
    except Exception:
        raise HTTPException(404, "Not found")
    doc = await db.site_visits.find_one({"_id": oid})
    if not doc:
        raise HTTPException(404, "Not found")
    await _get_lead_or_403(doc.get("lead_id", ""), user, include_deleted=True)
    await db.site_visits.update_one({"_id": oid}, {"$set": {"status": "completed", "completed_at": now_iso(), "completed_by": user["id"], "completed_by_name": user.get("name", "")}})
    await _log_timeline(doc["lead_id"], "site_visit", "Site visit completed", user=user)
    return {"ok": True}


@api.delete("/site-visits/{sid}")
async def delete_site_visit(sid: str, user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(sid)
    except Exception:
        raise HTTPException(404, "Not found")
    doc = await db.site_visits.find_one({"_id": oid})
    if not doc:
        raise HTTPException(404, "Not found")
    await _get_lead_or_403(doc.get("lead_id", ""), user, include_deleted=True)
    await db.site_visits.delete_one({"_id": oid})
    return {"ok": True}


@api.get("/leads/{lid}/communications")
async def list_comms(lid: str, user: dict = Depends(get_current_user)):
    await _get_lead_or_403(lid, user)
    docs = await db.lead_communications.find({"lead_id": lid}).sort("at", -1).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


@api.post("/leads/{lid}/communications")
async def create_comm(lid: str, p: CommIn, user: dict = Depends(get_current_user)):
    if p.lead_id != lid:
        raise HTTPException(400, "lead_id mismatch")
    lead = await _get_lead_or_403(lid, user)
    doc = p.model_dump()
    doc["at"] = now_iso()
    doc["by"] = user["id"]
    doc["by_name"] = user.get("name", "")
    res = await db.lead_communications.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    await _log_timeline(lid, "comm", f"{p.channel.upper()} · {p.subject or p.body[:60]}", p.body[:400], user=user)
    if p.direction == "out":
        await _touch_lead_first_contact(lid, user)
    return doc


@api.get("/leads/{lid}/timeline")
async def get_timeline(lid: str, user: dict = Depends(get_current_user)):
    await _get_lead_or_403(lid, user)
    docs = await db.lead_timeline.find({"lead_id": lid}).sort("at", -1).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


class BulkAssignIn(BaseModel):
    lead_ids: List[str]
    assigned_to: str
    assigned_to_name: str


class BulkStatusIn(BaseModel):
    lead_ids: List[str]
    stage: str


class BulkMessageIn(BaseModel):
    lead_ids: List[str]
    channel: Literal["whatsapp", "sms", "email"] = "whatsapp"
    body: str


@api.post("/leads/bulk-assign")
async def bulk_assign(p: BulkAssignIn, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "team_leader"))):
    await _assert_can_assign(user, p.assigned_to)
    ids = [o for o in (_oid_or_none(i) for i in p.lead_ids) if o]
    leads = await (await _leads_for(user)).find({"_id": {"$in": ids}, "deleted_at": {"$exists": False}}).to_list(len(ids))
    modified = 0
    for lead in leads:
        lid = str(lead["_id"])
        if lead.get("assigned_to") == p.assigned_to:
            continue
        fields = await _assignment_fields(user, p.assigned_to, prev=lead, reason="bulk")
        hist = fields.pop("_history")
        await db.leads.update_one({"_id": lead["_id"]}, {"$set": {**fields, "assigned_at": now_iso(), "auto_transfer_checked_for": None, "updated_at": now_iso()}, "$push": {"reassignment_history": hist}})
        await _log_timeline(lid, "assigned", f"Bulk-assigned: {hist['from_name'] or '—'} → {hist['to_name']}", f"by {user.get('name','')}", user=user)
        await _fu_reassign_for_lead(lid, p.assigned_to, hist["to_name"], user)
        modified += 1
    return {"ok": True, "matched": len(leads), "modified": modified}


@api.post("/leads/bulk-status")
async def bulk_status(p: BulkStatusIn, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "team_leader"))):
    ids = [o for o in (_oid_or_none(i) for i in p.lead_ids) if o]
    match = _and_q({"_id": {"$in": ids}, "deleted_at": {"$exists": False}}, await _lead_scope(user))
    allowed = [str(d["_id"]) for d in await db.leads.find(match, {"_id": 1}).to_list(len(ids))]
    r = await db.leads.update_many({"_id": {"$in": [ObjectId(i) for i in allowed]}}, {"$set": {"stage": p.stage, "updated_at": now_iso()}})
    for lid in allowed:
        await _log_timeline(lid, "status", f"Bulk stage change → {p.stage}", user=user)
    return {"ok": True, "matched": r.matched_count, "modified": r.modified_count}


@api.post("/leads/bulk-message")
async def bulk_message(p: BulkMessageIn, user: dict = Depends(get_current_user)):
    ids = [o for o in (_oid_or_none(i) for i in p.lead_ids) if o]
    leads = await (await _leads_for(user)).find({"_id": {"$in": ids}}).to_list(len(ids))
    for lead in leads:
        lid = str(lead["_id"])
        await db.lead_communications.insert_one({
            "lead_id": lid,
            "channel": p.channel,
            "direction": "out",
            "subject": "Bulk broadcast",
            "body": p.body,
            "at": now_iso(),
            "by": user["id"],
            "by_name": user.get("name", ""),
            "bulk": True,
        })
        await _log_timeline(lid, "comm", f"Bulk {p.channel.upper()} broadcast sent", p.body[:400], user=user)
        await _touch_lead_first_contact(lid, user)
    return {"ok": True, "sent_to": len(leads)}


@api.get("/dashboard/leaderboard")
async def leaderboard(user: dict = Depends(get_current_user)):
    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    pipeline = [
        {"$match": {"deleted_at": {"$exists": False}, "assigned_to": {"$nin": [None, ""]}, "created_at": {"$gte": month_start}}},
        {"$group": {
            "_id": {"id": "$assigned_to", "name": "$assigned_to_name"},
            "total_leads": {"$sum": 1},
            "converted": {"$sum": {"$cond": [{"$in": ["$stage", ["converted", "key_handover"]]}, 1, 0]}},
            "site_visits": {"$sum": {"$cond": [{"$eq": ["$stage", "site_visit"]}, 1, 0]}},
        }},
        {"$sort": {"converted": -1, "total_leads": -1}},
        {"$limit": 10},
    ]
    rows = await (await _leads_for(user)).aggregate(pipeline).to_list(10)
    return [{
        "user_id": r["_id"].get("id", ""),
        "user_name": r["_id"].get("name") or "Unassigned",
        "total_leads": r.get("total_leads", 0),
        "converted": r.get("converted", 0),
        "site_visits": r.get("site_visits", 0),
        "conversion_pct": round((r.get("converted", 0) / r.get("total_leads", 1)) * 100, 1) if r.get("total_leads") else 0,
    } for r in rows]


@api.get("/dashboard/smart-alerts")
async def smart_alerts(user: dict = Depends(get_current_user)):
    today = datetime.now(timezone.utc).strftime("%m-%d")
    yesterday_iso = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()

    q_lead = {"deleted_at": {"$exists": False}}
    L = await _leads_for(user)

    all_leads = await L.find(q_lead).to_list(2000)
    birthdays, anniversaries = [], []
    for l in all_leads:
        dob = l.get("dob") or ""
        anni = l.get("anniversary_date") or ""
        if len(dob) >= 10 and dob[5:10] == today:
            birthdays.append({"id": str(l["_id"]), "name": l.get("name"), "phone": l.get("phone"), "lead_code": l.get("lead_code", "")})
        if len(anni) >= 10 and anni[5:10] == today:
            anniversaries.append({"id": str(l["_id"]), "name": l.get("name"), "phone": l.get("phone"), "lead_code": l.get("lead_code", "")})

    stale_q = {**q_lead, "stage": {"$nin": ["converted", "key_handover", "lost"]}, "$or": [
        {"updated_at": {"$lt": yesterday_iso}},
        {"updated_at": {"$exists": False}, "created_at": {"$lt": yesterday_iso}},
    ]}
    stale_docs = await L.find(stale_q).sort("created_at", -1).limit(20).to_list(20)
    escalations = []
    now_utc = datetime.now(timezone.utc)
    for d in stale_docs:
        try:
            base = d.get("updated_at") or d.get("created_at") or now_iso()
            base_dt = datetime.fromisoformat(base.replace("Z", "+00:00"))
            hrs = int((now_utc - base_dt).total_seconds() / 3600)
        except Exception:
            hrs = 24
        escalations.append({
            "id": str(d["_id"]),
            "name": d.get("name"),
            "phone": d.get("phone"),
            "lead_code": d.get("lead_code", ""),
            "stage": d.get("stage"),
            "assigned_to_name": d.get("assigned_to_name") or "Unassigned",
            "hours_stale": hrs,
        })
    return {"birthdays": birthdays, "anniversaries": anniversaries, "escalations": escalations}


@api.get("/reports/monthly-sales")
async def monthly_sales_report(months: int = 6, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "hr"))):
    now = datetime.now(timezone.utc)
    result = []
    for i in range(months - 1, -1, -1):
        y = now.year
        m = now.month - i
        while m <= 0:
            m += 12
            y -= 1
        start = datetime(y, m, 1, tzinfo=timezone.utc)
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        end = datetime(ny, nm, 1, tzinfo=timezone.utc)
        count = await (await _leads_for(user)).count_documents({
            "deleted_at": {"$exists": False},
            "stage": {"$in": ["converted", "key_handover"]},
            "updated_at": {"$gte": start.isoformat(), "$lt": end.isoformat()},
        })
        result.append({"month": start.strftime("%b %Y"), "converted": count})
    return result


@api.get("/reports/missed-followups")
async def missed_followups_report(user: dict = Depends(get_current_user)):
    today = datetime.now(timezone.utc).date().isoformat()
    q = _and_q({"due_date": {"$lt": today}, "status": {"$ne": "done"}}, await _lead_child_scope(user))
    docs = await db.follow_ups.find(q).sort("due_date", 1).limit(500).to_list(500)
    result = []
    for d in docs:
        lead = None
        if d.get("lead_id"):
            try:
                lead = await db.leads.find_one({"_id": ObjectId(d["lead_id"])})
            except Exception:
                lead = None
        result.append({
            **doc_to_out(d),
            "lead_name": lead.get("name") if lead else "—",
            "lead_phone": lead.get("phone") if lead else "",
            "lead_code": lead.get("lead_code", "") if lead else "",
        })
    return result


@api.get("/reports/leads")
async def leads_wise_report(
    stage: Optional[str] = None,
    source: Optional[str] = None,
    assigned_to: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "team_leader", "hr", "accountant")),
):
    """Detailed per-lead report with follow-up / site-visit / comm counts + last activity."""
    q = {"deleted_at": {"$exists": False}}
    if stage and stage != "all":
        q["stage"] = stage
    if source and source != "all":
        q["source"] = source
    if assigned_to and assigned_to != "all":
        q["assigned_to"] = assigned_to
    if start_date or end_date:
        rng = {}
        if start_date: rng["$gte"] = start_date
        if end_date: rng["$lte"] = end_date + "T23:59:59.999Z"
        q["created_at"] = rng
    docs = await (await _leads_for(user)).find(q).sort("created_at", -1).limit(1000).to_list(1000)
    now_utc = datetime.now(timezone.utc)
    result = []
    for d in docs:
        lid = str(d["_id"])
        try:
            created = datetime.fromisoformat(d["created_at"].replace("Z", "+00:00"))
            aging = max(0, (now_utc - created).days)
        except Exception:
            aging = 0
        fu_total = await db.follow_ups.count_documents({"lead_id": lid})
        fu_pending = await db.follow_ups.count_documents({"lead_id": lid, "status": {"$ne": "done"}})
        fu_overdue = await db.follow_ups.count_documents({"lead_id": lid, "status": {"$ne": "done"}, "due_date": {"$lt": now_utc.date().isoformat()}})
        sv = await db.site_visits.count_documents({"lead_id": lid})
        sv_done = await db.site_visits.count_documents({"lead_id": lid, "status": "completed"})
        comms = await db.lead_communications.count_documents({"lead_id": lid})
        last_activity = await db.lead_timeline.find_one({"lead_id": lid}, sort=[("at", -1)])
        result.append({
            "id": lid,
            "lead_code": d.get("lead_code", ""),
            "name": d.get("name"),
            "phone": d.get("phone"),
            "email": d.get("email"),
            "stage": d.get("stage"),
            "temperature": d.get("temperature", "warm"),
            "source": d.get("source"),
            "deal_type": d.get("deal_type", "sale"),
            "property_nature": d.get("property_nature", ""),
            "assigned_to_name": d.get("assigned_to_name") or "Unassigned",
            "created_at": d.get("created_at"),
            "aging_days": aging,
            "follow_ups": fu_total,
            "follow_ups_pending": fu_pending,
            "follow_ups_overdue": fu_overdue,
            "site_visits": sv,
            "site_visits_done": sv_done,
            "communications": comms,
            "last_activity_at": last_activity.get("at") if last_activity else None,
            "last_activity_title": last_activity.get("title") if last_activity else None,
        })
    return result


@api.get("/leads/{lid}/detail")
async def get_lead_detail(lid: str, user: dict = Depends(get_current_user)):
    doc = await _get_lead_or_403(lid, user, include_deleted=True)
    d = doc_to_out(doc)
    d["can_reassign"] = user["role"] in LEAD_ASSIGNER_ROLES
    d["can_resend_receipt"] = user["role"] in ("super_admin", "admin") and bool(d.get("email"))
    try:
        created = datetime.fromisoformat(d["created_at"].replace("Z", "+00:00"))
        d["aging_days"] = max(0, (datetime.now(timezone.utc) - created).days)
    except Exception:
        d["aging_days"] = 0
    d["counts"] = {
        "follow_ups": await db.follow_ups.count_documents({"lead_id": lid}),
        "site_visits": await db.site_visits.count_documents({"lead_id": lid}),
        "communications": await db.lead_communications.count_documents({"lead_id": lid}),
        "timeline": await db.lead_timeline.count_documents({"lead_id": lid}),
    }
    return d


# ==========================================================================
# 10-STAGE PROPERTY PURCHASE JOURNEY
# ==========================================================================

JOURNEY_STAGES = [
    "new", "contacted", "follow_up", "site_visit", "booking",
    "sale_agreement", "loan_documentation", "loan_sanction",
    "loan_disbursement", "key_handover",
]
JOURNEY_LABEL = {
    "new": "New Lead",
    "contacted": "Contacted",
    "follow_up": "Follow-up",
    "site_visit": "Site Visit",
    "booking": "Booking",
    "sale_agreement": "Sale Agreement",
    "loan_documentation": "Loan Documentation",
    "loan_sanction": "Loan Sanction",
    "loan_disbursement": "Loan Disbursement",
    "key_handover": "Key Handover",
    "lost": "Lost",
}


class JourneyAdvanceIn(BaseModel):
    to: str
    note: Optional[str] = ""


@api.get("/journey/stages")
async def journey_stages_meta(user: dict = Depends(get_current_user)):
    return {"stages": JOURNEY_STAGES, "labels": JOURNEY_LABEL}


@api.post("/leads/{lid}/advance-journey")
async def advance_journey(lid: str, p: JourneyAdvanceIn, user: dict = Depends(get_current_user)):
    doc = await _get_lead_or_403(lid, user)
    oid = doc["_id"]
    current = doc.get("stage", "new")
    target = p.to
    if target not in JOURNEY_STAGES and target != "lost":
        raise HTTPException(400, "Invalid target stage")
    if target != "lost" and current in JOURNEY_STAGES and target in JOURNEY_STAGES:
        if JOURNEY_STAGES.index(target) <= JOURNEY_STAGES.index(current):
            raise HTTPException(400, f"Journey is forward-only. Cannot go back from '{JOURNEY_LABEL.get(current)}' to '{JOURNEY_LABEL.get(target)}'.")
    hist = doc.get("journey_history", []) or []
    hist.append({
        "from": current,
        "to": target,
        "note": (p.note or "").strip(),
        "at": now_iso(),
        "by": user["id"],
        "by_name": user.get("name", ""),
    })
    await db.leads.update_one({"_id": oid}, {"$set": {
        "stage": target,
        "journey_history": hist,
        "updated_at": now_iso(),
    }})
    await _log_timeline(
        lid, "status",
        f"Journey: {JOURNEY_LABEL.get(current, current)} \u2192 {JOURNEY_LABEL.get(target, target)}",
        detail=(p.note or ""), user=user,
    )
    return {"ok": True, "stage": target, "journey_history": hist}


@api.get("/leads/{lid}/journey")
async def get_lead_journey(lid: str, user: dict = Depends(get_current_user)):
    doc = await _get_lead_or_403(lid, user, include_deleted=True)
    oid = doc["_id"]
    current = doc.get("stage", "new")
    is_lost = current == "lost"
    current_idx = -1 if is_lost else (JOURNEY_STAGES.index(current) if current in JOURNEY_STAGES else 0)
    hist = doc.get("journey_history", []) or []
    reached = {}
    for h in hist:
        reached[h["to"]] = h
    reached.setdefault("new", {"at": doc.get("created_at"), "by_name": doc.get("created_by_name", ""), "note": "Lead created"})
    steps = []
    for i, s in enumerate(JOURNEY_STAGES):
        r = reached.get(s)
        if is_lost:
            status = "completed" if r else "pending"
        elif i < current_idx:
            status = "completed"
        elif i == current_idx:
            status = "current"
        else:
            status = "pending"
        steps.append({
            "key": s,
            "label": JOURNEY_LABEL[s],
            "status": status,
            "at": r.get("at") if r else None,
            "by_name": r.get("by_name") if r else None,
            "note": r.get("note") if r else None,
        })
    return {
        "current_stage": current,
        "is_lost": is_lost,
        "progress_pct": 0 if is_lost else round(((current_idx + 1) / len(JOURNEY_STAGES)) * 100),
        "steps": steps,
    }






# ==========================================================================
# STAFF ATTENDANCE MODULE (Feb 2026)
# ==========================================================================

class AttendanceIn(BaseModel):
    staff_id: str
    date: str  # YYYY-MM-DD
    status: Literal["present", "absent", "late"] = "present"
    reason: Optional[str] = ""


class AttendanceStatusIn(BaseModel):
    status: Literal["present", "absent", "late"]
    reason: Optional[str] = ""


ATTENDANCE_ADMIN_ROLES = ("super_admin", "admin", "senior_manager", "manager", "hr")


async def _collect_staff_pool():
    """Return combined pool of users + staff (dedup by email) for attendance sheet."""
    pool = {}
    for u in await db.users.find({"role": {"$nin": ["customer"]}}).to_list(1000):
        pool[str(u["_id"])] = {
            "id": str(u["_id"]),
            "name": u.get("name") or u.get("email", "—"),
            "email": u.get("email"),
            "role": u.get("role"),
            "branch": u.get("branch") or "",
        }
    for s in await db.staff.find({}).to_list(1000):
        sid = str(s["_id"])
        if any(p.get("email") == s.get("email") for p in pool.values()):
            continue
        pool[sid] = {
            "id": sid,
            "name": s.get("name", "—"),
            "email": s.get("email"),
            "role": s.get("role"),
            "branch": s.get("branch") or "",
        }
    return pool


@api.get("/attendance")
async def list_attendance(
    date: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    staff_id: Optional[str] = None,
    user: dict = Depends(require_role(*ATTENDANCE_ADMIN_ROLES)),
):
    """List attendance records. If `date` given, returns one row per staff for that date
    (with status="not_marked" for those without any record)."""
    q = {}
    if staff_id and staff_id != "all":
        q["staff_id"] = staff_id
    if date:
        q["date"] = date
    elif start_date or end_date:
        rng = {}
        if start_date: rng["$gte"] = start_date
        if end_date: rng["$lte"] = end_date
        q["date"] = rng
    docs = await db.attendance.find(q).sort([("date", -1), ("staff_name", 1)]).limit(5000).to_list(5000)
    marked_out = [doc_to_out(d) for d in docs]

    # When a single date is queried, include unmarked staff too
    if date:
        pool = await _collect_staff_pool()
        marked_ids = {d.get("staff_id") for d in marked_out}
        for sid, s in pool.items():
            if sid in marked_ids:
                continue
            if staff_id and staff_id != "all" and staff_id != sid:
                continue
            marked_out.append({
                "id": f"virtual-{sid}",
                "staff_id": sid,
                "staff_name": s["name"],
                "staff_email": s.get("email", ""),
                "staff_role": s.get("role", ""),
                "staff_branch": s.get("branch", ""),
                "date": date,
                "status": "not_marked",
                "reason": "",
                "source": "",
            })
    return marked_out


@api.post("/attendance")
async def upsert_attendance(
    payload: AttendanceIn,
    user: dict = Depends(require_role(*ATTENDANCE_ADMIN_ROLES)),
):
    """Mark a single staff for a single date (idempotent upsert)."""
    if payload.status == "absent" and not (payload.reason or "").strip():
        raise HTTPException(400, "Reason required when marking absent")
    # Resolve staff details
    staff = None
    try:
        staff = await db.users.find_one({"_id": ObjectId(payload.staff_id)})
    except Exception:
        pass
    if not staff:
        try:
            staff = await db.staff.find_one({"_id": ObjectId(payload.staff_id)})
        except Exception:
            pass
    if not staff:
        raise HTTPException(404, "Staff not found")
    doc = {
        "staff_id": payload.staff_id,
        "staff_name": staff.get("name", ""),
        "staff_email": staff.get("email", ""),
        "staff_role": staff.get("role", ""),
        "staff_branch": staff.get("branch", "") or "",
        "date": payload.date,
        "status": payload.status,
        "reason": (payload.reason or "").strip(),
        "marked_by": user["id"],
        "marked_by_name": user.get("name", ""),
        "source": "manual",
        "updated_at": now_iso(),
    }
    existing = await db.attendance.find_one({"staff_id": payload.staff_id, "date": payload.date})
    if existing:
        await db.attendance.update_one({"_id": existing["_id"]}, {"$set": doc})
        return {**doc, "id": str(existing["_id"])}
    doc["created_at"] = now_iso()
    res = await db.attendance.insert_one(doc)
    doc.pop("_id", None)
    return {**doc, "id": str(res.inserted_id)}


@api.patch("/attendance/{aid}")
async def update_attendance(
    aid: str,
    payload: AttendanceStatusIn,
    user: dict = Depends(require_role(*ATTENDANCE_ADMIN_ROLES)),
):
    if payload.status == "absent" and not (payload.reason or "").strip():
        raise HTTPException(400, "Reason required when marking absent")
    try:
        oid = ObjectId(aid)
    except Exception:
        raise HTTPException(404, "Not found")
    r = await db.attendance.update_one(
        {"_id": oid},
        {"$set": {
            "status": payload.status,
            "reason": (payload.reason or "").strip(),
            "marked_by": user["id"],
            "marked_by_name": user.get("name", ""),
            "source": "manual",
            "updated_at": now_iso(),
        }},
    )
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@api.delete("/attendance/{aid}")
async def delete_attendance(aid: str, user: dict = Depends(require_role("super_admin", "admin", "hr"))):
    try:
        oid = ObjectId(aid)
    except Exception:
        raise HTTPException(404, "Not found")
    await db.attendance.delete_one({"_id": oid})
    return {"ok": True}


@api.get("/attendance/export.xlsx")
async def export_attendance_excel(
    date: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user: dict = Depends(require_role(*ATTENDANCE_ADMIN_ROLES)),
):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    q = {}
    if date:
        q["date"] = date
    elif start_date or end_date:
        rng = {}
        if start_date: rng["$gte"] = start_date
        if end_date: rng["$lte"] = end_date
        q["date"] = rng
    docs = await db.attendance.find(q).sort([("date", -1), ("staff_name", 1)]).to_list(10000)
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"
    headers = ["Date", "Staff", "Email", "Role", "Branch", "Status", "Reason", "Source", "Marked by"]
    ws.append(headers)
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="0F4C81")
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="left")
    for d in docs:
        ws.append([
            d.get("date", ""),
            d.get("staff_name", ""),
            d.get("staff_email", ""),
            d.get("staff_role", ""),
            d.get("staff_branch", ""),
            d.get("status", ""),
            d.get("reason", ""),
            d.get("source", ""),
            d.get("marked_by_name", ""),
        ])
    # Column widths
    for col_idx, width in enumerate([12, 22, 28, 16, 16, 10, 40, 14, 20], start=1):
        ws.column_dimensions[chr(64 + col_idx)].width = width
    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    label = date or f"{start_date or ''}_{end_date or ''}" or "all"
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="attendance_{label}.xlsx"'},
    )


@api.get("/attendance/export.pdf")
async def export_attendance_pdf(
    date: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user: dict = Depends(require_role(*ATTENDANCE_ADMIN_ROLES)),
):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.units import mm
    q = {}
    if date:
        q["date"] = date
    elif start_date or end_date:
        rng = {}
        if start_date: rng["$gte"] = start_date
        if end_date: rng["$lte"] = end_date
        q["date"] = rng
    docs = await db.attendance.find(q).sort([("date", -1), ("staff_name", 1)]).to_list(10000)
    stream = io.BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=landscape(A4), leftMargin=12*mm, rightMargin=12*mm, topMargin=12*mm, bottomMargin=12*mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("t", parent=styles["Title"], fontSize=16, textColor=colors.HexColor("#0F4C81"))
    sub_style = ParagraphStyle("s", parent=styles["Normal"], fontSize=9, textColor=colors.grey)
    label = date if date else f"{start_date or '…'} → {end_date or '…'}"
    elements = [
        Paragraph("Staff Attendance Report", title_style),
        Paragraph(f"Property Hub Group · Period: {label} · Generated: {datetime.now(timezone.utc).strftime('%d-%b-%Y %H:%M UTC')}", sub_style),
        Spacer(1, 8),
    ]
    header = ["Date", "Staff", "Role", "Branch", "Status", "Reason", "Marked by"]
    data = [header]
    for d in docs:
        data.append([
            d.get("date", ""),
            d.get("staff_name", "")[:24],
            d.get("staff_role", "")[:12],
            (d.get("staff_branch", "") or "")[:12],
            d.get("status", ""),
            (d.get("reason", "") or "")[:60],
            (d.get("marked_by_name", "") or "")[:18],
        ])
    if len(data) == 1:
        data.append(["—", "No attendance records for this period", "", "", "", "", ""])
    table = Table(data, repeatRows=1, colWidths=[22*mm, 45*mm, 25*mm, 25*mm, 20*mm, 85*mm, 35*mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F4C81")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
    ]))
    elements.append(table)
    doc.build(elements)
    stream.seek(0)
    fname = date or f"{start_date or ''}_{end_date or ''}" or "all"
    return StreamingResponse(
        stream,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="attendance_{fname}.pdf"'},
    )


@api.get("/attendance/summary")
async def attendance_summary(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user: dict = Depends(require_role(*ATTENDANCE_ADMIN_ROLES)),
):
    """Per-staff summary of present/absent day counts within a date range."""
    q = {}
    if start_date or end_date:
        rng = {}
        if start_date: rng["$gte"] = start_date
        if end_date: rng["$lte"] = end_date
        q["date"] = rng
    pipeline = [
        {"$match": q},
        {"$group": {
            "_id": {"staff_id": "$staff_id", "name": "$staff_name", "role": "$staff_role", "branch": "$staff_branch"},
            "present": {"$sum": {"$cond": [{"$eq": ["$status", "present"]}, 1, 0]}},
            "absent": {"$sum": {"$cond": [{"$eq": ["$status", "absent"]}, 1, 0]}},
        }},
        {"$sort": {"present": -1}},
    ]
    rows = await db.attendance.aggregate(pipeline).to_list(1000)
    return [{
        "staff_id": r["_id"]["staff_id"],
        "name": r["_id"].get("name") or "—",
        "role": r["_id"].get("role") or "",
        "branch": r["_id"].get("branch") or "",
        "present": r.get("present", 0),
        "absent": r.get("absent", 0),
    } for r in rows]


# ==========================================================================
# LOGIN HOURS, NOTICES, LEAVES, SETTINGS (Feb 2026)
# ==========================================================================


@api.get("/attendance/login-hours")
async def login_hours(date: Optional[str] = None, user: dict = Depends(require_role(*ATTENDANCE_ADMIN_ROLES))):
    if not date:
        date = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()
    sessions = await db.login_sessions.find({"date": date}).to_list(5000)
    grouped = {}
    now_utc = datetime.now(timezone.utc)
    for s in sessions:
        try:
            login_at = datetime.fromisoformat(s["login_at"].replace("Z", "+00:00"))
        except Exception:
            continue
        if s.get("logout_at"):
            try:
                logout_at = datetime.fromisoformat(s["logout_at"].replace("Z", "+00:00"))
                mins = int((logout_at - login_at).total_seconds() / 60)
            except Exception:
                mins = s.get("duration_minutes", 0)
        else:
            mins = int((now_utc - login_at).total_seconds() / 60)
        uid = s["user_id"]
        if uid not in grouped:
            grouped[uid] = {
                "user_id": uid,
                "user_name": s.get("user_name", ""),
                "sessions": 0,
                "minutes": 0,
                "first_login": s["login_at"],
                "last_activity": s.get("logout_at") or s["login_at"],
                "open": False,
            }
        grouped[uid]["sessions"] += 1
        grouped[uid]["minutes"] += max(0, mins)
        if not s.get("logout_at"):
            grouped[uid]["open"] = True
        if s["login_at"] < grouped[uid]["first_login"]:
            grouped[uid]["first_login"] = s["login_at"]
    for g in grouped.values():
        g["hours"] = round(g["minutes"] / 60, 2)
    return list(grouped.values())


class NoticeIn(BaseModel):
    title: str
    body: str
    active: bool = True


@api.get("/notices/active")
async def get_active_notice(user: dict = Depends(get_current_user)):
    doc = await db.notices.find_one({"active": True}, sort=[("created_at", -1)])
    return doc_to_out(doc) if doc else None


@api.get("/notices")
async def list_notices(user: dict = Depends(require_role("super_admin", "admin"))):
    docs = await db.notices.find({}).sort("created_at", -1).to_list(500)
    return [doc_to_out(d) for d in docs]


@api.post("/notices")
async def create_notice(p: NoticeIn, user: dict = Depends(require_role("super_admin"))):
    if p.active:
        await db.notices.update_many({"active": True}, {"$set": {"active": False, "updated_at": now_iso()}})
    doc = p.model_dump()
    doc["created_by"] = user["id"]
    doc["created_by_name"] = user.get("name", "")
    doc["created_at"] = now_iso()
    doc["updated_at"] = now_iso()
    res = await db.notices.insert_one(doc)
    doc.pop("_id", None)
    return {**doc, "id": str(res.inserted_id)}


@api.patch("/notices/{nid}")
async def update_notice(nid: str, p: NoticeIn, user: dict = Depends(require_role("super_admin"))):
    try:
        oid = ObjectId(nid)
    except Exception:
        raise HTTPException(404, "Not found")
    if p.active:
        await db.notices.update_many({"_id": {"$ne": oid}, "active": True}, {"$set": {"active": False, "updated_at": now_iso()}})
    r = await db.notices.update_one({"_id": oid}, {"$set": {**p.model_dump(), "updated_at": now_iso()}})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@api.delete("/notices/{nid}")
async def delete_notice(nid: str, user: dict = Depends(require_role("super_admin"))):
    try:
        await db.notices.delete_one({"_id": ObjectId(nid)})
    except Exception:
        raise HTTPException(404, "Not found")
    return {"ok": True}


class LeaveRequestIn(BaseModel):
    start_date: str
    end_date: str
    type: Literal["sick", "casual", "personal", "emergency", "unpaid"] = "casual"
    reason: str


class LeaveReviewIn(BaseModel):
    review_note: Optional[str] = ""


HR_ROLES = ("super_admin", "admin", "senior_manager", "manager", "hr")


@api.get("/leaves")
async def list_leaves(status: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = {}
    if status and status != "all":
        q["status"] = status
    if user["role"] not in HR_ROLES:
        q["user_id"] = user["id"]
    docs = await db.leave_requests.find(q).sort("created_at", -1).limit(500).to_list(500)
    return [doc_to_out(d) for d in docs]


@api.post("/leaves")
async def create_leave(p: LeaveRequestIn, user: dict = Depends(get_current_user)):
    if p.end_date < p.start_date:
        raise HTTPException(400, "End date cannot be before start date")
    doc = p.model_dump()
    doc["user_id"] = user["id"]
    doc["user_name"] = user.get("name", "")
    doc["user_email"] = user.get("email", "")
    doc["user_role"] = user["role"]
    doc["status"] = "pending"
    doc["created_at"] = now_iso()
    res = await db.leave_requests.insert_one(doc)
    doc.pop("_id", None)
    return {**doc, "id": str(res.inserted_id)}


async def _apply_leave_to_attendance(lr: dict):
    from datetime import date as _date
    try:
        s = _date.fromisoformat(lr["start_date"])
        e = _date.fromisoformat(lr["end_date"])
    except Exception:
        return
    day = s
    while day <= e:
        d_iso = day.isoformat()
        await db.attendance.update_one(
            {"staff_id": lr["user_id"], "date": d_iso},
            {"$set": {
                "staff_id": lr["user_id"],
                "staff_name": lr.get("user_name", ""),
                "staff_email": lr.get("user_email", ""),
                "staff_role": lr.get("user_role", ""),
                "date": d_iso,
                "status": "absent",
                "reason": f"Leave approved ({lr.get('type','leave')}): {lr.get('reason','')[:120]}",
                "source": "leave_approved",
                "updated_at": now_iso(),
            }, "$setOnInsert": {"created_at": now_iso()}},
            upsert=True,
        )
        day = day + timedelta(days=1)


@api.patch("/leaves/{lid}/approve")
async def approve_leave(lid: str, p: LeaveReviewIn, user: dict = Depends(require_role(*HR_ROLES))):
    try:
        oid = ObjectId(lid)
    except Exception:
        raise HTTPException(404, "Not found")
    lr = await db.leave_requests.find_one({"_id": oid})
    if not lr:
        raise HTTPException(404, "Not found")
    await db.leave_requests.update_one({"_id": oid}, {"$set": {
        "status": "approved",
        "reviewed_by": user["id"],
        "reviewed_by_name": user.get("name", ""),
        "review_note": p.review_note or "",
        "reviewed_at": now_iso(),
    }})
    await _apply_leave_to_attendance(lr)
    return {"ok": True}


@api.patch("/leaves/{lid}/reject")
async def reject_leave(lid: str, p: LeaveReviewIn, user: dict = Depends(require_role(*HR_ROLES))):
    try:
        oid = ObjectId(lid)
    except Exception:
        raise HTTPException(404, "Not found")
    if not (p.review_note or "").strip():
        raise HTTPException(400, "Rejection reason required")
    r = await db.leave_requests.update_one({"_id": oid}, {"$set": {
        "status": "rejected",
        "reviewed_by": user["id"],
        "reviewed_by_name": user.get("name", ""),
        "review_note": p.review_note,
        "reviewed_at": now_iso(),
    }})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@api.delete("/leaves/{lid}")
async def delete_leave(lid: str, user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(lid)
    except Exception:
        raise HTTPException(404, "Not found")
    lr = await db.leave_requests.find_one({"_id": oid})
    if not lr:
        raise HTTPException(404, "Not found")
    if lr.get("user_id") != user["id"] and user["role"] not in HR_ROLES:
        raise HTTPException(403, "Forbidden")
    await db.leave_requests.delete_one({"_id": oid})
    return {"ok": True}


class SettingsIn(BaseModel):
    late_cutoff_time: Optional[str] = None


@api.get("/settings/system")
async def get_settings(user: dict = Depends(get_current_user)):
    doc = await db.settings.find_one({"_id": "system"}) or {}
    return {"late_cutoff_time": doc.get("late_cutoff_time", "10:00")}


@api.patch("/settings/system")
async def update_settings(p: SettingsIn, user: dict = Depends(require_role("super_admin", "admin"))):
    payload = {}
    if p.late_cutoff_time:
        try:
            hh, mm = [int(x) for x in p.late_cutoff_time.split(":")]
            if not (0 <= hh < 24 and 0 <= mm < 60):
                raise ValueError()
        except Exception:
            raise HTTPException(400, "late_cutoff_time must be HH:MM")
        payload["late_cutoff_time"] = p.late_cutoff_time
    if not payload:
        return {"ok": True}
    payload["updated_at"] = now_iso()
    await db.settings.update_one({"_id": "system"}, {"$set": payload}, upsert=True)
    return {"ok": True, **payload}



# ============================================================
# SALE BILL / INVOICE MODULE (Property Hub → Sale Bill / Invoice)
# ============================================================

# ---------- Company profile (from Admin Company Settings — never hard-coded in bills) ----------
class CompanyProfileIn(BaseModel):
    company_name: Optional[str] = None
    office_address: Optional[str] = None
    mobile: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    rera_number: Optional[str] = None
    bill_terms: Optional[str] = None


DEFAULT_BILL_TERMS = (
    "1. This bill/invoice is issued towards our professional services (brokerage/documentation) for the above transaction.\n"
    "2. Amounts once paid towards brokerage/service charges are non-refundable.\n"
    "3. Stamp duty, registration fee and other government charges are payable by the purchaser directly.\n"
    "4. This is a computer-generated bill and does not require a physical signature.\n"
    "5. Subject to Palghar jurisdiction only."
)


async def _get_company_profile() -> dict:
    doc = await db.settings.find_one({"_id": "company"}) or {}
    return {
        "company_name": doc.get("company_name") or "PROPERTY HUB",
        "office_address": doc.get("office_address") or COMPANY_INFO.get("address", ""),
        "mobile": doc.get("mobile") or COMPANY_INFO.get("phone", ""),
        "email": doc.get("email") or COMPANY_INFO.get("email", ""),
        "website": doc.get("website") or "www.propertyhubs.in",
        "rera_number": doc.get("rera_number") or COMPANY_INFO.get("rera", ""),
        "bill_terms": doc.get("bill_terms") or DEFAULT_BILL_TERMS,
    }


@api.get("/settings/company")
async def get_company_profile(user: dict = Depends(get_current_user)):
    return await _get_company_profile()


@api.patch("/settings/company")
async def update_company_profile(p: CompanyProfileIn, user: dict = Depends(require_role("super_admin", "admin"))):
    payload = {k: v for k, v in p.model_dump().items() if v is not None}
    if not payload:
        return {"ok": True, **(await _get_company_profile())}
    payload["updated_at"] = now_iso()
    payload["updated_by_name"] = user.get("name") or user.get("email")
    await db.settings.update_one({"_id": "company"}, {"$set": payload}, upsert=True)
    return {"ok": True, **(await _get_company_profile())}


# ---------- Bill model ----------
class BillIn(BaseModel):
    bill_no: Optional[str] = None  # auto-generated PH/SALE/YYYY/####; admin may override
    bill_date: Optional[str] = None  # YYYY-MM-DD, default today
    # Builder / Developer
    builder_name: Optional[str] = ""
    builder_company: Optional[str] = ""
    project_name: Optional[str] = ""
    builder_rera: Optional[str] = ""
    builder_address: Optional[str] = ""
    builder_mobile: Optional[str] = ""
    builder_email: Optional[str] = ""
    builder_gst: Optional[str] = ""
    # Customer / Purchaser
    customer_name: str
    joint_purchaser_name: Optional[str] = ""
    customer_mobile: Optional[str] = ""
    customer_email: Optional[str] = ""
    customer_address: Optional[str] = ""
    customer_pan: Optional[str] = ""
    # Property
    building_wing: Optional[str] = ""
    flat_number: Optional[str] = ""
    floor: Optional[str] = ""
    flat_type: Optional[str] = ""
    carpet_area: Optional[float] = 0
    property_address: Optional[str] = ""
    project_rera: Optional[str] = ""
    # Transaction
    sale_booking_date: Optional[str] = ""
    agreement_date: Optional[str] = ""
    agreement_regn_number: Optional[str] = ""
    total_agreement_value: Optional[float] = 0
    booking_amount: Optional[float] = 0
    down_payment: Optional[float] = 0
    loan_amount: Optional[float] = 0
    balance_amount: Optional[float] = 0  # auto: total - booking - down - loan
    bank_name: Optional[str] = ""
    # Brokerage / Service charges
    brokerage_pct: Optional[float] = 0
    brokerage_amount: Optional[float] = 0
    documentation_charges: Optional[float] = 0
    other_charges: Optional[float] = 0
    discount: Optional[float] = 0
    tax_gst: Optional[float] = 0
    final_payable: Optional[float] = 0  # auto: brokerage + doc + other + tax - discount
    # Payment
    amount_received: Optional[float] = 0
    payment_date: Optional[str] = ""
    payment_mode: Optional[str] = ""  # Cash/UPI/NEFT/RTGS/Cheque/Bank Transfer
    transaction_ref: Optional[str] = ""
    balance_due: Optional[float] = 0  # auto: final_payable - amount_received
    payment_status: Optional[str] = "unpaid"  # paid / partially_paid / unpaid (auto)
    remarks: Optional[str] = ""
    terms: Optional[str] = None  # default from company settings
    # Edit-Invoice extensions (Module: Sale Bill editing)
    customer_gstin: Optional[str] = ""
    due_date: Optional[str] = ""
    reference_number: Optional[str] = ""
    items: Optional[List[dict]] = None
    company: Optional[dict] = None
    bank: Optional[dict] = None
    signatory_name: Optional[str] = ""
    details_verified: Optional[bool] = None


def _num(v):
    try:
        return float(v or 0)
    except Exception:
        return 0.0


def _bill_compute(body: dict) -> dict:
    """Server-side auto-calculations — always enforced."""
    brokerage_pct = _num(body.get("brokerage_pct"))
    total_val = _num(body.get("total_agreement_value"))
    brokerage_amt = _num(body.get("brokerage_amount"))
    if brokerage_pct > 0:
        brokerage_amt = round(total_val * brokerage_pct / 100.0, 2)
    doc_c = _num(body.get("documentation_charges"))
    other_c = _num(body.get("other_charges"))
    discount = _num(body.get("discount"))
    tax = _num(body.get("tax_gst"))
    final_payable = max(0.0, round(brokerage_amt + doc_c + other_c + tax - discount, 2))
    booking = _num(body.get("booking_amount"))
    down = _num(body.get("down_payment"))
    loan = _num(body.get("loan_amount"))
    balance_amount = round(total_val - booking - down - loan, 2)
    received = _num(body.get("amount_received"))
    balance_due = round(final_payable - received, 2)
    if final_payable > 0:
        if received >= final_payable:
            status = "paid"
        elif received > 0:
            status = "partially_paid"
        else:
            status = "unpaid"
    else:
        status = "unpaid"
    body.update({
        "brokerage_amount": brokerage_amt,
        "final_payable": final_payable,
        "balance_amount": balance_amount,
        "balance_due": balance_due,
        "payment_status": status,
    })
    return body


async def _next_bill_no() -> str:
    year = datetime.now(timezone.utc).year
    count = await db.bills.count_documents({}) + 1
    return f"PH/SALE/{year}/{count:04d}"


BILL_ROLES_VIEW = ("super_admin", "admin", "senior_manager", "manager", "accountant", "legal", "document_executive")
BILL_ROLES_EDIT = ("super_admin", "admin", "senior_manager", "manager", "accountant")


def _bill_out(d: dict) -> dict:
    d["id"] = str(d.pop("_id"))
    d["verification_required"] = not bool(d.get("company"))
    d.setdefault("items", [])
    if d.get("final_payable") is not None and not d.get("amount_in_words"):
        d["amount_in_words"] = _amount_in_words(d.get("final_payable") or 0)
    for k in ("created_at", "updated_at"):
        if isinstance(d.get(k), datetime):
            d[k] = d[k].isoformat()
    return d


@api.post("/bills")
async def create_bill(payload: BillIn, user: dict = Depends(require_role(*BILL_ROLES_EDIT))):
    body = payload.model_dump()
    if not body.get("bill_no"):
        body["bill_no"] = await _next_bill_no()
        while await db.bills.find_one({"bill_no": body["bill_no"]}):
            prefix, _, seq = body["bill_no"].rpartition("/")
            body["bill_no"] = f"{prefix}/{int(seq) + 1:04d}" if seq.isdigit() else f"{body['bill_no']}-1"
    else:
        existing = await db.bills.find_one({"bill_no": body["bill_no"]})
        if existing:
            raise HTTPException(400, "Bill number already exists")
    if not body.get("bill_date"):
        body["bill_date"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not body.get("terms"):
        body["terms"] = (await _get_company_profile())["bill_terms"]
    if body.get("company") or body.get("bank"):
        await _bill_require(user, "edit_company_bank")
    body["company"] = _bill_clean_company(body.get("company")) or await _default_company_snapshot()
    body["bank"] = _bill_clean_bank(body.get("bank")) if body.get("bank") is not None else await _default_bank_snapshot()
    if body.get("signatory_name"):
        body["company"]["signatory_name"] = body["signatory_name"]
    body = _bill_items_compute(body)
    body = _bill_apply_qr(body, None)
    body["details_verified"] = True
    body["edit_history"] = []
    now = datetime.now(timezone.utc)
    body["created_at"] = now
    body["updated_at"] = now
    body["created_by_id"] = user.get("id")
    body["created_by_name"] = user.get("name") or user.get("email")
    res = await db.bills.insert_one(body)
    body["id"] = str(res.inserted_id)
    body.pop("_id", None)
    return _bill_out({**body, "_id": res.inserted_id})


@api.get("/bills")
async def list_bills(
    customer: Optional[str] = None,
    builder: Optional[str] = None,
    project: Optional[str] = None,
    flat: Optional[str] = None,
    bill_no: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    payment_status: Optional[str] = None,
    user: dict = Depends(require_role(*BILL_ROLES_VIEW)),
):
    q = {}
    if customer:
        q["customer_name"] = {"$regex": re.escape(customer), "$options": "i"}
    if builder:
        q["$or"] = [
            {"builder_name": {"$regex": re.escape(builder), "$options": "i"}},
            {"builder_company": {"$regex": re.escape(builder), "$options": "i"}},
        ]
    if project:
        q["project_name"] = {"$regex": re.escape(project), "$options": "i"}
    if flat:
        q["flat_number"] = {"$regex": re.escape(flat), "$options": "i"}
    if bill_no:
        q["bill_no"] = {"$regex": re.escape(bill_no), "$options": "i"}
    if date_from or date_to:
        q["bill_date"] = {}
        if date_from:
            q["bill_date"]["$gte"] = date_from
        if date_to:
            q["bill_date"]["$lte"] = date_to
    if payment_status in ("paid", "partially_paid", "unpaid"):
        q["payment_status"] = payment_status
    docs = await db.bills.find(q).sort("bill_date", -1).to_list(1000)
    return [_bill_out(d) for d in docs]


@api.get("/bills/{bid}")
async def get_bill(bid: str, user: dict = Depends(require_role(*BILL_ROLES_VIEW))):
    try:
        d = await db.bills.find_one({"_id": ObjectId(bid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not d:
        raise HTTPException(404, "Not found")
    return _bill_out(d)


@api.patch("/bills/{bid}")
async def update_bill(bid: str, payload: BillIn, user: dict = Depends(require_role(*BILL_ROLES_EDIT))):
    await _bill_require(user, "edit_invoice")
    try:
        existing = await db.bills.find_one({"_id": ObjectId(bid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not existing:
        raise HTTPException(404, "Not found")
    body = payload.model_dump()
    new_company = _bill_clean_company(body.get("company"))
    new_bank = _bill_clean_bank(body.get("bank")) if body.get("bank") is not None else None
    if body.get("signatory_name") and new_company is not None:
        new_company["signatory_name"] = body["signatory_name"]
    company_changed = new_company is not None and new_company != (_bill_clean_company(existing.get("company")) or {})
    bank_changed = new_bank is not None and new_bank != _bill_clean_bank(existing.get("bank"))
    if (company_changed or bank_changed) and not (await _bill_perms(user)).get("edit_company_bank"):
        raise HTTPException(403, "You need the 'Edit Invoice Company & Bank Details' permission to change the company or bank details on this invoice.")
    if not existing.get("company") and new_company is None:
        raise HTTPException(409, {"code": "verification_required", "message": "This invoice has no saved company / bank details. Verify them in the Company & Bank section before saving."})
    body["company"] = new_company if new_company is not None else existing.get("company")
    body["bank"] = new_bank if new_bank is not None else (existing.get("bank") or {})
    body["details_verified"] = True
    if not existing.get("company"):
        body["details_verified_by"] = user.get("name") or user.get("email")
        body["details_verified_at"] = now_iso()
    if not body.get("bill_no"):
        body["bill_no"] = existing.get("bill_no")
    elif body["bill_no"] != existing.get("bill_no"):
        clash = await db.bills.find_one({"bill_no": body["bill_no"], "_id": {"$ne": ObjectId(bid)}})
        if clash:
            raise HTTPException(400, "Bill number already exists")
    if not body.get("bill_date"):
        body["bill_date"] = existing.get("bill_date")
    if not body.get("terms"):
        body["terms"] = existing.get("terms") or (await _get_company_profile())["bill_terms"]
    if body.get("items") is None:
        body["items"] = existing.get("items") or []
    body = _bill_items_compute(body)
    body = _bill_apply_qr(body, existing)
    changes = _bill_diff(existing, body)
    body["updated_at"] = datetime.now(timezone.utc)
    body["updated_by_id"] = user.get("id")
    body["updated_by_name"] = user.get("name") or user.get("email")
    entry = {"at": now_iso(), "at_ist": _ist_now().strftime("%Y-%m-%d %H:%M IST"), "by_id": user.get("id"), "by_name": user.get("name") or user.get("email"), "changes": changes}
    update: dict = {"$set": body}
    if changes or not existing.get("company"):
        update["$push"] = {"edit_history": entry}
    await db.bills.update_one({"_id": ObjectId(bid)}, update)
    d = await db.bills.find_one({"_id": ObjectId(bid)})
    return _bill_out(d)


@api.delete("/bills/{bid}")
async def delete_bill(bid: str, user: dict = Depends(require_role(*BILL_ROLES_EDIT))):
    try:
        r = await db.bills.delete_one({"_id": ObjectId(bid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if r.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@api.post("/bills/{bid}/duplicate")
async def duplicate_bill(bid: str, user: dict = Depends(require_role(*BILL_ROLES_EDIT))):
    try:
        d = await db.bills.find_one({"_id": ObjectId(bid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not d:
        raise HTTPException(404, "Not found")
    d.pop("_id", None)
    d["bill_no"] = await _next_bill_no()
    d["bill_date"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = datetime.now(timezone.utc)
    d["created_at"] = now
    d["updated_at"] = now
    d["created_by_id"] = user.get("id")
    d["created_by_name"] = user.get("name") or user.get("email")
    d["duplicated_from"] = bid
    res = await db.bills.insert_one(d)
    d["_id"] = res.inserted_id
    return _bill_out(d)


# ---------- Bill PDF (A4 professional) ----------
def _bill_image_bytes_sync(url: str) -> Optional[bytes]:
    if not url:
        return None
    if url.startswith("data:image"):
        try:
            return base64.b64decode(url.split(",", 1)[1])
        except Exception:  # noqa: BLE001
            return None
    return _BILL_IMG_CACHE.get(url)


_BILL_IMG_CACHE: dict = {}


async def _bill_prefetch_images(bill: dict, company: dict) -> None:
    """Resolve logo / signature / stamp / QR bytes asynchronously so the sync PDF builder can embed them."""
    company = bill.get("company") or company
    for url in (company.get("logo_url"), company.get("signature_url"), company.get("stamp_url"), bill.get("qr_data_url")):
        if url and not url.startswith("data:image") and url not in _BILL_IMG_CACHE:
            data = await _bill_image_bytes(url)
            if data:
                _BILL_IMG_CACHE[url] = data
    if len(_BILL_IMG_CACHE) > 200:
        _BILL_IMG_CACHE.clear()


def _bill_clean_company(c: Optional[dict]) -> Optional[dict]:
    if not c or not str(c.get("company_name") or "").strip():
        return None
    return {**{k: str(c.get(k) or "").strip() for k in BILL_COMPANY_FIELDS}, "profile_id": str(c.get("profile_id") or ""), "signatory_name": str(c.get("signatory_name") or "").strip(), "signature_url": str(c.get("signature_url") or ""), "stamp_url": str(c.get("stamp_url") or "")}


def _bill_clean_bank(b: Optional[dict]) -> dict:
    if not b:
        return {}
    out = {k: str(b.get(k) or "").strip() for k in BILL_BANK_FIELDS}
    out["account_id"] = str(b.get("account_id") or "")
    return out if any(out[k] for k in BILL_BANK_FIELDS) else {}


def _generate_bill_pdf(bill: dict, company: dict) -> bytes:
    """Sale Bill / Invoice PDF — navy & gold theme shared with the Shree Samarth quotation."""
    company = bill.get("company") or company
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image as _RLImage
    from reportlab.lib.units import mm
    from reportlab.lib.enums import TA_CENTER
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    _F, _FB = "PHGQ", "PHGQ-Bold"  # DejaVu Sans has the ₹ glyph (same family as the quotation)
    try:
        pdfmetrics.getFont(_F)
    except Exception:
        try:
            pdfmetrics.registerFont(TTFont(_F, "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
            pdfmetrics.registerFont(TTFont(_FB, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))
            from reportlab.pdfbase.pdfmetrics import registerFontFamily
            registerFontFamily(_F, normal=_F, bold=_FB, italic=_F, boldItalic=_FB)
        except Exception:
            _F, _FB = "Helvetica", "Helvetica-Bold"

    NAVY = colors.HexColor("#062750"); GOLD = colors.HexColor("#F4C542"); DGOLD = colors.HexColor("#D4A017")
    LBLUE = colors.HexColor("#EAF3FC"); TEXT = colors.HexColor("#111827"); GREY = colors.HexColor("#475569"); WHITE = colors.white
    W, H = A4

    def _decor(canvas, _doc):
        canvas.saveState()
        for i, wdt in ((0, 2.2), (6, 1.2), (11, 0.6)):
            canvas.setStrokeColor(DGOLD if i == 0 else GOLD); canvas.setLineWidth(wdt)
            p = canvas.beginPath(); p.moveTo(W * 0.55 + i, H); p.curveTo(W * 0.75 + i, H - 14 * mm, W * 0.9 + i, H - 4 * mm, W, H - 22 * mm - i); canvas.drawPath(p, stroke=1, fill=0)
            p2 = canvas.beginPath(); p2.moveTo(0, 15.5 * mm + i * 0.4); p2.curveTo(W * 0.12, 11 * mm + i * 0.4, W * 0.3, 15 * mm + i * 0.4, W * 0.48 - i, 10.5 * mm); canvas.drawPath(p2, stroke=1, fill=0)
        canvas.setFillColor(NAVY); canvas.rect(0, 0, W, 9 * mm, stroke=0, fill=1)
        canvas.setFillColor(GOLD); canvas.rect(0, 9 * mm, W, 1.2 * mm, stroke=0, fill=1)
        canvas.setFillColor(WHITE); canvas.setFont(_F, 7.5)
        foot = "  ·  ".join(x for x in [company.get("company_name") or "PROPERTY HUB", f"MahaRERA {company.get('rera_number')}" if company.get("rera_number") else "", company.get("website") or "", f"Page {_doc.page}"] if x)
        canvas.drawCentredString(W / 2, 3.4 * mm, foot)
        canvas.restoreState()

    stream = io.BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=A4, leftMargin=14*mm, rightMargin=14*mm, topMargin=10*mm, bottomMargin=16*mm)
    styles = getSampleStyleSheet()
    co_name = ParagraphStyle("cn", parent=styles["Normal"], fontName=_FB, fontSize=21, textColor=WHITE, alignment=TA_CENTER, leading=25)
    co_sub = ParagraphStyle("cs", parent=styles["Normal"], fontName=_FB, fontSize=9.5, textColor=GOLD, alignment=TA_CENTER, leading=12)
    co_small = ParagraphStyle("csm", parent=styles["Normal"], fontName=_F, fontSize=8, textColor=WHITE, alignment=TA_CENTER, leading=10)
    title_style = ParagraphStyle("bt", parent=styles["Normal"], fontName=_FB, fontSize=12, textColor=WHITE, alignment=TA_CENTER, leading=15)
    lbl = ParagraphStyle("l", parent=styles["Normal"], fontName=_FB, fontSize=9, textColor=NAVY, leading=11.5)
    val = ParagraphStyle("v", parent=styles["Normal"], fontName=_F, fontSize=9, textColor=TEXT, leading=11.5)
    sect = ParagraphStyle("s", parent=styles["Normal"], fontName=_FB, fontSize=9.5, textColor=WHITE, leading=12)
    small_g = ParagraphStyle("sg", parent=styles["Normal"], fontName=_F, fontSize=8, textColor=GREY, leading=10)
    term = ParagraphStyle("t", parent=styles["Normal"], fontName=_F, fontSize=8.5, textColor=TEXT, leading=12)

    def inr(v):
        """Accepts numbers or legacy 'Rs. 1,234.00' strings → ₹ with Indian grouping."""
        if isinstance(v, str):
            m = re.fullmatch(r"\s*(-?)\s*Rs\.\s*([\d,]+(?:\.\d+)?)\s*", v)
            if not m:
                return v
            return ("-" if m.group(1) else "") + _inr(m.group(2).replace(",", ""))
        return _inr(v)

    # ---------- HEADER ----------
    R = _bill_rows(bill, company)
    hdr_rows = [[Paragraph(company.get("company_name") or "PROPERTY HUB", co_name)], [Paragraph("Real Estate &amp; Legal Consultancy", co_sub)]]
    ids_line = "    |    ".join(f"{k}: {v}" for k, v in R["company"])
    if ids_line:
        hdr_rows.append([Paragraph(ids_line, co_small)])
    contact = "  ·  ".join(x for x in [company.get("office_address"), f"Mob: {company.get('mobile')}" if company.get("mobile") else "", company.get("email"), company.get("website")] if x)
    if contact:
        hdr_rows.append([Paragraph(contact, co_small)])
    hdr_rows.append([Paragraph("SALE BILL  ·  TAX INVOICE", title_style)])
    hdr_text = Table(hdr_rows, colWidths=[134*mm])
    hdr_text.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1), ("TOPPADDING", (0, -1), (-1, -1), 4)]))
    logo_cell = Paragraph("", co_small)
    _logo_bytes = _bill_image_bytes_sync(company.get("logo_url") or "")
    if _logo_bytes:
        try:
            logo_cell = _RLImage(io.BytesIO(_logo_bytes), width=24*mm, height=24*mm, kind="proportional")
        except Exception:  # noqa: BLE001
            _logo_bytes = None
    if not _logo_bytes and _brand_logo_bytes():
        logo_cell = _RLImage(io.BytesIO(_brand_logo_bytes()), width=42*mm, height=17*mm, kind="proportional")
    hdr = Table([[logo_cell, hdr_text]], colWidths=[48*mm, 134*mm])
    hdr.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LINEABOVE", (0, 0), (-1, 0), 3, GOLD), ("LINEBELOW", (0, -1), (-1, -1), 3, GOLD)]))

    # ---------- META ----------
    meta_map = dict(R["meta"])
    meta_cells = [Paragraph(f"<b>INVOICE NO.</b><br/><font size=10.5 color='#062750'><b>{bill.get('bill_no') or '—'}</b></font>", val), Paragraph(f"<b>INVOICE DATE</b><br/><font size=10.5>{bill.get('bill_date') or _ist_now().date().isoformat()}</font>", val),
                  Paragraph(f"<b>DUE DATE</b><br/><font size=10.5>{meta_map.get('Due Date') or '—'}</font>", val), Paragraph(f"<b>REFERENCE NO.</b><br/><font size=10.5>{meta_map.get('Reference No') or '—'}</font>", val)]
    meta = Table([meta_cells], colWidths=[52*mm, 42*mm, 42*mm, 46*mm])
    meta.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, NAVY), ("INNERGRID", (0, 0), (-1, -1), 0.4, NAVY), ("BACKGROUND", (0, 0), (-1, -1), WHITE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))

    def section_table(title, rows, widths=(45*mm, 45.5*mm, 45*mm, 46.5*mm)):
        """rows = list of 2-tuples or 4-tuples (label, value) pairs; empty values are dropped."""
        empty = (None, "", "—", 0, 0.0, "Rs. 0.00", "₹0.00")
        cleaned = []
        for r in rows:
            if len(r) == 2:
                if r[1] not in empty:
                    cleaned.append(r)
            else:
                l_ok, r_ok = r[1] not in empty, r[3] not in empty
                if l_ok and r_ok:
                    cleaned.append(r)
                elif l_ok:
                    cleaned.append((r[0], r[1]))
                elif r_ok:
                    cleaned.append((r[2], r[3]))
        if not cleaned:
            return None
        data = [[Paragraph(f"<b>{title}</b>", sect), "", "", ""]]
        for r in cleaned:
            if len(r) == 2:
                data.append([Paragraph(f"<b>{r[0]}</b>", lbl), Paragraph(str(r[1]), val), "", ""])
            else:
                data.append([Paragraph(f"<b>{r[0]}</b>", lbl), Paragraph(str(r[1]), val), Paragraph(f"<b>{r[2]}</b>", lbl), Paragraph(str(r[3]), val)])
        t = Table(data, colWidths=list(widths))
        st = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("SPAN", (0, 0), (-1, 0)), ("LINEBELOW", (0, 0), (-1, 0), 1.2, GOLD), ("GRID", (0, 1), (-1, -1), 0.4, NAVY), ("BOX", (0, 0), (-1, -1), 0.8, NAVY),
              ("BACKGROUND", (0, 1), (0, -1), LBLUE), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LEFTPADDING", (0, 0), (-1, -1), 8)]
        for i, r in enumerate(cleaned, start=1):
            if len(r) == 2:
                st.append(("SPAN", (1, i), (3, i)))
            else:
                st.append(("BACKGROUND", (2, i), (2, i), LBLUE))
        t.setStyle(TableStyle(st))
        return t

    cust_tbl = section_table("CUSTOMER / PURCHASER DETAILS", [
        ("Customer Name", bill.get("customer_name"), "Joint Purchaser", bill.get("joint_purchaser_name")),
        ("Mobile", bill.get("customer_mobile"), "Email", bill.get("customer_email")),
        ("PAN", bill.get("customer_pan"), "GSTIN", bill.get("customer_gstin")),
        ("Billing Address", bill.get("customer_address")),
    ])
    build_tbl = section_table("BUILDER / DEVELOPER DETAILS", [
        ("Builder Name", bill.get("builder_name"), "Company", bill.get("builder_company")),
        ("Project Name", bill.get("project_name"), "Builder RERA", bill.get("builder_rera")),
        ("Mobile", bill.get("builder_mobile"), "Email", bill.get("builder_email")),
        ("GST No.", bill.get("builder_gst"), "Office Address", bill.get("builder_address")),
    ])
    prop_tbl = section_table("PROPERTY DETAILS", [
        ("Project", bill.get("project_name"), "Building / Wing", bill.get("building_wing")),
        ("Flat Number", bill.get("flat_number"), "Floor", bill.get("floor")),
        ("Flat Type", bill.get("flat_type"), "Carpet Area", f"{_num(bill.get('carpet_area')):g} sq. mtr" if _num(bill.get("carpet_area")) else "—"),
        ("Agreement Value", inr(bill.get("total_agreement_value")) if _num(bill.get("total_agreement_value")) else "—", "Project RERA", bill.get("project_rera")),
        ("Property Address", bill.get("property_address")),
    ])
    money = lambda k: inr(bill.get(k)) if _num(bill.get(k)) else "—"  # noqa: E731
    txn_tbl = section_table("TRANSACTION DETAILS", [
        ("Sale / Booking Date", bill.get("sale_booking_date"), "Agreement Date", bill.get("agreement_date")),
        ("Agreement Regn. No.", bill.get("agreement_regn_number"), "Bank / Loan Provider", bill.get("bank_name")),
        ("Total Agreement Value", money("total_agreement_value"), "Booking Amount", money("booking_amount")),
        ("Down Payment", money("down_payment"), "Loan Amount", money("loan_amount")),
        ("Balance (Agreement)", money("balance_amount"), "", ""),
    ])

    # ---------- CHARGES ----------
    totals = [(k, inr(v)) for k, v in R["totals"]]
    if bill.get("items"):
        charges_rows = [["#", "DESCRIPTION", "QTY", "RATE", "DISC.", "TAX", "AMOUNT"]]
        for i, it in enumerate(bill["items"], start=1):
            charges_rows.append([str(i), Paragraph(it.get("description") or "Service", val), f"{_num(it.get('qty')):g}", _inr(it.get("rate")), _inr(it.get("discount")) if _num(it.get("discount")) else "", f"{_num(it.get('tax_rate')):g}%" if _num(it.get("tax_rate")) else "", _inr(it.get("total"))])
        for k, v in totals:
            charges_rows.append([k, "", "", "", "", "", v])
        ch_tbl = Table(charges_rows, colWidths=[10*mm, 54*mm, 12*mm, 30*mm, 22*mm, 14*mm, 40*mm])
        n_items = len(charges_rows) - len(totals)
        extra = [("SPAN", (0, i), (5, i)) for i in range(n_items, len(charges_rows))] + [("ALIGN", (2, 0), (-1, -1), "RIGHT"), ("ALIGN", (0, 0), (0, n_items - 1), "CENTER"), ("ALIGN", (0, n_items), (5, -1), "RIGHT"), ("FONTNAME", (0, n_items), (-1, -1), _FB)]
    else:
        charges_rows = [["#", "PARTICULARS", "AMOUNT"]] + [[str(i), k, inr(v)] for i, (k, v) in enumerate(R["charges"], start=1)] + [[k, "", v] for k, v in totals]
        ch_tbl = Table(charges_rows, colWidths=[12*mm, 118*mm, 52*mm])
        n_items = len(charges_rows) - len(totals)
        extra = [("SPAN", (0, i), (1, i)) for i in range(n_items, len(charges_rows))] + [("ALIGN", (0, 0), (0, n_items - 1), "CENTER"), ("ALIGN", (0, n_items), (1, -1), "RIGHT"), ("ALIGN", (2, 0), (2, -1), "RIGHT"), ("FONTNAME", (0, n_items), (-1, -1), _FB)]
    ch_tbl.setStyle(TableStyle(extra + [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), WHITE), ("FONTNAME", (0, 0), (-1, 0), _FB), ("FONTNAME", (0, 1), (-1, n_items - 1), _F), ("TEXTCOLOR", (0, 1), (-1, -2), TEXT), ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                                         ("GRID", (0, 0), (-1, -1), 0.5, NAVY), ("ROWBACKGROUNDS", (0, 1), (-1, -2), [WHITE, LBLUE]), ("BACKGROUND", (0, -1), (-1, -1), GOLD), ("FONTNAME", (0, -1), (-1, -1), _FB), ("TEXTCOLOR", (0, -1), (-1, -1), colors.black), ("FONTSIZE", (0, -1), (-1, -1), 11.5),
                                         ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6)]))
    words_tbl = Table([[Paragraph(f"<font color='#062750'><b>Amount in words:</b></font> {R['amount_in_words']}", val)]], colWidths=[182*mm])
    words_tbl.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, NAVY), ("BACKGROUND", (0, 0), (-1, -1), LBLUE), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))

    # ---------- PAYMENT ----------
    pay_status_lbl = {"paid": "PAID", "partially_paid": "PARTIALLY PAID", "unpaid": "UNPAID"}.get(bill.get("payment_status"), "UNPAID")
    pay_colour = {"PAID": "#15803d", "PARTIALLY PAID": "#b45309"}.get(pay_status_lbl, "#b91c1c")
    pay_tbl = section_table("PAYMENT DETAILS", [
        ("Amount Received", inr(bill.get("amount_received")), "Payment Date", bill.get("payment_date")),
        ("Payment Mode", bill.get("payment_mode"), "Transaction / UTR / Cheque No.", bill.get("transaction_ref")),
        ("Balance Due", inr(bill.get("balance_due")), "Payment Status", f"<font color='{pay_colour}'><b>{pay_status_lbl}</b></font>"),
    ])

    # ---------- BANK (rounded gold box, QR right) ----------
    bank_tbl = None
    if R["bank"] or bill.get("qr_data_url"):
        body = Paragraph("<br/>".join(f"<font color='#062750'><b>{k}:</b></font> {v}" for k, v in R["bank"]) or "—", val)
        qr_cell = Paragraph("", small_g)
        qr_bytes = _bill_image_bytes_sync(bill.get("qr_data_url") or "")
        if qr_bytes:
            try:
                qr_cell = Table([[_RLImage(io.BytesIO(qr_bytes), width=30*mm, height=30*mm, kind="proportional")], [Paragraph("<font color='#062750'><b>Scan to pay via UPI</b></font>", ParagraphStyle("qrl", parent=small_g, alignment=TA_CENTER))]])
                qr_cell.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("BOX", (0, 0), (-1, -1), 0.8, DGOLD), ("BACKGROUND", (0, 0), (-1, -1), WHITE)]))
            except Exception:  # noqa: BLE001
                qr_cell = Paragraph("", small_g)
        bank_tbl = Table([[Paragraph("<b>COMPANY BANK / PAYMENT DETAILS</b>", sect), ""], [body, qr_cell]], colWidths=[138*mm, 44*mm])
        bank_tbl.setStyle(TableStyle([("SPAN", (0, 0), (1, 0)), ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("BACKGROUND", (0, 1), (-1, 1), LBLUE), ("ROUNDEDCORNERS", [6, 6, 6, 6]), ("BOX", (0, 0), (-1, -1), 1.2, DGOLD), ("VALIGN", (0, 1), (-1, 1), "MIDDLE"),
                                      ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))

    # ---------- RERA ----------
    rera_tbl = Table([[Paragraph(f"<font color='#062750'><b>MahaRERA Reg. No.:</b></font> {company.get('rera_number') or '—'}    |    <font color='#062750'><b>Project RERA No.:</b></font> {bill.get('project_rera') or '—'}    |    <font color='#062750'><b>Builder RERA No.:</b></font> {bill.get('builder_rera') or '—'}", val)]], colWidths=[182*mm])
    rera_tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), WHITE), ("BOX", (0, 0), (-1, -1), 0.6, NAVY), ("LINEBELOW", (0, 0), (-1, -1), 2, GOLD), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 0), (-1, -1), 10)]))

    def text_block(title, text):
        t = Table([[Paragraph(f"<b>{title}</b>", sect)], [Paragraph(text, term)]], colWidths=[182*mm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), NAVY), ("LINEBELOW", (0, 0), (0, 0), 1.2, GOLD), ("BACKGROUND", (0, 1), (0, 1), WHITE), ("BOX", (0, 0), (-1, -1), 0.6, NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
        return t

    terms_lines = [ln.strip() for ln in (bill.get("terms") or "").split("\n") if ln.strip()]
    terms_tbl = text_block("TERMS &amp; CONDITIONS", "<br/>".join(f"<font color='#D4A017'><b>»</b></font>  {x}" for x in terms_lines) or "—")

    # ---------- SIGNATURE ----------
    _stamp = _bill_image_bytes_sync(company.get("stamp_url") or "")
    _sign = _bill_image_bytes_sync(company.get("signature_url") or "")
    stamp_cell = Table([[_RLImage(io.BytesIO(_stamp), width=26*mm, height=26*mm, kind="proportional")], [Paragraph("<b>Company Stamp</b>", small_g)]]) if _stamp else Paragraph("<b>Company Stamp</b><br/><br/><br/>", small_g)
    sign_img = Table([[_RLImage(io.BytesIO(_sign), width=34*mm, height=14*mm, kind="proportional")]]) if _sign else Paragraph("<br/><br/>", small_g)
    signatory = (company.get("signatory_name") or bill.get("signatory_name") or "")
    sig_tbl = Table([[Paragraph("<b>Customer Signature</b><br/><br/><br/>___________________<br/>" + (bill.get("customer_name") or ""), small_g), stamp_cell,
                      Table([[Paragraph("<font color='#062750'><b>Authorised Signatory</b></font>", small_g)], [sign_img], [Paragraph("___________________<br/>" + (f"{signatory}<br/>" if signatory else "") + "For " + (company.get("company_name") or "PROPERTY HUB"), small_g)]])]], colWidths=[60.6*mm, 60.6*mm, 60.6*mm])
    sig_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("ALIGN", (1, 0), (1, 0), "CENTER"), ("TOPPADDING", (0, 0), (-1, -1), 14), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))

    elements = [hdr, Spacer(1, 6), meta, Spacer(1, 6)]
    for t in (cust_tbl, build_tbl, prop_tbl, txn_tbl):
        if t is not None:
            elements += [t, Spacer(1, 6)]
    elements += [Spacer(1, 2), ch_tbl, Spacer(1, 4), words_tbl, Spacer(1, 8)]
    if pay_tbl is not None:
        elements += [pay_tbl, Spacer(1, 6)]
    if bank_tbl is not None:
        elements += [bank_tbl, Spacer(1, 6)]
    elements += [rera_tbl, Spacer(1, 8)]
    if bill.get("remarks"):
        elements += [text_block("NOTES", str(bill.get("remarks")).replace("\n", "<br/>")), Spacer(1, 6)]
    elements += [terms_tbl, Spacer(1, 10), sig_tbl]
    doc.build(elements, onFirstPage=_decor, onLaterPages=_decor)
    stream.seek(0)
    return stream.getvalue()


@api.get("/bills/{bid}/pdf")
async def download_bill_pdf(bid: str, user: dict = Depends(require_role(*BILL_ROLES_VIEW))):
    try:
        d = await db.bills.find_one({"_id": ObjectId(bid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not d:
        raise HTTPException(404, "Not found")
    await _bill_require(user, "download")
    await _bill_prefetch_images(d, {})
    pdf = _generate_bill_pdf(d, _bill_company_for_output(d))
    filename = f"Sale_Invoice_{(d.get('bill_no') or bid).replace('/', '-')}.pdf"
    return StreamingResponse(iter([pdf]), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@api.post("/bills/preview-pdf")
async def preview_bill_pdf(payload: BillIn, user: dict = Depends(require_role(*BILL_ROLES_EDIT))):
    body = payload.model_dump()
    body["company"] = _bill_clean_company(body.get("company")) or await _default_company_snapshot()
    body["bank"] = _bill_clean_bank(body.get("bank")) if body.get("bank") is not None else await _default_bank_snapshot()
    if body.get("signatory_name"):
        body["company"]["signatory_name"] = body["signatory_name"]
    body = _bill_items_compute(body)
    body = _bill_apply_qr(body, None)
    await _bill_prefetch_images(body, {})
    if not body.get("bill_no"):
        body["bill_no"] = "PH/SALE/XXXX/DRAFT"
    company = await _get_company_profile()
    pdf = _generate_bill_pdf(body, company)
    return StreamingResponse(iter([pdf]), media_type="application/pdf",
                             headers={"Content-Disposition": 'inline; filename="bill_preview.pdf"'})


class BillShareIn(BaseModel):
    kind: Literal["bill_pdf"] = "bill_pdf"


@api.post("/bills/{bid}/share")
async def share_bill(bid: str, payload: BillShareIn, request: Request,
                     user: dict = Depends(require_role(*BILL_ROLES_EDIT))):
    try:
        d = await db.bills.find_one({"_id": ObjectId(bid)})
    except Exception:
        raise HTTPException(404, "Not found")
    if not d:
        raise HTTPException(404, "Not found")
    company = d.get("company") or await _get_company_profile()
    await _bill_prefetch_images(d, company)
    data = _generate_bill_pdf(d, company)
    hint = f"bill_{(d.get('bill_no') or bid).replace('/', '_')}"
    stored = await _store_shared_file(data=data, kind="quotation_pdf", filename_hint=hint, user=user)
    base = _public_base_url(request)
    return {
        "share_url": f"{base}/api/legal/shared/{stored['token']}",
        "token": stored["token"],
        "filename": stored["filename"],
        "expires_at": stored["expires_at"].isoformat(),
    }



# ============================================================
# DYNAMIC WEBSITE MODULES (Branches, Flats, Services, Documents, Site Content)
# All admin routes RBAC gated; public read endpoints open.
# ============================================================

WEBSITE_ROLES_EDIT = ("super_admin", "admin", "senior_manager", "manager")

# ---- Utility: strip Mongo _id and normalise ----
def _wdoc(d: dict) -> dict:
    if not d:
        return d
    d["id"] = str(d.pop("_id"))
    return d


def _parse_object_id(v: str):
    try:
        return ObjectId(v)
    except Exception:
        raise HTTPException(400, "Invalid id")


# ---------- BRANCHES / OFFICES ----------
class BranchIn(BaseModel):
    name: str
    branch_code: Optional[str] = ""
    address_line1: Optional[str] = ""
    address_line2: Optional[str] = ""
    city: Optional[str] = ""
    state: Optional[str] = ""
    pincode: Optional[str] = ""
    phone: OptionalMobile = ""
    email: Optional[str] = ""
    map_link: Optional[str] = ""
    manager_name: Optional[str] = ""
    is_head_office: Optional[bool] = False
    is_active: Optional[bool] = True
    display_order: Optional[int] = 0


@api.get("/website/branches")
async def list_branches(active_only: bool = False, user: dict = Depends(get_current_user)):
    q = {"is_active": True} if active_only else {}
    cur = db.website_branches.find(q).sort([("display_order", 1), ("created_at", -1)])
    return [_wdoc(d) async for d in cur]


@api.get("/website/branches/{bid}")
async def get_branch(bid: str, user: dict = Depends(get_current_user)):
    d = await db.website_branches.find_one({"_id": _parse_object_id(bid)})
    if not d:
        raise HTTPException(404, "Not found")
    return _wdoc(d)


@api.post("/website/branches")
async def create_branch(p: BranchIn, user: dict = Depends(require_role(*WEBSITE_ROLES_EDIT))):
    doc = p.model_dump()
    doc["created_at"] = now_iso()
    doc["updated_at"] = now_iso()
    doc["created_by"] = user.get("name") or user.get("email")
    r = await db.website_branches.insert_one(doc)
    return _wdoc(await db.website_branches.find_one({"_id": r.inserted_id}))


@api.patch("/website/branches/{bid}")
async def update_branch(bid: str, p: BranchIn, user: dict = Depends(require_role(*WEBSITE_ROLES_EDIT))):
    oid = _parse_object_id(bid)
    doc = p.model_dump()
    doc["updated_at"] = now_iso()
    r = await db.website_branches.update_one({"_id": oid}, {"$set": doc})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return _wdoc(await db.website_branches.find_one({"_id": oid}))


@api.delete("/website/branches/{bid}")
async def delete_branch(bid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    await db.website_branches.delete_one({"_id": _parse_object_id(bid)})
    return {"ok": True}


# ---------- FLATS (new module, base64 images) ----------
FLAT_STATUSES = ("available", "sold", "reserved", "coming_soon")


class FlatIn(BaseModel):
    title: str
    subtitle: Optional[str] = ""
    project_name: Optional[str] = ""
    builder_name: Optional[str] = ""
    location: Optional[str] = ""
    city: Optional[str] = ""
    address: Optional[str] = ""
    map_link: Optional[str] = ""
    price: Optional[float] = 0
    price_label: Optional[str] = ""  # e.g. "Starting at" / "All-inclusive"
    bhk: Optional[str] = ""  # "2 BHK"
    carpet_area: Optional[float] = 0
    built_up_area: Optional[float] = 0
    floor: Optional[str] = ""
    facing: Optional[str] = ""
    furnishing: Optional[str] = ""  # unfurnished / semi / full
    listing_type: Optional[str] = "sale"  # sale/rent
    status: Optional[str] = "available"
    rera_number: Optional[str] = ""
    possession: Optional[str] = ""
    description: Optional[str] = ""
    amenities: Optional[List[str]] = []
    highlights: Optional[List[str]] = []
    images: Optional[List[str]] = []  # base64 data URIs
    is_featured: Optional[bool] = False
    is_active: Optional[bool] = True
    display_order: Optional[int] = 0


MAX_FLAT_IMAGE_BYTES = 1_400_000  # ~1 MB raw ≈ 1.36 MB base64
MAX_FLAT_IMAGES = 12


def _validate_flat_images(images: Optional[List[str]]):
    if not images:
        return []
    if len(images) > MAX_FLAT_IMAGES:
        raise HTTPException(400, f"Maximum {MAX_FLAT_IMAGES} images allowed per flat")
    for idx, im in enumerate(images):
        if not isinstance(im, str) or not im.strip():
            raise HTTPException(400, f"Image {idx+1} invalid")
        if len(im) > MAX_FLAT_IMAGE_BYTES:
            raise HTTPException(400, f"Image {idx+1} exceeds 1 MB limit")
    return images


@api.get("/website/flats")
async def list_flats(
    featured: Optional[bool] = None,
    status: Optional[str] = None,
    listing_type: Optional[str] = None,
    active_only: bool = False,
    limit: int = 100,
    user: dict = Depends(get_current_user),
):
    q: dict = {}
    if active_only:
        q["is_active"] = True
    if featured is not None:
        q["is_featured"] = featured
    if status:
        q["status"] = status
    if listing_type:
        q["listing_type"] = listing_type
    cur = db.website_flats.find(q).sort([("is_featured", -1), ("display_order", 1), ("created_at", -1)]).limit(max(1, min(200, limit)))
    return [_wdoc(d) async for d in cur]


@api.get("/website/flats/{fid}")
async def get_flat(fid: str, user: dict = Depends(get_current_user)):
    d = await db.website_flats.find_one({"_id": _parse_object_id(fid)})
    if not d:
        raise HTTPException(404, "Not found")
    return _wdoc(d)


@api.post("/website/flats")
async def create_flat(p: FlatIn, user: dict = Depends(require_role(*WEBSITE_ROLES_EDIT, "sales_executive"))):
    if p.status and p.status not in FLAT_STATUSES:
        raise HTTPException(400, f"status must be one of {FLAT_STATUSES}")
    _validate_flat_images(p.images)
    doc = p.model_dump()
    doc["created_at"] = now_iso()
    doc["updated_at"] = now_iso()
    doc["created_by"] = user.get("name") or user.get("email")
    r = await db.website_flats.insert_one(doc)
    return _wdoc(await db.website_flats.find_one({"_id": r.inserted_id}))


@api.patch("/website/flats/{fid}")
async def update_flat(fid: str, p: FlatIn, user: dict = Depends(require_role(*WEBSITE_ROLES_EDIT, "sales_executive"))):
    if p.status and p.status not in FLAT_STATUSES:
        raise HTTPException(400, f"status must be one of {FLAT_STATUSES}")
    _validate_flat_images(p.images)
    oid = _parse_object_id(fid)
    doc = p.model_dump()
    doc["updated_at"] = now_iso()
    r = await db.website_flats.update_one({"_id": oid}, {"$set": doc})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return _wdoc(await db.website_flats.find_one({"_id": oid}))


@api.delete("/website/flats/{fid}")
async def delete_flat(fid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    await db.website_flats.delete_one({"_id": _parse_object_id(fid)})
    return {"ok": True}


# ---------- SERVICES ----------
class ServiceIn(BaseModel):
    title: str
    short_description: Optional[str] = ""
    long_description: Optional[str] = ""
    icon: Optional[str] = ""  # lucide icon name (frontend maps)
    category: Optional[str] = ""  # e.g. Legal, Loan, Advisory
    price_note: Optional[str] = ""
    is_active: Optional[bool] = True
    display_order: Optional[int] = 0


@api.get("/website/services")
async def list_services(active_only: bool = False, category: Optional[str] = None, user: dict = Depends(get_current_user)):
    q: dict = {}
    if active_only:
        q["is_active"] = True
    if category:
        q["category"] = category
    cur = db.website_services.find(q).sort([("display_order", 1), ("created_at", -1)])
    return [_wdoc(d) async for d in cur]


@api.post("/website/services")
async def create_service(p: ServiceIn, user: dict = Depends(require_role(*WEBSITE_ROLES_EDIT))):
    doc = p.model_dump()
    doc["created_at"] = now_iso()
    doc["updated_at"] = now_iso()
    r = await db.website_services.insert_one(doc)
    return _wdoc(await db.website_services.find_one({"_id": r.inserted_id}))


@api.patch("/website/services/{sid}")
async def update_service(sid: str, p: ServiceIn, user: dict = Depends(require_role(*WEBSITE_ROLES_EDIT))):
    oid = _parse_object_id(sid)
    doc = p.model_dump()
    doc["updated_at"] = now_iso()
    r = await db.website_services.update_one({"_id": oid}, {"$set": doc})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return _wdoc(await db.website_services.find_one({"_id": oid}))


@api.delete("/website/services/{sid}")
async def delete_service(sid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    await db.website_services.delete_one({"_id": _parse_object_id(sid)})
    return {"ok": True}


# ---------- REQUIRED DOCUMENTS ----------
class RequiredDocIn(BaseModel):
    title: str
    description: Optional[str] = ""
    category: Optional[str] = ""  # Home Loan / Registration / KYC / Agreement etc.
    items: Optional[List[str]] = []  # checklist items
    is_active: Optional[bool] = True
    display_order: Optional[int] = 0


@api.get("/website/documents")
async def list_documents(active_only: bool = False, category: Optional[str] = None, user: dict = Depends(get_current_user)):
    q: dict = {}
    if active_only:
        q["is_active"] = True
    if category:
        q["category"] = category
    cur = db.website_documents.find(q).sort([("display_order", 1), ("created_at", -1)])
    return [_wdoc(d) async for d in cur]


@api.post("/website/documents")
async def create_document(p: RequiredDocIn, user: dict = Depends(require_role(*WEBSITE_ROLES_EDIT, "legal", "document_executive"))):
    doc = p.model_dump()
    doc["created_at"] = now_iso()
    doc["updated_at"] = now_iso()
    r = await db.website_documents.insert_one(doc)
    return _wdoc(await db.website_documents.find_one({"_id": r.inserted_id}))


@api.patch("/website/documents/{did}")
async def update_document(did: str, p: RequiredDocIn, user: dict = Depends(require_role(*WEBSITE_ROLES_EDIT, "legal", "document_executive"))):
    oid = _parse_object_id(did)
    doc = p.model_dump()
    doc["updated_at"] = now_iso()
    r = await db.website_documents.update_one({"_id": oid}, {"$set": doc})
    if r.matched_count == 0:
        raise HTTPException(404, "Not found")
    return _wdoc(await db.website_documents.find_one({"_id": oid}))


@api.delete("/website/documents/{did}")
async def delete_document(did: str, user: dict = Depends(require_role("super_admin", "admin"))):
    await db.website_documents.delete_one({"_id": _parse_object_id(did)})
    return {"ok": True}


# ---------- SITE CONTENT (hero, about, contact strip, socials) ----------
DEFAULT_SITE_CONTENT = {
    "hero_eyebrow": "Est. 2012 · India's Trusted Property Advisor",
    "hero_title_line1": "Where addresses",
    "hero_title_line2": "become signatures.",
    "hero_subtitle": "A boutique brokerage curating the finest homes, commercial spaces and land parcels — matched with an end-to-end concierge for buyers, sellers and investors.",
    "hero_image_url": "https://images.unsplash.com/photo-1534655610770-dd69616f05ff?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA1OTV8MHwxfHNlYXJjaHwzfHxsdXh1cnklMjBoaWdocmlzZSUyMGFwYXJ0bWVudCUyMGJ1aWxkaW5nJTIwZXh0ZXJpb3J8ZW58MHx8fHwxNzgxODU2NzQ4fDA&ixlib=rb-4.1.0&q=85",
    "stats": [
        {"value": "1.2k+", "label": "Homes Sold"},
        {"value": "₹8,400 Cr", "label": "Transactions"},
        {"value": "12", "label": "Branches"},
        {"value": "96%", "label": "Client Retention"},
    ],
    "about_title": "A single, seamless bridge between you and your next address.",
    "about_body": "Property Hub Group is a boutique real-estate advisory built on integrity, curation and end-to-end service. From first enquiry to registration, we stay.",
    "featured_title": "Featured Signatures",
    "featured_subtitle": "A curated collection of homes we're proud to represent.",
    "services_title": "Our Services",
    "services_subtitle": "Every step of the property journey — handled.",
    "branches_title": "Visit a Branch",
    "branches_subtitle": "Walk in, we're happy to help.",
    "documents_title": "Documents You'll Need",
    "documents_subtitle": "A quick reference for common property transactions.",
    "cta_title": "List your property with the advisors India's most discerning owners trust.",
    "cta_body": "Get a valuation report, marketing plan and buyer shortlist within 48 hours — with zero listing fees.",
    "contact_phone": "",
    "contact_email": "",
    "contact_address": "",
    "whatsapp_number": "",
    "instagram_url": "",
    "facebook_url": "",
    "youtube_url": "",
    "linkedin_url": "",
}


class SiteContentIn(BaseModel):
    hero_eyebrow: Optional[str] = None
    hero_title_line1: Optional[str] = None
    hero_title_line2: Optional[str] = None
    hero_subtitle: Optional[str] = None
    hero_image_url: Optional[str] = None
    stats: Optional[List[dict]] = None
    about_title: Optional[str] = None
    about_body: Optional[str] = None
    featured_title: Optional[str] = None
    featured_subtitle: Optional[str] = None
    services_title: Optional[str] = None
    services_subtitle: Optional[str] = None
    branches_title: Optional[str] = None
    branches_subtitle: Optional[str] = None
    documents_title: Optional[str] = None
    documents_subtitle: Optional[str] = None
    cta_title: Optional[str] = None
    cta_body: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    contact_address: Optional[str] = None
    whatsapp_number: Optional[str] = None
    instagram_url: Optional[str] = None
    facebook_url: Optional[str] = None
    youtube_url: Optional[str] = None
    linkedin_url: Optional[str] = None


async def _get_site_content() -> dict:
    doc = await db.settings.find_one({"_id": "site_content"}) or {}
    out = {**DEFAULT_SITE_CONTENT}
    for k, v in (doc or {}).items():
        if k in ("_id", "updated_at", "updated_by"):
            continue
        if v is not None:
            out[k] = v
    return out


@api.get("/settings/site")
async def get_site_content_endpoint(user: dict = Depends(get_current_user)):
    return await _get_site_content()


@api.patch("/settings/site")
async def update_site_content(p: SiteContentIn, user: dict = Depends(require_role(*WEBSITE_ROLES_EDIT))):
    payload = {k: v for k, v in p.model_dump().items() if v is not None}
    if not payload:
        return await _get_site_content()
    payload["updated_at"] = now_iso()
    payload["updated_by"] = user.get("name") or user.get("email")
    await db.settings.update_one({"_id": "site_content"}, {"$set": payload}, upsert=True)
    return await _get_site_content()


# ---------- PUBLIC (unauthenticated) endpoints for the website ----------
@api.get("/public/site")
async def public_site_content():
    return await _get_site_content()


@api.get("/public/branches")
async def public_branches():
    cur = db.website_branches.find({"is_active": True}).sort([("display_order", 1), ("created_at", -1)])
    return [_wdoc(d) async for d in cur]


@api.get("/public/services")
async def public_services():
    cur = db.website_services.find({"is_active": True}).sort([("display_order", 1), ("created_at", -1)])
    return [_wdoc(d) async for d in cur]


@api.get("/public/documents")
async def public_documents():
    cur = db.website_documents.find({"is_active": True}).sort([("display_order", 1), ("created_at", -1)])
    return [_wdoc(d) async for d in cur]


@api.get("/public/flats")
async def public_flats(featured: Optional[bool] = None, listing_type: Optional[str] = None, limit: int = 24):
    q: dict = {"is_active": True}
    if featured is not None:
        q["is_featured"] = featured
    if listing_type:
        q["listing_type"] = listing_type
    cur = db.website_flats.find(q).sort([("is_featured", -1), ("display_order", 1), ("created_at", -1)]).limit(max(1, min(60, limit)))
    return [_wdoc(d) async for d in cur]


@api.get("/public/flats/{fid}")
async def public_flat_detail(fid: str):
    d = await db.website_flats.find_one({"_id": _parse_object_id(fid), "is_active": True})
    if not d:
        raise HTTPException(404, "Not found")
    return _wdoc(d)


# ---------- Property Listings (public-website inventory; separate from legacy /properties) ----------
from starlette.concurrency import run_in_threadpool
from fastapi.responses import Response as _RawResponse
import uuid as _uuid

LISTING_TYPES = ["flat", "shop", "bungalow", "plot", "office", "other"]
LISTING_PURPOSES = ["sale", "rent"]
LISTING_STATUSES = ["draft", "published", "unpublished", "archived"]
LISTING_FURNISHING = ["unfurnished", "semi_furnished", "fully_furnished"]
LISTING_POSSESSION = ["ready_to_move", "under_construction", "new_launch"]
_LISTING_IMG_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
_LISTING_MAX_IMG = 8 * 1024 * 1024


class ListingIn(BaseModel):
    title: str
    property_type: Literal["flat", "shop", "bungalow", "plot", "office", "other"] = "flat"
    purpose: Literal["sale", "rent"] = "sale"
    project_name: Optional[str] = ""
    builder_name: Optional[str] = ""
    address: Optional[str] = ""
    location: Optional[str] = ""       # area / locality
    city: Optional[str] = ""
    carpet_area: Optional[float] = None  # sq ft
    configuration: Optional[str] = ""  # e.g. 2 BHK
    floor: Optional[str] = ""
    total_floors: Optional[str] = ""
    furnishing: Optional[str] = ""  # unfurnished|semi_furnished|fully_furnished
    parking: Optional[str] = ""
    possession_status: Optional[str] = ""  # ready_to_move|under_construction|new_launch
    description: Optional[str] = ""
    amenities: List[str] = []
    photos: List[str] = []
    video_link: Optional[str] = ""
    price: float = 0                    # asking price (sale) or monthly rent (rent)
    maintenance_charges: Optional[float] = None
    rera_number: Optional[str] = ""
    featured: bool = False


class ListingStatusIn(BaseModel):
    status: Literal["draft", "published", "unpublished", "archived"]


async def _listing_caps(user: dict) -> dict:
    return {
        "can_view": await _has_perm(user, "listings", "view"),
        "can_create": await _has_perm(user, "listings", "create"),
        "can_edit": await _has_perm(user, "listings", "edit"),      # edit + publish/unpublish
        "can_archive": await _has_perm(user, "listings", "delete"),  # archive + hard delete (super_admin only for delete)
    }


async def _next_listing_code() -> str:
    c = await db.counters.find_one_and_update({"_id": "listing_code"}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
    return f"PH-L-{(c or {}).get('seq', 1):04d}"


def _listing_oid(lid: str) -> ObjectId:
    try:
        return ObjectId(lid)
    except Exception:
        raise HTTPException(404, "Not found")


def _listing_public(d: dict) -> dict:
    """Strip internal fields for the public website."""
    out = doc_to_out(dict(d))
    for k in ("created_by", "created_by_name", "updated_by", "updated_by_name", "history"):
        out.pop(k, None)
    return out


@api.get("/listings/meta")
async def listings_meta(user: dict = Depends(get_current_user)):
    caps = await _listing_caps(user)
    cities = await db.listings.distinct("city")
    return {**caps, "me": {"id": user["id"], "role": user["role"]}, "property_types": LISTING_TYPES, "purposes": LISTING_PURPOSES,
            "statuses": LISTING_STATUSES, "furnishing": LISTING_FURNISHING, "possession": LISTING_POSSESSION,
            "cities": sorted([c for c in cities if c])}


@api.post("/listings/upload")
async def listings_upload(request: Request, file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    caps = await _listing_caps(user)
    if not (caps["can_create"] or caps["can_edit"]):
        raise HTTPException(403, "Forbidden")
    ctype = (file.content_type or "").lower()
    if ctype not in _LISTING_IMG_TYPES:
        raise HTTPException(400, "Only JPG, PNG or WEBP images are allowed")
    data = await file.read()
    if len(data) > _LISTING_MAX_IMG:
        raise HTTPException(400, "Image must be under 8 MB")
    token = _uuid.uuid4().hex
    path = f"{_STORAGE_APP}/listings/{token}{_LISTING_IMG_TYPES[ctype]}"
    result = await run_in_threadpool(_put_object, path, data, ctype)
    await db.listing_media.insert_one({"token": token, "storage_path": result["path"], "content_type": ctype,
                                       "size": len(data), "uploaded_by": user["id"], "created_at": now_iso()})
    return {"url": f"{_public_base_url(request)}/api/listings/media/{token}", "token": token, "size": len(data)}


@api.get("/listings/media/{token}")
async def listings_media(token: str):
    m = await db.listing_media.find_one({"token": token})
    if not m:
        raise HTTPException(404, "Not found")
    content, ctype = await run_in_threadpool(_get_object, m["storage_path"])
    return _RawResponse(content=content, media_type=m.get("content_type") or ctype,
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})


@api.get("/listings")
async def list_listings(
    q: Optional[str] = None,
    status: Optional[str] = None,
    purpose: Optional[str] = None,
    property_type: Optional[str] = None,
    city: Optional[str] = None,
    sort: Literal["updated_at", "created_at", "price", "title"] = "updated_at",
    order: Literal["asc", "desc"] = "desc",
    user: dict = Depends(get_current_user),
):
    caps = await _listing_caps(user)
    if not caps["can_view"]:
        raise HTTPException(403, "Forbidden")
    query: dict = {}
    if status and status != "all":
        query["status"] = status
    if purpose and purpose != "all":
        query["purpose"] = purpose
    if property_type and property_type != "all":
        query["property_type"] = property_type
    if city:
        query["city"] = {"$regex": re.escape(city), "$options": "i"}
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        query["$or"] = [{"title": rx}, {"project_name": rx}, {"builder_name": rx}, {"location": rx}, {"city": rx}, {"address": rx}, {"listing_code": rx}]
    docs = await db.listings.find(query).sort(sort, 1 if order == "asc" else -1).limit(1000).to_list(1000)
    all_status = await db.listings.aggregate([{"$group": {"_id": "$status", "n": {"$sum": 1}}}]).to_list(10)
    counts = {s: 0 for s in LISTING_STATUSES}
    for r in all_status:
        if r["_id"] in counts:
            counts[r["_id"]] = r["n"]
    counts["all"] = sum(counts.values())
    return {"items": [doc_to_out(d) for d in docs], "counts": counts}


@api.get("/listings/{lid}")
async def get_listing(lid: str, user: dict = Depends(get_current_user)):
    caps = await _listing_caps(user)
    if not caps["can_view"]:
        raise HTTPException(403, "Forbidden")
    d = await db.listings.find_one({"_id": _listing_oid(lid)})
    if not d:
        raise HTTPException(404, "Not found")
    return doc_to_out(d)


def _listing_clean(payload: ListingIn) -> dict:
    doc = payload.model_dump()
    doc["title"] = payload.title.strip()
    doc["amenities"] = [a.strip() for a in payload.amenities if a and a.strip()]
    doc["photos"] = [p for p in payload.photos if p]
    doc["price"] = float(payload.price or 0)
    return doc


@api.post("/listings")
async def create_listing(payload: ListingIn, publish: bool = False, user: dict = Depends(get_current_user)):
    caps = await _listing_caps(user)
    if not caps["can_create"]:
        raise HTTPException(403, "Forbidden")
    if publish and not caps["can_edit"]:
        raise HTTPException(403, "You can save drafts but not publish")
    if not payload.title.strip():
        raise HTTPException(400, "Title required")
    if publish and payload.price <= 0:
        raise HTTPException(400, "Price / rent must be greater than 0 to publish")
    doc = _listing_clean(payload)
    doc.update({"listing_code": await _next_listing_code(), "status": "published" if publish else "draft",
                "created_at": now_iso(), "updated_at": now_iso(), "created_by": user["id"], "created_by_name": user.get("name", ""),
                "published_at": now_iso() if publish else None})
    res = await db.listings.insert_one(doc)
    return doc_to_out({**doc, "_id": res.inserted_id})


@api.put("/listings/{lid}")
async def update_listing(lid: str, payload: ListingIn, publish: Optional[bool] = None, user: dict = Depends(get_current_user)):
    caps = await _listing_caps(user)
    d = await db.listings.find_one({"_id": _listing_oid(lid)})
    if not d:
        raise HTTPException(404, "Not found")
    if not (caps["can_edit"] or (caps["can_create"] and d.get("created_by") == user["id"] and d.get("status") == "draft")):
        raise HTTPException(403, "Forbidden")
    if publish and not caps["can_edit"]:
        raise HTTPException(403, "You can save drafts but not publish")
    if not payload.title.strip():
        raise HTTPException(400, "Title required")
    update = _listing_clean(payload)
    update.update({"updated_at": now_iso(), "updated_by": user["id"], "updated_by_name": user.get("name", "")})
    if publish is True:
        if payload.price <= 0:
            raise HTTPException(400, "Price / rent must be greater than 0 to publish")
        update["status"] = "published"
        update["published_at"] = d.get("published_at") or now_iso()
    elif publish is False and d.get("status") == "published":
        update["status"] = "unpublished"
    await db.listings.update_one({"_id": d["_id"]}, {"$set": update})
    return doc_to_out(await db.listings.find_one({"_id": d["_id"]}))


@api.patch("/listings/{lid}/status")
async def set_listing_status(lid: str, payload: ListingStatusIn, user: dict = Depends(get_current_user)):
    caps = await _listing_caps(user)
    d = await db.listings.find_one({"_id": _listing_oid(lid)})
    if not d:
        raise HTTPException(404, "Not found")
    if payload.status == "archived" and not caps["can_archive"]:
        raise HTTPException(403, "Only authorised staff can archive listings")
    if payload.status != "archived" and not caps["can_edit"]:
        raise HTTPException(403, "Forbidden")
    if payload.status == "published" and float(d.get("price") or 0) <= 0:
        raise HTTPException(400, "Set a price / rent before publishing")
    update = {"status": payload.status, "updated_at": now_iso(), "updated_by": user["id"], "updated_by_name": user.get("name", "")}
    if payload.status == "published":
        update["published_at"] = d.get("published_at") or now_iso()
    await db.listings.update_one({"_id": d["_id"]}, {"$set": update})
    return doc_to_out(await db.listings.find_one({"_id": d["_id"]}))


@api.delete("/listings/{lid}")
async def delete_listing(lid: str, user: dict = Depends(require_role("super_admin"))):
    r = await db.listings.delete_one({"_id": _listing_oid(lid)})
    if r.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@api.get("/public/listings")
async def public_listings(
    q: Optional[str] = None,
    purpose: Optional[str] = None,
    property_type: Optional[str] = None,
    configuration: Optional[str] = None,   # 1rk | 1bhk | 2bhk | 3bhk | 4bhk (4+)
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    sort: Literal["newest", "price_asc", "price_desc"] = "newest",
    limit: int = Query(24, le=60),
    skip: int = 0,
):
    query: dict = {"status": "published"}
    if purpose in LISTING_PURPOSES:
        query["purpose"] = purpose
    if property_type and property_type in LISTING_TYPES:
        query["property_type"] = property_type
    if configuration and configuration != "all":
        m = re.match(r"^(\d)\s*(rk|bhk)$", configuration.strip().lower())
        if m:
            n, kind = m.groups()
            num = r"([4-9]|\d{2})" if (kind == "bhk" and n == "4") else n
            query["configuration"] = {"$regex": rf"^\s*{num}\s*\.?\d*\s*{kind}\b", "$options": "i"}
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"location": rx}, {"city": rx}, {"address": rx}, {"project_name": rx}, {"title": rx}]
    price_q: dict = {}
    if min_price is not None:
        price_q["$gte"] = min_price
    if max_price is not None:
        price_q["$lte"] = max_price
    if price_q:
        query["price"] = price_q
    sort_spec = {"newest": [("featured", -1), ("published_at", -1)], "price_asc": [("price", 1)], "price_desc": [("price", -1)]}[sort]
    total = await db.listings.count_documents(query)
    docs = await db.listings.find(query).sort(sort_spec).skip(skip).limit(limit).to_list(limit)
    cities = await db.listings.distinct("city", {"status": "published"})
    return {"total": total, "items": [_listing_public(d) for d in docs], "cities": sorted([c for c in cities if c])}


@api.get("/public/listings/{lid}")
async def public_listing_detail(lid: str):
    d = await db.listings.find_one({"_id": _listing_oid(lid), "status": "published"})
    if not d:
        raise HTTPException(404, "Not found")
    similar = await db.listings.find({"status": "published", "_id": {"$ne": d["_id"]}, "purpose": d.get("purpose"),
                                      "$or": [{"city": d.get("city")}, {"property_type": d.get("property_type")}]}).sort("published_at", -1).limit(3).to_list(3)
    return {**_listing_public(d), "similar": [_listing_public(s) for s in similar]}


async def _homepage_featured_listings(limit: int = 6) -> list:
    """Published listings for the homepage: featured first, then latest. Shaped like the legacy FlatCard."""
    docs = await db.listings.find({"status": "published"}).sort([("featured", -1), ("published_at", -1)]).limit(limit).to_list(limit)
    out = []
    for d in docs:
        out.append({
            "id": str(d["_id"]), "title": d.get("title"), "images": d.get("photos") or [], "listing_type": d.get("purpose"),
            "location": d.get("location"), "city": d.get("city"), "bhk": d.get("configuration"), "carpet_area": d.get("carpet_area"),
            "price": d.get("price"), "is_featured": bool(d.get("featured")), "status": "available", "property_type": d.get("property_type"),
        })
    return out



# =====================================================================
# DATA CENTRE — Super Admin Excel export / import for every module
# =====================================================================
def _dx_dstr(v) -> str:
    """Normalise any stored date value to YYYY-MM-DD for period filtering."""
    if isinstance(v, datetime):
        return v.date().isoformat()
    return str(v)[:10] if v else ""


def _dx_cell(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, list):
        return ", ".join(str(x) for x in v if not isinstance(x, (dict, list)))
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, datetime):
        return v.astimezone(IST).strftime("%d-%m-%Y %H:%M")
    if isinstance(v, ObjectId):
        return str(v)
    return v


# Each spec: label, collection, date_field, unique (match keys for upsert), fields [(Header, key)],
# types {key: num|bool|list|date}, importable, ref (lead/staff resolvers), defaults, filter
DX_SPECS: dict = {
    "properties": {"label": "Properties (Legacy)", "collection": "properties", "date_field": "created_at", "unique": ["title"],
        "fields": [("Title", "title"), ("Property type", "property_type"), ("Listing type", "listing_type"), ("Price", "price"), ("Area sqft", "area_sqft"), ("Bedrooms", "bedrooms"), ("Bathrooms", "bathrooms"), ("Address", "address"), ("City", "city"), ("State", "state"), ("Pincode", "pincode"), ("Amenities", "amenities"), ("Nearby", "nearby"), ("Status", "status"), ("Featured", "featured"), ("Owner name", "owner_name"), ("Owner mobile", "owner_mobile"), ("Sourcing manager", "sourcing_manager_name"), ("Sourcing manager mobile", "sourcing_manager_mobile"), ("Description", "description"), ("Created", "created_at")],
        "types": {"price": "num", "area_sqft": "num", "bedrooms": "int", "bathrooms": "int", "amenities": "list", "nearby": "list", "featured": "bool"}, "filter": {"deleted_at": {"$exists": False}}, "readonly": ["created_at"]},
    "listings": {"label": "Website Listings", "collection": "listings", "date_field": "created_at", "unique": ["listing_code"],
        "fields": [("Listing code", "listing_code"), ("Title", "title"), ("Property type", "property_type"), ("Purpose", "purpose"), ("Project", "project_name"), ("Builder", "builder_name"), ("Address", "address"), ("Location", "location"), ("City", "city"), ("Carpet area", "carpet_area"), ("Configuration", "configuration"), ("Floor", "floor"), ("Total floors", "total_floors"), ("Furnishing", "furnishing"), ("Parking", "parking"), ("Possession", "possession_status"), ("Price", "price"), ("Maintenance", "maintenance_charges"), ("RERA no", "rera_number"), ("Amenities", "amenities"), ("Video link", "video_link"), ("Featured", "featured"), ("Status", "status"), ("Description", "description"), ("Created", "created_at"), ("Created by", "created_by_name")],
        "types": {"carpet_area": "num", "price": "num", "maintenance_charges": "num", "amenities": "list", "featured": "bool"}, "readonly": ["created_at", "created_by_name"], "defaults": {"status": "draft", "photos": [], "related": ""}},
    "leads": {"label": "Leads", "collection": "leads", "date_field": "created_at", "unique": ["lead_code", "phone"],
        "fields": [("Lead code", "lead_code"), ("Name", "name"), ("Phone", "phone"), ("Email", "email"), ("Source", "source"), ("Stage", "stage"), ("Temperature", "temperature"), ("Interest", "interest"), ("Deal type", "deal_type"), ("Property nature", "property_nature"), ("Property type", "property_type"), ("City", "city"), ("Budget min", "budget_min"), ("Budget max", "budget_max"), ("Assigned to", "assigned_to_name"), ("Follow-up date", "follow_up_date"), ("DOB", "dob"), ("Anniversary", "anniversary_date"), ("Notes", "notes"), ("Created", "created_at")],
        "types": {"budget_min": "num", "budget_max": "num"}, "filter": {"deleted_at": {"$exists": False}}, "ref": {"assigned_to_name": "staff"}, "readonly": ["created_at"], "defaults": {"stage": "new", "source": "manual"}},
    "follow_ups": {"label": "Follow-ups", "collection": "follow_ups", "date_field": "follow_up_date", "unique": [],
        "fields": [("Lead code", "lead_code"), ("Customer", "lead_name"), ("Phone", "phone"), ("Stage", "stage"), ("Assigned to", "assigned_to_name"), ("Follow-up date", "follow_up_date"), ("Time", "follow_up_time"), ("Priority", "priority"), ("Type", "type"), ("Conversation", "conversation"), ("Next action", "next_action"), ("Next follow-up date", "next_follow_up_date"), ("Next time", "next_follow_up_time"), ("Status", "status"), ("Created by", "created_by_name"), ("Completed at", "completed_at"), ("Completed by", "completed_by_name")],
        "types": {}, "ref": {"lead_code": "lead", "assigned_to_name": "staff"}, "readonly": ["lead_name", "created_by_name", "completed_at", "completed_by_name"], "defaults": {"status": "pending", "priority": "Medium", "type": "Phone Call", "schema_v": 2, "history": []}},
    "site_visits": {"label": "Site Visits", "collection": "site_visits", "date_field": "visit_date", "unique": [],
        "fields": [("Lead code", "lead_code"), ("Lead", "lead_name"), ("Visit date", "visit_date"), ("Time", "visit_time"), ("Property address", "property_address"), ("Maps URL", "google_maps_url"), ("Status", "status"), ("Notes", "notes"), ("Created by", "created_by_name"), ("Created", "created_at")],
        "types": {}, "ref": {"lead_code": "lead"}, "readonly": ["lead_name", "created_by_name", "created_at"], "defaults": {"status": "scheduled"}},
    "meetings": {"label": "Meetings", "collection": "meetings", "date_field": "meeting_date", "unique": ["title+meeting_date"],
        "fields": [("Title", "title"), ("Date", "meeting_date"), ("Time", "meeting_time"), ("Duration (min)", "duration_min"), ("Location", "location"), ("Online link", "online_link"), ("Participants", "participants_names"), ("Agenda", "agenda"), ("Notes", "notes"), ("Status", "status"), ("Created by", "created_by_name")],
        "types": {"duration_min": "int", "participants_names": "list"}, "readonly": ["created_by_name"], "defaults": {"status": "scheduled", "participants": []}},
    "customers": {"label": "Customers", "collection": "customers", "date_field": "created_at", "unique": ["phone", "email"],
        "fields": [("Name", "name"), ("Phone", "phone"), ("Email", "email"), ("Customer type", "customer_type"), ("Address", "address"), ("City", "city"), ("Notes", "notes"), ("Created", "created_at")],
        "types": {}, "filter": {"deleted_at": {"$exists": False}}, "readonly": ["created_at"], "defaults": {"customer_type": "buyer"}},
    "staff": {"label": "Staff", "collection": "staff", "date_field": "joining_date", "unique": ["email", "phone"],
        "fields": [("Name", "name"), ("Email", "email"), ("Phone", "phone"), ("Role", "role"), ("Designation", "designation"), ("Department", "department"), ("Branch", "branch"), ("Salary", "salary"), ("Joining date", "joining_date"), ("Status", "status"), ("Created", "created_at")],
        "types": {"salary": "num"}, "readonly": ["created_at"], "defaults": {"status": "active"}},
    "attendance": {"label": "Attendance", "collection": "attendance", "date_field": "date", "unique": ["staff_name+date"],
        "fields": [("Staff", "staff_name"), ("Date", "date"), ("Status", "status"), ("Reason", "reason"), ("Marked by", "marked_by_name"), ("Marked at", "created_at")],
        "types": {}, "ref": {"staff_name": "staff"}, "readonly": ["marked_by_name", "created_at"], "defaults": {"status": "present"}},
    "leaves": {"label": "Leaves", "collection": "leave_requests", "date_field": "start_date", "unique": ["user_name+start_date"],
        "fields": [("Staff", "user_name"), ("Start date", "start_date"), ("End date", "end_date"), ("Type", "type"), ("Reason", "reason"), ("Status", "status"), ("Review note", "review_note"), ("Reviewed by", "reviewed_by_name"), ("Applied", "created_at")],
        "types": {}, "ref": {"user_name": "staff"}, "readonly": ["reviewed_by_name", "created_at"], "defaults": {"status": "pending", "type": "casual"}},
    "agreements": {"label": "Legal · Agreements", "collection": "agreements", "date_field": "created_at", "unique": ["agreement_no"],
        "fields": [("Agreement no", "agreement_no"), ("Type", "agreement_type"), ("First party", "party_first_name"), ("First party mobile", "party_first_mobile"), ("First party PAN", "party_first_pan"), ("Second party", "party_second_name"), ("Second party mobile", "party_second_mobile"), ("Second party PAN", "party_second_pan"), ("Property address", "property_address"), ("Property type", "property_type"), ("Area sqft", "property_area_sqft"), ("Consideration", "consideration"), ("Token amount", "token_amount"), ("Security deposit", "security_deposit"), ("Duration (months)", "duration_months"), ("Agreement date", "agreement_date"), ("Possession date", "possession_date"), ("Place", "place"), ("Workflow status", "workflow_status"), ("Agreement value", "agreement_value"), ("Stamp duty", "stamp_duty"), ("Registration fee", "regn_fee"), ("Created", "created_at"), ("Created by", "created_by_name")],
        "types": {"property_area_sqft": "num", "consideration": "num", "token_amount": "num", "security_deposit": "num", "duration_months": "int", "agreement_value": "num", "stamp_duty": "num", "regn_fee": "num"}, "readonly": ["created_at", "created_by_name"], "defaults": {"workflow_status": "draft"}},
    "quotations": {"label": "Legal · Quotations", "collection": "quotations", "date_field": "created_at", "unique": ["quotation_no"],
        "fields": [("Quotation no", "quotation_no"), ("Type", "agreement_type"), ("Client", "party_first_name"), ("Client mobile", "party_first_mobile"), ("Second party", "party_second_name"), ("Property address", "property_address"), ("Agreement value", "agreement_value"), ("Government value", "government_value"), ("Stamp duty", "stamp_duty"), ("Registration fee", "regn_fee"), ("DHC", "dhc"), ("Society transfer", "society_trf_set"), ("Other service charges", "other_service_chg"), ("Quotation total", "quotation_total"), ("Status", "status"), ("Created", "created_at"), ("Created by", "created_by_name")],
        "types": {"agreement_value": "num", "government_value": "num", "stamp_duty": "num", "regn_fee": "num", "dhc": "num", "society_trf_set": "num", "other_service_chg": "num", "quotation_total": "num"}, "readonly": ["created_at", "created_by_name"], "defaults": {"status": "draft"}},
    "bills": {"label": "Sale Bills", "collection": "bills", "date_field": "bill_date", "unique": ["bill_no"],
        "fields": [("Bill no", "bill_no"), ("Bill date", "bill_date"), ("Customer", "customer_name"), ("Customer mobile", "customer_mobile"), ("Customer email", "customer_email"), ("Customer PAN", "customer_pan"), ("Joint purchaser", "joint_purchaser_name"), ("Builder", "builder_name"), ("Builder company", "builder_company"), ("Project", "project_name"), ("Wing", "building_wing"), ("Flat no", "flat_number"), ("Floor", "floor"), ("Flat type", "flat_type"), ("Carpet area", "carpet_area"), ("Property address", "property_address"), ("Booking date", "sale_booking_date"), ("Agreement date", "agreement_date"), ("Agreement value", "total_agreement_value"), ("Booking amount", "booking_amount"), ("Down payment", "down_payment"), ("Loan amount", "loan_amount"), ("Bank", "bank_name"), ("Brokerage %", "brokerage_pct"), ("Brokerage amount", "brokerage_amount"), ("Documentation charges", "documentation_charges"), ("Other charges", "other_charges"), ("Discount", "discount"), ("GST", "tax_gst"), ("Final payable", "final_payable"), ("Amount received", "amount_received"), ("Balance due", "balance_due"), ("Payment date", "payment_date"), ("Payment mode", "payment_mode"), ("Transaction ref", "transaction_ref"), ("Payment status", "payment_status"), ("Remarks", "remarks"), ("Created by", "created_by_name")],
        "types": {k: "num" for k in ("carpet_area", "total_agreement_value", "booking_amount", "down_payment", "loan_amount", "brokerage_pct", "brokerage_amount", "documentation_charges", "other_charges", "discount", "tax_gst", "final_payable", "amount_received", "balance_due")}, "readonly": ["created_by_name"], "defaults": {"payment_status": "pending"}},
    "web_branches": {"label": "Website · Branches", "collection": "website_branches", "date_field": "created_at", "unique": ["branch_code", "name"],
        "fields": [("Name", "name"), ("Branch code", "branch_code"), ("Address line 1", "address_line1"), ("Address line 2", "address_line2"), ("City", "city"), ("State", "state"), ("Pincode", "pincode"), ("Phone", "phone"), ("Email", "email"), ("Map link", "map_link"), ("Manager", "manager_name"), ("Head office", "is_head_office"), ("Active", "is_active"), ("Display order", "display_order")],
        "types": {"is_head_office": "bool", "is_active": "bool", "display_order": "int"}, "defaults": {"is_active": True, "display_order": 0}},
    "web_flats": {"label": "Website · Flats (photos excluded)", "collection": "website_flats", "date_field": "created_at", "unique": ["title+project_name"],
        "fields": [("Title", "title"), ("Subtitle", "subtitle"), ("Project", "project_name"), ("Builder", "builder_name"), ("Location", "location"), ("City", "city"), ("Address", "address"), ("Map link", "map_link"), ("Price", "price"), ("Price label", "price_label"), ("BHK", "bhk"), ("Carpet area", "carpet_area"), ("Built-up area", "built_up_area"), ("Floor", "floor"), ("Facing", "facing"), ("Furnishing", "furnishing"), ("Listing type", "listing_type"), ("Status", "status"), ("RERA no", "rera_number"), ("Possession", "possession"), ("Amenities", "amenities"), ("Highlights", "highlights"), ("Featured", "is_featured"), ("Active", "is_active"), ("Display order", "display_order"), ("Description", "description")],
        "types": {"price": "num", "carpet_area": "num", "built_up_area": "num", "amenities": "list", "highlights": "list", "is_featured": "bool", "is_active": "bool", "display_order": "int"}, "defaults": {"is_active": True, "images": [], "display_order": 0, "listing_type": "sale", "status": "available"}},
    "web_services": {"label": "Website · Services", "collection": "website_services", "date_field": "created_at", "unique": ["title"],
        "fields": [("Title", "title"), ("Short description", "short_description"), ("Long description", "long_description"), ("Icon", "icon"), ("Category", "category"), ("Price note", "price_note"), ("Active", "is_active"), ("Display order", "display_order")],
        "types": {"is_active": "bool", "display_order": "int"}, "defaults": {"is_active": True, "display_order": 0}},
    "web_documents": {"label": "Website · Required Documents", "collection": "website_documents", "date_field": "created_at", "unique": ["title"],
        "fields": [("Title", "title"), ("Description", "description"), ("Category", "category"), ("Items", "items"), ("Active", "is_active"), ("Display order", "display_order")],
        "types": {"items": "list", "is_active": "bool", "display_order": "int"}, "defaults": {"is_active": True, "display_order": 0}},
}
# Page groups → sheets. "reports" is export-only (computed).
DX_GROUPS: dict = {
    "properties": ["properties"], "listings": ["listings"], "leads": ["leads"], "follow_ups": ["follow_ups"], "site_visits": ["site_visits"],
    "meetings": ["meetings"], "customers": ["customers"], "staff": ["staff"], "attendance": ["attendance"], "leaves": ["leaves"],
    "legal": ["agreements", "quotations"], "bills": ["bills"], "website": ["web_branches", "web_flats", "web_services", "web_documents"], "reports": [],
}
DX_GROUP_LABELS = {"properties": "Properties", "listings": "Website Listings", "leads": "Leads", "follow_ups": "Follow-ups", "site_visits": "Site Visits", "meetings": "Meetings",
                   "customers": "Customers", "staff": "Staff", "attendance": "Attendance", "leaves": "Leaves", "legal": "Legal (Agreements + Quotations)", "bills": "Sale Bills",
                   "website": "Website (Branches, Flats, Services, Documents)", "reports": "Reports (export only)"}


def _dx_period(period: str, date_from: Optional[str], date_to: Optional[str]) -> tuple:
    today = _ist_now().date()
    if period == "month":
        return today.replace(day=1).isoformat(), today.isoformat()
    if period == "quarter":
        return today.replace(month=3 * ((today.month - 1) // 3) + 1, day=1).isoformat(), today.isoformat()
    if period == "year":
        return today.replace(month=1, day=1).isoformat(), today.isoformat()
    if period == "all":
        return "", ""
    if not (date_from and date_to):
        raise HTTPException(400, "date_from and date_to are required for a custom range")
    return date_from, date_to


async def _dx_fetch(spec: dict, start: str, end: str) -> list:
    docs = await db[spec["collection"]].find(spec.get("filter") or {}).limit(50000).to_list(50000)
    if start:
        docs = [d for d in docs if start <= _dx_dstr(d.get(spec["date_field"])) <= end]
    docs.sort(key=lambda d: _dx_dstr(d.get(spec["date_field"])), reverse=True)
    return docs


def _dx_write_sheet(ws, spec: dict, docs: list):
    from openpyxl.styles import Font, PatternFill
    headers = ["ID"] + [h for h, _ in spec["fields"]]
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0F4C81")
    for d in docs:
        ws.append([str(d["_id"])] + [_dx_cell(d.get(k)) for _, k in spec["fields"]])
    ws.column_dimensions["A"].width = 26
    for i, (h, _) in enumerate(spec["fields"], start=2):
        col = ws.cell(row=1, column=i).column_letter
        ws.column_dimensions[col].width = min(48, max(12, len(h) + 4))
    ws.freeze_panes = "B2"


async def _dx_reports_sheets(wb, start: str, end: str):
    from openpyxl.styles import Font, PatternFill
    def hdr(ws):
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0F4C81")
    leads = await _dx_fetch(DX_SPECS["leads"], start, end)
    ws = wb.active; ws.title = "Leads by stage"; ws.append(["Stage", "Leads"]); hdr(ws)
    for k, v in JOURNEY_LABEL.items():
        ws.append([v, sum(1 for l in leads if l.get("stage") == k)])
    ws2 = wb.create_sheet("Leads by source"); ws2.append(["Source", "Leads"]); hdr(ws2)
    src: dict = {}
    for l in leads:
        src[l.get("source") or "—"] = src.get(l.get("source") or "—", 0) + 1
    for k, v in sorted(src.items(), key=lambda x: -x[1]):
        ws2.append([k, v])
    fus = await _dx_fetch(DX_SPECS["follow_ups"], start, end)
    visits = await _dx_fetch(DX_SPECS["site_visits"], start, end)
    ws3 = wb.create_sheet("Staff performance"); ws3.append(["Staff", "Leads assigned", "Leads converted (Key handover)", "Lost", "Follow-ups", "Follow-ups completed", "Site visits"]); hdr(ws3)
    staff: dict = {}
    for l in leads:
        s = staff.setdefault(l.get("assigned_to_name") or "Unassigned", [0, 0, 0, 0, 0, 0])
        s[0] += 1; s[1] += l.get("stage") == "key_handover"; s[2] += l.get("stage") == "lost"
    for f in fus:
        s = staff.setdefault(f.get("assigned_to_name") or "Unassigned", [0, 0, 0, 0, 0, 0]); s[3] += 1; s[4] += f.get("status") == "completed"
    for v in visits:
        s = staff.setdefault(v.get("created_by_name") or "Unassigned", [0, 0, 0, 0, 0, 0]); s[5] += 1
    for name, s in sorted(staff.items()):
        ws3.append([name, *s])
    bills = await _dx_fetch(DX_SPECS["bills"], start, end)
    ws4 = wb.create_sheet("Billing summary"); ws4.append(["Bills", "Total agreement value", "Brokerage", "Final payable", "Received", "Balance due"]); hdr(ws4)
    ws4.append([len(bills)] + [round(sum(float(b.get(k) or 0) for b in bills), 2) for k in ("total_agreement_value", "brokerage_amount", "final_payable", "amount_received", "balance_due")])
    ws5 = wb.create_sheet("Attendance summary"); ws5.append(["Staff", "Present", "Late", "Absent"]); hdr(ws5)
    att: dict = {}
    for a in await _dx_fetch(DX_SPECS["attendance"], start, end):
        s = att.setdefault(a.get("staff_name") or "—", [0, 0, 0]); i = {"present": 0, "late": 1, "absent": 2}.get(a.get("status"), 0); s[i] += 1
    for name, s in sorted(att.items()):
        ws5.append([name, *s])


@api.get("/data/modules")
async def dx_modules(user: dict = Depends(require_role("super_admin"))):
    return {"modules": [{"key": k, "label": DX_GROUP_LABELS[k], "sheets": [DX_SPECS[s]["label"] for s in v], "importable": bool(v)} for k, v in DX_GROUPS.items()]}


@api.get("/data/export.xlsx")
async def dx_export(module: str, period: Literal["month", "quarter", "year", "custom", "all"] = "month",
                    date_from: Optional[str] = None, date_to: Optional[str] = None, user: dict = Depends(require_role("super_admin"))):
    from openpyxl import Workbook
    if module not in DX_GROUPS:
        raise HTTPException(404, "Unknown module")
    start, end = _dx_period(period, date_from, date_to)
    wb = Workbook()
    if module == "reports":
        await _dx_reports_sheets(wb, start, end)
    else:
        first = True
        for key in DX_GROUPS[module]:
            spec = DX_SPECS[key]
            ws = wb.active if first else wb.create_sheet()
            ws.title = spec["label"].split("·")[-1].strip()[:31]
            first = False
            _dx_write_sheet(ws, spec, await _dx_fetch(spec, start, end))
    stream = io.BytesIO(); wb.save(stream); stream.seek(0)
    fname = f"{module}_{period}{('_' + start + '_' + end) if start else ''}.xlsx"
    return StreamingResponse(stream, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


def _dx_cast(v, t: str):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None if t in ("num", "int") else ([] if t == "list" else ("" if t != "bool" else False))
    if t == "num":
        try:
            return float(str(v).replace(",", "").replace("₹", "").strip())
        except ValueError:
            return None
    if t == "int":
        try:
            return int(float(str(v).replace(",", "").strip()))
        except ValueError:
            return None
    if t == "bool":
        return str(v).strip().lower() in ("yes", "true", "1", "y")
    if t == "list":
        return [x.strip() for x in str(v).split(",") if x.strip()]
    if isinstance(v, datetime):
        return v.date().isoformat()
    s = str(v).strip()
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return s


async def _dx_import_sheet(spec: dict, rows: list, user: dict) -> dict:
    header = [str(h or "").strip().lower() for h in rows[0]]
    key_by_header = {h.lower(): k for h, k in spec["fields"]}
    cols = [(i, key_by_header[h]) for i, h in enumerate(header) if h in key_by_header]
    id_idx = header.index("id") if "id" in header else None
    if not cols:
        return {"created": 0, "updated": 0, "errors": [f"{spec['label']}: no recognised columns"]}
    readonly = set(spec.get("readonly") or [])
    types = spec.get("types") or {}
    refs = spec.get("ref") or {}
    staff_map = {}
    if "staff" in refs.values():
        async for u in db.users.find({"role": {"$nin": ["customer"]}}, {"name": 1, "email": 1}):
            staff_map[(u.get("name") or "").lower()] = (str(u["_id"]), u.get("name") or u.get("email", ""))
        async for s in db.staff.find({}, {"name": 1}):
            staff_map.setdefault((s.get("name") or "").lower(), (str(s["_id"]), s.get("name", "")))
    coll = db[spec["collection"]]
    created = updated = 0
    errors: list = []
    for rn, r in enumerate(rows[1:], start=2):
        if not any(str(c).strip() for c in r if c is not None):
            continue
        doc: dict = {}
        for i, k in cols:
            if k in readonly or i >= len(r):
                continue
            doc[k] = _dx_cast(r[i], types.get(k, "str"))
        # reference resolution
        for k, kind in refs.items():
            val = (doc.get(k) or "").strip() if isinstance(doc.get(k), str) else doc.get(k)
            if kind == "staff" and val:
                hit = staff_map.get(str(val).lower())
                if not hit:
                    errors.append(f"Row {rn}: staff '{val}' not found"); doc = None; break
                if k == "assigned_to_name":
                    doc["assigned_to"], doc["assigned_to_name"] = hit
                elif k == "staff_name":
                    doc["staff_id"], doc["staff_name"] = hit
                elif k == "user_name":
                    doc["user_id"], doc["user_name"] = hit
            elif kind == "lead" and val:
                digits = re.sub(r"\D", "", str(val))
                ors = [{"lead_code": str(val).strip()}]
                if len(digits) >= 10:
                    ors.append({"phone": {"$regex": digits[-10:] + "$"}})
                lead = await db.leads.find_one({"$or": ors, "deleted_at": {"$exists": False}})
                if not lead:
                    errors.append(f"Row {rn}: lead '{val}' not found"); doc = None; break
                doc.update({"lead_id": str(lead["_id"]), "lead_code": lead.get("lead_code", ""), "lead_name": lead.get("name", ""), "phone": doc.get("phone") or lead.get("phone", "")})
        if doc is None:
            continue
        # match existing: ID column → unique keys
        existing = None
        if id_idx is not None and id_idx < len(r) and r[id_idx]:
            try:
                existing = await coll.find_one({"_id": ObjectId(str(r[id_idx]).strip())})
            except Exception:
                existing = None
        if not existing:
            for uk in spec.get("unique") or []:
                parts = uk.split("+")
                if all(doc.get(p) not in (None, "", []) for p in parts):
                    existing = await coll.find_one({**{p: doc[p] for p in parts}, "deleted_at": {"$exists": False}})
                    if existing:
                        break
        doc = {k: v for k, v in doc.items() if not (v is None and k in types)}
        if existing:
            await coll.update_one({"_id": existing["_id"]}, {"$set": {**doc, "updated_at": now_iso(), "updated_by_name": user.get("name", "")}})
            updated += 1
        else:
            new_doc = {**(spec.get("defaults") or {}), **doc, "created_at": now_iso(), "created_by": user["id"], "created_by_name": user.get("name", ""), "imported": True}
            if spec["collection"] == "leads" and not new_doc.get("lead_code"):
                new_doc["lead_code"] = await _next_lead_code()
            if spec["collection"] == "listings" and not new_doc.get("listing_code"):
                new_doc["listing_code"] = await _next_listing_code()
            if spec["collection"] == "follow_ups":
                new_doc["history"] = [_hist(user, "created", "Imported from Excel")]
            await coll.insert_one(new_doc)
            created += 1
    return {"created": created, "updated": updated, "errors": errors}


@api.post("/data/import")
async def dx_import(module: str, file: UploadFile = File(...), user: dict = Depends(require_role("super_admin"))):
    from openpyxl import load_workbook
    if module not in DX_GROUPS or not DX_GROUPS[module]:
        raise HTTPException(400, "This module does not support import")
    raw = await file.read()
    sheets: dict = {}
    if (file.filename or "").lower().endswith(".csv"):
        sheets["__csv__"] = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    else:
        try:
            wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        except Exception:
            raise HTTPException(400, "Could not read file — upload .xlsx or .csv")
        for ws in wb.worksheets:
            sheets[ws.title] = [list(r) for r in ws.iter_rows(values_only=True)]
    results = []
    keys = DX_GROUPS[module]
    for title, rows in sheets.items():
        if not rows or len(rows) < 2:
            continue
        spec_key = keys[0]
        if len(keys) > 1:
            match = [k for k in keys if DX_SPECS[k]["label"].split("·")[-1].strip()[:31].lower() == title.strip().lower()]
            if not match:
                results.append({"sheet": title, "created": 0, "updated": 0, "errors": [f"Sheet '{title}' skipped — name it one of: " + ", ".join(DX_SPECS[k]["label"].split("·")[-1].strip() for k in keys)]}); continue
            spec_key = match[0]
        res = await _dx_import_sheet(DX_SPECS[spec_key], rows, user)
        results.append({"sheet": DX_SPECS[spec_key]["label"], **res})
    return {"ok": True, "created": sum(r["created"] for r in results), "updated": sum(r["updated"] for r in results),
            "errors": [e for r in results for e in r["errors"]][:100], "error_count": sum(len(r["errors"]) for r in results), "sheets": results}


# =====================================================================
# STAFF GOALS — targets vs CRM activity (calls, follow-ups, site visits, bookings), IST periods
# =====================================================================
GOAL_METRICS = ["calls", "follow_ups", "site_visits", "bookings"]
GOAL_METRIC_LABEL = {"calls": "Calls", "follow_ups": "Completed Follow-ups", "site_visits": "Completed Site Visits", "bookings": "Confirmed Bookings"}
GOAL_PERIODS = ["daily", "weekly", "monthly", "yearly"]
GOAL_ADMIN_ROLES = ("super_admin", "admin")


class GoalIn(BaseModel):
    staff_ids: List[str]
    period: Literal["daily", "weekly", "monthly", "yearly"]
    targets: dict                    # {calls, follow_ups, site_visits, bookings}
    start_date: str
    end_date: Optional[str] = ""
    note: Optional[str] = ""


def _goal_is_admin(user: dict) -> bool:
    return user["role"] in GOAL_ADMIN_ROLES


def _goal_targets(t: dict) -> dict:
    out = {}
    for m in GOAL_METRICS:
        try:
            out[m] = max(0, int(float(t.get(m) or 0)))
        except (TypeError, ValueError):
            out[m] = 0
    return out


def _ist_dt(v) -> Optional[datetime]:
    """Any stored timestamp/date → aware IST datetime."""
    if not v:
        return None
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).astimezone(IST)
    s = str(v)
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(IST)
    except ValueError:
        pass
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").replace(tzinfo=IST)
    except ValueError:
        return None


def _period_range(period: str, anchor: Optional[str] = None) -> tuple:
    """(start_date, end_date) ISO strings in IST for the period containing anchor (default today)."""
    d = _ist_now().date() if not anchor else datetime.strptime(anchor[:10], "%Y-%m-%d").date()
    if period == "daily":
        return d.isoformat(), d.isoformat()
    if period == "weekly":
        st = d - timedelta(days=d.weekday())
        return st.isoformat(), (st + timedelta(days=6)).isoformat()
    if period == "monthly":
        st = d.replace(day=1)
        nxt = (st.replace(year=st.year + 1, month=1) if st.month == 12 else st.replace(month=st.month + 1))
        return st.isoformat(), (nxt - timedelta(days=1)).isoformat()
    return d.replace(month=1, day=1).isoformat(), d.replace(month=12, day=31).isoformat()


async def _goal_activity(staff_ids: list, start: str, end: str, detail: bool = False) -> dict:
    """Actuals per staff between IST dates (inclusive). Returns {sid: {metric: count | [records]}}."""
    ids = set(staff_ids)
    res = {sid: {m: [] for m in GOAL_METRICS} for sid in ids}

    def in_range(v):
        dt = _ist_dt(v)
        return dt is not None and start <= dt.date().isoformat() <= end

    def add(sid, m, rec):
        if sid in res:
            res[sid][m].append(rec)

    async for c in db.call_logs.find({"created_by": {"$in": list(ids)}}):
        when = c.get("call_date") or c.get("created_at")
        if in_range(when):
            add(c["created_by"], "calls", {"id": str(c["_id"]), "when": when, "title": c.get("entity_name") or c.get("notes", "")[:60], "sub": c.get("outcome", ""), "link": f"/admin/leads/{c.get('entity_id')}" if c.get("entity_type") == "lead" else "/admin/customers"})
    async for f in db.follow_ups.find({"status": "completed", "completed_by": {"$in": list(ids)}}):
        if in_range(f.get("completed_at")):
            add(f["completed_by"], "follow_ups", {"id": str(f["_id"]), "when": f.get("completed_at"), "title": f.get("lead_name", ""), "sub": JOURNEY_LABEL.get(f.get("stage"), f.get("stage", "")), "link": f"/admin/leads/{f.get('lead_id')}"})
    async for v in db.site_visits.find({"status": "completed"}):
        who = v.get("completed_by") or v.get("created_by")
        when = v.get("completed_at") or v.get("visit_date")
        if who in ids and in_range(when):
            add(who, "site_visits", {"id": str(v["_id"]), "when": when, "title": v.get("lead_name", ""), "sub": v.get("property_address", ""), "link": f"/admin/leads/{v.get('lead_id')}"})
    async for l in db.leads.find({"deleted_at": {"$exists": False}, "journey_history.to": "booking"}, {"name": 1, "lead_code": 1, "journey_history": 1}):
        first = next((h for h in (l.get("journey_history") or []) if h.get("to") == "booking"), None)   # count a lead's booking once
        if first and first.get("by") in ids and in_range(first.get("at")):
            add(first["by"], "bookings", {"id": str(l["_id"]), "when": first.get("at"), "title": l.get("name", ""), "sub": l.get("lead_code", ""), "link": f"/admin/leads/{l['_id']}"})
    if detail:
        for sid in res:
            for m in GOAL_METRICS:
                res[sid][m].sort(key=lambda r: str(r.get("when") or ""), reverse=True)
        return res
    return {sid: {m: len(v[m]) for m in GOAL_METRICS} for sid, v in res.items()}


async def _goal_for(sid: str, period: str, on_date: str) -> Optional[dict]:
    """Active goal (latest start) for staff/period covering on_date."""
    q = {"staff_id": sid, "period": period, "start_date": {"$lte": on_date}, "$or": [{"end_date": ""}, {"end_date": None}, {"end_date": {"$gte": on_date}}]}
    return await db.goals.find_one(q, sort=[("start_date", -1), ("updated_at", -1)])


def _goal_row(metric: str, target: int, achieved: int) -> dict:
    diff = achieved - target
    return {"metric": metric, "label": GOAL_METRIC_LABEL[metric], "target": target, "achieved": achieved,
            "remaining": max(0, -diff), "above": max(0, diff), "diff": diff,
            "pct": round(achieved * 100 / target, 1) if target else (100.0 if achieved else 0.0),
            "status_label": ("on target" if diff == 0 else f"{diff} above target" if diff > 0 else f"{-diff} below target") if target else "no target set"}


async def _goal_staff_pool() -> list:
    users = await db.users.find({"role": {"$nin": ["customer"]}, "active": {"$ne": False}}, {"name": 1, "email": 1, "role": 1}).to_list(1000)
    return sorted([{"id": str(u["_id"]), "name": u.get("name") or u.get("email", ""), "role": u.get("role", "")} for u in users], key=lambda x: x["name"].lower())


@api.get("/goals/meta")
async def goals_meta(user: dict = Depends(get_current_user)):
    return {"is_admin": _goal_is_admin(user), "me": {"id": user["id"], "name": user.get("name", ""), "role": user["role"]},
            "staff": await _goal_staff_pool() if _goal_is_admin(user) else [{"id": user["id"], "name": user.get("name", ""), "role": user["role"]}],
            "metrics": [{"key": m, "label": GOAL_METRIC_LABEL[m]} for m in GOAL_METRICS], "periods": GOAL_PERIODS, "today_ist": _ist_today()}


@api.get("/goals")
async def list_goals(staff_id: Optional[str] = None, period: Optional[str] = None, user: dict = Depends(get_current_user)):
    q: dict = {}
    if not _goal_is_admin(user):
        q["staff_id"] = user["id"]
    elif staff_id and staff_id != "all":
        q["staff_id"] = staff_id
    if period and period != "all":
        q["period"] = period
    docs = await db.goals.find(q).sort([("period", 1), ("start_date", -1)]).limit(2000).to_list(2000)
    return {"items": [doc_to_out(d) for d in docs]}


@api.post("/goals")
async def create_goals(p: GoalIn, user: dict = Depends(get_current_user)):
    ids = [i for i in p.staff_ids if i]
    if not ids:
        raise HTTPException(400, "Select at least one staff member")
    if not _goal_is_admin(user) and any(i != user["id"] for i in ids):
        raise HTTPException(403, "You can only set goals for yourself")
    if not p.start_date:
        raise HTTPException(400, "Start date required")
    if p.end_date and p.end_date < p.start_date:
        raise HTTPException(400, "End date must be after start date")
    pool = {s["id"]: s["name"] for s in await _goal_staff_pool()}
    targets = _goal_targets(p.targets)
    created = []
    for sid in ids:
        if sid not in pool:
            raise HTTPException(400, "Staff not found")
        doc = {"staff_id": sid, "staff_name": pool[sid], "period": p.period, "targets": targets, "start_date": p.start_date, "end_date": p.end_date or "",
               "note": (p.note or "").strip(), "created_at": now_iso(), "updated_at": now_iso(), "created_by": user["id"], "created_by_name": user.get("name", ""),
               "history": [{"at": now_iso(), "by": user["id"], "by_name": user.get("name", ""), "action": "created", "targets": targets, "start_date": p.start_date, "end_date": p.end_date or "", "note": (p.note or "").strip()}]}
        r = await db.goals.insert_one(doc)
        created.append(doc_to_out({**doc, "_id": r.inserted_id}))
    return {"ok": True, "items": created}


@api.put("/goals/{gid}")
async def update_goal(gid: str, p: GoalIn, user: dict = Depends(get_current_user)):
    d = await db.goals.find_one({"_id": _task_oid(gid)})
    if not d:
        raise HTTPException(404, "Not found")
    if not _goal_is_admin(user) and d.get("staff_id") != user["id"]:
        raise HTTPException(403, "Forbidden")
    if p.end_date and p.end_date < p.start_date:
        raise HTTPException(400, "End date must be after start date")
    targets = _goal_targets(p.targets)
    upd = {"period": p.period, "targets": targets, "start_date": p.start_date, "end_date": p.end_date or "", "note": (p.note or "").strip(), "updated_at": now_iso(), "updated_by_name": user.get("name", "")}
    hist = {"at": now_iso(), "by": user["id"], "by_name": user.get("name", ""), "action": "edited", "targets": targets, "start_date": p.start_date, "end_date": p.end_date or "", "note": upd["note"], "previous_targets": d.get("targets", {})}
    await db.goals.update_one({"_id": d["_id"]}, {"$set": upd, "$push": {"history": hist}})
    return doc_to_out(await db.goals.find_one({"_id": d["_id"]}))


@api.delete("/goals/{gid}")
async def delete_goal(gid: str, user: dict = Depends(get_current_user)):
    d = await db.goals.find_one({"_id": _task_oid(gid)})
    if not d:
        raise HTTPException(404, "Not found")
    if not _goal_is_admin(user) and d.get("staff_id") != user["id"]:
        raise HTTPException(403, "Forbidden")
    await db.goals.delete_one({"_id": d["_id"]})
    return {"ok": True}


@api.get("/goals/dashboard")
async def goals_dashboard(staff_id: Optional[str] = None, date: Optional[str] = None, user: dict = Depends(get_current_user)):
    """Target | Achieved | Remaining/Above | % for all four periods containing `date` (IST, default today)."""
    sid = staff_id if (_goal_is_admin(user) and staff_id) else user["id"]
    if not _goal_is_admin(user) and sid != user["id"]:
        raise HTTPException(403, "Forbidden")
    anchor = date or _ist_today()
    out = {"staff_id": sid, "date": anchor, "periods": {}}
    for period in GOAL_PERIODS:
        start, end = _period_range(period, anchor)
        goal = await _goal_for(sid, period, anchor)
        actual = (await _goal_activity([sid], start, end))[sid]
        targets = (goal or {}).get("targets") or {}
        out["periods"][period] = {"start": start, "end": end, "goal_id": str(goal["_id"]) if goal else None, "note": (goal or {}).get("note", ""),
                                  "has_goal": bool(goal), "rows": [_goal_row(m, int(targets.get(m) or 0), actual[m]) for m in GOAL_METRICS]}
    pool = {s["id"]: s["name"] for s in await _goal_staff_pool()}
    out["staff_name"] = pool.get(sid, "")
    return out


@api.get("/goals/records")
async def goals_records(metric: str, start: str, end: str, staff_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    """Underlying records behind an achieved number."""
    if metric not in GOAL_METRICS:
        raise HTTPException(400, "Invalid metric")
    sid = staff_id if (_goal_is_admin(user) and staff_id) else user["id"]
    if not _goal_is_admin(user) and sid != user["id"]:
        raise HTTPException(403, "Forbidden")
    detail = await _goal_activity([sid], start, end, detail=True)
    rules = {"calls": "Call logs created by the staff member, by call date (IST).",
             "follow_ups": "Follow-ups with status Completed, counted for the person who completed them, by completion date/time (IST).",
             "site_visits": "Site visits with status Completed, counted for the person who marked them complete, by completion date (IST).",
             "bookings": "Leads that first moved to the Booking stage, counted once for the staff who moved them, by that date/time (IST). Lost/cancelled leads are excluded."}
    return {"metric": metric, "label": GOAL_METRIC_LABEL[metric], "rule": rules[metric], "start": start, "end": end, "items": detail[sid][metric], "count": len(detail[sid][metric])}


@api.get("/goals/monthly")
async def goals_monthly(month: Optional[str] = None, staff_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    """Monthly comparison: selected month vs previous month, per staff + all-staff summary."""
    today = _ist_now().date()
    m = month or today.strftime("%Y-%m")
    y, mo = int(m[:4]), int(m[5:7])
    cur_start, cur_end = _period_range("monthly", f"{y:04d}-{mo:02d}-01")
    py, pm = (y - 1, 12) if mo == 1 else (y, mo - 1)
    prev_start, prev_end = _period_range("monthly", f"{py:04d}-{pm:02d}-01")
    if _goal_is_admin(user):
        staff = await _goal_staff_pool()
        if staff_id and staff_id != "all":
            staff = [s for s in staff if s["id"] == staff_id]
    else:
        staff = [{"id": user["id"], "name": user.get("name", ""), "role": user["role"]}]
    ids = [s["id"] for s in staff]
    cur_act = await _goal_activity(ids, cur_start, cur_end)
    prev_act = await _goal_activity(ids, prev_start, prev_end)

    async def monthly_target(sid, on_date):
        g = await _goal_for(sid, "monthly", on_date)
        if g:
            return {k: int((g.get("targets") or {}).get(k) or 0) for k in GOAL_METRICS}
        g = await _goal_for(sid, "daily", on_date)   # derive from daily × working days of month if no monthly goal
        if g:
            d0 = datetime.strptime(on_date[:10], "%Y-%m-%d").date(); _, last = _period_range("monthly", on_date)
            days = (datetime.strptime(last, "%Y-%m-%d").date() - d0.replace(day=1)).days + 1
            return {k: int((g.get("targets") or {}).get(k) or 0) * days for k in GOAL_METRICS}
        return {k: 0 for k in GOAL_METRICS}

    rows = []
    for s in staff:
        tgt = await monthly_target(s["id"], cur_start)
        ptgt = await monthly_target(s["id"], prev_start)
        metrics = {}
        for k in GOAL_METRICS:
            c, p = cur_act[s["id"]][k], prev_act[s["id"]][k]
            metrics[k] = {"target": tgt[k], "actual": c, "prev_target": ptgt[k], "prev_actual": p, "change": c - p,
                          "change_pct": round((c - p) * 100 / p, 1) if p else (100.0 if c else 0.0), "pct": round(c * 100 / tgt[k], 1) if tgt[k] else None}
        rows.append({"staff_id": s["id"], "staff_name": s["name"], "role": s["role"], "metrics": metrics})
    summary = {}
    for k in GOAL_METRICS:
        c = sum(r["metrics"][k]["actual"] for r in rows); p = sum(r["metrics"][k]["prev_actual"] for r in rows); t = sum(r["metrics"][k]["target"] for r in rows)
        summary[k] = {"target": t, "actual": c, "prev_actual": p, "change": c - p, "change_pct": round((c - p) * 100 / p, 1) if p else (100.0 if c else 0.0), "pct": round(c * 100 / t, 1) if t else None}
    in_progress = cur_start <= today.isoformat() <= cur_end
    return {"month": m, "prev_month": f"{py:04d}-{pm:02d}", "range": [cur_start, cur_end], "prev_range": [prev_start, prev_end],
            "in_progress": in_progress, "days_elapsed": (min(today, datetime.strptime(cur_end, "%Y-%m-%d").date()) - datetime.strptime(cur_start, "%Y-%m-%d").date()).days + 1 if in_progress else None,
            "rows": rows, "summary": summary}


@api.get("/public/homepage")
async def public_homepage():
    """Bundle endpoint powering the redesigned homepage."""
    site = await _get_site_content()

    # Published listings — featured first, then latest (up to 6). Falls back to legacy website_flats if none.
    featured = await _homepage_featured_listings(6)
    if not featured:
        feat_cur = db.website_flats.find({"is_active": True, "is_featured": True}).sort([("display_order", 1), ("created_at", -1)]).limit(6)
        featured = [_wdoc(d) async for d in feat_cur]
        seen = {f["id"] for f in featured}
        fill_cur = db.website_flats.find({"is_active": True, "status": {"$ne": "sold"}}).sort([("created_at", -1)]).limit(12)
        async for d in fill_cur:
            wd = _wdoc(d)
            if wd["id"] in seen:
                continue
            featured.append(wd)
            if len(featured) >= 6:
                break

    services_cur = db.website_services.find({"is_active": True}).sort([("display_order", 1), ("created_at", -1)]).limit(9)
    services = [_wdoc(d) async for d in services_cur]

    branches_cur = db.website_branches.find({"is_active": True}).sort([("is_head_office", -1), ("display_order", 1)]).limit(12)
    branches = [_wdoc(d) async for d in branches_cur]

    documents_cur = db.website_documents.find({"is_active": True}).sort([("display_order", 1), ("created_at", -1)]).limit(8)
    documents = [_wdoc(d) async for d in documents_cur]

    return {
        "site": site,
        "featured_flats": featured,
        "services": services,
        "branches": branches,
        "documents": documents,
    }


@app.on_event("shutdown")
async def shutdown():
    client.close()



# ==========================================================================
# DAILY AGENDA POPUP — Today / Tomorrow tasks, follow-ups & site visits (IST)
# ==========================================================================
AGENDA_ADMIN_ROLES = LEAD_ASSIGNER_ROLES  # may view team members' agendas (scoped to their reporting tree)


def _agenda_is_admin(user: dict) -> bool:
    return user["role"] in AGENDA_ADMIN_ROLES


def _agenda_bucket(date_s: str, time_s: str, status: str, done_statuses: tuple, now: datetime) -> str:
    today = now.date().isoformat()
    if status in done_statuses:
        return "completed"
    if status in ("missed", "cancelled"):
        return "missed"
    if date_s and (date_s < today or (date_s == today and (time_s or "23:59") < now.strftime("%H:%M"))):
        return "overdue"
    return "in_progress" if status == "in_progress" else "pending"


def _agenda_item(kind: str, d: dict, lead: dict, now: datetime) -> dict:
    lead = lead or {}
    if kind == "task":
        date_s, time_s = d.get("due_date") or "", d.get("due_time") or ""
        status = d.get("status", "not_started")
        bucket = _agenda_bucket(date_s, time_s, status, ("completed",), now)
        customer = d.get("related_name") if d.get("related_type") in ("lead", "customer") else (lead.get("name") or "")
        prop = d.get("related_name") if d.get("related_type") == "property" else (lead.get("interest") or lead.get("city") or "")
        return {
            "key": f"task:{d['_id']}", "kind": "task", "id": str(d["_id"]), "title": d.get("title", ""), "description": d.get("description") or d.get("title", ""),
            "customer_name": customer or "", "phone": lead.get("phone") or "", "property": prop or d.get("category") or "", "lead_id": d.get("related_id") if d.get("related_type") == "lead" else "",
            "assigned_to": d.get("assigned_to") or "", "assigned_to_name": d.get("assigned_to_name") or "", "date": date_s, "time": time_s,
            "status": status, "bucket": bucket, "priority": d.get("priority") or "", "remarks": d.get("remarks") or "", "stage": d.get("category") or "",
        }
    if kind == "follow_up":
        date_s, time_s = d.get("follow_up_date") or "", d.get("follow_up_time") or ""
        status = d.get("status", "pending")
        bucket = _agenda_bucket(date_s, time_s, status, ("completed",), now)
        return {
            "key": f"follow_up:{d['_id']}", "kind": "follow_up", "id": str(d["_id"]), "title": f"{JOURNEY_LABEL.get(d.get('stage'), 'Follow-up')} · {d.get('type') or 'Phone Call'}",
            "description": d.get("next_action") or d.get("conversation") or "Follow-up call", "customer_name": d.get("lead_name") or lead.get("name") or "",
            "phone": d.get("phone") or lead.get("phone") or "", "property": lead.get("interest") or lead.get("city") or "", "lead_id": d.get("lead_id") or "",
            "assigned_to": d.get("assigned_to") or "", "assigned_to_name": d.get("assigned_to_name") or "", "date": date_s, "time": time_s,
            "status": status, "bucket": bucket, "priority": d.get("priority") or "", "remarks": d.get("remarks") or d.get("conversation") or "", "stage": d.get("stage") or "",
        }
    date_s, time_s = d.get("visit_date") or "", d.get("visit_time") or ""
    status = d.get("status", "scheduled")
    bucket = _agenda_bucket(date_s, time_s, status, ("completed",), now)
    return {
        "key": f"site_visit:{d['_id']}", "kind": "site_visit", "id": str(d["_id"]), "title": "Site Visit", "description": d.get("notes") or f"Site visit at {d.get('property_address', '')}",
        "customer_name": lead.get("name") or "", "phone": lead.get("phone") or "", "property": d.get("property_address") or "", "lead_id": d.get("lead_id") or "",
        "assigned_to": d.get("assigned_to") or lead.get("assigned_to") or d.get("created_by") or "", "assigned_to_name": d.get("assigned_to_name") or lead.get("assigned_to_name") or d.get("created_by_name") or "",
        "date": date_s, "time": time_s, "status": status, "bucket": bucket, "priority": "", "remarks": d.get("remarks") or d.get("notes") or "", "stage": "site_visit", "maps_url": d.get("google_maps_url") or "",
    }


async def _agenda_leads(ids: set) -> dict:
    oids = []
    for i in ids:
        try:
            oids.append(ObjectId(i))
        except Exception:
            pass
    if not oids:
        return {}
    docs = await db.leads.find({"_id": {"$in": oids}}, {"name": 1, "phone": 1, "interest": 1, "city": 1, "assigned_to": 1, "assigned_to_name": 1}).to_list(len(oids))
    return {str(d["_id"]): d for d in docs}


@api.get("/daily-agenda")
async def daily_agenda(staff_id: Optional[str] = None, include_snoozed: bool = False, user: dict = Depends(get_current_user)):
    """Login popup feed: today's + tomorrow's tasks, follow-ups & site visits for me (admins: everyone, filterable)."""
    now = _ist_now()
    today = now.date().isoformat()
    tomorrow = (now.date() + timedelta(days=1)).isoformat()
    is_admin = _agenda_is_admin(user)
    tree = None if user["role"] in LEAD_ADMIN_ROLES else await _subtree_ids(user["id"])
    if is_admin and staff_id and staff_id != "all":
        who = [staff_id] if (tree is None or staff_id in tree) else []
    elif is_admin:
        who = None if tree is None else list(tree)
    else:
        who = [user["id"]]

    tq: dict = {"$or": [{"due_date": {"$in": [today, tomorrow]}}, {"status": {"$in": TASK_OPEN_STATUSES}}]}
    fq: dict = {"$or": [{"follow_up_date": {"$in": [today, tomorrow]}}, {"status": {"$in": list(FU_OPEN)}, "follow_up_date": {"$lt": today, "$ne": ""}}]}
    sq: dict = {"$or": [{"visit_date": {"$in": [today, tomorrow]}}, {"status": "scheduled", "visit_date": {"$lt": today}}]}
    if who is not None:
        tq["assigned_to"] = {"$in": who}
        fq["assigned_to"] = {"$in": who}
    tasks = await db.tasks.find(tq).limit(2000).to_list(2000)
    fus = await db.follow_ups.find(fq).limit(2000).to_list(2000)
    svs = await db.site_visits.find(sq).limit(2000).to_list(2000)

    lead_ids = {d.get("lead_id") for d in fus + svs if d.get("lead_id")} | {d.get("related_id") for d in tasks if d.get("related_type") == "lead" and d.get("related_id")}
    leads = await _agenda_leads(lead_ids)
    if who is not None:
        svs = [d for d in svs if any(x in who for x in (d.get("assigned_to"), d.get("created_by"), (leads.get(d.get("lead_id")) or {}).get("assigned_to")) if x)]

    seen, items = set(), []
    for kind, docs, lid_key in (("task", tasks, "related_id"), ("follow_up", fus, "lead_id"), ("site_visit", svs, "lead_id")):
        for d in docs:
            it = _agenda_item(kind, d, leads.get(d.get(lid_key) or ""), now)
            if it["key"] in seen:
                continue
            seen.add(it["key"])
            su = (d.get("snoozed_until") or {}).get(user["id"], "") if isinstance(d.get("snoozed_until"), dict) else ""
            it["snoozed_until"] = su
            it["snoozed"] = bool(su) and su > now.isoformat()
            items.append(it)
    items.sort(key=lambda x: (x["date"] or "9999-12-31", x["time"] or "23:59"))
    snoozed_count = sum(1 for i in items if i["snoozed"])
    if not include_snoozed:
        items = [i for i in items if not i["snoozed"]]

    def sec(pred):
        return [i for i in items if pred(i)]
    open_b = ("pending", "in_progress", "overdue")
    today_s = {
        "tasks": sec(lambda i: i["kind"] == "task" and i["date"] == today),
        "follow_ups": sec(lambda i: i["kind"] == "follow_up" and i["date"] == today),
        "site_visits": sec(lambda i: i["kind"] == "site_visit" and i["date"] == today),
        "pending": sec(lambda i: i["kind"] == "task" and i["bucket"] in ("pending", "in_progress") and i["date"] not in (today, tomorrow)),
        "overdue": sec(lambda i: i["bucket"] == "overdue" and i["date"] < today),
    }
    tomorrow_s = {
        "tasks": sec(lambda i: i["kind"] == "task" and i["date"] == tomorrow),
        "follow_ups": sec(lambda i: i["kind"] == "follow_up" and i["date"] == tomorrow),
        "site_visits": sec(lambda i: i["kind"] == "site_visit" and i["date"] == tomorrow),
    }
    today_keys = {i["key"] for s in today_s.values() for i in s}
    tomorrow_keys = {i["key"] for s in tomorrow_s.values() for i in s}
    today_items = [i for i in items if i["key"] in today_keys]
    counts = {
        "today": len(today_keys), "tomorrow": len(tomorrow_keys), "total": len(today_keys | tomorrow_keys),
        "today_open": sum(1 for i in today_items if i["bucket"] in open_b), "today_completed": sum(1 for i in today_items if i["bucket"] == "completed"),
        "overdue": len(today_s["overdue"]), "pending": len(today_s["pending"]), "snoozed": snoozed_count,
    }
    staff = []
    if is_admin:
        suq: dict = {"role": {"$nin": ["customer"]}, "active": {"$ne": False}}
        if tree is not None:
            suq["_id"] = {"$in": [ObjectId(i) for i in tree]}
        docs = await db.users.find(suq, {"name": 1, "email": 1, "role": 1}).to_list(1000)
        staff = sorted([{"id": str(u["_id"]), "name": u.get("name") or u.get("email", ""), "role": u.get("role", "")} for u in docs], key=lambda x: x["name"].lower())
    return {"today": today_s, "tomorrow": tomorrow_s, "counts": counts, "is_admin": is_admin, "staff": staff, "staff_id": (staff_id if is_admin and staff_id else "all"),
            "today_ist": today, "tomorrow_ist": tomorrow, "generated_at": now.isoformat(), "me": {"id": user["id"], "name": user.get("name", "")}}


class AgendaActionIn(BaseModel):
    action: Literal["complete", "reschedule", "remark"]
    date: Optional[str] = ""
    time: Optional[str] = ""
    remarks: Optional[str] = ""


@api.post("/daily-agenda/{kind}/{item_id}/action")
async def daily_agenda_action(kind: Literal["task", "follow_up", "site_visit"], item_id: str, p: AgendaActionIn, user: dict = Depends(get_current_user)):
    """Quick actions from the login popup: mark completed, reschedule, add remarks."""
    oid = _fu_oid(item_id)
    coll = {"task": db.tasks, "follow_up": db.follow_ups, "site_visit": db.site_visits}[kind]
    d = await coll.find_one({"_id": oid})
    if not d:
        raise HTTPException(404, "Not found")
    lead_id = d.get("lead_id") or (d.get("related_id") if d.get("related_type") == "lead" else "")
    lead = None
    if lead_id:
        try:
            lead = await db.leads.find_one({"_id": ObjectId(lead_id)}, {"assigned_to": 1})
        except Exception:
            lead = None
    allowed = {d.get("assigned_to"), d.get("created_by"), (lead or {}).get("assigned_to")} - {None, ""}
    if user["role"] not in LEAD_ADMIN_ROLES and not (allowed & await _subtree_ids(user["id"])):
        raise HTTPException(403, "Forbidden")
    date_f, time_f = {"task": ("due_date", "due_time"), "follow_up": ("follow_up_date", "follow_up_time"), "site_visit": ("visit_date", "visit_time")}[kind]
    upd: dict = {"updated_at": now_iso()}
    if p.action == "complete":
        upd.update({"status": "completed", "completed_at": now_iso(), "completed_by": user["id"], "completed_by_name": user.get("name", "")})
        h = _hist(user, "completed", "via daily agenda")
    elif p.action == "reschedule":
        try:
            datetime.strptime(p.date or "", "%Y-%m-%d")
            if p.time:
                datetime.strptime(p.time, "%H:%M")
        except ValueError:
            raise HTTPException(400, "Valid date (YYYY-MM-DD) and time (HH:MM) required")
        upd[date_f] = p.date
        upd[time_f] = p.time or ""
        if d.get("status") in ("missed",):
            upd["status"] = "pending"
        h = _hist(user, "rescheduled", f"{_fmt_in_date(d.get(date_f))} {d.get(time_f) or ''} → {_fmt_in_date(p.date)} {p.time or ''}".strip())
    else:
        if not (p.remarks or "").strip():
            raise HTTPException(400, "Remarks required")
        upd["remarks"] = p.remarks.strip()
        h = _hist(user, "remark", p.remarks.strip()[:500])
    await coll.update_one({"_id": oid}, {"$set": upd, "$push": {"history": h}})
    if lead:
        label = {"task": "Task", "follow_up": "Follow-up", "site_visit": "Site visit"}[kind]
        await _log_timeline(lead_id, "followup" if kind == "follow_up" else kind, f"{label} {h['action']} (daily agenda)", h.get("details", ""), user=user)
        if kind == "follow_up" and p.action == "reschedule":
            await db.leads.update_one({"_id": lead["_id"]}, {"$set": {"follow_up_date": p.date, "updated_at": now_iso()}})
    return {"ok": True, "action": p.action}



# ==========================================================================
# TEAM CHAT — direct messages, group rooms, per-lead discussion threads
# ==========================================================================
class ChatRoomIn(BaseModel):
    type: Literal["direct", "group"]
    member_ids: List[str] = []
    name: Optional[str] = ""


class ChatAttachment(BaseModel):
    kind: Literal["lead", "property", "listing"]
    id: str
    label: str = ""
    sub: str = ""


class ChatMessageIn(BaseModel):
    text: str = ""
    attachments: List[ChatAttachment] = []


async def _chat_room_or_403(rid: str, user: dict) -> dict:
    oid = _oid_or_none(rid)
    room = await db.chat_rooms.find_one({"_id": oid}) if oid else None
    if not room:
        raise HTTPException(404, "Room not found")
    if room["type"] == "lead":
        await _get_lead_or_403(room["lead_id"], user, include_deleted=True)
    elif user["id"] not in room.get("member_ids", []):
        raise HTTPException(403, "You are not a member of this room")
    return room


def _chat_room_out(room: dict, user: dict, names: dict) -> dict:
    d = doc_to_out(room)
    me = user["id"]
    if room["type"] == "direct":
        other = next((m for m in room.get("member_ids", []) if m != me), me)
        d["title"] = names.get(other, "Direct chat")
        d["other_id"] = other
    elif room["type"] == "lead":
        d["title"] = room.get("name") or "Lead discussion"
    else:
        d["title"] = room.get("name") or "Group"
    d["member_names"] = [names.get(m, "?") for m in room.get("member_ids", [])]
    last_read = (room.get("last_read") or {}).get(me, "")
    d["unread"] = room.get("_unread", 0)
    d["last_read_at"] = last_read
    return d


async def _chat_names(ids: set) -> dict:
    oids = [o for o in (_oid_or_none(i) for i in ids) if o]
    docs = await db.users.find({"_id": {"$in": oids}}, {"name": 1, "email": 1}).to_list(len(oids) + 1) if oids else []
    return {str(d["_id"]): d.get("name") or d.get("email", "") for d in docs}


async def _chat_unread_counts(rooms: list, user: dict) -> None:
    for r in rooms:
        if user["id"] not in r.get("member_ids", []):
            r["_unread"] = 0  # lead threads I haven't joined don't nag
            continue
        last_read = (r.get("last_read") or {}).get(user["id"], "")
        q = {"room_id": str(r["_id"]), "sender_id": {"$ne": user["id"]}}
        if last_read:
            q["created_at"] = {"$gt": last_read}
        r["_unread"] = await db.chat_messages.count_documents(q)


async def _my_rooms_query(user: dict) -> dict:
    visible = await _visible_lead_ids(user)
    lead_q = {"type": "lead"} if visible is None else {"type": "lead", "lead_id": {"$in": visible}}
    return {"$or": [{"type": {"$in": ["direct", "group"]}, "member_ids": user["id"]}, lead_q]}


@api.get("/chat/rooms")
async def chat_rooms(user: dict = Depends(get_current_user)):
    rooms = await db.chat_rooms.find(await _my_rooms_query(user)).sort("last_message_at", -1).limit(300).to_list(300)
    rooms = [r for r in rooms if r["type"] != "lead" or r.get("message_count", 0) > 0 or user["id"] in r.get("member_ids", [])]
    await _chat_unread_counts(rooms, user)
    ids = {m for r in rooms for m in r.get("member_ids", [])}
    names = await _chat_names(ids)
    return [_chat_room_out(r, user, names) for r in rooms]


@api.get("/chat/unread")
async def chat_unread(user: dict = Depends(get_current_user)):
    rooms = await db.chat_rooms.find({"$or": [{"type": {"$in": ["direct", "group"]}, "member_ids": user["id"]}, {"type": "lead", "member_ids": user["id"]}]}, {"last_read": 1, "type": 1, "member_ids": 1}).to_list(1000)
    await _chat_unread_counts(rooms, user)
    return {"unread": sum(r["_unread"] for r in rooms)}


@api.get("/chat/contacts")
async def chat_contacts(user: dict = Depends(get_current_user)):
    docs = await db.users.find({"role": {"$ne": "customer"}, "active": {"$ne": False}, "_id": {"$ne": ObjectId(user["id"])}}, {"name": 1, "email": 1, "role": 1, "designation": 1}).to_list(2000)
    return sorted([{"id": str(d["_id"]), "name": d.get("name") or d.get("email", ""), "role": d.get("role", ""), "designation": d.get("designation", "")} for d in docs], key=lambda x: x["name"].lower())


@api.post("/chat/rooms")
async def chat_create_room(p: ChatRoomIn, user: dict = Depends(get_current_user)):
    members = sorted({*(m for m in p.member_ids if m), user["id"]})
    if p.type == "direct":
        if len(members) != 2:
            raise HTTPException(400, "Pick exactly one person for a direct chat")
        existing = await db.chat_rooms.find_one({"type": "direct", "member_ids": members})
        if existing:
            return _chat_room_out(existing, user, await _chat_names(set(members)))
    elif len(members) < 2 or not (p.name or "").strip():
        raise HTTPException(400, "Group needs a name and at least one other member")
    valid = await db.users.count_documents({"_id": {"$in": [o for o in (_oid_or_none(m) for m in members) if o]}})
    if valid != len(members):
        raise HTTPException(400, "Unknown member")
    doc = {"type": p.type, "name": (p.name or "").strip(), "member_ids": members, "created_by": user["id"], "created_at": now_iso(),
           "last_message": "", "last_message_at": now_iso(), "message_count": 0, "last_read": {user["id"]: now_iso()}}
    res = await db.chat_rooms.insert_one(doc)
    return _chat_room_out({**doc, "_id": res.inserted_id}, user, await _chat_names(set(members)))


@api.delete("/chat/rooms/{rid}")
async def chat_leave_room(rid: str, user: dict = Depends(get_current_user)):
    """Leave a group/DM (creator or admin deletes a group outright). Lead threads cannot be deleted."""
    room = await _chat_room_or_403(rid, user)
    if room["type"] == "lead":
        raise HTTPException(400, "Lead discussions cannot be deleted")
    is_owner = room.get("created_by") == user["id"] or user["role"] in LEAD_ADMIN_ROLES
    if room["type"] == "direct" or (room["type"] == "group" and is_owner):
        await db.chat_messages.delete_many({"room_id": rid})
        await db.chat_rooms.delete_one({"_id": room["_id"]})
        return {"ok": True, "deleted": True}
    await db.chat_rooms.update_one({"_id": room["_id"]}, {"$pull": {"member_ids": user["id"]}})
    return {"ok": True, "left": True}


@api.get("/chat/rooms/lead/{lead_id}")
async def chat_lead_room(lead_id: str, user: dict = Depends(get_current_user)):
    lead = await _get_lead_or_403(lead_id, user, include_deleted=True)
    room = await db.chat_rooms.find_one({"type": "lead", "lead_id": lead_id})
    if not room:
        doc = {"type": "lead", "lead_id": lead_id, "name": f"{lead.get('name', 'Lead')} · {lead.get('lead_code', '')}".strip(" ·"), "member_ids": [user["id"]],
               "created_by": user["id"], "created_at": now_iso(), "last_message": "", "last_message_at": now_iso(), "message_count": 0, "last_read": {}}
        res = await db.chat_rooms.insert_one(doc)
        room = {**doc, "_id": res.inserted_id}
    elif user["id"] not in room.get("member_ids", []):
        await db.chat_rooms.update_one({"_id": room["_id"]}, {"$addToSet": {"member_ids": user["id"]}})
        room["member_ids"] = room.get("member_ids", []) + [user["id"]]
    room["_unread"] = 0
    out = _chat_room_out(room, user, await _chat_names(set(room["member_ids"])))
    out["lead"] = {"id": lead_id, "name": lead.get("name", ""), "phone": lead.get("phone", ""), "stage": lead.get("stage", ""), "assigned_to_name": lead.get("assigned_to_name", "")}
    return out


@api.get("/chat/rooms/{rid}/messages")
async def chat_messages(rid: str, after: Optional[str] = None, limit: int = 100, user: dict = Depends(get_current_user)):
    room = await _chat_room_or_403(rid, user)
    q: dict = {"room_id": rid}
    if after:
        q["created_at"] = {"$gt": after}
    docs = await db.chat_messages.find(q).sort("created_at", -1).limit(min(limit, 200)).to_list(200)
    docs.reverse()
    await db.chat_rooms.update_one({"_id": room["_id"]}, {"$set": {f"last_read.{user['id']}": now_iso()}})
    return {"items": [doc_to_out(d) for d in docs], "room_id": rid, "server_time": now_iso()}


@api.post("/chat/rooms/{rid}/messages")
async def chat_send(rid: str, p: ChatMessageIn, user: dict = Depends(get_current_user)):
    room = await _chat_room_or_403(rid, user)
    text = (p.text or "").strip()
    if not text and not p.attachments:
        raise HTTPException(400, "Message is empty")
    atts = []
    for a in p.attachments[:5]:
        if a.kind == "lead":
            lead = await _get_lead_or_403(a.id, user, include_deleted=True)
            atts.append({"kind": "lead", "id": a.id, "label": lead.get("name", ""), "sub": f"{lead.get('lead_code', '')} · {JOURNEY_LABEL.get(lead.get('stage'), lead.get('stage', ''))}".strip(" ·")})
        else:
            coll = db.properties if a.kind == "property" else db.listings
            oid = _oid_or_none(a.id)
            doc = await coll.find_one({"_id": oid}) if oid else None
            if not doc:
                raise HTTPException(404, f"{a.kind} not found")
            atts.append({"kind": a.kind, "id": a.id, "label": doc.get("title", ""), "sub": doc.get("location") or doc.get("city") or ""})
    msg = {"room_id": rid, "sender_id": user["id"], "sender_name": user.get("name", ""), "text": text[:4000], "attachments": atts, "created_at": now_iso()}
    res = await db.chat_messages.insert_one(msg)
    preview = text[:80] or ("📎 " + (atts[0]["label"] if atts else "attachment"))
    await db.chat_rooms.update_one({"_id": room["_id"]}, {"$set": {"last_message": preview, "last_message_at": msg["created_at"], "last_sender_name": user.get("name", ""), f"last_read.{user['id']}": msg["created_at"]}, "$inc": {"message_count": 1}})
    if room["type"] == "lead":
        await _log_timeline(room["lead_id"], "note", f"Team chat: {user.get('name', '')}", text[:200], user=user)
    return doc_to_out({**msg, "_id": res.inserted_id})


@api.get("/chat/share-search")
async def chat_share_search(q: str = "", user: dict = Depends(get_current_user)):
    """Leads (within my visibility) and properties/listings matching q, for sharing as cards."""
    q = (q or "").strip()
    if len(q) < 2:
        return {"items": []}
    rx = {"$regex": re.escape(q), "$options": "i"}
    L = await _leads_for(user)
    leads = await L.find({"deleted_at": {"$exists": False}, "$or": [{"name": rx}, {"phone": rx}, {"lead_code": rx}]}, {"name": 1, "lead_code": 1, "stage": 1}).limit(6).to_list(6)
    props = await db.properties.find({"$or": [{"title": rx}, {"location": rx}]}, {"title": 1, "location": 1}).limit(5).to_list(5)
    lst = await db.listings.find({"$or": [{"title": rx}, {"location": rx}, {"listing_code": rx}]}, {"title": 1, "location": 1, "listing_code": 1}).limit(5).to_list(5)
    items = [{"kind": "lead", "id": str(d["_id"]), "label": d.get("name", ""), "sub": f"{d.get('lead_code', '')} · {JOURNEY_LABEL.get(d.get('stage'), '')}".strip(" ·")} for d in leads]
    items += [{"kind": "property", "id": str(d["_id"]), "label": d.get("title", ""), "sub": d.get("location", "")} for d in props]
    items += [{"kind": "listing", "id": str(d["_id"]), "label": d.get("title", ""), "sub": f"{d.get('listing_code', '')} · {d.get('location', '')}".strip(" ·")} for d in lst]
    return {"items": items}


# ---------- Agenda snooze (hides the item until a time; due date unchanged) ----------
class SnoozeIn(BaseModel):
    until: Literal["1h", "tomorrow", "clear"]


@api.post("/daily-agenda/{kind}/{item_id}/snooze")
async def daily_agenda_snooze(kind: Literal["task", "follow_up", "site_visit"], item_id: str, p: SnoozeIn, user: dict = Depends(get_current_user)):
    oid = _fu_oid(item_id)
    coll = {"task": db.tasks, "follow_up": db.follow_ups, "site_visit": db.site_visits}[kind]
    d = await coll.find_one({"_id": oid})
    if not d:
        raise HTTPException(404, "Not found")
    lead_oid = _oid_or_none(d.get("lead_id") or (d.get("related_id") if d.get("related_type") == "lead" else ""))
    lead = await db.leads.find_one({"_id": lead_oid}, {"assigned_to": 1}) if lead_oid else None
    allowed = {d.get("assigned_to"), d.get("created_by"), (lead or {}).get("assigned_to")} - {None, ""}
    if user["role"] not in LEAD_ADMIN_ROLES and not (allowed & await _subtree_ids(user["id"])):
        raise HTTPException(403, "Forbidden")
    now = _ist_now()
    if p.until == "clear":
        until = ""
    elif p.until == "1h":
        until = (now + timedelta(hours=1)).isoformat()
    else:
        until = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=now.tzinfo).replace(hour=8).isoformat()
    if until:
        await coll.update_one({"_id": oid}, {"$set": {f"snoozed_until.{user['id']}": until}})
    else:
        await coll.update_one({"_id": oid}, {"$unset": {f"snoozed_until.{user['id']}": ""}})
    return {"ok": True, "snoozed_until": until}



# ==========================================================================
# GPS LOCATION TRACKING & ACTIVE SESSIONS
# ==========================================================================
@api.get("/auth/session")
async def auth_session_check(user: dict = Depends(get_current_user)):
    """Cheap heartbeat: 200 while this device holds the active session, 401 otherwise."""
    return {"ok": True, "sid": user["sid"]}


@api.post("/location/ping")
async def location_ping(p: GeoPoint, user: dict = Depends(get_current_user)):
    return await _record_location(user, user["sid"], p, "ping")


async def _tracking_user_ids(user: dict) -> Optional[list]:
    if user["role"] in LEAD_ADMIN_ROLES:
        return None
    if user["role"] not in LEAD_ASSIGNER_ROLES:
        raise HTTPException(403, "Forbidden")
    return list(await _subtree_ids(user["id"]))


@api.get("/location/tracking")
async def location_tracking(date: Optional[str] = None, staff_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    """Admin/Manager location dashboard: per-employee latest fix + whole-day trail for the chosen IST date."""
    ids = await _tracking_user_ids(user)
    day = date or _ist_now().date().isoformat()
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(400, "date must be YYYY-MM-DD")
    uq: dict = {"role": {"$ne": "customer"}}
    if ids is not None:
        uq["_id"] = {"$in": [ObjectId(i) for i in ids]}
    if staff_id:
        if not _oid_or_none(staff_id):
            raise HTTPException(400, "Invalid staff_id")
        if ids is not None and staff_id not in ids:
            raise HTTPException(403, "That employee is not in your reporting team")
        uq["_id"] = {"$in": [ObjectId(staff_id)]}
    users = await db.users.find(uq, {"name": 1, "role": 1, "employee_id": 1, "designation": 1, "reports_to": 1}).to_list(5000)
    user_ids = [str(u["_id"]) for u in users]
    logs = await db.location_logs.find({"user_id": {"$in": user_ids}, "date_ist": day}).sort("at", 1).to_list(50000)
    sessions = await db.auth_sessions.find({"user_id": {"$in": user_ids}, "active": True}).to_list(5000)
    sess_by_user = {s_["user_id"]: s_ for s_ in sessions}
    trail: dict = {}
    for lg in logs:
        trail.setdefault(lg["user_id"], []).append({"lat": lg["lat"], "lng": lg["lng"], "accuracy": lg.get("accuracy"), "address": lg.get("address", ""), "at": lg["at"], "time_ist": lg.get("time_ist", ""), "kind": lg.get("kind", "ping")})
    rows = []
    for u in users:
        uid = str(u["_id"])
        pts = trail.get(uid, [])
        s_ = sess_by_user.get(uid)
        rows.append({
            "user_id": uid, "name": u.get("name", ""), "role": u.get("role", ""), "employee_id": u.get("employee_id", ""), "designation": u.get("designation", ""),
            "online": bool(s_), "device": (s_ or {}).get("device", ""), "ip": (s_ or {}).get("ip", ""), "login_at": (s_ or {}).get("login_at", ""), "last_seen": (s_ or {}).get("last_seen", ""),
            "latest": pts[-1] if pts else None, "points": len(pts), "trail": pts,
        })
    rows.sort(key=lambda r: (not r["online"], not r["latest"], r["name"].lower()))
    return {"date": day, "rows": rows, "is_admin": ids is None, "generated_at": now_iso()}


@api.get("/location/sessions")
async def location_sessions(user: dict = Depends(get_current_user)):
    """Active devices: who is logged in where (admins: everyone; managers: their reporting tree)."""
    ids = await _tracking_user_ids(user)
    q: dict = {"active": True}
    if ids is not None:
        q["user_id"] = {"$in": ids}
    docs = await db.auth_sessions.find(q).sort("login_at", -1).to_list(5000)
    return [{k: v for k, v in doc_to_out(d).items() if k not in ("user_agent",)} for d in docs]


@api.post("/location/sessions/{sid}/terminate")
async def terminate_session(sid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    r = await db.auth_sessions.update_one({"sid": sid, "active": True}, {"$set": {"active": False, "ended_at": now_iso(), "ended_reason": "admin_terminated"}})
    if r.matched_count == 0:
        raise HTTPException(404, "Active session not found")
    return {"ok": True}


@api.get("/location/my-history")
async def my_location_history(date: Optional[str] = None, user: dict = Depends(get_current_user)):
    day = date or _ist_now().date().isoformat()
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(400, "date must be YYYY-MM-DD")
    logs = await db.location_logs.find({"user_id": user["id"], "date_ist": day}).sort("at", 1).to_list(5000)
    return {"date": day, "items": [doc_to_out(d) for d in logs]}



# ==========================================================================
# CALL & WHATSAPP FOLLOW-UP MODULE — unified communication log (comm_logs)
# ==========================================================================
COMM_CHANNELS = ("call", "wa_call", "wa_msg", "sms")
COMM_RESULTS = ("answered", "not_answered", "busy", "rejected", "failed")
COMM_CHANNEL_LABEL = {"call": "Mobile Call", "wa_call": "WhatsApp Call", "wa_msg": "WhatsApp Message", "sms": "SMS"}


class CommStartIn(BaseModel):
    lead_id: str
    channel: Literal["call", "wa_call", "wa_msg", "sms"]
    message: Optional[str] = ""          # wa_msg / sms content (recorded as sent)
    template_id: Optional[str] = ""


class CommOutcomeIn(BaseModel):
    result: Literal["answered", "not_answered", "busy", "rejected", "failed"]
    duration_seconds: Optional[int] = None   # manual entry; only meaningful for answered calls
    remarks: Optional[str] = ""
    next_follow_up_date: Optional[str] = ""
    next_follow_up_time: Optional[str] = ""


def _wa_number(phone: str) -> str:
    d = re.sub(r"\D", "", phone or "")
    return f"91{d}" if len(d) == 10 else d


def _comm_launch_url(channel: str, phone: str, message: str) -> str:
    from urllib.parse import quote
    if channel == "call":
        return f"tel:{phone}"
    if channel == "sms":
        return f"sms:{phone}?body={quote(message or '')}" if message else f"sms:{phone}"
    return f"https://wa.me/{_wa_number(phone)}" + (f"?text={quote(message)}" if (channel == "wa_msg" and message) else "")


async def _comm_or_403(cid: str, user: dict) -> dict:
    oid = _oid_or_none(cid)
    d = await db.comm_logs.find_one({"_id": oid}) if oid else None
    if not d:
        raise HTTPException(404, "Communication record not found")
    if user["id"] != d.get("employee_id_ref"):
        await _get_lead_or_403(d["lead_id"], user, include_deleted=True)
    return d


@api.post("/comms/start")
async def comm_start(p: CommStartIn, user: dict = Depends(get_current_user)):
    """Create the activity record first, then hand the user over to the dialer / WhatsApp / SMS app."""
    lead = await _get_lead_or_403(p.lead_id, user)
    if not lead.get("phone"):
        raise HTTPException(400, "This lead has no mobile number")
    message = (p.message or "").strip()
    if p.template_id and not message:
        t_oid = _oid_or_none(p.template_id)
        t = await db.wa_templates.find_one({"_id": t_oid}) if t_oid else None
        message = (t or {}).get("message", "")
    message = re.sub(r"\{\{?\s*(name|customer_name)\s*\}?\}", lead.get("name", ""), message, flags=re.I)
    message = re.sub(r"\{\{?\s*(agent_name|employee_name|agent)\s*\}?\}", user.get("name", ""), message, flags=re.I)
    message = re.sub(r"\{\{?\s*(interest|property|project|requirement)\s*\}?\}", lead.get("interest") or lead.get("property_interest") or lead.get("requirement") or "", message, flags=re.I)
    message = re.sub(r"\{\{?\s*(follow_up_date|next_follow_up|date)\s*\}?\}", _fmt_in_date(lead.get("next_follow_up_date")) if lead.get("next_follow_up_date") else "", message, flags=re.I)
    if p.channel in ("wa_msg", "sms") and not message:
        raise HTTPException(400, "Message text is required")
    now = _ist_now()
    doc = {
        "lead_id": p.lead_id, "lead_name": lead.get("name", ""), "lead_code": lead.get("lead_code", ""), "phone": lead.get("phone", ""),
        "employee_id_ref": user["id"], "employee_name": user.get("name", ""), "employee_code": user.get("employee_id", ""),
        "channel": p.channel, "channel_label": COMM_CHANNEL_LABEL[p.channel], "message": message if p.channel in ("wa_msg", "sms") else "",
        "template_id": p.template_id or "", "delivery_status": "not_available" if p.channel in ("wa_msg", "sms") else "",
        "status": "sent" if p.channel in ("wa_msg", "sms") else "initiated",
        "result": "", "duration_seconds": None, "duration_source": "", "verified": False,
        "started_at": now_iso(), "ended_at": None, "date_ist": now.date().isoformat(), "time_ist": now.strftime("%H:%M:%S"),
        "remarks": "", "next_follow_up_date": "", "next_follow_up_time": "", "created_at": now_iso(), "locked": p.channel in ("wa_msg", "sms"),
    }
    res = await db.comm_logs.insert_one(doc)
    cid = str(res.inserted_id)
    if p.channel in ("wa_msg", "sms"):
        await _log_timeline(p.lead_id, "whatsapp" if p.channel == "wa_msg" else "sms", f"{COMM_CHANNEL_LABEL[p.channel]} sent by {user.get('name', '')}", message[:300], user=user)
        await _touch_lead_first_contact(p.lead_id, user)
    return {"id": cid, "launch_url": _comm_launch_url(p.channel, lead["phone"], message), "channel": p.channel, "lead_name": lead.get("name", ""), "phone": lead.get("phone", "")}


@api.post("/comms/{cid}/outcome")
async def comm_outcome(cid: str, p: CommOutcomeIn, user: dict = Depends(get_current_user)):
    """Post-call confirmation. Duration here is MANUAL (verified=false); never an estimate."""
    d = await _comm_or_403(cid, user)
    if d["channel"] not in ("call", "wa_call"):
        raise HTTPException(400, "Outcome applies to calls only")
    if d.get("locked") and user["role"] not in LEAD_ADMIN_ROLES:
        raise HTTPException(403, "This record is locked. Ask an admin to amend it.")
    if p.next_follow_up_date:
        try:
            datetime.strptime(p.next_follow_up_date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(400, "next_follow_up_date must be YYYY-MM-DD")
    dur = p.duration_seconds if (p.result == "answered" and p.duration_seconds is not None and p.duration_seconds >= 0) else None
    upd = {"result": p.result, "status": "completed", "duration_seconds": dur, "duration_source": "manual" if dur is not None else "",
           "verified": False, "ended_at": now_iso(), "remarks": (p.remarks or "").strip()[:2000],
           "next_follow_up_date": p.next_follow_up_date or "", "next_follow_up_time": p.next_follow_up_time or "", "locked": True,
           "outcome_by": user["id"], "outcome_by_name": user.get("name", ""), "outcome_at": now_iso()}
    await db.comm_logs.update_one({"_id": d["_id"]}, {"$set": upd, "$push": {"history": _hist(user, "outcome", f"{p.result}" + (f" · {dur}s" if dur is not None else ""))}})
    label = COMM_CHANNEL_LABEL[d["channel"]]
    pretty = p.result.replace("_", " ")
    await _log_timeline(d["lead_id"], "call", f"{label}: {pretty}" + (f" · {dur // 60}m {dur % 60}s (manual)" if dur is not None else ""), upd["remarks"], user=user)
    if p.result == "answered":
        await _touch_lead_first_contact(d["lead_id"], user)
    if p.next_follow_up_date:
        lead = await db.leads.find_one({"_id": ObjectId(d["lead_id"])}) or {}
        fu = {"lead_id": d["lead_id"], "lead_name": d["lead_name"], "lead_code": d.get("lead_code", ""), "phone": d.get("phone", ""), "stage": lead.get("stage", "follow_up"),
              "type": "Phone Call", "assigned_to": lead.get("assigned_to") or user["id"], "assigned_to_name": lead.get("assigned_to_name") or user.get("name", ""),
              "follow_up_date": p.next_follow_up_date, "follow_up_time": p.next_follow_up_time or "", "priority": "medium",
              "conversation": upd["remarks"], "next_action": f"Follow-up after {label.lower()} ({pretty})", "status": "pending",
              "created_at": now_iso(), "created_by": user["id"], "created_by_name": user.get("name", ""), "source": "comm_outcome", "schema_v": 2, "history": [_hist(user, "created", "from call outcome")]}
        await db.follow_ups.insert_one(fu)
        await db.leads.update_one({"_id": ObjectId(d["lead_id"])}, {"$set": {"follow_up_date": p.next_follow_up_date, "updated_at": now_iso()}})
    return doc_to_out(await db.comm_logs.find_one({"_id": d["_id"]}))


@api.get("/comms")
async def comm_list(lead_id: Optional[str] = None, staff_id: Optional[str] = None, date_from: Optional[str] = None, date_to: Optional[str] = None,
                    pending: bool = False, limit: int = 300, user: dict = Depends(get_current_user)):
    q: dict = {}
    if lead_id:
        await _get_lead_or_403(lead_id, user, include_deleted=True)
        q["lead_id"] = lead_id
    else:
        q = _and_q(q, await _lead_child_scope(user)) if user["role"] not in LEAD_ADMIN_ROLES else q
    if staff_id:
        q = _and_q(q, {"employee_id_ref": staff_id})
    if date_from or date_to:
        rng = {}
        if date_from:
            rng["$gte"] = date_from
        if date_to:
            rng["$lte"] = date_to
        q = _and_q(q, {"date_ist": rng})
    if pending:
        q = _and_q(q, {"status": "initiated", "employee_id_ref": user["id"]})
    docs = await db.comm_logs.find(q).sort("started_at", -1).limit(max(1, min(limit, 2000))).to_list(2000)
    return {"items": [doc_to_out(d) for d in docs]}


@api.delete("/comms/{cid}")
async def comm_delete(cid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    """Only admins may remove a communication record (employees can never edit/delete history)."""
    oid = _oid_or_none(cid)
    r = await db.comm_logs.delete_one({"_id": oid}) if oid else None
    if not r or r.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@api.get("/comms/report")
async def comm_report(period: Literal["daily", "weekly", "monthly"] = "daily", date: Optional[str] = None, user: dict = Depends(get_current_user)):
    """Employee-wise totals for managers/admins (scoped to the reporting tree)."""
    if user["role"] not in LEAD_ASSIGNER_ROLES:
        raise HTTPException(403, "Forbidden")
    anchor = _ist_now().date()
    if date:
        try:
            anchor = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(400, "date must be YYYY-MM-DD")
    if period == "daily":
        start, end = anchor, anchor
    elif period == "weekly":
        start = anchor - timedelta(days=anchor.weekday()); end = start + timedelta(days=6)
    else:
        start = anchor.replace(day=1); end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    tree = None if user["role"] in LEAD_ADMIN_ROLES else list(await _subtree_ids(user["id"]))
    q: dict = {"date_ist": {"$gte": start.isoformat(), "$lte": end.isoformat()}}
    if tree is not None:
        q["employee_id_ref"] = {"$in": tree}
    docs = await db.comm_logs.find(q).to_list(100000)
    rows: dict = {}
    for d in docs:
        r = rows.setdefault(d["employee_id_ref"], {"employee_id": d["employee_id_ref"], "name": d.get("employee_name", ""), "employee_code": d.get("employee_code", ""),
                                                   "total_calls": 0, "answered": 0, "unanswered": 0, "wa_calls": 0, "wa_messages": 0, "sms": 0, "pending_outcome": 0, "duration_seconds": 0, "leads": set()})
        r["leads"].add(d["lead_id"])
        ch = d["channel"]
        if ch in ("call", "wa_call"):
            r["total_calls"] += 1
            if ch == "wa_call":
                r["wa_calls"] += 1
            if d.get("status") == "initiated":
                r["pending_outcome"] += 1
            elif d.get("result") == "answered":
                r["answered"] += 1
                r["duration_seconds"] += int(d.get("duration_seconds") or 0)
            else:
                r["unanswered"] += 1
        elif ch == "wa_msg":
            r["wa_messages"] += 1
        else:
            r["sms"] += 1
    out = []
    for r in rows.values():
        r["unique_leads"] = len(r.pop("leads"))
        out.append(r)
    out.sort(key=lambda r: (-r["total_calls"], r["name"].lower()))
    totals = {k: sum(r[k] for r in out) for k in ("total_calls", "answered", "unanswered", "wa_calls", "wa_messages", "sms", "pending_outcome", "duration_seconds")}
    return {"period": period, "start": start.isoformat(), "end": end.isoformat(), "rows": out, "totals": totals, "is_admin": tree is None}



# ==========================================================================
# AI VOICE AGENT PERMISSIONS — independent of CRM login & GPS (admin controlled)
# ==========================================================================
VOICE_COMMANDS = ["leads", "customers", "followups", "habits", "communications", "properties", "site_visits", "deals", "payments", "attendance", "employees", "tasks", "goals", "reports", "documents", "notifications", "admin_settings"]
VOICE_COMMAND_LABEL = {"habits": "Habit Tracker", "leads": "Leads (add, search, edit, assign)", "customers": "Customers", "followups": "Follow-ups", "communications": "Calls & WhatsApp", "properties": "Properties & listings", "site_visits": "Site visits",
                       "deals": "Booking, agreement & loan stages", "payments": "Payments, bills & commission", "attendance": "Attendance & leave", "employees": "Employees & team performance", "tasks": "Tasks & to-do",
                       "goals": "Goals & targets", "reports": "MIS reports", "documents": "Legal documents", "notifications": "Reminders, agenda & notes", "admin_settings": "Admin settings"}


class VoicePermIn(BaseModel):
    voice_access: Optional[bool] = None
    voice_permissions: Optional[dict] = None


class VoiceBulkIn(BaseModel):
    user_ids: List[str] = []
    all: bool = False
    voice_access: bool
    voice_permissions: Optional[dict] = None


class VoiceCommandIn(BaseModel):
    command: str
    text: Optional[str] = ""


def _voice_view(u: dict) -> dict:
    perms = u.get("voice_permissions") or {}
    return {"id": str(u["_id"]), "name": u.get("name") or u.get("email", ""), "email": u.get("email", ""), "role": u.get("role", ""), "employee_id": u.get("employee_id", ""),
            "designation": u.get("designation", ""), "active": u.get("active", True) is not False,
            "voice_access": bool(u.get("voice_access", False)), "voice_permissions": {c: bool(perms.get(c, False)) for c in VOICE_COMMANDS}}


async def _voice_log(admin: dict, target: dict, action: str, changes: dict):
    await db.voice_permission_history.insert_one({"admin_id": admin["id"], "admin_name": admin.get("name", ""), "employee_id": str(target["_id"]), "employee_name": target.get("name", ""),
                                                  "employee_code": target.get("employee_id", ""), "action": action, "changes": changes, "at": now_iso(), "date_ist": _ist_now().date().isoformat(), "time_ist": _ist_now().strftime("%H:%M:%S")})


@api.get("/voice/me")
async def voice_me(user: dict = Depends(get_current_user)):
    """Live permission snapshot for the logged-in employee (polled so admin changes apply instantly)."""
    u = await db.users.find_one({"_id": ObjectId(user["id"])}) or {}
    v = _voice_view({**u, "_id": ObjectId(user["id"])})
    return {"voice_access": v["voice_access"], "voice_permissions": v["voice_permissions"], "labels": VOICE_COMMAND_LABEL}


@api.get("/voice/permissions")
async def voice_permissions_list(user: dict = Depends(require_role("super_admin", "admin"))):
    docs = await db.users.find({"role": {"$ne": "customer"}}).sort("name", 1).to_list(5000)
    return {"commands": [{"key": c, "label": VOICE_COMMAND_LABEL[c]} for c in VOICE_COMMANDS], "items": [_voice_view(u) for u in docs]}


@api.put("/voice/permissions/{uid}")
async def voice_permissions_update(uid: str, p: VoicePermIn, user: dict = Depends(require_role("super_admin", "admin"))):
    oid = _oid_or_none(uid)
    target = await db.users.find_one({"_id": oid}) if oid else None
    if not target:
        raise HTTPException(404, "User not found")
    if target.get("role") == "super_admin" and user["role"] != "super_admin":
        raise HTTPException(403, "Only the Super Admin can change Super Admin voice access")
    upd: dict = {}
    if p.voice_access is not None:
        upd["voice_access"] = bool(p.voice_access)
    if p.voice_permissions is not None:
        upd["voice_permissions"] = {c: bool(p.voice_permissions.get(c, False)) for c in VOICE_COMMANDS}
    if not upd:
        raise HTTPException(400, "Nothing to update")
    await db.users.update_one({"_id": oid}, {"$set": {**upd, "voice_updated_at": now_iso(), "voice_updated_by": user["id"]}})
    await _voice_log(user, target, "update", upd)
    return _voice_view(await db.users.find_one({"_id": oid}))


@api.post("/voice/permissions/bulk")
async def voice_permissions_bulk(p: VoiceBulkIn, user: dict = Depends(require_role("super_admin", "admin"))):
    q: dict = {"role": {"$ne": "customer"}} if p.all else {"_id": {"$in": [o for o in (_oid_or_none(i) for i in p.user_ids) if o]}}
    if user["role"] != "super_admin":
        q["role"] = {"$nin": ["customer", "super_admin"]}
    targets = await db.users.find(q).to_list(5000)
    upd: dict = {"voice_access": p.voice_access, "voice_updated_at": now_iso(), "voice_updated_by": user["id"]}
    if p.voice_permissions is not None:
        upd["voice_permissions"] = {c: bool(p.voice_permissions.get(c, False)) for c in VOICE_COMMANDS}
    if targets:
        await db.users.update_many({"_id": {"$in": [t["_id"] for t in targets]}}, {"$set": upd})
        for t in targets:
            await _voice_log(user, t, "bulk_all" if p.all else "bulk", {k: v for k, v in upd.items() if k.startswith("voice_") and not k.startswith("voice_updated")})
    return {"ok": True, "updated": len(targets)}


@api.get("/voice/permissions/history")
async def voice_permissions_history(user_id: Optional[str] = None, limit: int = 200, user: dict = Depends(require_role("super_admin", "admin"))):
    q = {"employee_id": user_id} if user_id else {}
    docs = await db.voice_permission_history.find(q).sort("at", -1).limit(max(1, min(limit, 1000))).to_list(1000)
    return {"items": [doc_to_out(d) for d in docs]}


# ==========================================================================
# AI VOICE WORK AGENT — Hindi / English / Hinglish, executes real CRM actions
# through the existing /api endpoints (same RBAC, same session, same identity).
# ==========================================================================
from emergentintegrations.llm.chat import LlmChat, UserMessage, TextDelta, ToolCallStart, ToolCallReady, StreamDone  # noqa: E402

VOICE_INTERNAL_API = os.environ["VOICE_INTERNAL_API"]
VOICE_MODEL = ("openai", "gpt-5.4")
DEAL_STAGES = {"booking", "sale_agreement", "loan_documentation", "loan_sanction", "loan_disbursement", "key_handover"}
_VOICE_LEGACY_MAP = {"add_edit_leads": "leads", "search_leads": "leads", "assign_leads": "leads", "update_followups": "followups", "make_calls": "communications",
                     "send_whatsapp": "communications", "set_reminders": "notifications", "check_attendance": "attendance", "view_reports": "reports", "view_team_performance": "reports"}


@app.on_event("startup")
async def _voice_migrate_legacy_permissions():
    async for u in db.users.find({"voice_permissions": {"$exists": True}}, {"voice_permissions": 1}):
        perms = u.get("voice_permissions") or {}
        if not any(k in _VOICE_LEGACY_MAP for k in perms):
            continue
        new = {m: bool(perms.get(m, False)) for m in VOICE_COMMANDS}
        for old, mod in _VOICE_LEGACY_MAP.items():
            if perms.get(old):
                new[mod] = True
        await db.users.update_one({"_id": u["_id"]}, {"$set": {"voice_permissions": new}})


class VoiceChatIn(BaseModel):
    session_id: str
    text: str
    lang: Optional[str] = "auto"
    context: Optional[dict] = None


class VoiceResetIn(BaseModel):
    session_id: str


class _VoiceCtx:
    """Forwards the caller's own cookie/bearer to the internal API so every action runs as that employee."""

    def __init__(self, request: Request, user: dict):
        self.user = user
        self.headers = {k: v for k, v in request.headers.items() if k.lower() in ("cookie", "authorization")}
        self.headers["x-voice-agent"] = "1"
        self.effects: List[dict] = []

    async def call(self, method: str, path: str, json_body: Optional[dict] = None, params: Optional[dict] = None):
        params = {k: v for k, v in (params or {}).items() if v not in (None, "", [])}
        async with httpx.AsyncClient(base_url=VOICE_INTERNAL_API, timeout=40) as c:
            r = await c.request(method, path, json=json_body, params=params, headers=self.headers)
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail")
            except Exception:
                detail = r.text[:200]
            if not isinstance(detail, str):
                detail = json.dumps(detail)[:300]
            if r.status_code == 403:
                detail = f"Not permitted by CRM role permissions: {detail}"
            return {"error": detail, "status": r.status_code}
        try:
            return r.json()
        except Exception:
            return {"ok": True}


VOICE_TOOLS: dict = {}
_JTYPE = {"s": "string", "n": "number", "i": "integer", "b": "boolean"}


def vtool(module: str, desc: str, params: Optional[dict] = None, required: Optional[List[str]] = None, sensitive: bool = False):
    def deco(fn):
        props = {}
        for k, v in (params or {}).items():
            t, d = v.split("|", 1)
            if t.startswith("e:"):
                props[k] = {"type": "string", "enum": t[2:].split(","), "description": d}
            else:
                props[k] = {"type": _JTYPE[t], "description": d}
        VOICE_TOOLS[fn.__name__.removeprefix("va_")] = {"module": module, "desc": desc, "schema": {"type": "object", "properties": props, "required": required or []}, "sensitive": sensitive, "fn": fn}
        return fn
    return deco


def _is_err(x) -> bool:
    return isinstance(x, dict) and ("error" in x or "ambiguous" in x)


def _lead_brief(d: dict) -> dict:
    return {"lead_id": d.get("id"), "name": d.get("name"), "phone": d.get("phone"), "stage": d.get("stage"), "temperature": d.get("temperature"), "interest": d.get("interest"), "city": d.get("city"),
            "budget": [d.get("budget_min"), d.get("budget_max")], "assigned_to": d.get("assigned_to_name"), "owner_id": d.get("assigned_to"), "next_follow_up": d.get("follow_up_date"), "source": d.get("source")}


async def _resolve_lead(ctx: _VoiceCtx, a: dict):
    lid = (a.get("lead_id") or "").strip()
    if not lid and ctx.user.get("_ctx_lead_id") and not (a.get("lead_query") or "").strip():
        lid = ctx.user["_ctx_lead_id"]
    if lid:
        d = await ctx.call("GET", f"/leads/{lid}/detail")
        return d if _is_err(d) else d
    q = (a.get("lead_query") or "").strip()
    if not q:
        return {"error": "Which lead/customer? Ask the user for the name or mobile number."}
    rows = await ctx.call("GET", "/leads", params={"search": q})
    if _is_err(rows):
        return rows
    exact = [r for r in rows if (r.get("name") or "").strip().lower() == q.lower() or (r.get("phone") or "").endswith(q[-10:])]
    rows = exact or rows
    if not rows:
        return {"error": f"No lead found matching '{q}' that you are allowed to see."}
    if len(rows) > 1:
        return {"ambiguous": [_lead_brief(r) for r in rows[:6]], "instruction": "Several leads match. List them briefly (name, phone, stage) and ask the user which one."}
    return await ctx.call("GET", f"/leads/{rows[0]['id']}/detail")


async def _resolve_staff(ctx: _VoiceCtx, q: str, for_assignment: bool = False):
    q = (q or "").strip().lower()
    if not q:
        return {"error": "Which employee? Ask the user for the staff member's name."}
    if for_assignment:
        res = await ctx.call("GET", "/staff/eligible-for-leads")
        pool = res.get("items", []) if not _is_err(res) else res
    else:
        pool = await ctx.call("GET", "/chat/contacts")
    if _is_err(pool):
        return pool
    if q in ("me", "myself", "mujhe", "main", "mai", "khud"):
        return {"id": ctx.user["id"], "name": ctx.user.get("name", "")}
    hits = [s for s in pool if q == (s.get("name") or "").lower()] or [s for s in pool if q in (s.get("name") or "").lower()] or [s for s in pool if q.split()[0] in (s.get("name") or "").lower()]
    if not hits:
        return {"error": f"No employee named '{q}' is available to you."}
    if len(hits) > 1:
        return {"ambiguous": [{"id": s["id"], "name": s["name"], "role": s.get("role", "")} for s in hits[:6]], "instruction": "Several employees match. Ask the user which one."}
    return {"id": hits[0]["id"], "name": hits[0]["name"]}


def _money(v) -> str:
    try:
        return f"₹{float(v):,.0f}"
    except Exception:
        return str(v)


# ---------- Leads ----------
@vtool("leads", "Search leads by name, mobile, interest, city or stage. Use for 'find/show/dikhao leads'.",
       {"query": "s|name, phone fragment, city or keyword", "stage": "s|optional stage: new, contacted, follow_up, site_visit, booking, sale_agreement, loan_documentation, loan_sanction, loan_disbursement, key_handover, lost", "limit": "i|max rows (default 10)"})
async def va_search_leads(ctx, a):
    rows = await ctx.call("GET", "/leads", params={"search": a.get("query"), "stage": a.get("stage")})
    if _is_err(rows):
        return rows
    n = int(a.get("limit") or 10)
    return {"count": len(rows), "leads": [_lead_brief(r) for r in rows[:n]]}


@vtool("leads", "Get full details of one lead (by id, by name/phone query, or the lead open on screen).", {"lead_id": "s|lead id if known", "lead_query": "s|name or mobile to look up"})
async def va_get_lead_details(ctx, a):
    d = await _resolve_lead(ctx, a)
    if _is_err(d):
        return d
    ctx.effects.append({"navigate": f"/admin/leads/{d['id']}"})
    return {**_lead_brief(d), "notes": d.get("notes"), "deal_type": d.get("deal_type"), "property_type": d.get("property_type"), "created_at": d.get("created_at"), "counts": d.get("counts")}


@vtool("leads", "Create a new lead. Needs at least name and 10-digit mobile.",
       {"name": "s|customer name", "phone": "s|10-digit mobile", "interest": "s|what they want e.g. 2 BHK in Palghar", "city": "s|city/location", "budget_min": "n|min budget in rupees", "budget_max": "n|max budget in rupees",
        "deal_type": "e:sale,rent,lease|deal type", "property_type": "s|flat/shop/plot etc", "temperature": "e:cold,warm,hot|lead temperature", "source": "s|lead source e.g. walk_in, referral, website, facebook, call", "notes": "s|extra remarks", "follow_up_date": "s|YYYY-MM-DD next follow-up"},
       ["name", "phone"], sensitive=True)
async def va_create_lead(ctx, a, dry_run=False):
    body = {k: a[k] for k in ("name", "phone", "interest", "city", "budget_min", "budget_max", "deal_type", "property_type", "temperature", "source", "notes", "follow_up_date") if a.get(k) not in (None, "")}
    body.setdefault("source", "call")
    if dry_run:
        return f"Create lead: {body['name']}, mobile {body['phone']}" + (f", interest {body['interest']}" if body.get("interest") else "") + (f", city {body['city']}" if body.get("city") else "") + (f", budget {_money(body.get('budget_min') or 0)}–{_money(body.get('budget_max') or 0)}" if body.get("budget_max") else "")
    r = await ctx.call("POST", "/leads", body)
    if not _is_err(r):
        ctx.effects.append({"navigate": f"/admin/leads/{r['id']}"})
        return {"ok": True, "lead": _lead_brief(r)}
    return r


@vtool("leads", "Update fields of an existing lead (interest, budget, city, temperature, notes, phone, name, follow_up_date).",
       {"lead_id": "s|lead id", "lead_query": "s|name or mobile", "name": "s|", "phone": "s|", "interest": "s|", "city": "s|", "budget_min": "n|", "budget_max": "n|", "temperature": "e:cold,warm,hot|", "notes": "s|append remarks", "follow_up_date": "s|YYYY-MM-DD", "property_type": "s|", "deal_type": "e:sale,rent,lease|"}, sensitive=True)
async def va_update_lead(ctx, a, dry_run=False):
    d = await _resolve_lead(ctx, a)
    if _is_err(d):
        return d
    changes = {k: a[k] for k in ("name", "phone", "interest", "city", "budget_min", "budget_max", "temperature", "follow_up_date", "property_type", "deal_type") if a.get(k) not in (None, "")}
    if a.get("notes"):
        changes["notes"] = ((d.get("notes") or "") + "\n" + a["notes"]).strip()
    if not changes:
        return {"error": "Nothing to update — ask what should change."}
    if dry_run:
        return f"Update lead {d['name']}: " + ", ".join(f"{k} → {v}" for k, v in changes.items())
    body = {k: d.get(k) for k in LeadIn.model_fields if d.get(k) is not None}
    body.update(changes)
    r = await ctx.call("PUT", f"/leads/{d['id']}", body)
    return r if _is_err(r) else {"ok": True, "lead": _lead_brief(r)}


@vtool("leads", "Assign / transfer a lead to an employee.", {"lead_id": "s|", "lead_query": "s|lead name or mobile", "staff": "s|employee name (or 'me')"}, ["staff"], sensitive=True)
async def va_assign_lead(ctx, a, dry_run=False):
    d = await _resolve_lead(ctx, a)
    if _is_err(d):
        return d
    s = await _resolve_staff(ctx, a.get("staff"), for_assignment=True)
    if _is_err(s):
        return s
    if dry_run:
        return f"Assign lead {d['name']} ({d.get('phone')}) to {s['name']}"
    body = {k: d.get(k) for k in LeadIn.model_fields if d.get(k) is not None}
    body.update({"assigned_to": s["id"], "assigned_to_name": s["name"]})
    r = await ctx.call("PUT", f"/leads/{d['id']}", body)
    return r if _is_err(r) else {"ok": True, "lead": _lead_brief(r)}


@vtool("leads", "Move a lead to another journey stage (contacted, follow_up, site_visit, booking, sale_agreement, loan_documentation, loan_sanction, loan_disbursement, key_handover, lost). Deal stages need the Deals permission.",
       {"lead_id": "s|", "lead_query": "s|", "stage": "s|target stage key", "note": "s|remark"}, ["stage"])
async def va_move_lead_stage(ctx, a):
    st = (a.get("stage") or "").strip().lower().replace(" ", "_").replace("-", "_")
    if st in DEAL_STAGES and not await _voice_allowed(ctx.user, "deals"):
        return {"error": "Deals (booking/agreement/loan) permission is not enabled for your voice agent."}
    d = await _resolve_lead(ctx, a)
    if _is_err(d):
        return d
    r = await ctx.call("POST", f"/leads/{d['id']}/advance-journey", {"to": st, "note": a.get("note") or "via voice agent"})
    return r if _is_err(r) else {"ok": True, "lead": d["name"], "stage": st, "label": JOURNEY_LABEL.get(st, st)}


@vtool("leads", "Move a lead to the recycle bin (soft delete).", {"lead_id": "s|", "lead_query": "s|"}, sensitive=True)
async def va_delete_lead(ctx, a, dry_run=False):
    d = await _resolve_lead(ctx, a)
    if _is_err(d):
        return d
    if dry_run:
        return f"Delete lead {d['name']} ({d.get('phone')}) — it will go to the recycle bin"
    r = await ctx.call("DELETE", f"/leads/{d['id']}")
    return r if _is_err(r) else {"ok": True, "deleted": d["name"]}


@vtool("deals", "Show the deal pipeline: leads in booking / agreement / loan / handover stages, optionally for one stage.", {"stage": "s|optional deal stage key"})
async def va_deal_pipeline(ctx, a):
    rows = await ctx.call("GET", "/leads", params={"stage": a.get("stage")})
    if _is_err(rows):
        return rows
    rows = [r for r in rows if r.get("stage") in DEAL_STAGES]
    by = {}
    for r in rows:
        by.setdefault(JOURNEY_LABEL.get(r["stage"], r["stage"]), []).append(f"{r.get('name')} ({r.get('assigned_to_name') or 'unassigned'})")
    return {"total": len(rows), "by_stage": by}


# ---------- Customers ----------
@vtool("customers", "Search customers (buyers/sellers/tenants) by name, phone or city.", {"query": "s|", "customer_type": "s|buyer/seller/tenant/landlord"})
async def va_search_customers(ctx, a):
    rows = await ctx.call("GET", "/customers", params={"search": a.get("query"), "customer_type": a.get("customer_type")})
    return rows if _is_err(rows) else {"count": len(rows), "customers": [{"customer_id": r["id"], "name": r.get("name"), "phone": r.get("phone"), "type": r.get("customer_type"), "city": r.get("city")} for r in rows[:12]]}


@vtool("customers", "Create a customer record.", {"name": "s|", "phone": "s|10-digit", "customer_type": "s|buyer/seller/tenant/landlord", "city": "s|", "address": "s|", "notes": "s|"}, ["name", "phone"], sensitive=True)
async def va_create_customer(ctx, a, dry_run=False):
    body = {k: a[k] for k in ("name", "phone", "customer_type", "city", "address", "notes") if a.get(k)}
    if dry_run:
        return f"Create customer {body['name']}, mobile {body['phone']}, type {body.get('customer_type', 'buyer')}"
    r = await ctx.call("POST", "/customers", body)
    return r if _is_err(r) else {"ok": True, "customer_id": r["id"], "name": r["name"]}


# ---------- Follow-ups ----------
@vtool("followups", "List follow-ups: today's, upcoming, overdue/pending, completed, or for one lead.",
       {"scope": "e:today,upcoming,overdue,completed,all|which set", "lead_id": "s|", "lead_query": "s|", "date_from": "s|YYYY-MM-DD", "date_to": "s|YYYY-MM-DD", "status": "e:pending,in_progress,completed,missed|"})
async def va_list_followups(ctx, a):
    lid = a.get("lead_id")
    if not lid and a.get("lead_query"):
        d = await _resolve_lead(ctx, a)
        if _is_err(d):
            return d
        lid = d["id"]
    res = await ctx.call("GET", "/follow-ups", params={"scope": a.get("scope") or "today", "lead_id": lid, "date_from": a.get("date_from"), "date_to": a.get("date_to"), "status": a.get("status")})
    if _is_err(res):
        return res
    items = res.get("items", res) if isinstance(res, (dict, list)) else []
    return {"count": len(items), "follow_ups": [{"follow_up_id": f.get("id"), "lead": f.get("lead_name"), "phone": f.get("phone") or f.get("lead_phone"), "date": f.get("follow_up_date"), "time": f.get("follow_up_time"), "type": f.get("type"), "status": f.get("status"), "priority": f.get("priority"), "next_action": f.get("next_action"), "assigned_to": f.get("assigned_to_name")} for f in items[:15]]}


@vtool("followups", "Schedule a follow-up for a lead.", {"lead_id": "s|", "lead_query": "s|", "follow_up_date": "s|YYYY-MM-DD", "follow_up_time": "s|HH:MM 24h", "type": "e:Phone Call,WhatsApp,SMS,Email,Office Visit,Site Visit|", "priority": "e:High,Medium,Low|", "next_action": "s|what to do", "conversation": "s|summary of talk"}, ["follow_up_date"])
async def va_create_followup(ctx, a):
    d = await _resolve_lead(ctx, a)
    if _is_err(d):
        return d
    body = {"lead_id": d["id"], "follow_up_date": a["follow_up_date"], "follow_up_time": a.get("follow_up_time") or "", "type": a.get("type") or "Phone Call", "priority": a.get("priority") or "Medium", "next_action": a.get("next_action") or "", "conversation": a.get("conversation") or "", "phone": d.get("phone") or ""}
    r = await ctx.call("POST", "/follow-ups", body)
    return r if _is_err(r) else {"ok": True, "follow_up_id": r.get("id"), "lead": d["name"], "date": body["follow_up_date"], "time": body["follow_up_time"]}


@vtool("followups", "Mark a follow-up completed, missed or in progress; or reschedule it to a new date/time; or add remarks.",
       {"follow_up_id": "s|id from list_followups", "action": "e:complete,missed,in_progress,reschedule,remark|", "date": "s|new date YYYY-MM-DD for reschedule", "time": "s|new time HH:MM", "remarks": "s|"}, ["follow_up_id", "action"])
async def va_update_followup(ctx, a):
    fid, act = a["follow_up_id"], a["action"]
    if act == "complete":
        r = await ctx.call("PATCH", f"/follow-ups/{fid}/complete")
    elif act in ("missed", "in_progress"):
        r = await ctx.call("PATCH", f"/follow-ups/{fid}/status", {"status": act})
    else:
        r = await ctx.call("POST", f"/daily-agenda/follow_up/{fid}/action", {"action": act, "date": a.get("date") or "", "time": a.get("time") or "", "remarks": a.get("remarks") or ""})
    return r if _is_err(r) else {"ok": True, "action": act}


# ---------- Communications ----------
@vtool("communications", "Start a normal phone call or a WhatsApp voice call to a lead. Opens the dialer on the employee's phone and logs the attempt.", {"lead_id": "s|", "lead_query": "s|", "channel": "e:call,wa_call|call = normal mobile call, wa_call = WhatsApp call"}, ["channel"])
async def va_start_call(ctx, a):
    d = await _resolve_lead(ctx, a)
    if _is_err(d):
        return d
    r = await ctx.call("POST", "/comms/start", {"lead_id": d["id"], "channel": a["channel"]})
    if _is_err(r):
        return r
    ctx.effects.append({"launch": r["launch_url"], "label": f"{'WhatsApp call' if a['channel'] == 'wa_call' else 'Call'} {d['name']}"})
    return {"ok": True, "comm_id": r["id"], "lead": d["name"], "phone": d.get("phone"), "note": "Dialer opened. After the call ask the user for the outcome and use log_call_outcome with this comm_id."}


@vtool("communications", "Send a WhatsApp message or SMS to a lead (opens WhatsApp/SMS app with the text ready).", {"lead_id": "s|", "lead_query": "s|", "message": "s|full message text", "channel": "e:wa_msg,sms|"}, ["message"], sensitive=True)
async def va_send_message(ctx, a, dry_run=False):
    d = await _resolve_lead(ctx, a)
    if _is_err(d):
        return d
    ch = a.get("channel") or "wa_msg"
    if dry_run:
        return f"Send {'WhatsApp' if ch == 'wa_msg' else 'SMS'} to {d['name']} ({d.get('phone')}): \"{a['message']}\""
    r = await ctx.call("POST", "/comms/start", {"lead_id": d["id"], "channel": ch, "message": a["message"]})
    if _is_err(r):
        return r
    ctx.effects.append({"launch": r["launch_url"], "label": f"Open {'WhatsApp' if ch == 'wa_msg' else 'SMS'} for {d['name']}"})
    return {"ok": True, "comm_id": r["id"], "lead": d["name"]}


@vtool("communications", "Record the outcome of a call just made (answered / not answered / busy / rejected) with duration and remarks.",
       {"comm_id": "s|id returned by start_call", "result": "e:answered,not_answered,busy,rejected,failed|", "duration_seconds": "i|talk time in seconds (manual)", "remarks": "s|", "next_follow_up_date": "s|YYYY-MM-DD", "next_follow_up_time": "s|HH:MM"}, ["comm_id", "result"])
async def va_log_call_outcome(ctx, a):
    r = await ctx.call("POST", f"/comms/{a['comm_id']}/outcome", {k: a.get(k) for k in ("result", "duration_seconds", "remarks", "next_follow_up_date", "next_follow_up_time") if a.get(k) not in (None, "")})
    return r if _is_err(r) else {"ok": True}


@vtool("communications", "Call/WhatsApp history of a lead.", {"lead_id": "s|", "lead_query": "s|"})
async def va_communication_history(ctx, a):
    d = await _resolve_lead(ctx, a)
    if _is_err(d):
        return d
    r = await ctx.call("GET", "/comms", params={"lead_id": d["id"]})
    return r if _is_err(r) else {"lead": d["name"], "items": [{"channel": i.get("channel_label"), "result": i.get("result"), "when": i.get("started_at") or i.get("created_at"), "by": i.get("staff_name"), "remarks": i.get("remarks")} for i in r.get("items", [])[:15]]}


# ---------- Properties ----------
@vtool("properties", "Search property listings and inventory (e.g. '2 BHK under 30 lakh in Palghar', shops for rent).",
       {"query": "s|free text / project / location", "city": "s|", "bedrooms": "i|BHK", "max_price": "n|max price in rupees", "min_price": "n|", "purpose": "e:sale,rent|", "property_type": "s|flat/shop/bungalow/plot/office"})
async def va_search_properties(ctx, a):
    lst = await ctx.call("GET", "/listings", params={"q": a.get("query"), "city": a.get("city"), "purpose": a.get("purpose"), "property_type": a.get("property_type")})
    inv = await ctx.call("GET", "/properties", params={"search": a.get("query"), "city": a.get("city"), "listing_type": a.get("purpose")})
    out = []
    for r in (lst.get("items", lst) if not _is_err(lst) else []):
        out.append({"id": r.get("id"), "module": "listing", "title": r.get("title"), "config": r.get("configuration"), "price": r.get("price"), "location": r.get("location") or r.get("address"), "city": r.get("city"), "type": r.get("property_type"), "purpose": r.get("purpose"), "status": r.get("status")})
    for r in (inv.get("items", inv) if not _is_err(inv) else []):
        out.append({"id": r.get("id"), "module": "inventory", "title": r.get("title"), "config": f"{r.get('bedrooms') or ''} BHK".strip(), "price": r.get("price"), "location": r.get("address"), "city": r.get("city"), "type": r.get("property_type"), "purpose": r.get("listing_type"), "status": r.get("status")})
    bhk, mx, mn = a.get("bedrooms"), a.get("max_price"), a.get("min_price")
    if bhk:
        out = [o for o in out if str(bhk) in (o.get("config") or "")]
    if mx:
        out = [o for o in out if (o.get("price") or 0) <= float(mx)]
    if mn:
        out = [o for o in out if (o.get("price") or 0) >= float(mn)]
    return {"count": len(out), "properties": out[:12]}


@vtool("properties", "Add a new property listing (saved as draft; admin can publish later).",
       {"title": "s|", "property_type": "e:flat,shop,bungalow,plot,office,other|", "purpose": "e:sale,rent|", "location": "s|area e.g. Palghar West", "city": "s|", "price": "n|rupees", "configuration": "s|e.g. 2 BHK", "carpet_area": "n|sq ft", "project_name": "s|", "description": "s|"}, ["title"], sensitive=True)
async def va_create_property_listing(ctx, a, dry_run=False):
    body = {k: a[k] for k in ("title", "property_type", "purpose", "location", "city", "price", "configuration", "carpet_area", "project_name", "description") if a.get(k) not in (None, "")}
    if dry_run:
        return f"Add listing '{body['title']}' ({body.get('configuration', '')} {body.get('property_type', 'flat')} for {body.get('purpose', 'sale')}) at {body.get('location', '')} {body.get('city', '')}, price {_money(body.get('price', 0))}"
    r = await ctx.call("POST", "/listings", body)
    if not _is_err(r):
        ctx.effects.append({"navigate": "/admin/listings"})
        return {"ok": True, "listing_id": r.get("id"), "title": r.get("title"), "status": r.get("status")}
    return r


@vtool("properties", "Publish, unpublish or archive a website listing.", {"listing_id": "s|", "status": "e:published,unpublished,archived,draft|"}, ["listing_id", "status"], sensitive=True)
async def va_set_listing_status(ctx, a, dry_run=False):
    if dry_run:
        return f"Set listing {a['listing_id']} status to {a['status']}"
    r = await ctx.call("PATCH", f"/listings/{a['listing_id']}/status", {"status": a["status"]})
    return r if _is_err(r) else {"ok": True, "status": a["status"]}


# ---------- Site visits ----------
@vtool("site_visits", "List site visits (optionally for a lead or by status).", {"lead_id": "s|", "lead_query": "s|", "status": "e:scheduled,completed,cancelled|"})
async def va_list_site_visits(ctx, a):
    lid = a.get("lead_id")
    if not lid and a.get("lead_query"):
        d = await _resolve_lead(ctx, a)
        if _is_err(d):
            return d
        lid = d["id"]
    r = await ctx.call("GET", "/site-visits", params={"lead_id": lid, "status": a.get("status")})
    return r if _is_err(r) else {"count": len(r), "site_visits": [{"site_visit_id": v.get("id"), "lead": v.get("lead_name"), "address": v.get("property_address"), "date": v.get("visit_date"), "time": v.get("visit_time"), "status": v.get("status")} for v in r[:15]]}


@vtool("site_visits", "Schedule a site visit for a lead.", {"lead_id": "s|", "lead_query": "s|", "property_address": "s|where", "visit_date": "s|YYYY-MM-DD", "visit_time": "s|HH:MM", "notes": "s|"}, ["property_address", "visit_date"])
async def va_schedule_site_visit(ctx, a):
    d = await _resolve_lead(ctx, a)
    if _is_err(d):
        return d
    r = await ctx.call("POST", "/site-visits", {"lead_id": d["id"], "property_address": a["property_address"], "visit_date": a["visit_date"], "visit_time": a.get("visit_time") or "", "notes": a.get("notes") or ""})
    return r if _is_err(r) else {"ok": True, "site_visit_id": r.get("id"), "lead": d["name"], "date": a["visit_date"], "time": a.get("visit_time")}


@vtool("site_visits", "Mark a site visit completed or reschedule it.", {"site_visit_id": "s|", "action": "e:complete,reschedule,remark|", "date": "s|", "time": "s|", "remarks": "s|"}, ["site_visit_id", "action"])
async def va_update_site_visit(ctx, a):
    r = await ctx.call("POST", f"/daily-agenda/site_visit/{a['site_visit_id']}/action", {"action": a["action"], "date": a.get("date") or "", "time": a.get("time") or "", "remarks": a.get("remarks") or ""})
    return r if _is_err(r) else {"ok": True}


# ---------- Payments / bills / commission ----------
def _bill_brief(b: dict) -> dict:
    return {"bill_id": b.get("id"), "bill_no": b.get("bill_no"), "customer": b.get("customer_name"), "project": b.get("project_name"), "flat": b.get("flat_number"), "agreement_value": b.get("total_agreement_value"), "booking_amount": b.get("booking_amount"),
            "loan_amount": b.get("loan_amount"), "bank": b.get("bank_name"), "brokerage": b.get("brokerage_amount"), "final_payable": b.get("final_payable"), "received": b.get("amount_received"), "balance_due": b.get("balance_due"), "payment_status": b.get("payment_status"), "agreement_date": b.get("agreement_date")}


@vtool("payments", "List brokerage bills / payments (filter by customer, project, payment status).", {"customer": "s|", "project": "s|", "payment_status": "e:unpaid,partial,paid|", "date_from": "s|", "date_to": "s|"})
async def va_list_bills(ctx, a):
    r = await ctx.call("GET", "/bills", params={k: a.get(k) for k in ("customer", "project", "payment_status", "date_from", "date_to")})
    items = r.get("items", r) if not _is_err(r) else None
    return r if items is None else {"count": len(items), "bills": [_bill_brief(b) for b in items[:12]]}


@vtool("payments", "Record a payment received against a customer's bill (brokerage/commission). Resolves the bill by customer name if bill_id not given.",
       {"bill_id": "s|", "customer": "s|customer name on bill", "amount": "n|amount received in rupees", "payment_date": "s|YYYY-MM-DD (default today)", "payment_mode": "s|cash/UPI/cheque/NEFT", "transaction_ref": "s|"}, ["amount"], sensitive=True)
async def va_record_payment(ctx, a, dry_run=False):
    if a.get("bill_id"):
        b = await ctx.call("GET", f"/bills/{a['bill_id']}")
    else:
        r = await ctx.call("GET", "/bills", params={"customer": a.get("customer")})
        if _is_err(r):
            return r
        items = r.get("items", r)
        if not items:
            return {"error": f"No bill found for '{a.get('customer')}'."}
        if len(items) > 1:
            return {"ambiguous": [_bill_brief(x) for x in items[:6]], "instruction": "Several bills match; ask which bill (bill no / project / flat)."}
        b = items[0]
    if _is_err(b):
        return b
    amt = float(a["amount"])
    new_recv = float(b.get("amount_received") or 0) + amt
    payable = float(b.get("final_payable") or 0)
    bal = max(payable - new_recv, 0)
    status = "paid" if payable and new_recv >= payable else ("partial" if new_recv > 0 else "unpaid")
    if dry_run:
        return f"Record payment of {_money(amt)} on bill {b.get('bill_no')} for {b.get('customer_name')} ({b.get('project_name') or ''}). Total received becomes {_money(new_recv)}, balance {_money(bal)}, status {status}"
    body = {k: b.get(k) for k in BillIn.model_fields if b.get(k) is not None}
    body.update({"amount_received": new_recv, "balance_due": bal, "payment_status": status, "payment_date": a.get("payment_date") or _ist_now().date().isoformat(), "payment_mode": a.get("payment_mode") or b.get("payment_mode") or "", "transaction_ref": a.get("transaction_ref") or b.get("transaction_ref") or ""})
    r = await ctx.call("PATCH", f"/bills/{b['id']}", body)
    return r if _is_err(r) else {"ok": True, "bill": _bill_brief(r)}


@vtool("payments", "Commission / brokerage summary across bills (total brokerage, received, balance) optionally for a date range or project.", {"date_from": "s|", "date_to": "s|", "project": "s|"})
async def va_commission_summary(ctx, a):
    r = await ctx.call("GET", "/bills", params={k: a.get(k) for k in ("date_from", "date_to", "project")})
    if _is_err(r):
        return r
    items = r.get("items", r)
    tot = sum(float(b.get("brokerage_amount") or 0) for b in items)
    pay = sum(float(b.get("final_payable") or 0) for b in items)
    rec = sum(float(b.get("amount_received") or 0) for b in items)
    return {"bills": len(items), "brokerage_total": tot, "final_payable_total": pay, "received_total": rec, "balance_total": max(pay - rec, 0), "unpaid_bills": sum(1 for b in items if (b.get("payment_status") or "unpaid") != "paid")}


# ---------- Attendance ----------
@vtool("attendance", "Attendance: today's/any date attendance list (managers) or summary; employees see their own login hours.", {"date": "s|YYYY-MM-DD", "start_date": "s|", "end_date": "s|", "staff": "s|employee name"})
async def va_check_attendance(ctx, a):
    sid = None
    if a.get("staff"):
        s = await _resolve_staff(ctx, a["staff"])
        if _is_err(s):
            return s
        sid = s["id"]
    r = await ctx.call("GET", "/attendance", params={"date": a.get("date") or (None if a.get("start_date") else _ist_now().date().isoformat()), "start_date": a.get("start_date"), "end_date": a.get("end_date"), "staff_id": sid})
    if _is_err(r) and r.get("status") == 403:
        r = await ctx.call("GET", "/attendance/login-hours", params={"date": a.get("date")})
    if _is_err(r):
        return r
    rows = r if isinstance(r, list) else r.get("items", r)
    if isinstance(rows, list):
        return {"count": len(rows), "rows": [{"staff": x.get("staff_name") or x.get("name"), "date": x.get("date"), "status": x.get("status"), "hours": x.get("login_hours") or x.get("hours"), "reason": x.get("reason")} for x in rows[:40]]}
    return rows


@vtool("attendance", "Mark attendance (present/absent/late) for an employee on a date — managers/HR only.", {"staff": "s|employee name", "date": "s|YYYY-MM-DD (default today)", "status": "e:present,absent,late|", "reason": "s|"}, ["staff", "status"], sensitive=True)
async def va_mark_attendance(ctx, a, dry_run=False):
    s = await _resolve_staff(ctx, a["staff"])
    if _is_err(s):
        return s
    dt = a.get("date") or _ist_now().date().isoformat()
    if dry_run:
        return f"Mark {s['name']} as {a['status']} on {dt}"
    r = await ctx.call("POST", "/attendance", {"staff_id": s["id"], "date": dt, "status": a["status"], "reason": a.get("reason") or ""})
    return r if _is_err(r) else {"ok": True}


@vtool("attendance", "Apply for leave for the logged-in employee.", {"start_date": "s|", "end_date": "s|", "type": "e:sick,casual,personal,emergency,unpaid|", "reason": "s|"}, ["start_date", "end_date", "reason"], sensitive=True)
async def va_apply_leave(ctx, a, dry_run=False):
    if dry_run:
        return f"Apply {a.get('type', 'casual')} leave from {a['start_date']} to {a['end_date']}: {a['reason']}"
    r = await ctx.call("POST", "/leaves", {"start_date": a["start_date"], "end_date": a["end_date"], "type": a.get("type") or "casual", "reason": a["reason"]})
    return r if _is_err(r) else {"ok": True}


# ---------- Employees ----------
@vtool("employees", "List employees / find an employee, their role, designation and reporting manager.", {"query": "s|name or role"})
async def va_find_employees(ctx, a):
    rows = await ctx.call("GET", "/users")
    if _is_err(rows):
        rows = await ctx.call("GET", "/chat/contacts")
    if _is_err(rows):
        return rows
    q = (a.get("query") or "").lower()
    rows = [u for u in rows if u.get("role") != "customer" and (not q or q in (u.get("name") or "").lower() or q in (u.get("role") or "").lower() or q in (u.get("designation") or "").lower())]
    return {"count": len(rows), "employees": [{"id": u["id"], "name": u.get("name"), "role": u.get("role"), "designation": u.get("designation"), "employee_id": u.get("employee_id"), "reports_to": u.get("reports_to_name") or u.get("reports_to"), "active": u.get("active", True)} for u in rows[:25]]}


@vtool("employees", "Team performance / staff report (leads, conversions per employee) for a period.", {"start_date": "s|", "end_date": "s|", "role": "s|"})
async def va_team_performance(ctx, a):
    r = await ctx.call("GET", "/reports/staff", params={"start_date": a.get("start_date"), "end_date": a.get("end_date"), "role": a.get("role")})
    if _is_err(r):
        return r
    items = r.get("items", r) if isinstance(r, dict) else r
    return {"rows": items[:25] if isinstance(items, list) else items}


@vtool("employees", "Update an employee record (designation, department, active status, role) — admin only.", {"staff": "s|name", "designation": "s|", "department": "s|", "active": "b|", "role": "s|"}, ["staff"], sensitive=True)
async def va_update_employee(ctx, a, dry_run=False):
    s = await _resolve_staff(ctx, a["staff"])
    if _is_err(s):
        return s
    changes = {k: a[k] for k in ("designation", "department", "active", "role") if a.get(k) is not None and a.get(k) != ""}
    if not changes:
        return {"error": "Nothing to change."}
    if dry_run:
        return f"Update employee {s['name']}: " + ", ".join(f"{k} → {v}" for k, v in changes.items())
    r = await ctx.call("PUT", f"/users/{s['id']}", changes)
    return r if _is_err(r) else {"ok": True}


# ---------- Tasks ----------
@vtool("tasks", "List my tasks / to-dos (today, overdue, in progress, completed, all) or search by title.", {"tab": "e:in_progress,today,overdue,completed,delegated,all|", "search": "s|"})
async def va_list_tasks(ctx, a):
    r = await ctx.call("GET", "/tasks", params={"tab": a.get("tab") or "in_progress", "search": a.get("search")})
    if _is_err(r):
        return r
    items = r.get("items", r) if isinstance(r, dict) else r
    return {"count": len(items), "tasks": [{"task_id": t.get("id"), "title": t.get("title"), "due_date": t.get("due_date"), "due_time": t.get("due_time"), "priority": t.get("priority"), "status": t.get("status"), "assigned_to": t.get("assigned_to_name"), "category": t.get("category")} for t in items[:20]]}


@vtool("tasks", "Create a task / to-do, optionally assigned to a colleague.", {"title": "s|", "due_date": "s|YYYY-MM-DD", "due_time": "s|HH:MM", "priority": "e:low,medium,high,very_high,now|", "assigned_to": "s|employee name (default me)", "description": "s|", "category": "s|"}, ["title"])
async def va_create_task(ctx, a):
    body = {"title": a["title"], "due_date": a.get("due_date") or "", "due_time": a.get("due_time") or "", "priority": a.get("priority") or "medium", "description": a.get("description") or "", "category": a.get("category") or "Office Work"}
    if a.get("assigned_to"):
        s = await _resolve_staff(ctx, a["assigned_to"])
        if _is_err(s):
            return s
        body.update({"assigned_to": s["id"], "assigned_to_name": s["name"], "status": "delegated" if s["id"] != ctx.user["id"] else "not_started"})
    r = await ctx.call("POST", "/tasks", body)
    return r if _is_err(r) else {"ok": True, "task_id": r.get("id"), "title": r.get("title"), "due": body["due_date"]}


@vtool("tasks", "Complete, reopen or change status of a task.", {"task_id": "s|", "action": "e:complete,reopen,in_progress,not_started|"}, ["task_id", "action"])
async def va_update_task(ctx, a):
    tid, act = a["task_id"], a["action"]
    if act in ("complete", "reopen"):
        r = await ctx.call("PATCH", f"/tasks/{tid}/{act}")
    else:
        r = await ctx.call("PATCH", f"/tasks/{tid}/status", {"status": act})
    return r if _is_err(r) else {"ok": True, "action": act}


# ---------- Goals ----------
@vtool("goals", "My (or a staff member's) goals/targets dashboard and achievement for today / this month.", {"staff": "s|employee name (managers)", "month": "s|YYYY-MM"})
async def va_goals_progress(ctx, a):
    sid = None
    if a.get("staff"):
        s = await _resolve_staff(ctx, a["staff"])
        if _is_err(s):
            return s
        sid = s["id"]
    dash = await ctx.call("GET", "/goals/dashboard", params={"staff_id": sid})
    monthly = await ctx.call("GET", "/goals/monthly", params={"staff_id": sid, "month": a.get("month")})
    return {"today": dash, "monthly": monthly}


@vtool("goals", "Set a target/goal for an employee (managers/admin).", {"staff": "s|", "period": "e:daily,weekly,monthly,yearly|", "metric": "s|e.g. calls, follow_ups, site_visits, bookings, leads", "target": "n|", "start_date": "s|YYYY-MM-DD"}, ["staff", "period", "metric", "target", "start_date"], sensitive=True)
async def va_set_goal(ctx, a, dry_run=False):
    s = await _resolve_staff(ctx, a["staff"])
    if _is_err(s):
        return s
    if dry_run:
        return f"Set {a['period']} target for {s['name']}: {a['metric']} = {a['target']} from {a['start_date']}"
    r = await ctx.call("POST", "/goals", {"staff_ids": [s["id"]], "period": a["period"], "targets": {a["metric"]: a["target"]}, "start_date": a["start_date"]})
    return r if _is_err(r) else {"ok": True}


# ---------- Reports ----------
@vtool("reports", "MIS / performance reports: dashboard stats, summary, monthly sales, missed follow-ups, leads report, leaderboard, call report, productivity.",
       {"report": "e:dashboard,summary,monthly_sales,missed_followups,leads,leaderboard,calls,productivity,smart_alerts|", "period": "e:daily,weekly,monthly|for calls report", "date_from": "s|", "date_to": "s|"}, ["report"])
async def va_get_report(ctx, a):
    rep = a["report"]
    path, params = {"dashboard": ("/dashboard/stats", {}), "summary": ("/reports/summary", {}), "monthly_sales": ("/reports/monthly-sales", {"months": 6}), "missed_followups": ("/reports/missed-followups", {}),
                    "leads": ("/reports/leads", {"date_from": a.get("date_from"), "date_to": a.get("date_to")}), "leaderboard": ("/dashboard/leaderboard", {}), "calls": ("/comms/report", {"period": a.get("period") or "daily"}),
                    "productivity": ("/productivity/summary", {}), "smart_alerts": ("/dashboard/smart-alerts", {})}[rep]
    r = await ctx.call("GET", path, params=params)
    if _is_err(r):
        return r
    s = json.dumps(r, default=str)
    return r if len(s) <= 6000 else {"truncated": True, "data": s[:6000]}


# ---------- Documents ----------
@vtool("documents", "Legal documents: list sale/rent agreements, quotations or upcoming renewals.", {"kind": "e:agreements,quotations,renewals|", "query": "s|"}, ["kind"])
async def va_list_documents(ctx, a):
    path = {"agreements": "/legal/agreements", "quotations": "/legal/quotations", "renewals": "/legal/agreements/upcoming-renewals"}[a["kind"]]
    r = await ctx.call("GET", path, params={"q": a.get("query"), "search": a.get("query")})
    if _is_err(r):
        return r
    items = r.get("items", r) if isinstance(r, dict) else r
    return {"count": len(items), "items": [{k: v for k, v in it.items() if k in ("id", "agreement_no", "quotation_no", "type", "agreement_type", "customer_name", "party_a", "party_b", "status", "workflow_status", "created_at", "end_date", "renewal_date", "total")} for it in items[:15]]}


# ---------- Notifications / reminders / agenda ----------
@vtool("notifications", "Today's and tomorrow's agenda: tasks, follow-ups, site visits, pending and overdue items (the login reminder popup).", {"day": "e:today,tomorrow,both|"})
async def va_daily_agenda(ctx, a):
    r = await ctx.call("GET", "/daily-agenda")
    if _is_err(r):
        return r
    day = a.get("day") or "both"
    out = {}
    for k in ("today", "tomorrow"):
        if day in (k, "both") and isinstance(r.get(k), dict):
            out[k] = {sec: [{"id": i.get("id"), "title": i.get("title") or i.get("lead_name") or i.get("customer"), "time": i.get("time"), "status": i.get("status"), "kind": i.get("kind")} for i in (items or [])[:12]] for sec, items in r[k].items() if isinstance(items, list)}
    out["counts"] = r.get("counts")
    return out


@vtool("notifications", "Set a reminder / meeting / note for me (meeting with date-time, or a sticky note).", {"kind": "e:reminder,meeting,note|", "title": "s|", "date": "s|YYYY-MM-DD", "time": "s|HH:MM", "details": "s|", "lead_query": "s|related lead name"}, ["kind", "title"])
async def va_set_reminder(ctx, a):
    if a["kind"] == "note":
        r = await ctx.call("POST", "/notes", {"title": a["title"], "body": a.get("details") or a["title"]})
    elif a["kind"] == "meeting":
        r = await ctx.call("POST", "/meetings", {"title": a["title"], "meeting_date": a.get("date") or _ist_now().date().isoformat(), "meeting_time": a.get("time") or "", "agenda": a.get("details") or ""})
    else:
        r = await ctx.call("POST", "/tasks", {"title": a["title"], "due_date": a.get("date") or _ist_now().date().isoformat(), "due_time": a.get("time") or "", "priority": "high", "category": "Reminder", "description": a.get("details") or ""})
    return r if _is_err(r) else {"ok": True, "kind": a["kind"], "id": r.get("id")}


@vtool("notifications", "Upcoming lead follow-up reminders for the next N days.", {"days": "i|default 1"})
async def va_upcoming_reminders(ctx, a):
    r = await ctx.call("GET", "/leads/reminders/upcoming", params={"days": a.get("days") or 1})
    return r if _is_err(r) else {"items": (r.get("items", r) if isinstance(r, dict) else r)[:20]}


# ---------- Admin settings ----------
@vtool("admin_settings", "Read system settings, company profile, active notices (admin).", {"what": "e:system,company,notices|"}, ["what"])
async def va_admin_read_settings(ctx, a):
    return await ctx.call("GET", {"system": "/settings/system", "company": "/settings/company", "notices": "/notices"}[a["what"]])


@vtool("admin_settings", "Post a notice to all staff (admin).", {"title": "s|", "body": "s|"}, ["title", "body"], sensitive=True)
async def va_post_notice(ctx, a, dry_run=False):
    if dry_run:
        return f"Post notice '{a['title']}': {a['body']}"
    r = await ctx.call("POST", "/notices", {"title": a["title"], "body": a["body"], "active": True})
    return r if _is_err(r) else {"ok": True}


@vtool("admin_settings", "Enable or disable the voice agent for an employee (admin).", {"staff": "s|", "enabled": "b|"}, ["staff", "enabled"], sensitive=True)
async def va_set_voice_access(ctx, a, dry_run=False):
    s = await _resolve_staff(ctx, a["staff"])
    if _is_err(s):
        return s
    if dry_run:
        return f"{'Enable' if a['enabled'] else 'Disable'} Voice Agent for {s['name']}"
    r = await ctx.call("PUT", f"/voice/permissions/{s['id']}", {"voice_access": bool(a["enabled"])})
    return r if _is_err(r) else {"ok": True}


# ---------- Agent core ----------
async def _voice_allowed(user: dict, module: str) -> bool:
    u = await db.users.find_one({"_id": ObjectId(user["id"])}, {"voice_access": 1, "voice_permissions": 1}) or {}
    return bool(u.get("voice_access")) and bool((u.get("voice_permissions") or {}).get(module))


async def _voice_dispatch(ctx: _VoiceCtx, name: str, args: dict, session: dict) -> dict:
    if name == "confirm_pending_action":
        pend = session.get("pending")
        if not pend:
            return {"error": "There is no pending action to confirm."}
        if pend.get("turn") == session.get("_turn"):
            return {"error": "The user has not confirmed yet. Read back the summary and wait for their yes/no in their next message."}
        spec = VOICE_TOOLS[pend["tool"]]
        if not await _voice_allowed(ctx.user, spec["module"]):
            session["pending"] = None
            return {"error": "Permission was revoked before confirmation. Action cancelled."}
        session["pending"] = None
        return await spec["fn"](ctx, pend["args"])
    if name == "cancel_pending_action":
        session["pending"] = None
        return {"ok": True, "cancelled": True}
    spec = VOICE_TOOLS.get(name)
    if not spec:
        return {"error": "Unknown action"}
    if not await _voice_allowed(ctx.user, spec["module"]):
        return {"error": f"Voice permission for '{VOICE_COMMAND_LABEL[spec['module']]}' is not enabled for you. Ask your administrator."}
    if not (await _ai_settings())["agents"].get(_VOICE_MODULE_AGENT.get(spec["module"], "chat"), True):
        return {"error": "That AI agent is switched off by the administrator in AI Control Center."}
    if name.startswith("delete_") and ctx.user.get("role") not in DELETE_ROLES:
        await db.deletion_log.insert_one({"user_id": ctx.user["id"], "user_name": ctx.user.get("name", ""), "role": ctx.user.get("role"), "module": spec["module"], "path": f"voice:{name}", "method": "VOICE", "record_id": args.get("lead_id"),
                                          "record_summary": args.get("lead_query") or "", "via": "voice_agent", "status": "blocked", "at": now_iso(), "date_ist": _ist_now().date().isoformat(), "time_ist": _ist_now().strftime("%H:%M:%S")})
        return {"error": DELETE_DENIED_MSG}
    if spec["sensitive"]:
        res = await spec["fn"](ctx, args, dry_run=True)
        if _is_err(res):
            return res
        session["pending"] = {"tool": name, "args": args, "summary": res, "turn": session.get("_turn")}
        return {"needs_confirmation": True, "summary": res, "instruction": "Read this summary back to the user in their language and ask them to say yes to confirm or no to cancel. Do nothing else now."}
    return await spec["fn"](ctx, args)


_VOICE_MODULE_AGENT = {"leads": "lead", "customers": "lead", "followups": "followup", "communications": "followup", "site_visits": "site_visit", "properties": "property_search", "deals": "lead", "payments": "mis", "attendance": "performance",
                       "employees": "performance", "tasks": "tasks_habits", "habits": "tasks_habits", "goals": "tasks_habits", "reports": "mis", "documents": "lead", "notifications": "followup", "admin_settings": "chat"}


def _voice_tools_for(perms: dict, agents: Optional[dict] = None) -> list:
    agents = agents or {}
    tools = [{"type": "function", "function": {"name": n, "description": s["desc"], "parameters": s["schema"]}} for n, s in VOICE_TOOLS.items() if perms.get(s["module"]) and agents.get(_VOICE_MODULE_AGENT.get(s["module"], "chat"), True)]
    tools.append({"type": "function", "function": {"name": "confirm_pending_action", "description": "Execute the pending action after the user says yes/haan/confirm/ok/kar do.", "parameters": {"type": "object", "properties": {}}}})
    tools.append({"type": "function", "function": {"name": "cancel_pending_action", "description": "Cancel the pending action when the user says no/nahi/cancel/rehne do.", "parameters": {"type": "object", "properties": {}}}})
    return tools


def _voice_system_prompt(user: dict, perms: dict, session: dict, context: dict) -> str:
    now = _ist_now()
    allowed = [VOICE_COMMAND_LABEL[m] for m in VOICE_COMMANDS if perms.get(m)]
    hist = "\n".join(f"{m['role'].upper()}: {m['content'][:900]}" for m in (session.get("messages") or [])[-16:])
    pend = session.get("pending")
    pending_line = ("PENDING ACTION awaiting the user's yes/no: " + pend["summary"]) if pend else ""
    ctx_lines = []
    if context.get("lead_id"):
        ctx_lines.append(f"The employee currently has lead id {context['lead_id']} open on screen — 'this lead / is lead / yeh customer' refers to it.")
    if context.get("path"):
        ctx_lines.append(f"Current CRM page: {context['path']}")
    return f"""You are the Property Hub Group CRM Voice Work Agent for {user.get('name')} (role: {user.get('role')}, employee id: {user.get('employee_id') or '-'}).
Today is {now.strftime('%A %d %B %Y, %H:%M')} IST (date {now.date().isoformat()}). Resolve relative dates (aaj/kal/parso/next Monday) to YYYY-MM-DD yourself; kal = tomorrow unless the sentence is clearly about the past.
Language: the employee speaks Hindi, English or Hinglish. ALWAYS reply in the same language and script they used (Devanagari for Hindi, Latin Hinglish for Hinglish, English for English). Replies are spoken aloud: keep them short (1–3 sentences), natural, no markdown, no bullet symbols, no tool names, amounts in Indian style (50,000 / 30 lakh).
You can only act through the provided tools. Never invent data; if a tool returns an error, explain it briefly. Only these CRM modules are enabled for this employee's voice agent: {', '.join(allowed) or 'none'}. If asked for anything else, say the admin has not enabled that module for voice.
Rules: (1) If required details are missing (e.g. mobile number for a new lead), ask for them — one question at a time. (2) If a tool returns 'ambiguous', read the short list and ask which one. (3) If a tool returns needs_confirmation, read back the summary and ask for yes/no; when the user confirms call confirm_pending_action, if they decline call cancel_pending_action. (4) After a successful action, confirm clearly what was saved (name, date, amount). (5) Every action runs under this employee's own login and CRM role; you cannot bypass CRM permissions. (6) For lists, mention the count and the top few items briefly.
{chr(10).join(ctx_lines)}
{pending_line}
Conversation so far:
{hist or '(new conversation)'}"""


async def _voice_stream(request: Request, user: dict, p: VoiceChatIn):
    u = await db.users.find_one({"_id": ObjectId(user["id"])}) or {}
    perms = {m: bool((u.get("voice_permissions") or {}).get(m)) for m in VOICE_COMMANDS} if u.get("voice_access") else {}
    if not u.get("voice_access"):
        yield f"data: {json.dumps({'t': 'error', 'message': 'Voice Agent access is disabled for your account.'})}\n\n"
        return
    try:
        _ai_cfg = await _ai_guard("voice", user)
    except HTTPException as e:
        yield f"data: {json.dumps({'t': 'error', 'message': e.detail})}\n\n"
        return
    session = await db.voice_sessions.find_one({"session_id": p.session_id, "user_id": user["id"]}) or {"session_id": p.session_id, "user_id": user["id"], "messages": [], "pending": None, "created_at": now_iso()}
    context = p.context or {}
    session["_turn"] = str(ObjectId())
    ctx = _VoiceCtx(request, {**user, "_ctx_lead_id": context.get("lead_id")})
    text = p.text.strip()[:2000]
    chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=f"voice-{p.session_id}-{int(_ist_now().timestamp())}", system_message=_voice_system_prompt(user, perms, session, context)).with_model("openai", _ai_cfg["model"]).with_tools(_voice_tools_for(perms, _ai_cfg["agents"]), tool_choice="auto")
    reply_parts: List[str] = []
    tool_log: List[dict] = []
    user_msg = UserMessage(text=text)
    try:
        for _round in range(6):
            pending = []
            async for ev in chat.stream_message(user_msg):
                if isinstance(ev, TextDelta):
                    reply_parts.append(ev.content)
                    yield f"data: {json.dumps({'t': 'delta', 'c': ev.content})}\n\n"
                elif isinstance(ev, ToolCallStart):
                    yield f"data: {json.dumps({'t': 'tool', 'name': ev.name, 'status': 'running'})}\n\n"
                elif isinstance(ev, ToolCallReady):
                    pending.append(ev.tool_call)
                elif isinstance(ev, StreamDone):
                    break
            if not pending:
                break
            for tc in pending:
                args = tc.arguments if isinstance(tc.arguments, dict) else (json.loads(tc.arguments or "{}") if tc.arguments else {})
                try:
                    res = await _voice_dispatch(ctx, tc.name, args, session)
                except Exception as e:  # noqa: BLE001
                    res = {"error": f"Action failed: {str(e)[:200]}"}
                tool_log.append({"tool": tc.name, "args": args, "ok": not _is_err(res), "result": json.dumps(res, default=str)[:600]})
                st = "error" if _is_err(res) else ("pending" if isinstance(res, dict) and res.get("needs_confirmation") else "done")
                yield f"data: {json.dumps({'t': 'tool', 'name': tc.name, 'status': st})}\n\n"
                chat.add_tool_result(tc.id, json.dumps(res, default=str))
            user_msg = None
    except Exception as e:  # noqa: BLE001
        logging.exception("voice agent failure")
        _voice_err = str(e)[:300]
        yield f"data: {json.dumps({'t': 'error', 'message': f'Voice agent error: {str(e)[:200]}'})}\n\n"
    else:
        _voice_err = ""
    reply = "".join(reply_parts).strip()
    await _ai_log("voice", user, len(text) + 4000, len(reply) + sum(len(t["result"]) for t in tool_log), not _voice_err, error=_voice_err, meta={"tools": [t["tool"] for t in tool_log]}, model=_ai_cfg["model"])
    msgs = (session.get("messages") or []) + [{"role": "user", "content": text, "at": now_iso()}, {"role": "assistant", "content": reply, "at": now_iso()}]
    await db.voice_sessions.update_one({"session_id": p.session_id, "user_id": user["id"]}, {"$set": {"messages": msgs[-40:], "pending": session.get("pending"), "last_turn": session.get("_turn"), "updated_at": now_iso(), "created_at": session.get("created_at")}}, upsert=True)
    await db.voice_command_log.insert_one({"user_id": user["id"], "user_name": user.get("name", ""), "role": user.get("role"), "session_id": p.session_id, "text": text, "lang": p.lang, "reply": reply[:1000], "tools": tool_log,
                                           "actions_executed": [t["tool"] for t in tool_log if t["ok"] and t["tool"] != "cancel_pending_action" and not (t["result"].startswith('{"needs_confirmation"'))],
                                           "status": "ok" if all(t["ok"] for t in tool_log) else "partial", "at": now_iso(), "date_ist": _ist_now().date().isoformat()})
    yield f"data: {json.dumps({'t': 'done', 'reply': reply, 'pending': session.get('pending'), 'effects': ctx.effects})}\n\n"


@api.post("/voice/agent/chat")
async def voice_agent_chat(p: VoiceChatIn, request: Request, user: dict = Depends(get_current_user)):
    """SSE stream: delta / tool / done events. Runs the employee's spoken or typed command through the AI agent."""
    return StreamingResponse(_voice_stream(request, user, p), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@api.post("/voice/agent/reset")
async def voice_agent_reset(p: VoiceResetIn, user: dict = Depends(get_current_user)):
    await db.voice_sessions.delete_one({"session_id": p.session_id, "user_id": user["id"]})
    return {"ok": True}


@api.get("/voice/logs")
async def voice_logs(user_id: Optional[str] = None, date: Optional[str] = None, limit: int = 100, user: dict = Depends(require_role("super_admin", "admin"))):
    q: dict = {}
    if user_id:
        q["user_id"] = user_id
    if date:
        q["date_ist"] = date
    docs = await db.voice_command_log.find(q).sort("at", -1).limit(max(1, min(limit, 500))).to_list(500)
    return {"items": [doc_to_out(d) for d in docs]}




# ==========================================================================
# CENTRAL DELETE / EXPORT / ASSIGN POLICY MIDDLEWARE
# Every DELETE (and delete-like POST) under /api passes through here, so new modules
# inherit the policy automatically. Enforced server-side, logged to deletion_log.
# ==========================================================================
_POLICY_MODULE_MAP = [
    ("/api/habits", "habits"), ("/api/leads", "leads"), ("/api/follow-ups", "leads"), ("/api/site-visits", "leads"), ("/api/comms", "leads"), ("/api/call-logs", "leads"),
    ("/api/customers", "customers"), ("/api/properties", "properties"), ("/api/listings", "listings"), ("/api/website", "website"),
    ("/api/users", "staff"), ("/api/staff", "staff"), ("/api/teams", "staff"), ("/api/attendance", "staff"), ("/api/leaves", "staff"), ("/api/goals", "staff"), ("/api/location", "staff"),
    ("/api/tasks", "tasks"), ("/api/todo-categories", "tasks"), ("/api/meetings", "tasks"), ("/api/notes", "tasks"), ("/api/notices", "tasks"), ("/api/daily-agenda", "tasks"),
    ("/api/legal", "legal"), ("/api/whatsapp", "legal"), ("/api/bills", "finance"), ("/api/reports", "reports"), ("/api/data", "reports"),
    ("/api/settings", "settings"), ("/api/voice", "settings"), ("/api/permissions", "settings"),
]
_POLICY_COLLECTION = {"/api/habits/logs": "habit_logs", "/api/habits": "habits", "/api/leads/trash": "leads", "/api/leads": "leads", "/api/follow-ups": "follow_ups", "/api/site-visits": "site_visits", "/api/comms": "comm_logs", "/api/call-logs": "call_logs", "/api/customers": "customers",
                      "/api/properties": "properties", "/api/listings": "listings", "/api/website/flats": "website_flats", "/api/website/branches": "branches", "/api/website/services": "services", "/api/website/documents": "required_documents",
                      "/api/users": "users", "/api/staff": "staff", "/api/teams": "teams", "/api/attendance": "attendance", "/api/leaves": "leaves", "/api/goals": "goals", "/api/tasks": "tasks", "/api/meetings": "meetings", "/api/notes": "notes",
                      "/api/notices": "notices", "/api/legal/agreements": "agreements", "/api/legal/quotations": "quotations", "/api/legal/custom-types": "legal_custom_types", "/api/whatsapp/templates": "wa_templates", "/api/bills": "bills"}
_DELETE_LIKE_POST = ("/trash/empty", "/purge", "/bulk-delete")
_POLICY_EXEMPT_DELETE = ("/api/chat/rooms/",)     # leaving a chat room is not a data deletion
_SNAPSHOT_SKIP = {"images", "photos", "floor_plans", "data", "file", "content", "base64", "image", "logo", "password_hash", "password"}
_NAME_KEYS = ("name", "title", "bill_no", "quotation_no", "agreement_no", "subject", "customer_name", "email", "property_address", "conversation")


def _policy_module(path: str) -> str:
    for prefix, mod in _POLICY_MODULE_MAP:
        if path.startswith(prefix):
            return mod
    return "settings"


async def _policy_user(request: Request) -> Optional[dict]:
    token = request.cookies.get("access_token") or (request.headers.get("Authorization", "")[7:] if request.headers.get("Authorization", "").startswith("Bearer ") else "")
    if not token:
        return None
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
        sess = await db.auth_sessions.find_one({"sid": payload.get("sid", "")}, {"active": 1})
        if not sess or not sess.get("active"):
            return None
        u = await db.users.find_one({"_id": ObjectId(payload["sub"])})
        return doc_to_out(u) if u else None
    except Exception:  # noqa: BLE001
        return None


async def _policy_snapshot(path: str) -> tuple:
    seg = path.rstrip("/").split("/")
    rid = next((x for x in reversed(seg) if len(x) == 24 and all(c in "0123456789abcdefABCDEF" for c in x)), None)
    coll = next((c for p, c in sorted(_POLICY_COLLECTION.items(), key=lambda kv: -len(kv[0])) if path.startswith(p)), None)
    if not rid or not coll:
        return rid, None, ""
    doc = await db[coll].find_one({"_id": ObjectId(rid)}, {k: 0 for k in _SNAPSHOT_SKIP})
    if not doc:
        return rid, None, ""
    snap = json.loads(json.dumps(doc_to_out(doc), default=str))
    summary = next((str(snap[k]) for k in _NAME_KEYS if snap.get(k)), rid)
    return rid, snap, summary[:200]


@app.middleware("http")
async def delete_policy_middleware(request: Request, call_next):
    path = request.url.path
    method = request.method
    is_delete = (method == "DELETE" or (method == "POST" and path.endswith(_DELETE_LIKE_POST))) and path.startswith("/api/") and not path.startswith(_POLICY_EXEMPT_DELETE)
    is_export = method == "GET" and path.startswith("/api/") and ("/export" in path or path.endswith(".xlsx")) and "/template" not in path
    is_assign = method == "POST" and path == "/api/leads/bulk-assign"
    if not (is_delete or is_export or is_assign):
        return await call_next(request)
    user = await _policy_user(request)
    if not user:
        return await call_next(request)       # endpoint returns 401 itself
    module = _policy_module(path)
    if is_export or is_assign:
        action = "export" if is_export else "assign"
        if not await _has_perm(user, module, action):
            return JSONResponse(status_code=403, content={"detail": f"{action.title()} permission is not enabled for your role ({module})."})
        return await call_next(request)
    ip = _client_ip(request)
    rid, snap, summary = await _policy_snapshot(path)
    base = {"user_id": user["id"], "user_name": user.get("name", ""), "role": user.get("role"), "module": module, "path": path, "method": method, "record_id": rid, "record_summary": summary,
            "ip": ip, "via": "voice_agent" if request.headers.get("x-voice-agent") else "app", "at": now_iso(), "date_ist": _ist_now().date().isoformat(), "time_ist": _ist_now().strftime("%H:%M:%S")}
    if not await _has_perm(user, module, "delete"):
        await db.deletion_log.insert_one({**base, "status": "blocked"})
        return JSONResponse(status_code=403, content={"detail": DELETE_DENIED_MSG})
    response = await call_next(request)
    if response.status_code < 300:
        await db.deletion_log.insert_one({**base, "status": "deleted", "snapshot": snap, "soft_delete": path.startswith("/api/leads/") and "/trash/" not in path or "/legal/quotations/" in path and "permanent" not in str(request.url.query)})
    return response


@api.get("/permissions/deletion-log")
async def deletion_log(user_id: Optional[str] = None, module: Optional[str] = None, status: Optional[str] = None, date: Optional[str] = None, limit: int = 200, user: dict = Depends(require_role("super_admin", "admin"))):
    q: dict = {}
    if user_id:
        q["user_id"] = user_id
    if module:
        q["module"] = module
    if status:
        q["status"] = status
    if date:
        q["date_ist"] = date
    docs = await db.deletion_log.find(q, {"snapshot": 0}).sort("at", -1).limit(max(1, min(limit, 1000))).to_list(1000)
    return {"items": [doc_to_out(d) for d in docs]}


@api.get("/permissions/deletion-log/{log_id}")
async def deletion_log_detail(log_id: str, user: dict = Depends(require_role("super_admin", "admin"))):
    oid = _oid_or_none(log_id)
    d = await db.deletion_log.find_one({"_id": oid}) if oid else None
    if not d:
        raise HTTPException(404, "Not found")
    return doc_to_out(d)


@api.get("/permissions/me")
async def my_permissions(user: dict = Depends(get_current_user)):
    """Effective action flags for the logged-in user (used by the UI to hide controls; the server enforces regardless)."""
    out = {m: {a: await _has_perm(user, m, a) for a in ACTIONS} for m in MODULES}
    return {"role": user["role"], "can_delete": user["role"] in DELETE_ROLES, "modules": out}




# ==========================================================================
# HABIT TRACKER — daily habits (tick or count-to-target), company habits assigned
# to employees, history, daily/weekly/monthly reports, 15 granular permissions
# (per role in Role & Permission Management + per-employee overrides).
# ==========================================================================
HABIT_ACTIONS = ["view", "create", "edit", "complete", "own_history", "team_history", "create_company", "assign", "edit_assigned",
                 "report_daily", "report_weekly", "report_monthly", "export", "delete", "delete_history"]
HABIT_ACTION_LABEL = {"view": "View Habit Tracker", "create": "Create Habit", "edit": "Edit Habit", "complete": "Mark Habit as Complete", "own_history": "View Own Habit History", "team_history": "View Team Habit History",
                      "create_company": "Create Company Habits", "assign": "Assign Habits to Employees", "edit_assigned": "Edit Assigned Employee Habits", "report_daily": "View Daily Reports", "report_weekly": "View Weekly Reports",
                      "report_monthly": "View Monthly Reports", "export": "Export Habit Reports", "delete": "Delete Habit", "delete_history": "Delete Habit History"}
_H_OWN = {"view", "create", "edit", "complete", "own_history"}
_H_MGR = _H_OWN | {"team_history", "create_company", "assign", "edit_assigned", "report_daily", "report_weekly", "report_monthly", "export"}
HABIT_DEFAULTS = {r: {a: True for a in HABIT_ACTIONS} for r in ("super_admin", "admin")}
HABIT_DEFAULTS.update({r: {a: (a in _H_MGR) for a in HABIT_ACTIONS} for r in ("senior_manager", "manager")})
HABIT_DEFAULTS["team_leader"] = {a: (a in _H_OWN | {"team_history", "report_daily", "report_weekly"}) for a in HABIT_ACTIONS}
HABIT_DEFAULTS.update({r: {a: (a in _H_OWN) for a in HABIT_ACTIONS} for r in ("sales_executive", "telecaller", "reception", "hr", "accountant", "legal", "document_executive")})
HABIT_DEFAULTS["customer"] = {a: False for a in HABIT_ACTIONS}


def _habit_matrix(stored: Optional[dict]) -> dict:
    out = {}
    for r in ROLES:
        base = dict(HABIT_DEFAULTS.get(r, {a: False for a in HABIT_ACTIONS}))
        base.update({k: bool(v) for k, v in ((stored or {}).get(r) or {}).items() if k in HABIT_ACTIONS})
        if r not in DELETE_ROLES:
            base["delete"] = base["delete_history"] = False
        out[r] = base
    return out


async def _habit_perms(user: dict) -> dict:
    doc = await db.permissions.find_one({"_id": "habits"})
    perms = dict(_habit_matrix((doc or {}).get("roles")).get(user["role"], {}))
    u = await db.users.find_one({"_id": ObjectId(user["id"])}, {"habit_permissions_override": 1}) or {}
    for k, v in (u.get("habit_permissions_override") or {}).items():
        if k in HABIT_ACTIONS and not (k in ("delete", "delete_history") and user["role"] not in DELETE_ROLES):
            perms[k] = bool(v)
    return perms


async def _habit_require(user: dict, *actions: str) -> dict:
    perms = await _habit_perms(user)
    for a in actions:
        if not perms.get(a):
            raise HTTPException(403, f"Habit Tracker permission required: {HABIT_ACTION_LABEL[a]}")
    return perms


async def _habit_scope_ids(user: dict, perms: dict, staff_id: Optional[str]) -> List[str]:
    """Which users' habits may this caller see: self always; team if team_history; everyone for admins."""
    if not staff_id or staff_id == user["id"]:
        return [user["id"]]
    if user["role"] in DELETE_ROLES:
        return [staff_id]
    if perms.get("team_history") and staff_id in await _subtree_ids(user["id"]):
        return [staff_id]
    raise HTTPException(403, "You can only view habits of employees in your reporting team")


class HabitIn(BaseModel):
    title: str
    description: Optional[str] = ""
    target: Optional[int] = None          # None → simple tick; else count towards target
    unit: Optional[str] = ""
    type: Literal["personal", "company"] = "personal"
    assigned_to: List[str] = []
    active: bool = True


class HabitLogIn(BaseModel):
    date: Optional[str] = None
    value: Optional[int] = None           # count habits
    done: Optional[bool] = None           # tick habits
    staff_id: Optional[str] = None        # managers/admins logging for an assigned employee
    note: Optional[str] = ""


class HabitPermsIn(BaseModel):
    matrix: dict


class HabitUserPermsIn(BaseModel):
    override: dict


def _habit_out(h: dict, log: Optional[dict] = None) -> dict:
    o = doc_to_out(dict(h))
    if log is not None:
        o["today"] = {"value": log.get("value", 0), "done": bool(log.get("done")), "note": log.get("note", ""), "log_id": log.get("id")} if log else {"value": 0, "done": False, "note": "", "log_id": None}
    return o


def _habit_done(h: dict, log: Optional[dict]) -> bool:
    if not log:
        return False
    return bool(log.get("done")) if not h.get("target") else int(log.get("value") or 0) >= int(h["target"])


def _habit_q_for(uid: str) -> dict:
    return {"active": {"$ne": False}, "$or": [{"type": "personal", "owner_id": uid}, {"type": "company", "assigned_to": uid}]}


# ---- permissions management ----
@api.get("/habits/permissions")
async def habit_permissions_get(user: dict = Depends(require_role("super_admin", "admin"))):
    doc = await db.permissions.find_one({"_id": "habits"})
    return {"actions": [{"key": a, "label": HABIT_ACTION_LABEL[a]} for a in HABIT_ACTIONS], "roles": ROLES, "matrix": _habit_matrix((doc or {}).get("roles")), "updated_at": (doc or {}).get("updated_at")}


@api.put("/habits/permissions")
async def habit_permissions_put(p: HabitPermsIn, user: dict = Depends(require_role("super_admin", "admin"))):
    current = _habit_matrix(((await db.permissions.find_one({"_id": "habits"})) or {}).get("roles"))
    matrix = _habit_matrix({r: v for r, v in p.matrix.items() if r in ROLES})
    if user["role"] != "super_admin":
        for locked in ("super_admin", "admin"):
            if matrix[locked] != current[locked]:
                raise HTTPException(403, f"Only the Super Admin can change {locked.replace('_', ' ').title()} privileges")
    for r, acts in p.matrix.items():
        if r not in DELETE_ROLES and isinstance(acts, dict) and (acts.get("delete") or acts.get("delete_history")):
            raise HTTPException(400, f"Delete permissions cannot be granted to {r.replace('_', ' ').title()}")
    await db.permission_history.insert_one({"admin_id": user["id"], "admin_name": user.get("name", ""), "section": "habits", "before": current, "after": matrix, "at": now_iso()})
    await db.permissions.update_one({"_id": "habits"}, {"$set": {"roles": matrix, "updated_at": now_iso(), "updated_by": user["id"]}}, upsert=True)
    return {"ok": True, "matrix": matrix}


@api.get("/habits/permissions/user/{uid}")
async def habit_user_perms_get(uid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    oid = _oid_or_none(uid)
    u = await db.users.find_one({"_id": oid}) if oid else None
    if not u:
        raise HTTPException(404, "User not found")
    eff = await _habit_perms({"id": uid, "role": u.get("role", "")})
    return {"user": {"id": uid, "name": u.get("name"), "role": u.get("role")}, "actions": [{"key": a, "label": HABIT_ACTION_LABEL[a]} for a in HABIT_ACTIONS], "override": u.get("habit_permissions_override") or {}, "effective": eff}


@api.put("/habits/permissions/user/{uid}")
async def habit_user_perms_put(uid: str, p: HabitUserPermsIn, user: dict = Depends(require_role("super_admin", "admin"))):
    oid = _oid_or_none(uid)
    u = await db.users.find_one({"_id": oid}) if oid else None
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") == "super_admin" and user["role"] != "super_admin":
        raise HTTPException(403, "Only the Super Admin can change Super Admin privileges")
    ov = {k: bool(v) for k, v in p.override.items() if k in HABIT_ACTIONS}
    if u.get("role") not in DELETE_ROLES and (ov.get("delete") or ov.get("delete_history")):
        raise HTTPException(400, "Delete permissions cannot be granted to this role")
    await db.users.update_one({"_id": oid}, {"$set": {"habit_permissions_override": ov}})
    await db.permission_history.insert_one({"admin_id": user["id"], "admin_name": user.get("name", ""), "section": "habits_user", "employee_id": uid, "employee_name": u.get("name", ""), "after": ov, "at": now_iso()})
    return {"ok": True, "effective": await _habit_perms({"id": uid, "role": u.get("role", "")})}


@api.get("/habits/me-permissions")
async def habit_me_perms(user: dict = Depends(get_current_user)):
    return {"permissions": await _habit_perms(user), "labels": HABIT_ACTION_LABEL}


# ---- habits CRUD ----
@api.get("/habits")
async def habits_list(date: Optional[str] = None, staff_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    perms = await _habit_require(user, "view")
    uid = (await _habit_scope_ids(user, perms, staff_id))[0]
    day = date or _ist_now().date().isoformat()
    habits = await db.habits.find(_habit_q_for(uid)).sort("created_at", 1).to_list(500)
    logs = {str(l["habit_id"]): doc_to_out(l) for l in await db.habit_logs.find({"user_id": uid, "date": day}).to_list(1000)}
    out = []
    for h in habits:
        hid = str(h["_id"])
        o = _habit_out(h, logs.get(hid))
        o["completed"] = _habit_done(h, logs.get(hid))
        out.append(o)
    return {"date": day, "staff_id": uid, "items": out, "done": sum(1 for o in out if o["completed"]), "total": len(out), "permissions": perms}


@api.post("/habits")
async def habit_create(p: HabitIn, user: dict = Depends(get_current_user)):
    need = ["create"] if p.type == "personal" else ["create_company"]
    if p.assigned_to:
        need.append("assign")
    perms = await _habit_require(user, *need)
    assigned = []
    if p.type == "company":
        allowed = None if user["role"] in DELETE_ROLES else await _subtree_ids(user["id"])
        for sid in p.assigned_to:
            if allowed is not None and sid not in allowed:
                raise HTTPException(403, "You can only assign habits to employees in your reporting team")
            assigned.append(sid)
    doc = {**p.model_dump(), "assigned_to": assigned, "owner_id": user["id"] if p.type == "personal" else None, "created_by": user["id"], "created_by_name": user.get("name", ""), "created_at": now_iso(), "updated_at": now_iso()}
    res = await db.habits.insert_one(doc)
    return _habit_out(await db.habits.find_one({"_id": res.inserted_id}))


async def _habit_load_editable(hid: str, user: dict) -> dict:
    oid = _oid_or_none(hid)
    h = await db.habits.find_one({"_id": oid}) if oid else None
    if not h:
        raise HTTPException(404, "Habit not found")
    if h.get("type") == "personal" and h.get("owner_id") == user["id"]:
        await _habit_require(user, "edit")
    else:
        await _habit_require(user, "edit_assigned")
        if user["role"] not in DELETE_ROLES and h.get("created_by") != user["id"]:
            sub = await _subtree_ids(user["id"])
            if not (set(h.get("assigned_to") or []) & sub or h.get("owner_id") in sub):
                raise HTTPException(403, "This habit belongs to another team")
    return h


@api.put("/habits/{hid}")
async def habit_update(hid: str, p: HabitIn, user: dict = Depends(get_current_user)):
    h = await _habit_load_editable(hid, user)
    upd = p.model_dump()
    if upd["assigned_to"] != (h.get("assigned_to") or []):
        await _habit_require(user, "assign")
    upd["type"] = h.get("type", "personal")
    upd["updated_at"] = now_iso()
    await db.habits.update_one({"_id": h["_id"]}, {"$set": upd})
    return _habit_out(await db.habits.find_one({"_id": h["_id"]}))


@api.delete("/habits/{hid}")
async def habit_delete(hid: str, user: dict = Depends(require_role(*DELETE_ROLES))):
    await _habit_require(user, "delete")
    oid = _oid_or_none(hid)
    r = await db.habits.delete_one({"_id": oid}) if oid else None
    if not r or r.deleted_count == 0:
        raise HTTPException(404, "Habit not found")
    await db.habit_logs.delete_many({"habit_id": hid})
    return {"ok": True}


# ---- logging / history ----
@api.post("/habits/{hid}/log")
async def habit_log(hid: str, p: HabitLogIn, user: dict = Depends(get_current_user)):
    oid = _oid_or_none(hid)
    h = await db.habits.find_one({"_id": oid}) if oid else None
    if not h:
        raise HTTPException(404, "Habit not found")
    target_uid = p.staff_id or user["id"]
    if target_uid == user["id"]:
        await _habit_require(user, "complete")
    else:
        perms = await _habit_require(user, "edit_assigned")
        await _habit_scope_ids(user, perms, target_uid)
    if not (h.get("type") == "personal" and h.get("owner_id") == target_uid or target_uid in (h.get("assigned_to") or [])):
        raise HTTPException(403, "This habit is not assigned to that employee")
    day = p.date or _ist_now().date().isoformat()
    if day > _ist_now().date().isoformat():
        raise HTTPException(400, "Cannot log a future date")
    value = int(p.value) if p.value is not None else (int(h["target"]) if (h.get("target") and p.done) else 0)
    done = bool(p.done) if not h.get("target") else value >= int(h["target"])
    await db.habit_logs.update_one({"habit_id": hid, "user_id": target_uid, "date": day},
                                   {"$set": {"value": value, "done": done, "note": p.note or "", "logged_by": user["id"], "logged_by_name": user.get("name", ""), "at": now_iso(), "habit_title": h.get("title", "")},
                                    "$setOnInsert": {"created_at": now_iso()}}, upsert=True)
    log = await db.habit_logs.find_one({"habit_id": hid, "user_id": target_uid, "date": day})
    return {"ok": True, "log": doc_to_out(log), "completed": done, "streak": await _habit_streak(hid, target_uid, h)}


async def _habit_streak(hid: str, uid: str, h: dict) -> int:
    logs = await db.habit_logs.find({"habit_id": hid, "user_id": uid}, {"date": 1, "done": 1, "value": 1}).sort("date", -1).limit(400).to_list(400)
    done_days = {l["date"] for l in logs if _habit_done(h, l)}
    d = _ist_now().date()
    if d.isoformat() not in done_days:
        d -= timedelta(days=1)
    n = 0
    while d.isoformat() in done_days:
        n += 1
        d -= timedelta(days=1)
    return n


@api.get("/habits/history")
async def habit_history(staff_id: Optional[str] = None, date_from: Optional[str] = None, date_to: Optional[str] = None, habit_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    perms = await _habit_require(user, "view")
    uid = (await _habit_scope_ids(user, perms, staff_id))[0]
    await _habit_require(user, "own_history" if uid == user["id"] else "team_history")
    end = date_to or _ist_now().date().isoformat()
    start = date_from or (_ist_now().date() - timedelta(days=29)).isoformat()
    q = {"user_id": uid, "date": {"$gte": start, "$lte": end}}
    if habit_id:
        q["habit_id"] = habit_id
    logs = await db.habit_logs.find(q).sort("date", -1).to_list(5000)
    habits = {str(h["_id"]): h for h in await db.habits.find({"_id": {"$in": [ObjectId(l["habit_id"]) for l in logs if _oid_or_none(l["habit_id"])]}}).to_list(500)}
    return {"staff_id": uid, "from": start, "to": end, "items": [{**doc_to_out(l), "completed": _habit_done(habits.get(l["habit_id"], {}), l), "target": habits.get(l["habit_id"], {}).get("target"), "unit": habits.get(l["habit_id"], {}).get("unit", "")} for l in logs]}


@api.delete("/habits/logs/{log_id}")
async def habit_log_delete(log_id: str, user: dict = Depends(require_role(*DELETE_ROLES))):
    await _habit_require(user, "delete_history")
    oid = _oid_or_none(log_id)
    r = await db.habit_logs.delete_one({"_id": oid}) if oid else None
    if not r or r.deleted_count == 0:
        raise HTTPException(404, "Record not found")
    return {"ok": True}


# ---- reports ----
async def _habit_report_rows(user: dict, perms: dict, period: str, date: Optional[str], staff_id: Optional[str]) -> dict:
    await _habit_require(user, {"daily": "report_daily", "weekly": "report_weekly", "monthly": "report_monthly"}[period])
    ref = datetime.strptime(date, "%Y-%m-%d").date() if date else _ist_now().date()
    if period == "daily":
        start = end = ref
    elif period == "weekly":
        start = ref - timedelta(days=ref.weekday())
        end = start + timedelta(days=6)
    else:
        start = ref.replace(day=1)
        end = (start.replace(month=start.month % 12 + 1, year=start.year + (start.month // 12)) - timedelta(days=1))
    end = min(end, _ist_now().date())
    days = (end - start).days + 1
    if staff_id:
        uids = await _habit_scope_ids(user, perms, staff_id)
    elif user["role"] in DELETE_ROLES:
        uids = [str(u["_id"]) for u in await db.users.find({"role": {"$nin": ["customer"]}, "active": {"$ne": False}}, {"_id": 1}).to_list(5000)]
    elif perms.get("team_history"):
        uids = sorted(await _subtree_ids(user["id"]))
    else:
        uids = [user["id"]]
    users = {str(u["_id"]): u for u in await db.users.find({"_id": {"$in": [ObjectId(x) for x in uids]}}, {"name": 1, "role": 1}).to_list(5000)}
    habits = await db.habits.find({"active": {"$ne": False}, "$or": [{"type": "personal", "owner_id": {"$in": uids}}, {"type": "company", "assigned_to": {"$in": uids}}]}).to_list(2000)
    logs = await db.habit_logs.find({"user_id": {"$in": uids}, "date": {"$gte": start.isoformat(), "$lte": end.isoformat()}}).to_list(100000)
    by = {}
    for l in logs:
        by.setdefault((l["habit_id"], l["user_id"]), []).append(l)
    rows = []
    for h in habits:
        hid = str(h["_id"])
        for uid in ([h.get("owner_id")] if h.get("type") == "personal" else [x for x in h.get("assigned_to", []) if x in users]):
            if uid not in users:
                continue
            ls = by.get((hid, uid), [])
            done_days = sum(1 for l in ls if _habit_done(h, l))
            total_val = sum(int(l.get("value") or 0) for l in ls)
            rows.append({"habit_id": hid, "habit": h.get("title"), "type": h.get("type"), "target": h.get("target"), "unit": h.get("unit", ""), "staff_id": uid, "staff": users[uid].get("name"), "role": users[uid].get("role"),
                         "days": days, "done_days": done_days, "pct": round(done_days * 100 / days) if days else 0, "total_value": total_val, "streak": await _habit_streak(hid, uid, h) if period == "daily" else None})
    rows.sort(key=lambda r: (r["staff"] or "", r["habit"] or ""))
    return {"period": period, "from": start.isoformat(), "to": end.isoformat(), "days": days, "rows": rows, "summary": {"habits": len(rows), "avg_pct": round(sum(r["pct"] for r in rows) / len(rows)) if rows else 0}}


@api.get("/habits/report")
async def habit_report(period: Literal["daily", "weekly", "monthly"] = "daily", date: Optional[str] = None, staff_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    perms = await _habit_require(user, "view")
    return await _habit_report_rows(user, perms, period, date, staff_id)


@api.get("/habits/report/export.xlsx")
async def habit_report_export(period: Literal["daily", "weekly", "monthly"] = "daily", date: Optional[str] = None, staff_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    perms = await _habit_require(user, "view", "export")
    rep = await _habit_report_rows(user, perms, period, date, staff_id)
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = f"Habits {period}"
    ws.append(["Employee", "Role", "Habit", "Type", "Target", "Unit", "Days", "Done days", "Completion %", "Total logged", "Streak"])
    for r in rep["rows"]:
        ws.append([r["staff"], r["role"], r["habit"], r["type"], r["target"], r["unit"], r["days"], r["done_days"], r["pct"], r["total_value"], r["streak"]])
    buf = io.BytesIO()
    wb.save(buf)
    return Response(content=buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="habit_report_{period}_{rep["from"]}.xlsx"'})


# ---- voice tools (permission-checked through the same endpoints) ----
@vtool("habits", "List my habits for today (or a date) with completion status, or a team member's (managers).", {"date": "s|YYYY-MM-DD", "staff": "s|employee name (managers/admins)"})
async def va_list_habits(ctx, a):
    sid = None
    if a.get("staff"):
        s = await _resolve_staff(ctx, a["staff"])
        if _is_err(s):
            return s
        sid = s["id"]
    r = await ctx.call("GET", "/habits", params={"date": a.get("date"), "staff_id": sid})
    return r if _is_err(r) else {"date": r["date"], "done": r["done"], "total": r["total"], "habits": [{"habit_id": h["id"], "title": h["title"], "target": h.get("target"), "unit": h.get("unit"), "today_value": h["today"]["value"], "completed": h["completed"]} for h in r["items"]]}


@vtool("habits", "Mark a habit complete or log a count for it (e.g. '25 calls done'). Habit by name.", {"habit": "s|habit title", "value": "i|count logged (for target habits)", "done": "b|true to mark complete", "date": "s|YYYY-MM-DD (default today)"}, ["habit"])
async def va_log_habit(ctx, a):
    r = await ctx.call("GET", "/habits")
    if _is_err(r):
        return r
    q = a["habit"].lower()
    hits = [h for h in r["items"] if q == h["title"].lower()] or [h for h in r["items"] if q in h["title"].lower()]
    if not hits:
        return {"error": f"No habit named '{a['habit']}' in your list."}
    if len(hits) > 1:
        return {"ambiguous": [{"habit_id": h["id"], "title": h["title"]} for h in hits], "instruction": "Ask which habit."}
    h = hits[0]
    body = {"date": a.get("date")}
    if a.get("value") is not None:
        body["value"] = int(a["value"])
    else:
        body["done"] = True if a.get("done") is None else bool(a["done"])
    res = await ctx.call("POST", f"/habits/{h['id']}/log", body)
    return res if _is_err(res) else {"ok": True, "habit": h["title"], "completed": res["completed"], "value": res["log"].get("value"), "target": h.get("target"), "streak": res["streak"]}


@vtool("habits", "Create a personal habit (or a company habit assigned to employees, if permitted).", {"title": "s|", "target": "i|daily count target, omit for a simple tick habit", "unit": "s|e.g. calls, visits", "type": "e:personal,company|", "assign_to": "s|comma separated employee names (company habits)"}, ["title"], sensitive=True)
async def va_create_habit(ctx, a, dry_run=False):
    ids = []
    if a.get("type") == "company" and a.get("assign_to"):
        for nm in a["assign_to"].split(","):
            s = await _resolve_staff(ctx, nm.strip())
            if _is_err(s):
                return s
            ids.append(s["id"])
    if dry_run:
        return f"Create {a.get('type') or 'personal'} habit '{a['title']}'" + (f" target {a['target']} {a.get('unit', '')}/day" if a.get("target") else " (daily tick)") + (f", assigned to {len(ids)} employee(s)" if ids else "")
    r = await ctx.call("POST", "/habits", {"title": a["title"], "target": a.get("target"), "unit": a.get("unit") or "", "type": a.get("type") or "personal", "assigned_to": ids})
    return r if _is_err(r) else {"ok": True, "habit_id": r["id"], "title": r["title"]}


@vtool("habits", "Habit completion report: daily, weekly or monthly, for me, my team or one employee.", {"period": "e:daily,weekly,monthly|", "staff": "s|employee name", "date": "s|YYYY-MM-DD"}, ["period"])
async def va_habit_report(ctx, a):
    sid = None
    if a.get("staff"):
        s = await _resolve_staff(ctx, a["staff"])
        if _is_err(s):
            return s
        sid = s["id"]
    r = await ctx.call("GET", "/habits/report", params={"period": a["period"], "date": a.get("date"), "staff_id": sid})
    return r if _is_err(r) else {"period": r["period"], "from": r["from"], "to": r["to"], "summary": r["summary"], "rows": [{"staff": x["staff"], "habit": x["habit"], "pct": x["pct"], "done_days": x["done_days"], "days": x["days"], "streak": x["streak"]} for x in r["rows"][:25]]}




# ==========================================================================
# FOLLOW-UP STAGES, SITE-VISIT PROPERTY SELECTION, LEAD ACTIVITY HISTORY,
# AUTOMATIC LEAD TRANSFER (qualifying-contact timer, admin configurable)
# ==========================================================================
QUALIFYING_OUTCOMES = {"answered", "interested", "not_interested", "callback_requested", "meeting_done", "replied"}
FU_OUTCOMES = {"answered": "Answered / Spoke", "not_answered": "Not answered", "busy": "Busy", "switched_off": "Switched off", "callback_requested": "Callback requested", "interested": "Interested",
               "not_interested": "Not interested", "meeting_done": "Meeting done", "message_sent": "Message sent (no reply yet)", "replied": "Customer replied"}
FU_CONTACT_METHODS = ["Normal Call", "WhatsApp Call", "WhatsApp Message", "Meeting"]
STAGE_OPTIONS = [{"value": k, "label": ("Lost / Not Interested" if k == "lost" else v)} for k, v in JOURNEY_LABEL.items()] + ([] if "lost" in JOURNEY_LABEL else [{"value": "lost", "label": "Lost / Not Interested"}])


async def _sv_property_snapshots(ids: List[str]) -> List[dict]:
    out = []
    for pid in ids or []:
        oid = _oid_or_none(pid)
        if not oid:
            continue
        p = await db.properties.find_one({"_id": oid}, {"title": 1, "address": 1, "city": 1, "bedrooms": 1, "price": 1, "listing_type": 1, "property_type": 1, "images": {"$slice": 1}, "unit_number": 1, "property_code": 1})
        src = "inventory"
        if not p:
            p = await db.listings.find_one({"_id": oid}, {"title": 1, "location": 1, "city": 1, "configuration": 1, "price": 1, "purpose": 1, "property_type": 1, "images": {"$slice": 1}, "unit_number": 1})
            src = "listing"
        if not p:
            continue
        cfg = (f"{p.get('bedrooms')} BHK" if p.get("bedrooms") else (p.get("configuration") or ""))
        out.append({"property_id": pid, "source": src, "title": p.get("title", ""), "location": p.get("address") or p.get("location") or "", "city": p.get("city", ""), "config": cfg, "price": p.get("price"),
                    "purpose": p.get("listing_type") or p.get("purpose") or "", "type": p.get("property_type", ""), "unit": p.get("unit_number") or "", "thumbnail": (p.get("images") or [None])[0] if isinstance(p.get("images"), list) else None})
    return out


async def _fu_prepare_site_visit(p, lead: dict, user: dict) -> Optional[dict]:
    """Stage 'site_visit' requires a visit: either an existing scheduled visit id or a new visit payload with ≥1 property."""
    if p.stage != "site_visit":
        return None
    if p.site_visit_id:
        sv = await db.site_visits.find_one({"_id": _oid_or_none(p.site_visit_id), "lead_id": p.lead_id})
        if not sv:
            raise HTTPException(400, "Linked site visit not found")
        return None
    sv = p.site_visit or {}
    if not sv:
        existing = await db.site_visits.find_one({"lead_id": p.lead_id, "status": "scheduled"})
        if existing:
            p.site_visit_id = str(existing["_id"])
            return None
        raise HTTPException(400, "Site Visit details are required when the stage is Site Visit")
    if not sv.get("visit_date"):
        raise HTTPException(400, "Site visit date is required")
    props = await _sv_property_snapshots(sv.get("property_ids") or [])
    if not props:
        raise HTTPException(400, "Select at least one property to be shown during the site visit")
    fe_id = sv.get("field_executive_id") or ""
    fe_name = ""
    if fe_id:
        fe = await db.users.find_one({"_id": _oid_or_none(fe_id)}, {"name": 1})
        if not fe:
            raise HTTPException(400, "Field executive not found")
        fe_name = fe.get("name", "")
    addr = sv.get("meeting_location") or "; ".join(x["title"] for x in props)
    from urllib.parse import quote_plus
    return {"lead_id": p.lead_id, "visit_date": sv["visit_date"], "visit_time": sv.get("visit_time") or "", "property_address": "; ".join(x["title"] for x in props), "google_maps_url": f"https://www.google.com/maps/search/?api=1&query={quote_plus(addr)}",
            "notes": sv.get("notes") or "", "status": sv.get("status") or "scheduled", "field_executive_id": fe_id, "field_executive_name": fe_name, "property_ids": [x["property_id"] for x in props], "properties": props,
            "meeting_location": sv.get("meeting_location") or "", "feedback": [], "history": [_hist(user, "scheduled", f"{sv['visit_date']} {sv.get('visit_time') or ''}".strip())],
            "created_at": now_iso(), "created_by": user["id"], "created_by_name": user.get("name", ""), "lead_name": lead.get("name", "")}


@api.get("/followup-options")
async def followup_options(user: dict = Depends(get_current_user)):
    fes = await db.users.find({"role": {"$in": ["sales_executive", "team_leader", "manager", "senior_manager"]}, "active": {"$ne": False}}, {"name": 1, "role": 1}).to_list(500)
    return {"stages": STAGE_OPTIONS, "contact_methods": FU_CONTACT_METHODS, "outcomes": [{"value": k, "label": v} for k, v in FU_OUTCOMES.items()], "qualifying": sorted(QUALIFYING_OUTCOMES),
            "field_executives": [{"id": str(u["_id"]), "name": u.get("name", ""), "role": u.get("role", "")} for u in fes], "sv_statuses": ["scheduled", "completed", "cancelled", "no_show"],
            "can_create_property": await _has_perm(user, "properties", "create")}


@api.get("/property-search")
async def properties_search(q: Optional[str] = None, config: Optional[str] = None, purpose: Optional[str] = None, limit: int = 20, user: dict = Depends(get_current_user)):
    """Searchable selector for site visits: name/project, location, property id, unit, configuration, sale/rent."""
    rx = {"$regex": re.escape(q.strip()), "$options": "i"} if q and q.strip() else None
    out = []
    pq: dict = {"status": {"$nin": ["sold", "rented", "archived"]}}
    if rx:
        ors = [{"title": rx}, {"address": rx}, {"city": rx}, {"property_code": rx}, {"unit_number": rx}, {"description": rx}]
        if _oid_or_none(q.strip()):
            ors.append({"_id": ObjectId(q.strip())})
        pq["$or"] = ors
    if purpose:
        pq["listing_type"] = purpose
    if config:
        m = re.match(r"(\d+)", config)
        if m:
            pq["bedrooms"] = int(m.group(1))
    for p in await db.properties.find(pq, {"title": 1, "address": 1, "city": 1, "bedrooms": 1, "price": 1, "listing_type": 1, "property_type": 1, "images": {"$slice": 1}, "unit_number": 1, "property_code": 1}).limit(limit).to_list(limit):
        out.append({"id": str(p["_id"]), "source": "inventory", "title": p.get("title"), "location": f"{p.get('address') or ''}{', ' + p['city'] if p.get('city') else ''}", "config": f"{p.get('bedrooms')} BHK" if p.get("bedrooms") else (p.get("property_type") or ""),
                    "price": p.get("price"), "purpose": p.get("listing_type"), "unit": p.get("unit_number") or "", "code": p.get("property_code") or "", "thumbnail": (p.get("images") or [None])[0]})
    lq: dict = {"status": {"$nin": ["archived"]}}
    if rx:
        lq["$or"] = [{"title": rx}, {"location": rx}, {"city": rx}, {"project_name": rx}, {"configuration": rx}, {"unit_number": rx}]
    if purpose:
        lq["purpose"] = purpose
    if config:
        lq["configuration"] = {"$regex": re.escape(config.split()[0]), "$options": "i"}
    for p in await db.listings.find(lq, {"title": 1, "location": 1, "city": 1, "configuration": 1, "price": 1, "purpose": 1, "property_type": 1, "images": {"$slice": 1}, "unit_number": 1, "project_name": 1}).limit(limit).to_list(limit):
        img = (p.get("images") or [None])[0]
        out.append({"id": str(p["_id"]), "source": "listing", "title": p.get("title"), "location": f"{p.get('location') or ''}{', ' + p['city'] if p.get('city') else ''}", "config": p.get("configuration") or (p.get("property_type") or ""),
                    "price": p.get("price"), "purpose": p.get("purpose"), "unit": p.get("unit_number") or "", "code": p.get("project_name") or "", "thumbnail": img.get("url") if isinstance(img, dict) else img})
    return {"items": out[:limit]}


class SiteVisitUpdateIn(BaseModel):
    visit_date: Optional[str] = None
    visit_time: Optional[str] = None
    status: Optional[Literal["scheduled", "completed", "cancelled", "no_show"]] = None
    field_executive_id: Optional[str] = None
    property_ids: Optional[List[str]] = None
    meeting_location: Optional[str] = None
    notes: Optional[str] = None


class SiteVisitFeedbackIn(BaseModel):
    property_id: str
    remarks: Optional[str] = ""
    customer_feedback: Optional[str] = ""
    rating: Optional[int] = None

    @field_validator("rating", mode="before")
    @classmethod
    def _empty_rating(cls, v):
        if v in ("", None):
            return None
        v = int(v)
        if not 1 <= v <= 5:
            raise ValueError("rating must be between 1 and 5")
        return v


class SiteVisitBookIn(BaseModel):
    property_id: str
    note: Optional[str] = ""


async def _sv_load(sid: str, user: dict) -> dict:
    sv = await db.site_visits.find_one({"_id": _oid_or_none(sid)}) if _oid_or_none(sid) else None
    if not sv:
        raise HTTPException(404, "Site visit not found")
    await _get_lead_or_403(sv["lead_id"], user)
    return sv


@api.put("/site-visits/{sid}")
async def update_site_visit(sid: str, p: SiteVisitUpdateIn, user: dict = Depends(get_current_user)):
    """Edit the SAME visit (no duplicates): reschedule, change executive/properties/location/status. Every change is recorded."""
    sv = await _sv_load(sid, user)
    upd: dict = {}
    changes = []
    for k in ("visit_date", "visit_time", "status", "meeting_location", "notes"):
        v = getattr(p, k)
        if v is not None and v != sv.get(k):
            upd[k] = v
            changes.append(f"{k.replace('_', ' ')}: {sv.get(k) or '—'} → {v or '—'}")
    if p.field_executive_id is not None and p.field_executive_id != sv.get("field_executive_id"):
        fe = await db.users.find_one({"_id": _oid_or_none(p.field_executive_id)}, {"name": 1}) if p.field_executive_id else None
        upd.update({"field_executive_id": p.field_executive_id, "field_executive_name": (fe or {}).get("name", "")})
        changes.append(f"field executive → {(fe or {}).get('name', '—')}")
    if p.property_ids is not None and p.property_ids != sv.get("property_ids"):
        props = await _sv_property_snapshots(p.property_ids)
        if not props:
            raise HTTPException(400, "Select at least one property")
        upd.update({"property_ids": [x["property_id"] for x in props], "properties": props, "property_address": "; ".join(x["title"] for x in props)})
        changes.append(f"properties → {', '.join(x['title'] for x in props)}")
    if not upd:
        return doc_to_out(sv)
    action = "rescheduled" if ("visit_date" in upd or "visit_time" in upd) else ("status" if "status" in upd else "updated")
    upd["updated_at"] = now_iso()
    await db.site_visits.update_one({"_id": sv["_id"]}, {"$set": upd, "$push": {"history": _hist(user, action, "; ".join(changes))}})
    await _log_timeline(sv["lead_id"], "site_visit", f"Site visit {action}", "; ".join(changes), user=user)
    return doc_to_out(await db.site_visits.find_one({"_id": sv["_id"]}))


@api.post("/site-visits/{sid}/feedback")
async def site_visit_feedback(sid: str, p: SiteVisitFeedbackIn, user: dict = Depends(get_current_user)):
    sv = await _sv_load(sid, user)
    prop = next((x for x in sv.get("properties") or [] if x["property_id"] == p.property_id), None)
    if not prop:
        raise HTTPException(400, "That property was not part of this visit")
    fb = [x for x in sv.get("feedback") or [] if x["property_id"] != p.property_id]
    fb.append({"property_id": p.property_id, "title": prop["title"], "remarks": p.remarks or "", "customer_feedback": p.customer_feedback or "", "rating": p.rating, "by": user["id"], "by_name": user.get("name", ""), "at": now_iso()})
    await db.site_visits.update_one({"_id": sv["_id"]}, {"$set": {"feedback": fb, "updated_at": now_iso()}, "$push": {"history": _hist(user, "feedback", f"{prop['title']}: {p.customer_feedback or p.remarks or ''}"[:200])}})
    await _log_timeline(sv["lead_id"], "site_visit", f"Visit feedback · {prop['title']}", (p.customer_feedback or p.remarks or "")[:200], user=user)
    return {"ok": True, "feedback": fb}


@api.post("/site-visits/{sid}/book")
async def site_visit_book(sid: str, p: SiteVisitBookIn, user: dict = Depends(get_current_user)):
    """Customer booked one of the shown properties → lead moves to Booked (never automatic on visit completion)."""
    sv = await _sv_load(sid, user)
    lead = await _get_lead_or_403(sv["lead_id"], user)
    prop = next((x for x in sv.get("properties") or [] if x["property_id"] == p.property_id), None)
    if not prop:
        snaps = await _sv_property_snapshots([p.property_id])
        if not snaps:
            raise HTTPException(400, "Property not found")
        prop = snaps[0]
    cur = lead.get("stage", "new")
    if cur in JOURNEY_STAGES and JOURNEY_STAGES.index(cur) >= JOURNEY_STAGES.index("booking"):
        raise HTTPException(400, f"Lead is already at '{JOURNEY_LABEL.get(cur, cur)}'")
    await db.leads.update_one({"_id": lead["_id"]}, {"$set": {"stage": "booking", "booked_property": {**prop, "booked_at": now_iso(), "site_visit_id": sid}, "updated_at": now_iso()},
                                                     "$push": {"journey_history": {"from": cur, "to": "booking", "note": f"Booked: {prop['title']}. {p.note or ''}".strip(), "at": now_iso(), "by": user["id"], "by_name": user.get("name", "")}}})
    await db.site_visits.update_one({"_id": sv["_id"]}, {"$set": {"booked_property_id": p.property_id, "updated_at": now_iso()}, "$push": {"history": _hist(user, "booked", prop["title"])}})
    await _log_timeline(sv["lead_id"], "status", f"Journey: {JOURNEY_LABEL.get(cur, cur)} → Booked", f"Property: {prop['title']} {prop.get('unit') or ''}".strip(), user=user)
    return {"ok": True, "stage": "booking", "booked_property": prop}


@api.get("/leads/{lid}/activity")
async def lead_activity(lid: str, kind: Optional[str] = None, user: dict = Depends(get_current_user)):
    """Chronological history: follow-ups, stage changes, transfers, site visits (latest first)."""
    lead = await _get_lead_or_403(lid, user, include_deleted=True)
    items: List[dict] = []
    for f in await db.follow_ups.find({"lead_id": lid, "deleted_at": {"$exists": False}}).to_list(2000):
        items.append({"kind": "followup", "id": str(f["_id"]), "at": f.get("contact_at") or f.get("created_at"), "by_name": f.get("created_by_name") or f.get("assigned_to_name"), "contact_method": f.get("contact_method") or f.get("type"), "outcome": f.get("outcome"),
                      "outcome_label": FU_OUTCOMES.get(f.get("outcome") or "", f.get("outcome") or ""), "notes": f.get("conversation"), "next_action": f.get("next_action"), "stage": f.get("stage"), "previous_stage": f.get("previous_stage"), "new_stage": f.get("new_stage"),
                      "next_follow_up": f"{f.get('next_follow_up_date') or ''} {f.get('next_follow_up_time') or ''}".strip(), "scheduled": f"{f.get('follow_up_date') or ''} {f.get('follow_up_time') or ''}".strip(), "status": f.get("status"), "assigned_to_name": f.get("assigned_to_name"), "qualifying": f.get("qualifying", False)})
    for h in lead.get("journey_history") or []:
        items.append({"kind": "stage", "at": h.get("at"), "by_name": h.get("by_name"), "previous_stage": h.get("from"), "new_stage": h.get("to"), "note": h.get("note")})
    for r in lead.get("reassignment_history") or []:
        items.append({"kind": "transfer", "at": r.get("at"), "by_name": r.get("by_name") or r.get("assigned_by_name") or ("System" if r.get("type") == "auto_transfer" else ""), "from_name": r.get("from_name"), "to_name": r.get("to_name"), "reason": r.get("reason") or r.get("note"), "auto": r.get("type") == "auto_transfer"})
    for sv in await db.site_visits.find({"lead_id": lid}).to_list(500):
        items.append({"kind": "site_visit", "id": str(sv["_id"]), "at": sv.get("updated_at") or sv.get("created_at"), "by_name": sv.get("created_by_name"), "visit_date": sv.get("visit_date"), "visit_time": sv.get("visit_time"), "status": sv.get("status"), "field_executive_name": sv.get("field_executive_name"),
                      "properties": sv.get("properties") or ([{"title": sv.get("property_address")}] if sv.get("property_address") else []), "meeting_location": sv.get("meeting_location"), "notes": sv.get("notes"), "feedback": sv.get("feedback") or [], "history": sv.get("history") or [], "booked_property_id": sv.get("booked_property_id")})
    if kind:
        items = [i for i in items if i["kind"] == kind]
    items.sort(key=lambda x: x.get("at") or "", reverse=True)
    for i in items:
        for k in ("previous_stage", "new_stage", "stage"):
            if i.get(k):
                i[k + "_label"] = JOURNEY_LABEL.get(i[k], "Lost / Not Interested" if i[k] == "lost" else i[k])
    return {"items": items, "counts": {k: sum(1 for i in items if i["kind"] == k) for k in ("followup", "stage", "transfer", "site_visit")}}


# ---------- automatic lead transfer (qualifying-contact timer) ----------
AUTO_TRANSFER_DEFAULT = {"enabled": False, "minutes": 30, "target": "manager"}
_auto_transfer_last_run = {"at": 0.0}


class AutoTransferSettingsIn(BaseModel):
    enabled: bool
    minutes: Literal[5, 10, 15, 30, 60]
    target: Literal["manager", "unassign"] = "manager"


async def _auto_transfer_settings() -> dict:
    doc = await db.settings.find_one({"_id": "lead_auto_transfer"}) or {}
    return {**AUTO_TRANSFER_DEFAULT, **{k: doc[k] for k in AUTO_TRANSFER_DEFAULT if k in doc}}


@api.get("/settings/lead-auto-transfer")
async def auto_transfer_get(user: dict = Depends(require_role("super_admin", "admin"))):
    s = await _auto_transfer_settings()
    s["last_run_at"] = ((await db.settings.find_one({"_id": "lead_auto_transfer"})) or {}).get("last_run_at")
    s["transfers_today"] = await db.lead_transfer_log.count_documents({"date_ist": _ist_now().date().isoformat()})
    return s


@api.put("/settings/lead-auto-transfer")
async def auto_transfer_put(p: AutoTransferSettingsIn, user: dict = Depends(require_role("super_admin", "admin"))):
    cur = await db.settings.find_one({"_id": "lead_auto_transfer"}) or {}
    upd = {**p.model_dump(), "updated_at": now_iso(), "updated_by": user.get("name", "")}
    if p.enabled and not cur.get("enabled"):
        upd["enabled_at"] = now_iso()          # only leads assigned after this moment are subject to the timer
    await db.settings.update_one({"_id": "lead_auto_transfer"}, {"$set": upd}, upsert=True)
    return await _auto_transfer_settings()


async def _auto_transfer_sweep(force: bool = False) -> dict:
    import time as _t
    if not force and _t.time() - _auto_transfer_last_run["at"] < 55:
        return {"skipped": True}
    _auto_transfer_last_run["at"] = _t.time()
    cfg = await _auto_transfer_settings()
    if not cfg["enabled"]:
        return {"enabled": False, "transferred": 0}
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=int(cfg["minutes"]))).isoformat()
    enabled_at = ((await db.settings.find_one({"_id": "lead_auto_transfer"})) or {}).get("enabled_at") or now_iso()
    q = {"deleted_at": {"$exists": False}, "assigned_to": {"$nin": [None, ""]}, "stage": {"$nin": ["booking", "sale_agreement", "loan_documentation", "loan_sanction", "loan_disbursement", "key_handover", "lost", "converted"]}}
    moved = 0
    async for lead in db.leads.find(q):
        start = lead.get("assigned_at") or lead.get("created_at") or ""
        if not start or start > cutoff or start < enabled_at:
            continue
        lq = lead.get("last_qualifying_contact_at") or ""
        if lq and lq >= start:
            continue
        if (lead.get("auto_transfer_checked_for") or "") == f"{lead.get('assigned_to')}@{start}":
            continue
        owner = await db.users.find_one({"_id": _oid_or_none(lead["assigned_to"])}, {"name": 1, "reports_to": 1, "role": 1}) if _oid_or_none(lead["assigned_to"]) else None
        if not owner or owner.get("role") in ("super_admin", "admin") or lead.get("assignment_type") == "auto_transfer":
            await db.leads.update_one({"_id": lead["_id"]}, {"$set": {"auto_transfer_checked_for": f"{lead.get('assigned_to')}@{start}"}})
            continue
        mgr = await db.users.find_one({"_id": _oid_or_none(owner.get("reports_to") or "")}, {"name": 1, "role": 1}) if cfg["target"] == "manager" and owner.get("reports_to") else None
        if mgr and mgr.get("role") in ("super_admin", "admin"):
            mgr = None
        to_id, to_name = (str(mgr["_id"]), mgr.get("name", "")) if mgr else (None, "Unassigned (Admin pool)")
        reason = f"No qualifying contact within {cfg['minutes']} minutes of assignment"
        entry = {"type": "auto_transfer", "from": lead.get("assigned_to"), "from_name": lead.get("assigned_to_name") or owner.get("name", ""), "to": to_id, "to_name": to_name, "reason": reason, "at": now_iso(), "by": None, "by_name": "System (auto-transfer)"}
        await db.leads.update_one({"_id": lead["_id"]}, {"$set": {"assigned_to": to_id, "assigned_to_name": to_name if to_id else "", "assigned_by": None, "assignment_type": "auto_transfer", "assigned_at": now_iso(), "auto_transfer_checked_for": None, "updated_at": now_iso()},
                                                         "$push": {"reassignment_history": entry}})
        await _log_timeline(str(lead["_id"]), "assigned", f"Auto-transferred: {entry['from_name']} → {to_name}", reason)
        await db.lead_transfer_log.insert_one({**entry, "lead_id": str(lead["_id"]), "lead_name": lead.get("name", ""), "minutes": cfg["minutes"], "date_ist": _ist_now().date().isoformat()})
        moved += 1
    await db.settings.update_one({"_id": "lead_auto_transfer"}, {"$set": {"last_run_at": now_iso()}}, upsert=True)
    return {"enabled": True, "transferred": moved, "minutes": cfg["minutes"]}


@api.post("/leads/auto-transfer/run")
async def auto_transfer_run(user: dict = Depends(require_role("super_admin", "admin"))):
    return await _auto_transfer_sweep(force=True)


@api.get("/leads/auto-transfer/log")
async def auto_transfer_log(limit: int = 100, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager"))):
    q = {} if user["role"] in ("super_admin", "admin") else {"$or": [{"to": user["id"]}, {"from": {"$in": list(await _subtree_ids(user["id"]))}}]}
    docs = await db.lead_transfer_log.find(q).sort("at", -1).limit(max(1, min(limit, 500))).to_list(500)
    return {"items": [doc_to_out(d) for d in docs]}


@api.post("/cron/lead-auto-transfer")
async def cron_lead_auto_transfer(request: Request):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    import hmac
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else ""
    if not token or not hmac.compare_digest(token, os.environ["WEBHOOK_CRON_SECRET"]):
        raise HTTPException(401, "Unauthorized")
    run_id = request.headers.get("X-Webhook-Id") or ""
    if run_id:
        dup = await db.cron_runs.find_one({"run_id": run_id})
        if dup:
            return {"ok": True, "duplicate": True}
        await db.cron_runs.insert_one({"run_id": run_id, "job": "lead-auto-transfer", "at": now_iso()})
    asyncio.create_task(_auto_transfer_sweep(force=True))
    return {"ok": True, "queued": True}




# ==========================================================================
# AI CONTROL CENTER — agent registry, admin settings, guards, usage/error logs,
# lead AI (summary / priority / duplicates), performance & MIS AI summaries.
# ==========================================================================
AI_AGENTS = [
    ("chat", "AI Chat Assistant", "Typed assistant in the floating panel", "voice"), ("voice", "Hindi & English Voice Assistant", "Speech commands across the CRM", "voice"),
    ("calling", "AI Calling Agent", "Retell AI / telephony adapter (Stage 4)", None), ("whatsapp", "WhatsApp AI Agent", "Meta Cloud API agent (Stage 3)", None),
    ("lead", "Lead Management Agent", "AI summary, priority, duplicates, assignment", "leads"), ("followup", "Follow-up Agent", "Today / tomorrow / overdue follow-ups", "followups"),
    ("site_visit", "Site Visit Agent", "Visit scheduling with property selection", "site_visits"), ("property_search", "Property Search Agent", "Searches the existing property database", "properties"),
    ("performance", "Staff Performance Agent", "Data-backed performance summaries", "reports"), ("mis", "Office MIS Reporting Agent", "Daily / weekly / monthly narrative reports", "reports"),
    ("tasks_habits", "Task & Habit Assistant", "Tasks, habits and goals by voice", "tasks"), ("automation", "Automation Engine", "n8n webhook bridge (Stage 2)", None),
    ("ads", "Instagram & Facebook Advertising Agent", "AI ad copy (EN/HI/MR), creatives, housing-compliant campaigns, lead-form leads", None),
]
AI_AGENT_STAGE = {"calling": "Stage 4 — needs Retell key", "whatsapp": "Stage 3 — needs Meta Cloud API", "automation": "Stage 2 — needs n8n URL"}
AI_DEFAULT_SETTINGS = {"agents": {k: (k not in AI_AGENT_STAGE) for k, *_ in AI_AGENTS}, "model": "gpt-6-sol", "monthly_spend_limit_usd": 50.0, "daily_request_limit": 500, "retention_days": 90,
                       "escalation_rules": "Escalate to the reporting manager when a customer asks about legal, pricing negotiation or complaints.", "report_schedule": {"daily_mis": "19:00", "weekly_day": "Monday", "monthly_day": 1},
                       "lead_ai_auto": True}
AI_PRICE_PER_1K = {"gpt-6-sol": 0.012, "gpt-6-astra": 0.03, "gpt-6-luna": 0.002, "gpt-5.6-terra": 0.006, "gpt-5.4": 0.005}


async def _ai_settings() -> dict:
    doc = await db.settings.find_one({"_id": "ai_agents"}) or {}
    out = {**AI_DEFAULT_SETTINGS, **{k: v for k, v in doc.items() if k in AI_DEFAULT_SETTINGS}}
    out["agents"] = {**AI_DEFAULT_SETTINGS["agents"], **(doc.get("agents") or {})}
    return out


async def _ai_usage_today() -> dict:
    day = _ist_now().date().isoformat()
    month = day[:7]
    pipe_day = await db.ai_usage_log.aggregate([{"$match": {"date_ist": day}}, {"$group": {"_id": None, "n": {"$sum": 1}, "cost": {"$sum": "$cost_usd"}, "errors": {"$sum": {"$cond": ["$ok", 0, 1]}}}}]).to_list(1)
    pipe_month = await db.ai_usage_log.aggregate([{"$match": {"date_ist": {"$regex": f"^{month}"}}}, {"$group": {"_id": None, "cost": {"$sum": "$cost_usd"}}}]).to_list(1)
    d = pipe_day[0] if pipe_day else {}
    return {"requests_today": d.get("n", 0), "errors_today": d.get("errors", 0), "cost_today_usd": round(d.get("cost", 0.0), 4), "cost_month_usd": round((pipe_month[0]["cost"] if pipe_month else 0.0), 4)}


async def _ai_guard(agent: str, user: Optional[dict] = None) -> dict:
    """Server-side gate for every AI call: agent enabled + daily request limit + monthly spend limit."""
    cfg = await _ai_settings()
    if not cfg["agents"].get(agent, False):
        raise HTTPException(503, f"The {dict((k, n) for k, n, *_ in AI_AGENTS).get(agent, agent)} is switched off by the administrator.")
    use = await _ai_usage_today()
    if use["requests_today"] >= int(cfg["daily_request_limit"]):
        raise HTTPException(429, "Daily AI request limit reached. Ask the administrator to raise it in AI Control Center.")
    if use["cost_month_usd"] >= float(cfg["monthly_spend_limit_usd"]):
        raise HTTPException(429, "Monthly AI spending limit reached. Ask the administrator to raise it in AI Control Center.")
    return cfg


async def _ai_log(agent: str, user: Optional[dict], prompt_chars: int, output_chars: int, ok: bool, error: str = "", meta: Optional[dict] = None, model: str = ""):
    tokens = int((prompt_chars + output_chars) / 4) + 1
    cost = tokens / 1000 * AI_PRICE_PER_1K.get(model, 0.01)
    await db.ai_usage_log.insert_one({"agent": agent, "user_id": (user or {}).get("id"), "user_name": (user or {}).get("name", "system"), "model": model, "tokens_est": tokens, "cost_usd": round(cost, 6), "ok": ok, "error": error[:500],
                                      "meta": meta or {}, "at": now_iso(), "date_ist": _ist_now().date().isoformat()})


async def _ai_complete(agent: str, system: str, prompt: str, user: Optional[dict] = None, json_mode: bool = True, meta: Optional[dict] = None) -> Any:
    """One non-streaming structured completion with guard + usage/error log."""
    cfg = await _ai_guard(agent, user)
    model = cfg["model"]
    try:
        chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=f"ai-{agent}-{int(_ist_now().timestamp() * 1000)}", system_message=system + (" Respond with a single valid JSON object only, no markdown." if json_mode else "")).with_model("openai", model)
        text = ""
        async for ev in chat.stream_message(UserMessage(text=prompt)):
            if isinstance(ev, TextDelta):
                text += ev.content
            elif isinstance(ev, StreamDone):
                break
        await _ai_log(agent, user, len(system) + len(prompt), len(text), True, meta=meta, model=model)
        if not json_mode:
            return text.strip()
        m = re.search(r"\{.*\}", text, re.S)
        return json.loads(m.group(0)) if m else {"text": text.strip()}
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        await _ai_log(agent, user, len(system) + len(prompt), 0, False, error=str(e), meta=meta, model=model)
        raise HTTPException(502, f"AI provider error: {str(e)[:160]}")


# ---------- settings / health / activity ----------
class AiSettingsIn(BaseModel):
    agents: Optional[dict] = None
    model: Optional[str] = None
    monthly_spend_limit_usd: Optional[float] = None
    daily_request_limit: Optional[int] = None
    retention_days: Optional[int] = None
    escalation_rules: Optional[str] = None
    report_schedule: Optional[dict] = None
    lead_ai_auto: Optional[bool] = None


@api.get("/ai/settings")
async def ai_settings_get(user: dict = Depends(require_role("super_admin", "admin"))):
    cfg = await _ai_settings()
    return {**cfg, "agents_meta": [{"key": k, "name": n, "description": d, "voice_module": vm, "enabled": cfg["agents"].get(k, False), "stage": AI_AGENT_STAGE.get(k)} for k, n, d, vm in AI_AGENTS],
            "models": list(AI_PRICE_PER_1K.keys()), "usage": await _ai_usage_today()}


@api.put("/ai/settings")
async def ai_settings_put(p: AiSettingsIn, user: dict = Depends(require_role("super_admin", "admin"))):
    upd = {k: v for k, v in p.model_dump().items() if v is not None}
    if "agents" in upd and user["role"] != "super_admin":
        raise HTTPException(403, "Only the Super Admin can switch AI agents on or off")
    if "agents" in upd:
        cur = (await _ai_settings())["agents"]
        upd["agents"] = {**cur, **{k: bool(v) for k, v in upd["agents"].items() if k in cur}}
    if "model" in upd and upd["model"] not in AI_PRICE_PER_1K:
        raise HTTPException(400, "Unknown model")
    upd["updated_at"] = now_iso()
    upd["updated_by"] = user.get("name", "")
    await db.settings.update_one({"_id": "ai_agents"}, {"$set": upd}, upsert=True)
    await db.permission_history.insert_one({"admin_id": user["id"], "admin_name": user.get("name", ""), "section": "ai_settings", "after": upd, "at": now_iso()})
    return await ai_settings_get(user)


@api.get("/ai/health")
async def ai_health(user: dict = Depends(require_role("super_admin", "admin"))):
    env = os.environ
    day = _ist_now().date().isoformat()
    errors = await db.ai_usage_log.find({"ok": False}, {"agent": 1, "error": 1, "at": 1, "user_name": 1}).sort("at", -1).limit(30).to_list(30)
    last_ok = await db.ai_usage_log.find_one({"ok": True}, sort=[("at", -1)])
    return {"integrations": [
        {"key": "openai", "name": "OpenAI (Emergent key)", "configured": bool(env.get("EMERGENT_LLM_KEY")), "status": "ok" if last_ok else "untested", "last_ok_at": (last_ok or {}).get("at")},
        {"key": "whatsapp", "name": "WhatsApp Cloud API (Meta)", "configured": bool(env.get("WHATSAPP_ACCESS_TOKEN")), "status": "pending", "note": AI_AGENT_STAGE["whatsapp"]},
        {"key": "retell", "name": "Retell AI calling", "configured": bool(env.get("RETELL_API_KEY")), "status": "pending", "note": AI_AGENT_STAGE["calling"]},
        {"key": "google_maps", "name": "Google Maps Platform", "configured": bool(env.get("GOOGLE_MAPS_API_KEY")), "status": "pending", "note": "Stage 5"},
        {"key": "n8n", "name": "n8n automation", "configured": bool(env.get("N8N_WEBHOOK_URL")), "status": "pending", "note": AI_AGENT_STAGE["automation"]},
        {"key": "meta_ads", "name": "Meta Marketing API (Instagram & Facebook Ads)", "configured": bool(env.get("META_SYSTEM_USER_TOKEN")), "status": "ok" if ((await db.settings.find_one({"_id": "meta_ads"}) or {}).get("token") or {}).get("is_valid") else ("configured" if env.get("META_SYSTEM_USER_TOKEN") else "pending"), "note": "Module 16 — test mode until the Super Admin enables live publishing"},
        {"key": "cron", "name": "Platform cron (lead auto-transfer)", "configured": bool(env.get("WEBHOOK_CRON_SECRET")), "status": "ok" if await db.cron_runs.find_one({}) else "untested"},
        {"key": "mongodb", "name": "MongoDB", "configured": True, "status": "ok"}],
        "errors": [doc_to_out(e) for e in errors], "usage": await _ai_usage_today(), "auto_transfer": await _auto_transfer_settings(), "date_ist": day}


@api.get("/ai/activity")
async def ai_activity(agent: Optional[str] = None, limit: int = 100, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager"))):
    q: dict = {}
    if agent:
        q["agent"] = agent
    if user["role"] not in ("super_admin", "admin"):
        q["user_id"] = {"$in": list(await _subtree_ids(user["id"]))}
    docs = await db.ai_usage_log.find(q).sort("at", -1).limit(max(1, min(limit, 500))).to_list(500)
    return {"items": [doc_to_out(d) for d in docs]}


@api.post("/ai/retention/run")
async def ai_retention_run(user: dict = Depends(require_role("super_admin"))):
    cfg = await _ai_settings()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=int(cfg["retention_days"]))).isoformat()
    r1 = await db.ai_usage_log.delete_many({"at": {"$lt": cutoff}})
    r2 = await db.voice_command_log.delete_many({"at": {"$lt": cutoff}})
    r3 = await db.voice_sessions.delete_many({"updated_at": {"$lt": cutoff}})
    return {"ok": True, "deleted": {"ai_usage_log": r1.deleted_count, "voice_command_log": r2.deleted_count, "voice_sessions": r3.deleted_count}, "retention_days": cfg["retention_days"]}


# ---------- lead AI: summary, priority, duplicates ----------
async def _lead_ai_refresh(lid: str, user: Optional[dict] = None) -> Optional[dict]:
    lead = await db.leads.find_one({"_id": _oid_or_none(lid)}) if _oid_or_none(lid) else None
    if not lead:
        return None
    fus = await db.follow_ups.find({"lead_id": lid, "deleted_at": {"$exists": False}}).sort("created_at", -1).limit(8).to_list(8)
    svs = await db.site_visits.find({"lead_id": lid}).sort("created_at", -1).limit(3).to_list(3)
    comms = await db.comm_logs.find({"lead_id": lid}).sort("created_at", -1).limit(6).to_list(6)
    facts = {"name": lead.get("name"), "stage": lead.get("stage"), "temperature": lead.get("temperature"), "interest": lead.get("interest"), "city": lead.get("city"), "budget": [lead.get("budget_min"), lead.get("budget_max")], "source": lead.get("source"),
             "created_at": lead.get("created_at"), "last_qualifying_contact_at": lead.get("last_qualifying_contact_at"), "next_follow_up": lead.get("follow_up_date"), "notes": (lead.get("notes") or "")[:400],
             "follow_ups": [{"date": f.get("follow_up_date"), "method": f.get("contact_method") or f.get("type"), "outcome": f.get("outcome"), "notes": (f.get("conversation") or "")[:200], "stage": f.get("stage"), "status": f.get("status")} for f in fus],
             "site_visits": [{"date": s.get("visit_date"), "status": s.get("status"), "properties": [p.get("title") for p in s.get("properties") or []], "feedback": [x.get("customer_feedback") for x in s.get("feedback") or []]} for s in svs],
             "calls": [{"channel": c.get("channel"), "result": c.get("result"), "remarks": (c.get("remarks") or "")[:120]} for c in comms], "today_ist": _ist_now().date().isoformat()}
    system = ("You are the Lead Management Agent of a real-estate CRM (Property Hub Group, Maharashtra). Using ONLY the facts given, write a crisp 2-3 sentence summary of where this lead stands, "
              "recommend a priority (hot | warm | cold) with a one-line data-backed reason, and the single next best action. Never invent property availability, prices or facts. JSON keys: summary, priority, reason, next_action.")
    out = await _ai_complete("lead", system, json.dumps(facts, default=str), user, meta={"lead_id": lid})
    pr = str(out.get("priority", "")).lower()
    pr = pr if pr in ("hot", "warm", "cold") else "warm"
    ai = {"ai_summary": str(out.get("summary", ""))[:800], "ai_priority": pr, "ai_reason": str(out.get("reason", ""))[:300], "ai_next_action": str(out.get("next_action", ""))[:300], "ai_updated_at": now_iso()}
    await db.leads.update_one({"_id": lead["_id"]}, {"$set": ai})
    return ai


async def _lead_ai_auto(lid: str, user: Optional[dict] = None):
    try:
        cfg = await _ai_settings()
        if cfg.get("lead_ai_auto") and cfg["agents"].get("lead"):
            await _lead_ai_refresh(lid, user)
    except Exception as e:  # noqa: BLE001
        logging.warning("lead AI auto refresh skipped: %s", e)


@api.post("/leads/{lid}/ai-summary")
async def lead_ai_summary(lid: str, user: dict = Depends(get_current_user)):
    await _get_lead_or_403(lid, user)
    ai = await _lead_ai_refresh(lid, user)
    if ai is None:
        raise HTTPException(404, "Lead not found")
    return ai


@api.get("/leads/duplicates/scan")
async def lead_duplicates(user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager"))):
    """Groups of non-deleted leads sharing a mobile number (or same email), scoped to what the caller may see."""
    q = {"deleted_at": {"$exists": False}}
    if user["role"] not in ("super_admin", "admin"):
        q["assigned_to"] = {"$in": list(await _subtree_ids(user["id"]))}
    groups = await db.leads.aggregate([{"$match": {**q, "phone": {"$nin": [None, ""]}}}, {"$group": {"_id": "$phone", "n": {"$sum": 1}, "ids": {"$push": {"id": {"$toString": "$_id"}, "name": "$name", "stage": "$stage", "assigned_to_name": "$assigned_to_name", "created_at": "$created_at"}}}},
                                       {"$match": {"n": {"$gt": 1}}}, {"$sort": {"n": -1}}, {"$limit": 200}]).to_list(200)
    return {"groups": [{"phone": g["_id"], "count": g["n"], "leads": g["ids"]} for g in groups], "total_groups": len(groups)}


# ---------- performance & MIS AI ----------
class AiReportIn(BaseModel):
    period: Literal["daily", "weekly", "monthly"] = "daily"
    date: Optional[str] = None
    staff_id: Optional[str] = None
    refresh: bool = False


async def _ai_gather(request: Request, user: dict, p: AiReportIn) -> dict:
    ctx = _VoiceCtx(request, user)
    ref = datetime.strptime(p.date, "%Y-%m-%d").date() if p.date else _ist_now().date()
    start = ref if p.period == "daily" else (ref - timedelta(days=ref.weekday()) if p.period == "weekly" else ref.replace(day=1))
    rng = {"date_from": start.isoformat(), "date_to": ref.isoformat(), "start_date": start.isoformat(), "end_date": ref.isoformat()}
    data = {"period": p.period, "from": start.isoformat(), "to": ref.isoformat(),
            "dashboard": await ctx.call("GET", "/dashboard/stats"), "summary": await ctx.call("GET", "/reports/summary"), "staff": await ctx.call("GET", "/reports/staff", params=rng),
            "leads_report": await ctx.call("GET", "/reports/leads", params=rng), "missed_followups": await ctx.call("GET", "/reports/missed-followups"), "overdue_followups": await ctx.call("GET", "/follow-ups", params={"scope": "overdue"}),
            "calls": await ctx.call("GET", "/comms/report", params={"period": p.period}), "habits": await ctx.call("GET", "/habits/report", params={"period": p.period, "staff_id": p.staff_id}),
            "goals": await ctx.call("GET", "/goals/dashboard", params={"staff_id": p.staff_id}), "site_visits": await ctx.call("GET", "/site-visits"), "bills": await ctx.call("GET", "/bills", params=rng), "auto_transfers": await ctx.call("GET", "/leads/auto-transfer/log", params={"limit": 50})}
    def _trim(v, depth=0):
        if isinstance(v, list):
            return [_trim(x, depth + 1) for x in v[:40]]
        if isinstance(v, dict):
            return {k: _trim(x, depth + 1) for k, x in list(v.items())[:60] if k not in ("snapshot", "images", "history")}
        if isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", v):
            try:
                return datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M IST")
            except ValueError:
                return v
        return v
    data = _trim(data)
    data["generated_at_ist"] = _ist_now().strftime("%Y-%m-%d %H:%M IST")
    s = json.dumps(data, default=str)
    while len(s) > 60000:
        biggest = max((k for k in data if isinstance(data[k], (list, dict))), key=lambda k: len(json.dumps(data[k], default=str)))
        data[biggest] = {"truncated": True}
        s = json.dumps(data, default=str)
    return data


@api.post("/ai/performance-summary")
async def ai_performance_summary(p: AiReportIn, request: Request, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "team_leader"))):
    key = {"kind": "performance", "period": p.period, "date": p.date or _ist_now().date().isoformat(), "staff_id": p.staff_id or "", "scope_user": user["id"] if user["role"] not in ("super_admin", "admin") else "all"}
    if not p.refresh:
        cached = await db.ai_reports.find_one(key)
        if cached:
            return {**doc_to_out(cached), "cached": True}
    data = await _ai_gather(request, user, p)
    system = ("You are the Staff Performance Agent for a real-estate brokerage CRM. Analyse ONLY the JSON facts (new leads, calls completed, untouched/unattended leads, pending & overdue follow-ups, site visits scheduled/completed, bookings, pipeline, tasks/habits, goals). "
              "Write for a manager in clear English: an overall assessment (3-4 sentences), per-employee highlights (list of {name, highlight, concern}), top 3 data-backed recommendations, and risks. Never fabricate call durations, attendance or numbers not present. "
              "JSON keys: headline, assessment, employees, recommendations, risks.")
    out = await _ai_complete("performance", system, json.dumps(data, default=str), user, meta=key)
    doc = {**key, "result": out, "generated_by": user.get("name", ""), "at": now_iso()}
    await db.ai_reports.update_one(key, {"$set": doc}, upsert=True)
    return {**doc, "id": str((await db.ai_reports.find_one(key))["_id"]), "cached": False}


@api.post("/ai/mis-report")
async def ai_mis_report(p: AiReportIn, request: Request, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "accountant"))):
    key = {"kind": "mis", "period": p.period, "date": p.date or _ist_now().date().isoformat(), "staff_id": "", "scope_user": user["id"] if user["role"] not in ("super_admin", "admin") else "all"}
    if not p.refresh:
        cached = await db.ai_reports.find_one(key)
        if cached:
            return {**doc_to_out(cached), "cached": True}
    data = await _ai_gather(request, user, p)
    system = ("You are the Office MIS Reporting Agent for Property Hub Group (real-estate brokerage, India, IST). From ONLY the JSON facts produce a {period} office report: executive summary, lead funnel (new → contacted → follow-up → site visit → booked → agreement → loan → handover), "
              "lead-source conversion, employee-wise and manager-wise performance, follow-up delays, site visits, revenue & collection (keep the CRM's existing Advance and Paid definitions and totals exactly as given), and action items. Use Indian number formatting. Never invent figures. "
              "JSON keys: title, executive_summary, funnel, sources, employees, managers, followup_delays, revenue_collection, action_items.").replace("{period}", p.period)
    out = await _ai_complete("mis", system, json.dumps(data, default=str), user, meta=key)
    doc = {**key, "result": out, "generated_by": user.get("name", ""), "at": now_iso()}
    await db.ai_reports.update_one(key, {"$set": doc}, upsert=True)
    return {**doc, "id": str((await db.ai_reports.find_one(key))["_id"]), "cached": False}


@api.get("/ai/reports")
async def ai_reports_list(kind: Optional[str] = None, limit: int = 30, user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "team_leader", "accountant"))):
    q: dict = {} if user["role"] in ("super_admin", "admin") else {"scope_user": user["id"]}
    if kind:
        q["kind"] = kind
    docs = await db.ai_reports.find(q).sort("at", -1).limit(max(1, min(limit, 100))).to_list(100)
    return {"items": [doc_to_out(d) for d in docs]}




# ==========================================================================
# MODULE 16 — INSTAGRAM & FACEBOOK AI ADVERTISING AGENT
# Meta connection (System User token, server-side), AI ad copy (EN/HI/MR), creative workspace,
# housing-compliant campaign builder, review → approval → publish workflow (version-bound approval),
# verified leadgen webhooks → CRM leads, provider-reported performance, separate permissions, audit.
# ==========================================================================
import hashlib as _hashlib
import hmac as _hmac

ADS_ACTIONS = ["draft", "review", "publish_post", "activate_campaign", "change_budget", "view_performance", "manage_connection"]
ADS_ACTION_LABEL = {"draft": "Create / edit advertising drafts", "review": "Review and approve", "publish_post": "Publish organic posts", "activate_campaign": "Activate / pause paid campaigns",
                    "change_budget": "Change budgets", "view_performance": "View spending and performance", "manage_connection": "Manage Meta connections"}
ADS_DEFAULTS = {r: {a: True for a in ADS_ACTIONS} for r in ("super_admin", "admin")}
ADS_DEFAULTS.update({r: {a: (a in ("draft", "review", "view_performance")) for a in ADS_ACTIONS} for r in ("senior_manager", "manager")})
ADS_DEFAULTS["team_leader"] = {a: (a in ("draft", "view_performance")) for a in ADS_ACTIONS}
ADS_DEFAULTS.update({r: {a: False for a in ADS_ACTIONS} for r in ("sales_executive", "telecaller", "reception", "hr", "accountant", "legal", "document_executive", "customer")})

META_API_VERSION = "v27.0"
META_GRAPH_URL = "https://graph.facebook.com"
META_REQUIRED_SCOPES = {"pages_show_list": "List Pages", "pages_read_engagement": "Read Page", "pages_manage_posts": "Publish Page posts", "pages_manage_ads": "Page ads / lead forms", "instagram_basic": "Instagram account",
                        "instagram_content_publish": "Publish Instagram posts", "ads_management": "Create / manage ads", "ads_read": "Read ad insights", "leads_retrieval": "Retrieve lead-form leads", "business_management": "Business assets"}
META_REVIEW_NOTES = ["Business Verification completed in Meta Business Settings", "App Review / Advanced Access granted for every permission above", "Page connected to the professional Instagram account",
                     "System User assigned to the Page and Ad Account (tasks: CREATE_CONTENT, MANAGE / ADVERTISE)", "Leads Access Manager grants the CRM System User access to lead-form leads", "Webhook 'leadgen' subscription active on the Page"]
ADS_OBJECTIVES = [("OUTCOME_LEADS", "Leads (lead form / WhatsApp)"), ("OUTCOME_TRAFFIC", "Website traffic"), ("OUTCOME_ENGAGEMENT", "Engagement (messages / post)"), ("OUTCOME_AWARENESS", "Awareness / reach")]
ADS_PLACEMENTS = [("facebook_feed", "Facebook Feed"), ("facebook_stories", "Facebook Stories"), ("facebook_reels", "Facebook Reels"), ("facebook_marketplace", "Facebook Marketplace"), ("instagram_feed", "Instagram Feed"), ("instagram_stories", "Instagram Stories"), ("instagram_reels", "Instagram Reels"), ("instagram_explore", "Instagram Explore")]
ADS_CTAS = ["LEARN_MORE", "SIGN_UP", "CONTACT_US", "WHATSAPP_MESSAGE", "GET_QUOTE", "BOOK_NOW", "APPLY_NOW"]
ADS_LANGS = {"en": "English", "hi": "Hindi", "mr": "Marathi"}
ADS_STATUSES = ["draft", "internal_review", "approved", "submitted", "in_review", "active", "rejected", "paused", "completed", "failed"]
ADS_MATERIAL_FIELDS = ("copy", "assets", "selected_asset_ids", "audience", "destination", "budget", "schedule", "objective", "placements", "kind", "language", "property_id")
ADS_RISKY_WORDS = ["guaranteed", "guarantee", "assured return", "% return", "roi", "discount", "cashback", "free gift", "lowest price", "best price in", "no risk", "double your"]
ADS_IMG_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
ADS_VIDEO_TYPES = {"video/mp4": ".mp4", "video/quicktime": ".mov"}
ADS_MAX_IMG = 8 * 1024 * 1024
ADS_MAX_VIDEO = 60 * 1024 * 1024
ADS_IMAGE_COST_USD = 0.04
_ads_write_window: dict = {}


def _ads_matrix(stored: Optional[dict]) -> dict:
    out = {}
    for r in ROLES:
        base = dict(ADS_DEFAULTS.get(r, {a: False for a in ADS_ACTIONS}))
        base.update({k: bool(v) for k, v in ((stored or {}).get(r) or {}).items() if k in ADS_ACTIONS})
        out[r] = base
    return out


async def _ads_perms(user: dict) -> dict:
    doc = await db.permissions.find_one({"_id": "ads"})
    perms = dict(_ads_matrix((doc or {}).get("roles")).get(user["role"], {}))
    u = await db.users.find_one({"_id": ObjectId(user["id"])}, {"ads_permissions_override": 1}) or {}
    for k, v in (u.get("ads_permissions_override") or {}).items():
        if k in ADS_ACTIONS:
            perms[k] = bool(v)
    return perms


async def _ads_require(user: dict, *actions: str) -> dict:
    perms = await _ads_perms(user)
    if not any(perms.get(a) for a in actions):
        await _ads_audit(user, "blocked", "permission", "", f"Missing permission: {' or '.join(ADS_ACTION_LABEL[a] for a in actions)}")
        raise HTTPException(403, f"You need the '{ADS_ACTION_LABEL[actions[0]]}' advertising permission.")
    return perms


async def _ads_audit(user: Optional[dict], action: str, target_type: str, target_id: str, details: str = "", meta: Optional[dict] = None):
    await db.ads_audit.insert_one({"user_id": (user or {}).get("id"), "user_name": (user or {}).get("name", "system"), "role": (user or {}).get("role", ""), "action": action, "target_type": target_type,
                                   "target_id": str(target_id or ""), "details": details[:600], "meta": meta or {}, "at": now_iso(), "at_ist": _ist_now().strftime("%Y-%m-%d %H:%M:%S IST")})


# ---------- Meta connection (token stays on the server) ----------
def _meta_env() -> dict:
    e = os.environ
    return {"app_id": (e.get("META_APP_ID") or "").strip(), "app_secret": (e.get("META_APP_SECRET") or "").strip(), "token": (e.get("META_SYSTEM_USER_TOKEN") or "").strip(), "verify_token": (e.get("META_VERIFY_TOKEN") or "").strip()}


async def _ads_conn() -> dict:
    doc = await db.settings.find_one({"_id": "meta_ads"}) or {}
    defaults = {"page_id": "", "page_name": "", "ig_user_id": "", "ig_username": "", "ad_account_id": "", "ad_account_name": "", "currency": "INR", "account_status": None, "test_mode": True, "live_publishing_enabled": False,
                "token": {}, "page_tasks": [], "lead_rules": {"default_assignee_id": "", "auto_contact": False, "require_consent_for_auto_contact": True}, "last_checked_at": None, "last_error": None, "webhook_last_event_at": None}
    return {**defaults, **{k: v for k, v in doc.items() if k in defaults}}


def _meta_scopes(tok: dict) -> set:
    s = set(tok.get("scopes") or [])
    for g in tok.get("granular_scopes") or []:
        if isinstance(g, dict) and g.get("scope"):
            s.add(g["scope"])
    return s


def _ads_capabilities(conn: dict, env: dict) -> list:
    tok = conn.get("token") or {}
    scopes = _meta_scopes(tok)
    valid = bool(tok.get("is_valid")) and bool(env["token"])
    exp = tok.get("expires_at") or 0
    expired = bool(exp) and exp < int(datetime.now(timezone.utc).timestamp())

    def cap(key, name, needs: list, extra_ok=True, extra_reason=""):
        missing = [s for s in needs if s not in scopes]
        if not env["token"]:
            return {"key": key, "name": name, "supported": False, "reason": "Meta System User token not configured"}
        if not valid:
            return {"key": key, "name": name, "supported": False, "reason": "Token invalid or not yet verified — run the connection check"}
        if expired:
            return {"key": key, "name": name, "supported": False, "reason": "Token expired — generate a new System User token"}
        if missing:
            return {"key": key, "name": name, "supported": False, "reason": f"Missing permission(s): {', '.join(missing)}"}
        if not extra_ok:
            return {"key": key, "name": name, "supported": False, "reason": extra_reason}
        return {"key": key, "name": name, "supported": True, "reason": ""}
    return [cap("page_post", "Facebook Page organic post", ["pages_manage_posts", "pages_read_engagement"], bool(conn.get("page_id")), "Facebook Page not selected"),
            cap("ig_post", "Instagram organic post", ["instagram_basic", "instagram_content_publish"], bool(conn.get("ig_user_id")), "Instagram professional account not connected"),
            cap("paid_ads", "Paid campaigns (housing category)", ["ads_management", "ads_read", "pages_manage_ads"], bool(conn.get("ad_account_id")), "Ad account not selected"),
            cap("insights", "Ad performance insights", ["ads_read"], bool(conn.get("ad_account_id")), "Ad account not selected"),
            cap("leads", "Lead-form lead retrieval", ["leads_retrieval", "pages_manage_ads"], bool(conn.get("page_id")), "Facebook Page not selected"),
            {"key": "webhook", "name": "Leadgen webhook signature verification", "supported": bool(env["app_secret"]), "reason": "" if env["app_secret"] else "META_APP_SECRET not configured — signed webhooks cannot be verified"}]


async def _meta_graph(method: str, path: str, *, params: Optional[dict] = None, data: Optional[dict] = None, user: Optional[dict] = None, token: Optional[str] = None, idem: str = "") -> dict:
    env = _meta_env()
    tok = token or env["token"]
    if not tok:
        raise HTTPException(503, "Meta is not connected: META_SYSTEM_USER_TOKEN is not configured.")
    if method != "GET":
        minute = _ist_now().strftime("%Y%m%d%H%M")
        _ads_write_window.setdefault(minute, 0)
        _ads_write_window[minute] += 1
        for k in [k for k in _ads_write_window if k != minute]:
            _ads_write_window.pop(k, None)
        if _ads_write_window[minute] > 30:
            raise HTTPException(429, "Too many Meta write requests this minute — please wait before retrying.")
    url = f"{META_GRAPH_URL}/{META_API_VERSION}/{path.lstrip('/')}"
    attempts = 2 if method == "GET" else 1
    last = None
    for i in range(attempts):
        try:
            async with httpx.AsyncClient(timeout=40) as c:
                r = await c.request(method, url, params=params, data=data, headers={"Authorization": f"Bearer {tok}"})
            try:
                body = r.json()
            except Exception:  # noqa: BLE001
                body = {"raw": r.text[:300]}
            if r.is_error or "error" in body:
                e = body.get("error", {}) if isinstance(body, dict) else {}
                code = e.get("code")
                human = {190: "Access token invalid or expired — generate a new System User token", 10: "Permission denied by Meta — check App Review / asset assignment", 200: "Permission error — a required permission is missing",
                         613: "Meta rate limit reached — wait and retry", 100: "Invalid parameter — Meta rejected the request"}.get(code, e.get("message", "Graph API error"))
                await db.ads_integration_log.insert_one({"method": method, "path": path, "ok": False, "code": code, "subcode": e.get("error_subcode"), "message": str(e.get("message", ""))[:400], "human": human, "user_id": (user or {}).get("id"), "at": now_iso(), "idempotency_key": idem})
                if code == 190:
                    await db.settings.update_one({"_id": "meta_ads"}, {"$set": {"token.is_valid": False, "last_error": human}}, upsert=True)
                if code == 613 and i + 1 < attempts:
                    await asyncio.sleep(1.5 * (i + 1))
                    continue
                raise HTTPException(502, {"provider": "meta", "code": code, "message": human, "detail": str(e.get("message", ""))[:200]})
            await db.ads_integration_log.insert_one({"method": method, "path": path, "ok": True, "user_id": (user or {}).get("id"), "at": now_iso(), "idempotency_key": idem})
            return body
        except httpx.HTTPError as ex:
            last = ex
            if i + 1 < attempts:
                await asyncio.sleep(1.0)
    await db.ads_integration_log.insert_one({"method": method, "path": path, "ok": False, "code": "network", "message": str(last)[:300], "user_id": (user or {}).get("id"), "at": now_iso()})
    raise HTTPException(502, {"provider": "meta", "code": "network", "message": "Could not reach Meta Graph API"})


class AdsConnIn(BaseModel):
    page_id: Optional[str] = None
    ig_user_id: Optional[str] = None
    ad_account_id: Optional[str] = None
    test_mode: Optional[bool] = None
    live_publishing_enabled: Optional[bool] = None
    lead_rules: Optional[dict] = None


@api.get("/ads/connection")
async def ads_connection_get(user: dict = Depends(get_current_user)):
    perms = await _ads_perms(user)
    if not any(perms.values()):
        raise HTTPException(403, "No advertising permissions")
    conn, env = await _ads_conn(), _meta_env()
    tok = conn.get("token") or {}
    scopes = _meta_scopes(tok)
    exp = tok.get("expires_at") or 0
    return {**conn, "config": {"app_id": bool(env["app_id"]), "app_secret": bool(env["app_secret"]), "system_user_token": bool(env["token"]), "verify_token": bool(env["verify_token"]), "api_version": META_API_VERSION},
            "token_status": {"verified": bool(tok), "is_valid": bool(tok.get("is_valid")), "expires_at": exp or None, "never_expires": bool(tok) and not exp, "expired": bool(exp) and exp < int(datetime.now(timezone.utc).timestamp()),
                             "data_access_expires_at": tok.get("data_access_expires_at"), "checked_at": conn.get("last_checked_at")},
            "permissions": [{"scope": s, "label": l, "granted": s in scopes} for s, l in META_REQUIRED_SCOPES.items()], "review_requirements": META_REVIEW_NOTES, "capabilities": _ads_capabilities(conn, env),
            "webhook_url": "/api/webhooks/meta-leads", "my_permissions": perms, "live": bool(env["token"]) and not conn["test_mode"] and conn["live_publishing_enabled"]}


@api.post("/ads/connection/check")
async def ads_connection_check(user: dict = Depends(get_current_user)):
    await _ads_require(user, "manage_connection")
    env = _meta_env()
    if not env["token"]:
        raise HTTPException(503, "META_SYSTEM_USER_TOKEN is not configured. Add the Meta keys first.")
    upd: dict = {"last_checked_at": now_iso(), "last_error": None}
    try:
        if env["app_id"] and env["app_secret"]:
            dbg = await _meta_graph("GET", "debug_token", params={"input_token": env["token"], "access_token": f"{env['app_id']}|{env['app_secret']}", "fields": "app_id,is_valid,expires_at,data_access_expires_at,scopes,granular_scopes,type"}, user=user, token=f"{env['app_id']}|{env['app_secret']}")
            d = dbg.get("data", {})
            upd["token"] = {"is_valid": bool(d.get("is_valid")), "expires_at": d.get("expires_at"), "data_access_expires_at": d.get("data_access_expires_at"), "scopes": d.get("scopes") or [], "granular_scopes": d.get("granular_scopes") or [], "type": d.get("type")}
        else:
            perms = await _meta_graph("GET", "me/permissions", user=user)
            upd["token"] = {"is_valid": True, "expires_at": 0, "scopes": [p["permission"] for p in perms.get("data", []) if p.get("status") == "granted"], "granular_scopes": [], "type": "unknown (add META_APP_ID + META_APP_SECRET for full token inspection)"}
        conn = await _ads_conn()
        try:
            pages = await _meta_graph("GET", "me/accounts", params={"fields": "id,name,tasks,instagram_business_account{id,username}", "limit": 50}, user=user)
            upd["available_pages"] = [{"id": p["id"], "name": p.get("name"), "tasks": p.get("tasks") or [], "ig": p.get("instagram_business_account")} for p in pages.get("data", [])]
        except HTTPException as e:
            upd["available_pages"] = []
            upd["last_error"] = f"Pages: {e.detail.get('message') if isinstance(e.detail, dict) else e.detail}"
        pid = conn.get("page_id")
        if pid:
            try:
                pg = await _meta_graph("GET", pid, params={"fields": "id,name,instagram_business_account{id,username}"}, user=user)
                upd.update({"page_name": pg.get("name", ""), "ig_user_id": (pg.get("instagram_business_account") or {}).get("id", conn.get("ig_user_id", "")), "ig_username": (pg.get("instagram_business_account") or {}).get("username", "")})
            except HTTPException as e:
                upd["last_error"] = f"Page: {e.detail.get('message') if isinstance(e.detail, dict) else e.detail}"
        aid = conn.get("ad_account_id")
        if aid:
            try:
                acc = await _meta_graph("GET", f"act_{aid}", params={"fields": "id,name,account_status,currency,timezone_name"}, user=user)
                upd.update({"ad_account_name": acc.get("name", ""), "currency": acc.get("currency", "INR"), "account_status": acc.get("account_status"), "ad_account_timezone": acc.get("timezone_name")})
            except HTTPException as e:
                upd["last_error"] = f"Ad account: {e.detail.get('message') if isinstance(e.detail, dict) else e.detail}"
    except HTTPException as e:
        upd["last_error"] = e.detail.get("message") if isinstance(e.detail, dict) else str(e.detail)
        upd["token"] = {"is_valid": False}
    await db.settings.update_one({"_id": "meta_ads"}, {"$set": upd}, upsert=True)
    await _ads_audit(user, "connection_check", "connection", "meta", upd.get("last_error") or "Token and assets verified")
    return await ads_connection_get(user)


@api.put("/ads/connection")
async def ads_connection_put(p: AdsConnIn, user: dict = Depends(get_current_user)):
    await _ads_require(user, "manage_connection")
    upd = {k: v for k, v in p.model_dump().items() if v is not None}
    if ("live_publishing_enabled" in upd or ("test_mode" in upd and upd["test_mode"] is False)) and user["role"] != "super_admin":
        raise HTTPException(403, "Only the Super Admin can switch off test mode or enable live publishing")
    if upd.get("live_publishing_enabled"):
        conn, env = await _ads_conn(), _meta_env()
        caps = {c["key"]: c for c in _ads_capabilities(conn, env)}
        if not (caps["page_post"]["supported"] or caps["paid_ads"]["supported"]):
            raise HTTPException(400, "Live publishing cannot be enabled: run a successful connection check with a valid token and required permissions first.")
    if "lead_rules" in upd:
        cur = (await _ads_conn())["lead_rules"]
        upd["lead_rules"] = {**cur, **{k: v for k, v in upd["lead_rules"].items() if k in cur}}
    upd["updated_at"] = now_iso()
    await db.settings.update_one({"_id": "meta_ads"}, {"$set": upd}, upsert=True)
    await _ads_audit(user, "connection_update", "connection", "meta", json.dumps(upd, default=str)[:500])
    return await ads_connection_get(user)


# ---------- permissions management ----------
class AdsPermsIn(BaseModel):
    matrix: dict


class AdsUserPermsIn(BaseModel):
    override: dict


@api.get("/ads/permissions")
async def ads_permissions_get(user: dict = Depends(require_role("super_admin", "admin"))):
    doc = await db.permissions.find_one({"_id": "ads"})
    return {"actions": [{"key": a, "label": ADS_ACTION_LABEL[a]} for a in ADS_ACTIONS], "roles": ROLES, "matrix": _ads_matrix((doc or {}).get("roles")), "updated_at": (doc or {}).get("updated_at")}


@api.put("/ads/permissions")
async def ads_permissions_put(p: AdsPermsIn, user: dict = Depends(require_role("super_admin", "admin"))):
    current = _ads_matrix(((await db.permissions.find_one({"_id": "ads"})) or {}).get("roles"))
    matrix = _ads_matrix({r: v for r, v in p.matrix.items() if r in ROLES})
    if user["role"] != "super_admin":
        for locked in ("super_admin", "admin"):
            if matrix[locked] != current[locked]:
                raise HTTPException(403, f"Only the Super Admin can change {locked.replace('_', ' ').title()} privileges")
    await db.permission_history.insert_one({"admin_id": user["id"], "admin_name": user.get("name", ""), "section": "ads", "before": current, "after": matrix, "at": now_iso()})
    await db.permissions.update_one({"_id": "ads"}, {"$set": {"roles": matrix, "updated_at": now_iso(), "updated_by": user["id"]}}, upsert=True)
    return {"ok": True, "matrix": matrix}


@api.get("/ads/permissions/user/{uid}")
async def ads_user_perms_get(uid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    oid = _oid_or_none(uid)
    u = await db.users.find_one({"_id": oid}) if oid else None
    if not u:
        raise HTTPException(404, "User not found")
    return {"user": {"id": uid, "name": u.get("name"), "role": u.get("role")}, "actions": [{"key": a, "label": ADS_ACTION_LABEL[a]} for a in ADS_ACTIONS], "override": u.get("ads_permissions_override") or {}, "effective": await _ads_perms({"id": uid, "role": u.get("role", "")})}


@api.put("/ads/permissions/user/{uid}")
async def ads_user_perms_put(uid: str, p: AdsUserPermsIn, user: dict = Depends(require_role("super_admin", "admin"))):
    oid = _oid_or_none(uid)
    u = await db.users.find_one({"_id": oid}) if oid else None
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") == "super_admin" and user["role"] != "super_admin":
        raise HTTPException(403, "Only the Super Admin can change Super Admin privileges")
    ov = {k: bool(v) for k, v in p.override.items() if k in ADS_ACTIONS}
    await db.users.update_one({"_id": oid}, {"$set": {"ads_permissions_override": ov}})
    await db.permission_history.insert_one({"admin_id": user["id"], "admin_name": user.get("name", ""), "section": "ads_user", "employee_id": uid, "employee_name": u.get("name", ""), "after": ov, "at": now_iso()})
    return {"ok": True, "effective": await _ads_perms({"id": uid, "role": u.get("role", "")})}


@api.get("/ads/me-permissions")
async def ads_me_perms(user: dict = Depends(get_current_user)):
    return {"permissions": await _ads_perms(user), "labels": ADS_ACTION_LABEL}


# ---------- reference data & property facts ----------
@api.get("/ads/meta-info")
async def ads_meta_info(user: dict = Depends(get_current_user)):
    conn = await _ads_conn()
    return {"objectives": [{"key": k, "label": l} for k, l in ADS_OBJECTIVES], "placements": [{"key": k, "label": l} for k, l in ADS_PLACEMENTS], "ctas": ADS_CTAS, "languages": ADS_LANGS, "statuses": ADS_STATUSES,
            "destinations": [{"key": "lead_form", "label": "Instant lead form"}, {"key": "whatsapp", "label": "WhatsApp"}, {"key": "website", "label": "Website"}], "currency": conn["currency"],
            "housing_rules": ["Special Ad Category: HOUSING is always applied", "Age is fixed to 18–65+ and gender targeting is disabled", "Location targeting by city/region only (no pincode, no exclusion radius)",
                              "No detailed targeting on religion, caste, family status, disability, nationality or other protected traits", "Lookalike / Special Ad Audiences only when Meta permits them for housing"]}


def _ads_property_facts(src: str, d: dict) -> dict:
    """Verified CRM facts only — the AI may use nothing beyond this."""
    if src == "listing":
        return {"source": "listing", "id": str(d["_id"]), "code": d.get("listing_code"), "title": d.get("title"), "property_type": d.get("property_type"), "purpose": d.get("purpose"), "project_name": d.get("project_name"), "builder_name": d.get("builder_name"),
                "location": d.get("location"), "city": d.get("city"), "address": d.get("address"), "carpet_area_sqft": d.get("carpet_area"), "configuration": d.get("configuration"), "floor": d.get("floor"), "furnishing": d.get("furnishing"), "parking": d.get("parking"),
                "possession_status": d.get("possession_status"), "price": d.get("price"), "maintenance_charges": d.get("maintenance_charges"), "rera_number": d.get("rera_number") or "", "amenities": d.get("amenities") or [], "description": (d.get("description") or "")[:600],
                "photos": (d.get("photos") or [])[:10], "video_link": d.get("video_link") or "", "status": d.get("status"), "availability": "available" if d.get("status") == "published" else d.get("status")}
    return {"source": "property", "id": str(d["_id"]), "code": d.get("property_code"), "title": d.get("title"), "property_type": d.get("property_type"), "purpose": d.get("listing_type"), "location": d.get("address"), "city": d.get("city"), "address": d.get("address"),
            "carpet_area_sqft": d.get("area_sqft"), "configuration": f"{d.get('bedrooms')} BHK" if d.get("bedrooms") else "", "price": d.get("price"), "rera_number": "", "amenities": d.get("amenities") or [], "nearby": d.get("nearby") or [],
            "description": (d.get("description") or "")[:600], "photos": (d.get("images") or [])[:10], "video_link": (d.get("videos") or [""])[0] if d.get("videos") else "", "status": d.get("status"), "availability": d.get("status")}


async def _ads_load_property(src: str, pid: str) -> dict:
    oid = _oid_or_none(pid)
    if not oid:
        raise HTTPException(404, "Property not found")
    d = await (db.listings if src == "listing" else db.properties).find_one({"_id": oid})
    if not d or d.get("deleted_at"):
        raise HTTPException(404, "Property not found")
    return _ads_property_facts(src, d)


@api.get("/ads/properties")
async def ads_properties(q: Optional[str] = None, limit: int = 30, user: dict = Depends(get_current_user)):
    await _ads_require(user, "draft", "review")
    rx = {"$regex": re.escape(q), "$options": "i"} if q else None
    lq: dict = {"status": {"$in": ["published", "draft", "unpublished"]}, "deleted_at": {"$exists": False}}
    pq: dict = {"status": {"$in": ["available", "pending"]}, "deleted_at": {"$exists": False}}
    if rx:
        lq["$or"] = [{"title": rx}, {"project_name": rx}, {"location": rx}, {"city": rx}, {"listing_code": rx}]
        pq["$or"] = [{"title": rx}, {"address": rx}, {"city": rx}, {"property_code": rx}]
    ls = await db.listings.find(lq).sort("created_at", -1).limit(limit).to_list(limit)
    ps = await db.properties.find(pq).sort("created_at", -1).limit(limit).to_list(limit)
    return {"items": [_ads_property_facts("listing", d) for d in ls] + [_ads_property_facts("property", d) for d in ps]}


# ---------- drafts / creative workspace ----------
class AdDraftIn(BaseModel):
    property_source: Literal["listing", "property"]
    property_id: str
    kind: Literal["organic_post", "paid_campaign"] = "paid_campaign"
    name: Optional[str] = None


class AdDraftPatch(BaseModel):
    name: Optional[str] = None
    kind: Optional[Literal["organic_post", "paid_campaign"]] = None
    language: Optional[Literal["en", "hi", "mr"]] = None
    ad_copy: Optional[dict] = None
    selected_asset_ids: Optional[List[str]] = None
    objective: Optional[str] = None
    placements: Optional[List[str]] = None
    destination: Optional[dict] = None
    budget: Optional[dict] = None
    schedule: Optional[dict] = None
    audience: Optional[dict] = None
    notes: Optional[str] = None


def _ad_oid(aid: str) -> ObjectId:
    o = _oid_or_none(aid)
    if not o:
        raise HTTPException(404, "Advertisement not found")
    return o


async def _ad_load(aid: str) -> dict:
    """Internal raw-document loader; API responses always go through _ad_out()."""
    doc = await db.ad_campaigns.find_one({"_id": _ad_oid(aid)})
    if not doc:
        raise HTTPException(404, "Advertisement not found")
    raw: dict = dict(doc)
    return raw


def _ad_out(d: dict) -> dict:
    o = doc_to_out(dict(d))
    appr = o.get("approval") or {}
    o["approval_valid"] = bool(appr) and appr.get("version") == o.get("version")
    o["compliance_warnings"] = _ads_compliance(o)
    return o


def _ads_compliance(o: dict) -> list:
    warns = []
    text = json.dumps(o.get("copy") or {}, ensure_ascii=False).lower()
    for w in ADS_RISKY_WORDS:
        if w in text:
            warns.append(f"Copy contains '{w}' — remove unverified claims, discounts or return promises.")
    facts = o.get("property_snapshot") or {}
    if facts.get("availability") not in (None, "", "available", "published"):
        warns.append(f"Property is '{facts.get('availability')}' in the CRM — only advertise available / published properties.")
    if "rera" in text and not facts.get("rera_number"):
        warns.append("Copy mentions RERA but the CRM record has no RERA number.")
    if o.get("kind") == "paid_campaign":
        aud = o.get("audience") or {}
        if aud.get("age_min") not in (None, 18) or aud.get("age_max") not in (None, 65) or aud.get("genders"):
            warns.append("Housing ads cannot target by age or gender — reset to 18–65+, all genders.")
        if aud.get("pincodes") or aud.get("excluded_locations"):
            warns.append("Housing ads cannot target or exclude pincodes.")
        b = o.get("budget") or {}
        if not b.get("amount") or float(b.get("amount") or 0) <= 0:
            warns.append("Budget is not set.")
        if b.get("type") == "lifetime" and not (o.get("schedule") or {}).get("end"):
            warns.append("Lifetime budget requires an end date.")
        if not (o.get("destination") or {}).get("type"):
            warns.append("Destination (lead form / WhatsApp / website) not set.")
    if not o.get("selected_asset_ids"):
        warns.append("No creative asset selected.")
    for a in o.get("assets") or []:
        if a.get("id") in (o.get("selected_asset_ids") or []) and a.get("is_ai_generated") and not a.get("labelled"):
            warns.append(f"AI-generated visual '{a.get('label')}' must be labelled as illustrative, not the actual property.")
    return warns


def _ads_norm_audience(a: dict) -> dict:
    cities = [str(c).strip() for c in (a.get("cities") or []) if str(c).strip()][:20]
    return {"countries": ["IN"], "cities": cities, "regions": [str(r).strip() for r in (a.get("regions") or []) if str(r).strip()][:10], "age_min": 18, "age_max": 65, "genders": [], "pincodes": [], "excluded_locations": [],
            "languages": [l for l in (a.get("languages") or []) if l in ("en", "hi", "mr")], "interests_note": "Detailed targeting is limited by Meta for housing ads; only non-protected interests such as 'real estate' are allowed.", "special_ad_categories": ["HOUSING"]}


def _ads_norm_budget(b: dict, currency: str) -> dict:
    t = b.get("type") if b.get("type") in ("daily", "lifetime") else "daily"
    try:
        amt = round(float(b.get("amount") or 0), 2)
    except (TypeError, ValueError):
        raise HTTPException(400, "Budget amount must be a number")
    if amt < 0:
        raise HTTPException(400, "Budget cannot be negative")
    if amt and ((t == "daily" and amt < 100) if currency == "INR" else (t == "daily" and amt < 1)):
        raise HTTPException(400, f"Minimum daily budget is {'₹100' if currency == 'INR' else '1'} in {currency}")
    return {"type": t, "amount": amt, "currency": currency, "amount_minor": int(round(amt * 100))}


def _ads_norm_schedule(s: dict) -> dict:
    start, end = s.get("start") or "", s.get("end") or ""
    for v in (start, end):
        if v:
            try:
                datetime.fromisoformat(v)
            except ValueError:
                raise HTTPException(400, "Dates must be ISO (YYYY-MM-DDTHH:MM) in Asia/Kolkata")
    if start and end and end <= start:
        raise HTTPException(400, "End must be after start")
    return {"start": start, "end": end, "timezone": "Asia/Kolkata"}


@api.get("/ads/drafts")
async def ads_drafts_list(status: Optional[str] = None, kind: Optional[str] = None, limit: int = 100, user: dict = Depends(get_current_user)):
    perms = await _ads_perms(user)
    if not any(perms.values()):
        raise HTTPException(403, "No advertising permissions")
    q: dict = {}
    if status:
        q["status"] = status
    if kind:
        q["kind"] = kind
    if not (perms.get("review") or perms.get("view_performance") or perms.get("activate_campaign") or perms.get("publish_post")):
        q["created_by"] = user["id"]
    docs = await db.ad_campaigns.find(q).sort("updated_at", -1).limit(max(1, min(limit, 300))).to_list(300)
    return {"items": [_ad_out(d) for d in docs], "counts": {s: await db.ad_campaigns.count_documents({**q, "status": s}) for s in ADS_STATUSES}}


@api.post("/ads/drafts")
async def ads_draft_create(p: AdDraftIn, user: dict = Depends(get_current_user)):
    await _ads_require(user, "draft")
    facts = await _ads_load_property(p.property_source, p.property_id)
    conn = await _ads_conn()
    now = now_iso()
    doc = {"name": p.name or f"{facts.get('title')} — {'post' if p.kind == 'organic_post' else 'campaign'} {_ist_now().strftime('%d %b')}", "kind": p.kind, "property_source": p.property_source, "property_id": p.property_id, "property_snapshot": facts,
           "language": "en", "copy": {}, "assets": [], "selected_asset_ids": [], "objective": "OUTCOME_LEADS", "placements": ["facebook_feed", "instagram_feed"], "destination": {"type": "lead_form", "form_id": "", "whatsapp_number": "", "url": "", "lead_form_questions": []},
           "budget": {"type": "daily", "amount": 0, "currency": conn["currency"], "amount_minor": 0}, "schedule": {"start": "", "end": "", "timezone": "Asia/Kolkata"}, "audience": _ads_norm_audience({"cities": [facts.get("city")] if facts.get("city") else []}),
           "status": "draft", "version": 1, "approval": None, "meta": {}, "insights": None, "notes": "", "history": [{"at": now, "by": user.get("name", ""), "action": "created", "details": f"From {p.property_source} {facts.get('code') or facts.get('id')}"}],
           "created_by": user["id"], "created_by_name": user.get("name", ""), "created_at": now, "updated_at": now}
    res = await db.ad_campaigns.insert_one(doc)
    await _ads_audit(user, "draft_create", "ad", res.inserted_id, doc["name"])
    return _ad_out(await _ad_load(str(res.inserted_id)))


@api.get("/ads/drafts/{aid}")
async def ads_draft_get(aid: str, user: dict = Depends(get_current_user)):
    perms = await _ads_perms(user)
    d = await _ad_load(aid)
    if not any(perms.values()) or (not (perms.get("review") or perms.get("view_performance") or perms.get("activate_campaign") or perms.get("publish_post")) and d.get("created_by") != user["id"]):
        raise HTTPException(403, "Forbidden")
    return _ad_out(d)


async def _ad_apply_change(aid: str, user: dict, upd: dict, action: str, details: str = "", material: bool = True) -> dict:
    d = await _ad_load(aid)
    if d["status"] in ("submitted", "in_review", "active", "completed") and material and action != "budget_change":
        raise HTTPException(409, f"This advertisement is {d['status'].replace('_', ' ')} at Meta. Pause it or create a new version before editing.")
    sets = {**upd, "updated_at": now_iso()}
    hist = {"at": now_iso(), "by": user.get("name", ""), "action": action, "details": details}
    if material:
        sets["version"] = int(d.get("version", 1)) + 1
        if d.get("approval"):
            hist["details"] = (details + " · previous approval invalidated").strip(" ·")
            sets["approval"] = None
        if d["status"] in ("approved", "rejected", "internal_review") and action != "budget_change":
            sets["status"] = "draft"
    await db.ad_campaigns.update_one({"_id": d["_id"]}, {"$set": sets, "$push": {"history": hist}})
    await _ads_audit(user, action, "ad", aid, details)
    return _ad_out(await _ad_load(aid))


@api.put("/ads/drafts/{aid}")
async def ads_draft_update(aid: str, p: AdDraftPatch, user: dict = Depends(get_current_user)):
    perms = await _ads_require(user, "draft", "change_budget")
    d = await _ad_load(aid)
    body = {k: v for k, v in p.model_dump().items() if v is not None}
    if "ad_copy" in body:
        body["copy"] = {**(d.get("copy") or {}), **body.pop("ad_copy")}
    if "budget" in body and body["budget"] != d.get("budget"):
        if not perms.get("change_budget") and not (perms.get("draft") and d["status"] in ("draft", "internal_review", "rejected") and not d.get("meta", {}).get("campaign_id")):
            raise HTTPException(403, "You need the 'Change budgets' permission to change the budget of this advertisement.")
    elif not perms.get("draft"):
        raise HTTPException(403, "You need the 'Create / edit advertising drafts' permission.")
    conn = await _ads_conn()
    if "budget" in body:
        body["budget"] = _ads_norm_budget(body["budget"], conn["currency"])
    if "schedule" in body:
        body["schedule"] = _ads_norm_schedule(body["schedule"])
    if "audience" in body:
        body["audience"] = _ads_norm_audience(body["audience"])
    if "objective" in body and body["objective"] not in dict(ADS_OBJECTIVES):
        raise HTTPException(400, "Unsupported objective")
    if "placements" in body:
        body["placements"] = [x for x in body["placements"] if x in dict(ADS_PLACEMENTS)]
        if not body["placements"]:
            raise HTTPException(400, "Select at least one placement")
    if "destination" in body:
        dest = body["destination"]
        if dest.get("type") not in ("lead_form", "whatsapp", "website"):
            raise HTTPException(400, "Destination must be lead_form, whatsapp or website")
        if dest["type"] == "website" and not re.match(r"^https://", dest.get("url") or ""):
            raise HTTPException(400, "Website destination needs a valid https:// URL")
        if dest["type"] == "whatsapp":
            dest["whatsapp_number"] = _normalize_mobile(dest.get("whatsapp_number") or "", True)
        body["destination"] = {**d.get("destination", {}), **dest}
    if "selected_asset_ids" in body:
        ids = {a["id"] for a in d.get("assets") or [] if a.get("status", "ready") == "ready"}
        body["selected_asset_ids"] = [x for x in body["selected_asset_ids"] if x in ids]
    material = any(k in body for k in ADS_MATERIAL_FIELDS)
    if d.get("meta", {}).get("campaign_id") and "budget" in body and set(body) - {"budget"} == set():
        return await _ad_apply_change(aid, user, {"pending_budget": body["budget"]}, "budget_change", f"Budget change requested: {body['budget']['type']} {body['budget']['currency']} {body['budget']['amount']} (needs approval)", True)
    return await _ad_apply_change(aid, user, body, "edited", ", ".join(body.keys()), material)


@api.delete("/ads/drafts/{aid}")
async def ads_draft_delete(aid: str, user: dict = Depends(get_current_user)):
    if user["role"] not in DELETE_ROLES:
        raise HTTPException(403, DELETE_DENIED_MSG)
    d = await _ad_load(aid)
    if d["status"] in ("submitted", "in_review", "active"):
        raise HTTPException(409, "Pause / complete the advertisement at Meta before deleting it from the CRM")
    await db.ad_campaigns.delete_one({"_id": d["_id"]})
    await _ads_audit(user, "deleted", "ad", aid, d.get("name", ""))
    return {"ok": True}


# ---------- AI copy & creative ----------
class AdCopyIn(BaseModel):
    languages: List[Literal["en", "hi", "mr"]] = ["en", "hi", "mr"]
    tone: Optional[str] = "professional, trustworthy"
    focus: Optional[str] = ""


@api.post("/ads/drafts/{aid}/generate-copy")
async def ads_generate_copy(aid: str, p: AdCopyIn, user: dict = Depends(get_current_user)):
    await _ads_require(user, "draft")
    d = await _ad_load(aid)
    facts = await _ads_load_property(d["property_source"], d["property_id"])
    site = await _get_site_content()
    business = {"name": "Property Hub Group", "rera": COMPANY_INFO.get("rera", ""), "address": COMPANY_INFO.get("address", ""), "phone": site.get("contact_phone") or COMPANY_INFO.get("phone", ""), "whatsapp": site.get("whatsapp_number") or site.get("contact_phone") or ""}
    system = ("You are the Instagram & Facebook Advertising Agent for Property Hub Group, a RERA-registered real-estate brokerage in Maharashtra, India. Write advertising content using ONLY the verified property facts and business details given. "
              "HARD RULES: never invent amenities, discounts, offers, returns/ROI, appreciation promises, guaranteed outcomes, RERA numbers, possession dates, prices or any property claim not present in the facts. If a fact is missing, leave it out (do not guess). "
              "Comply with Meta housing-ad policy: no language that suggests a preference or exclusion based on religion, caste, family status, disability, nationality or other protected traits. Mention the agency RERA number only if given. Prices in Indian format (₹ lakh / crore). "
              "For each requested language produce natural, fluent copy in that language (Hindi in Devanagari, Marathi in Devanagari). "
              "Return JSON: {languages: {<lang>: {headline (<=40 chars), primary_text (<=125 words), description (<=30 words), cta (one of " + ", ".join(ADS_CTAS) + "), facebook_caption, instagram_caption (with up to 8 relevant hashtags)}}, "
              "image_brief: {concept, composition, text_overlay, mandatory_label: 'Illustrative image — not the actual property' when no real photo exists}, reel_script: {duration_sec, hook, voiceover_en, voiceover_hi, on_screen_text:[...]}, "
              "storyboard: [{scene, visual, text, duration_sec}] (4-6 scenes), lead_form_questions: [{question, type}] (4-6, no sensitive personal questions), whatsapp_draft: {en, hi, mr}, compliance_notes: [..]}")
    prompt = json.dumps({"languages": p.languages, "tone": p.tone, "focus": p.focus, "property": facts, "business": business, "destination": d.get("destination", {}).get("type"), "objective": d.get("objective")}, ensure_ascii=False, default=str)
    out = await _ai_complete("ads", system, prompt, user, meta={"ad_id": aid, "languages": p.languages})
    langs = out.get("languages") or {}
    copy_ = {**(d.get("copy") or {}), "languages": {**((d.get("copy") or {}).get("languages") or {}), **{k: v for k, v in langs.items() if k in ADS_LANGS}}, "image_brief": out.get("image_brief"), "reel_script": out.get("reel_script"), "storyboard": out.get("storyboard") or [],
             "lead_form_questions": out.get("lead_form_questions") or [], "whatsapp_draft": out.get("whatsapp_draft"), "compliance_notes": out.get("compliance_notes") or [], "generated_at": now_iso(), "generated_by": user.get("name", "")}
    return await _ad_apply_change(aid, user, {"copy": copy_, "property_snapshot": facts, "destination": {**d.get("destination", {}), "lead_form_questions": d.get("destination", {}).get("lead_form_questions") or out.get("lead_form_questions") or []}},
                                  "ai_copy", f"AI copy generated ({', '.join(p.languages)})", True)


class AdImageIn(BaseModel):
    prompt: Optional[str] = None
    size: Literal["1024x1024", "1024x1536", "1536x1024"] = "1024x1024"


ADS_IMAGE_MODEL = "gemini-2.5-flash-image"


async def _ads_image_job(aid: str, asset_id: str, prompt: str, user: dict, base_url: str):
    try:
        chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=f"ads-img-{asset_id}", system_message="You generate photorealistic-quality marketing illustrations. Output an image only.").with_model("gemini", ADS_IMAGE_MODEL).with_params(modalities=["image", "text"])
        _text, images = await asyncio.wait_for(chat.send_message_multimodal_response(UserMessage(text=prompt)), timeout=150)
        if not images:
            raise RuntimeError("Provider returned no image")
        data = base64.b64decode(images[0]["data"])
        ctype = images[0].get("mime_type") or "image/png"
        ext = ".jpg" if "jpeg" in ctype else ".png"
        result = await run_in_threadpool(_put_object, f"{_STORAGE_APP}/ads/{asset_id}{ext}", data, ctype)
        await db.listing_media.insert_one({"token": asset_id, "storage_path": result["path"], "content_type": ctype, "size": len(data), "uploaded_by": user["id"], "created_at": now_iso(), "kind": "ad_ai_image"})
        await db.ai_usage_log.insert_one({"agent": "ads", "user_id": user["id"], "user_name": user.get("name", ""), "model": ADS_IMAGE_MODEL, "tokens_est": 0, "cost_usd": ADS_IMAGE_COST_USD, "ok": True, "error": "", "meta": {"ad_id": aid, "kind": "image"}, "at": now_iso(), "date_ist": _ist_now().date().isoformat()})
        await db.ad_campaigns.update_one({"_id": ObjectId(aid), "assets.id": asset_id}, {"$set": {"assets.$.status": "ready", "assets.$.url": f"{base_url}/api/listings/media/{asset_id}", "assets.$.size": len(data), "assets.$.content_type": ctype, "assets.$.completed_at": now_iso()}, "$push": {"history": {"at": now_iso(), "by": user.get("name", ""), "action": "ai_image_ready", "details": f"AI image generated (${ADS_IMAGE_COST_USD})"}}})
    except Exception as e:  # noqa: BLE001
        err = str(e)[:300]
        await db.ai_usage_log.insert_one({"agent": "ads", "user_id": user["id"], "user_name": user.get("name", ""), "model": ADS_IMAGE_MODEL, "tokens_est": 0, "cost_usd": 0, "ok": False, "error": err, "meta": {"ad_id": aid, "kind": "image"}, "at": now_iso(), "date_ist": _ist_now().date().isoformat()})
        await db.ad_campaigns.update_one({"_id": ObjectId(aid), "assets.id": asset_id}, {"$set": {"assets.$.status": "failed", "assets.$.error": err, "assets.$.cost_usd": 0}, "$push": {"history": {"at": now_iso(), "by": user.get("name", ""), "action": "ai_image_failed", "details": err}}})


@api.post("/ads/drafts/{aid}/generate-image")
async def ads_generate_image(aid: str, p: AdImageIn, request: Request, user: dict = Depends(get_current_user)):
    """Starts an asynchronous AI image job; the asset appears with status 'generating' and flips to ready/failed."""
    await _ads_require(user, "draft")
    d = await _ad_load(aid)
    if not os.environ.get("EMERGENT_LLM_KEY"):
        raise HTTPException(503, "No image-generation provider is configured.")
    await _ai_guard("ads", user)
    if any(a.get("status") == "generating" for a in d.get("assets") or []):
        raise HTTPException(409, "An AI image is already being generated for this advertisement")
    brief = (d.get("copy") or {}).get("image_brief") or {}
    facts = d.get("property_snapshot") or {}
    prompt = p.prompt or f"Premium real-estate marketing illustration for a {facts.get('configuration') or ''} {facts.get('property_type') or 'property'} in {facts.get('location') or facts.get('city') or 'Maharashtra, India'}. {brief.get('concept') or ''} {brief.get('composition') or ''} Clean, aspirational, Indian urban context, no text, no logos, no readable signage, no people's faces."
    asset_id = _uuid.uuid4().hex
    asset = {"id": asset_id, "type": "ai_image", "url": "", "status": "generating", "label": "AI-generated illustrative image — not the actual property", "is_ai_generated": True, "is_actual_property_photo": False, "labelled": True,
             "prompt": prompt[:900], "cost_usd": ADS_IMAGE_COST_USD, "provider": f"Google {ADS_IMAGE_MODEL} (Nano Banana)", "created_at": now_iso(), "created_by": user.get("name", "")}
    out = await _ad_apply_change(aid, user, {"assets": [*(d.get("assets") or []), asset]}, "ai_image_requested", "AI image generation started", True)
    asyncio.create_task(_ads_image_job(aid, asset_id, prompt[:900], user, _public_base_url(request)))
    return out


@api.post("/ads/drafts/{aid}/assets")
async def ads_asset_upload(aid: str, request: Request, file: UploadFile = File(...), asset_type: str = Form("photo"), label: str = Form(""), is_actual_property_photo: bool = Form(True), user: dict = Depends(get_current_user)):
    await _ads_require(user, "draft")
    d = await _ad_load(aid)
    ctype = (file.content_type or "").lower()
    if asset_type not in ("photo", "logo", "video"):
        raise HTTPException(400, "asset_type must be photo, logo or video")
    types = ADS_VIDEO_TYPES if asset_type == "video" else ADS_IMG_TYPES
    if ctype not in types:
        raise HTTPException(400, "Only JPG/PNG/WEBP images or MP4/MOV videos are allowed")
    data = await file.read()
    if len(data) > (ADS_MAX_VIDEO if asset_type == "video" else ADS_MAX_IMG):
        raise HTTPException(400, "File too large (images ≤ 8 MB, videos ≤ 60 MB)")
    token = _uuid.uuid4().hex
    result = await run_in_threadpool(_put_object, f"{_STORAGE_APP}/ads/{token}{types[ctype]}", data, ctype)
    await db.listing_media.insert_one({"token": token, "storage_path": result["path"], "content_type": ctype, "size": len(data), "uploaded_by": user["id"], "created_at": now_iso(), "kind": f"ad_{asset_type}"})
    asset = {"id": token, "type": asset_type, "url": f"{_public_base_url(request)}/api/listings/media/{token}", "label": label or file.filename or asset_type, "is_ai_generated": False, "is_actual_property_photo": bool(is_actual_property_photo) and asset_type == "photo",
             "labelled": True, "size": len(data), "content_type": ctype, "created_at": now_iso(), "created_by": user.get("name", "")}
    return await _ad_apply_change(aid, user, {"assets": [*(d.get("assets") or []), asset]}, "asset_upload", f"{asset_type} uploaded: {asset['label']}", True)


@api.post("/ads/drafts/{aid}/assets/from-property")
async def ads_asset_from_property(aid: str, user: dict = Depends(get_current_user)):
    await _ads_require(user, "draft")
    d = await _ad_load(aid)
    have = {a.get("source_url") for a in d.get("assets") or []}
    new = [{"id": _uuid.uuid4().hex, "type": "photo", "url": u, "source_url": u, "label": f"Property photo {i + 1} (CRM record)", "is_ai_generated": False, "is_actual_property_photo": True, "labelled": True, "created_at": now_iso(), "created_by": user.get("name", "")}
           for i, u in enumerate((d.get("property_snapshot") or {}).get("photos") or []) if u and u not in have]
    if not new:
        raise HTTPException(400, "No new property photos to import")
    return await _ad_apply_change(aid, user, {"assets": [*(d.get("assets") or []), *new]}, "asset_import", f"{len(new)} CRM property photo(s) imported", True)


@api.delete("/ads/drafts/{aid}/assets/{asset_id}")
async def ads_asset_remove(aid: str, asset_id: str, user: dict = Depends(get_current_user)):
    await _ads_require(user, "draft")
    d = await _ad_load(aid)
    assets = [a for a in d.get("assets") or [] if a.get("id") != asset_id]
    if len(assets) == len(d.get("assets") or []):
        raise HTTPException(404, "Asset not found")
    return await _ad_apply_change(aid, user, {"assets": assets, "selected_asset_ids": [x for x in d.get("selected_asset_ids") or [] if x != asset_id]}, "asset_remove", asset_id, True)


# ---------- review & publish workflow ----------
class AdReviewIn(BaseModel):
    comment: Optional[str] = ""


def _ad_review_packet(d: dict, conn: dict) -> dict:
    """Exactly what the approver sees — approval is bound to this version."""
    lang = d.get("language") or "en"
    cp = ((d.get("copy") or {}).get("languages") or {}).get(lang) or {}
    assets = [a for a in d.get("assets") or [] if a.get("id") in (d.get("selected_asset_ids") or [])]
    b = d.get("budget") or {}
    sch = d.get("schedule") or {}
    days = None
    if sch.get("start") and sch.get("end"):
        try:
            days = max(1, (datetime.fromisoformat(sch["end"]) - datetime.fromisoformat(sch["start"])).days or 1)
        except ValueError:
            days = None
    est_total = (b.get("amount", 0) * days) if (b.get("type") == "daily" and days) else b.get("amount", 0) if b.get("type") == "lifetime" else None
    return {"version": d.get("version"), "kind": d.get("kind"), "name": d.get("name"), "language": lang, "copy": cp, "all_languages": list(((d.get("copy") or {}).get("languages") or {}).keys()), "assets": assets, "property": d.get("property_snapshot"),
            "identity": {"page_id": conn.get("page_id"), "page_name": conn.get("page_name"), "instagram": conn.get("ig_username") or conn.get("ig_user_id"), "ad_account_id": conn.get("ad_account_id"), "ad_account_name": conn.get("ad_account_name"), "currency": conn.get("currency")},
            "audience": d.get("audience"), "placements": d.get("placements"), "objective": d.get("objective"), "destination": d.get("destination"), "budget": b, "pending_budget": d.get("pending_budget"), "schedule": sch, "duration_days": days,
            "estimated_max_spend": est_total, "spending_note": "Daily budgets may be exceeded by up to 25% on individual days; Meta charges actual delivery up to the budget cap." if d.get("kind") == "paid_campaign" else "Organic post — no ad spend.",
            "mode": "LIVE" if (not conn.get("test_mode") and conn.get("live_publishing_enabled")) else "TEST (no publishing)", "compliance_warnings": _ads_compliance(doc_to_out(dict(d)))}


@api.get("/ads/drafts/{aid}/review-packet")
async def ads_review_packet(aid: str, user: dict = Depends(get_current_user)):
    await _ads_require(user, "draft", "review", "publish_post", "activate_campaign")
    return _ad_review_packet(await _ad_load(aid), await _ads_conn())


@api.post("/ads/drafts/{aid}/submit-review")
async def ads_submit_review(aid: str, p: AdReviewIn, user: dict = Depends(get_current_user)):
    await _ads_require(user, "draft")
    d = await _ad_load(aid)
    if d["status"] not in ("draft", "rejected", "paused"):
        raise HTTPException(409, f"Cannot submit for review from status '{d['status']}'")
    warns = _ads_compliance(doc_to_out(dict(d)))
    hard = [w for w in warns if "Budget is not set" in w or "No creative asset" in w or "Destination" in w or "Lifetime budget" in w] if d["kind"] == "paid_campaign" else [w for w in warns if "No creative asset" in w]
    hard += [w for w in warns if "only advertise available" in w]
    lang = d.get("language") or "en"
    if not (((d.get("copy") or {}).get("languages") or {}).get(lang) or {}).get("primary_text"):
        hard.append(f"No {ADS_LANGS[lang]} copy — generate or write the copy first.")
    if hard:
        raise HTTPException(400, {"message": "Fix before review", "issues": hard})
    await db.ad_campaigns.update_one({"_id": d["_id"]}, {"$set": {"status": "internal_review", "updated_at": now_iso()}, "$push": {"history": {"at": now_iso(), "by": user.get("name", ""), "action": "submitted_for_review", "details": p.comment or ""}}})
    await _ads_audit(user, "submit_review", "ad", aid, f"v{d.get('version')}")
    return _ad_out(await _ad_load(aid))


@api.post("/ads/drafts/{aid}/approve")
async def ads_approve(aid: str, p: AdReviewIn, user: dict = Depends(get_current_user)):
    await _ads_require(user, "review")
    d = await _ad_load(aid)
    if d["status"] not in ("internal_review", "paused", "active") and not d.get("pending_budget"):
        raise HTTPException(409, "Only advertisements in internal review (or with a pending budget change) can be approved")
    if d.get("pending_budget") and not (await _ads_perms(user)).get("change_budget"):
        raise HTTPException(403, "Approving a budget change needs the 'Change budgets' permission")
    conn = await _ads_conn()
    packet = _ad_review_packet(d, conn)
    approval = {"version": d.get("version"), "by": user["id"], "by_name": user.get("name", ""), "at": now_iso(), "comment": p.comment or "", "packet_hash": _hashlib.sha256(json.dumps(packet, sort_keys=True, default=str).encode()).hexdigest()[:16], "mode": packet["mode"]}
    sets = {"approval": approval, "updated_at": now_iso()}
    if d["status"] == "internal_review":
        sets["status"] = "approved"
    await db.ad_campaigns.update_one({"_id": d["_id"]}, {"$set": sets, "$push": {"history": {"at": now_iso(), "by": user.get("name", ""), "action": "approved", "details": f"v{d.get('version')} · {p.comment or ''}"}}})
    await _ads_audit(user, "approve", "ad", aid, f"v{d.get('version')} hash {approval['packet_hash']}")
    return _ad_out(await _ad_load(aid))


@api.post("/ads/drafts/{aid}/reject")
async def ads_reject(aid: str, p: AdReviewIn, user: dict = Depends(get_current_user)):
    await _ads_require(user, "review")
    d = await _ad_load(aid)
    if d["status"] not in ("internal_review", "approved"):
        raise HTTPException(409, "Only advertisements awaiting or holding internal approval can be rejected")
    await db.ad_campaigns.update_one({"_id": d["_id"]}, {"$set": {"status": "draft", "approval": None, "review_feedback": p.comment or "", "updated_at": now_iso()}, "$push": {"history": {"at": now_iso(), "by": user.get("name", ""), "action": "rejected_internal", "details": p.comment or ""}}})
    await _ads_audit(user, "reject_internal", "ad", aid, p.comment or "")
    return _ad_out(await _ad_load(aid))


def _ads_publish_payloads(d: dict, conn: dict) -> dict:
    lang = d.get("language") or "en"
    cp = ((d.get("copy") or {}).get("languages") or {}).get(lang) or {}
    assets = [a for a in d.get("assets") or [] if a.get("id") in (d.get("selected_asset_ids") or [])]
    img = next((a for a in assets if a["type"] in ("photo", "ai_image", "logo")), None)
    dest = d.get("destination") or {}
    link = dest.get("url") if dest.get("type") == "website" else (f"https://wa.me/91{dest.get('whatsapp_number')}" if dest.get("type") == "whatsapp" else (os.environ.get("FRONTEND_URL") or "https://propertyhubgroup.in"))
    if d["kind"] == "organic_post":
        return {"page_photo": {"path": f"{conn.get('page_id')}/photos", "data": {"url": (img or {}).get("url"), "caption": cp.get("facebook_caption") or cp.get("primary_text", ""), "published": "true"}},
                "ig_media": {"path": f"{conn.get('ig_user_id')}/media", "data": {"image_url": (img or {}).get("url"), "caption": cp.get("instagram_caption") or cp.get("primary_text", "")}}}
    b = d.get("pending_budget") or d.get("budget") or {}
    sch = d.get("schedule") or {}
    aud = d.get("audience") or {}
    targeting = {"geo_locations": {"countries": ["IN"], **({"cities": [{"name": c, "country": "IN"} for c in aud.get("cities") or []]} if aud.get("cities") else {})}, "age_min": 18, "age_max": 65}
    pos = {"facebook_positions": [p.replace("facebook_", "") for p in d.get("placements") or [] if p.startswith("facebook_")], "instagram_positions": [p.replace("instagram_", "") for p in d.get("placements") or [] if p.startswith("instagram_")]}
    targeting["publisher_platforms"] = [x for x in ("facebook", "instagram") if pos[f"{x}_positions"]]
    targeting.update({k: v for k, v in pos.items() if v})
    adset = {"name": f"{d['name']} — ad set", "billing_event": "IMPRESSIONS", "optimization_goal": "LEAD_GENERATION" if d.get("objective") == "OUTCOME_LEADS" else "LINK_CLICKS", "targeting": json.dumps(targeting), "status": "PAUSED", "promoted_object": json.dumps({"page_id": conn.get("page_id")})}
    if b.get("type") == "daily":
        adset["daily_budget"] = str(b.get("amount_minor", 0))
    else:
        adset["lifetime_budget"] = str(b.get("amount_minor", 0))
    if sch.get("start"):
        adset["start_time"] = datetime.fromisoformat(sch["start"]).replace(tzinfo=IST).isoformat()
    if sch.get("end"):
        adset["end_time"] = datetime.fromisoformat(sch["end"]).replace(tzinfo=IST).isoformat()
    if dest.get("type") == "whatsapp":
        adset["destination_type"] = "WHATSAPP"
    elif dest.get("type") == "website":
        adset["destination_type"] = "WEBSITE"
    else:
        adset["destination_type"] = "ON_AD"
    story = {"page_id": conn.get("page_id"), "link_data": {"link": link, "message": cp.get("primary_text", ""), "name": cp.get("headline", ""), "description": cp.get("description", ""), "call_to_action": {"type": cp.get("cta") or "LEARN_MORE", "value": ({"lead_gen_form_id": dest.get("form_id")} if dest.get("type") == "lead_form" and dest.get("form_id") else {"link": link})}}}
    if img:
        story["link_data"]["picture"] = img.get("url")
    if conn.get("ig_user_id"):
        story["instagram_actor_id"] = conn["ig_user_id"]
    return {"campaign": {"path": f"act_{conn.get('ad_account_id')}/campaigns", "data": {"name": d["name"], "objective": d.get("objective") or "OUTCOME_LEADS", "special_ad_categories": json.dumps(["HOUSING"]), "special_ad_category_country": json.dumps(["IN"]), "status": "PAUSED"}},
            "adset": {"path": f"act_{conn.get('ad_account_id')}/adsets", "data": adset}, "creative": {"path": f"act_{conn.get('ad_account_id')}/adcreatives", "data": {"name": f"{d['name']} — creative", "object_story_spec": json.dumps(story)}},
            "ad": {"path": f"act_{conn.get('ad_account_id')}/ads", "data": {"name": f"{d['name']} — ad", "status": "PAUSED"}}}


class AdPublishIn(BaseModel):
    confirm: bool = False
    idempotency_key: str


@api.post("/ads/drafts/{aid}/publish")
async def ads_publish(aid: str, p: AdPublishIn, user: dict = Depends(get_current_user)):
    d = await _ad_load(aid)
    perms = await _ads_require(user, "publish_post" if d["kind"] == "organic_post" else "activate_campaign")
    if d["kind"] == "organic_post" and not perms.get("publish_post"):
        raise HTTPException(403, "You need the 'Publish organic posts' permission")
    if d["kind"] == "paid_campaign" and not perms.get("activate_campaign"):
        raise HTTPException(403, "You need the 'Activate / pause paid campaigns' permission")
    if not p.confirm:
        raise HTTPException(400, "Explicit confirmation is required to publish")
    appr = d.get("approval") or {}
    if not appr or appr.get("version") != d.get("version"):
        raise HTTPException(409, "No valid approval for the current version. Changes after approval require a new review and approval.")
    if d["status"] not in ("approved", "paused", "active") or (d["status"] in ("paused", "active") and not d.get("pending_budget")):
        raise HTTPException(409, f"Cannot publish from status '{d['status']}'")
    prior = await db.ads_idempotency.find_one({"key": p.idempotency_key})
    if prior and (prior.get("ad_id") != aid or prior.get("version") != d.get("version")):
        raise HTTPException(409, "This idempotency key was already used for a different advertisement or version — generate a new key.")
    if prior:
        return {**_ad_out(await _ad_load(aid)), "idempotent_replay": True, "result": prior.get("result")}
    conn, env = await _ads_conn(), _meta_env()
    payloads = _ads_publish_payloads(d, conn)
    live = bool(env["token"]) and not conn["test_mode"] and conn["live_publishing_enabled"]
    if not live:
        result = {"mode": "test", "published": False, "message": "Test mode — nothing was sent to Meta. This is the exact request that would be sent once live publishing is enabled by the Super Admin.", "would_send": {k: {"path": v["path"], "data": {kk: (vv if kk != "targeting" and kk != "object_story_spec" else json.loads(vv)) for kk, vv in v["data"].items()}} for k, v in payloads.items()}}
        await db.ads_idempotency.insert_one({"key": p.idempotency_key, "ad_id": aid, "version": d.get("version"), "result": {"mode": "test"}, "at": now_iso()})
        await db.ad_campaigns.update_one({"_id": d["_id"]}, {"$set": {"last_dry_run": {"at": now_iso(), "by": user.get("name", ""), "version": d.get("version")}, "updated_at": now_iso()}, "$push": {"history": {"at": now_iso(), "by": user.get("name", ""), "action": "dry_run", "details": "Test mode — publish simulated, nothing sent to Meta"}}})
        await _ads_audit(user, "publish_dry_run", "ad", aid, f"v{d.get('version')}")
        return {**_ad_out(await _ad_load(aid)), "result": result}
    caps = {c["key"]: c for c in _ads_capabilities(conn, env)}
    need = "page_post" if d["kind"] == "organic_post" else "paid_ads"
    if not caps[need]["supported"]:
        raise HTTPException(409, f"Meta capability unavailable: {caps[need]['reason']}")
    await db.ads_idempotency.insert_one({"key": p.idempotency_key, "ad_id": aid, "version": d.get("version"), "result": {"pending": True}, "at": now_iso()})
    try:
        if d["kind"] == "organic_post":
            res: dict = {"mode": "live", "published": True}
            page_tok = env["token"]
            pg = await _meta_graph("GET", conn["page_id"], params={"fields": "access_token"}, user=user)
            page_tok = pg.get("access_token") or page_tok
            post = await _meta_graph("POST", payloads["page_photo"]["path"], data=payloads["page_photo"]["data"], user=user, token=page_tok, idem=p.idempotency_key)
            res["facebook_post_id"] = post.get("post_id") or post.get("id")
            if conn.get("ig_user_id") and caps["ig_post"]["supported"] and any(x.startswith("instagram") for x in d.get("placements") or []):
                cont = await _meta_graph("POST", payloads["ig_media"]["path"], data=payloads["ig_media"]["data"], user=user, idem=p.idempotency_key)
                pub = await _meta_graph("POST", f"{conn['ig_user_id']}/media_publish", data={"creation_id": cont["id"]}, user=user, idem=p.idempotency_key)
                res["instagram_media_id"] = pub.get("id")
            sets = {"status": "active", "meta": {**d.get("meta", {}), **res, "published_at": now_iso()}, "updated_at": now_iso()}
        else:
            meta = dict(d.get("meta") or {})
            if meta.get("campaign_id") and d.get("pending_budget"):
                b = d["pending_budget"]
                await _meta_graph("POST", meta["adset_id"], data={("daily_budget" if b["type"] == "daily" else "lifetime_budget"): str(b["amount_minor"])}, user=user, idem=p.idempotency_key)
                res = {"mode": "live", "budget_applied": b}
                sets = {"budget": b, "pending_budget": None, "meta": meta, "updated_at": now_iso()}
            else:
                camp = await _meta_graph("POST", payloads["campaign"]["path"], data=payloads["campaign"]["data"], user=user, idem=p.idempotency_key)
                meta["campaign_id"] = camp["id"]
                adset = await _meta_graph("POST", payloads["adset"]["path"], data={**payloads["adset"]["data"], "campaign_id": camp["id"]}, user=user, idem=p.idempotency_key)
                meta["adset_id"] = adset["id"]
                cr = await _meta_graph("POST", payloads["creative"]["path"], data=payloads["creative"]["data"], user=user, idem=p.idempotency_key)
                meta["creative_id"] = cr["id"]
                ad = await _meta_graph("POST", payloads["ad"]["path"], data={**payloads["ad"]["data"], "adset_id": adset["id"], "creative": json.dumps({"creative_id": cr["id"]})}, user=user, idem=p.idempotency_key)
                meta["ad_id"] = ad["id"]
                await _meta_graph("POST", camp["id"], data={"status": "ACTIVE"}, user=user, idem=p.idempotency_key)
                await _meta_graph("POST", adset["id"], data={"status": "ACTIVE"}, user=user, idem=p.idempotency_key)
                await _meta_graph("POST", ad["id"], data={"status": "ACTIVE"}, user=user, idem=p.idempotency_key)
                res = {"mode": "live", **meta}
                sets = {"status": "in_review", "meta": {**meta, "submitted_at": now_iso()}, "updated_at": now_iso()}
        await db.ad_campaigns.update_one({"_id": d["_id"]}, {"$set": sets, "$push": {"history": {"at": now_iso(), "by": user.get("name", ""), "action": "published", "details": json.dumps(res, default=str)[:300]}}})
        await db.ads_idempotency.update_one({"key": p.idempotency_key}, {"$set": {"result": res}})
        await _ads_audit(user, "publish", "ad", aid, json.dumps(res, default=str)[:400])
        return {**_ad_out(await _ad_load(aid)), "result": res}
    except HTTPException as e:
        msg = e.detail.get("message") if isinstance(e.detail, dict) else str(e.detail)
        await db.ad_campaigns.update_one({"_id": d["_id"]}, {"$set": {"status": "failed", "last_error": msg, "updated_at": now_iso()}, "$push": {"history": {"at": now_iso(), "by": user.get("name", ""), "action": "publish_failed", "details": msg}}})
        await db.ads_idempotency.delete_one({"key": p.idempotency_key})
        await _ads_audit(user, "publish_failed", "ad", aid, msg)
        raise


class AdStateIn(BaseModel):
    action: Literal["pause", "resume", "complete"]
    idempotency_key: str


@api.post("/ads/drafts/{aid}/state")
async def ads_state(aid: str, p: AdStateIn, user: dict = Depends(get_current_user)):
    await _ads_require(user, "activate_campaign")
    d = await _ad_load(aid)
    if d["kind"] != "paid_campaign" or not d.get("meta", {}).get("campaign_id"):
        raise HTTPException(409, "Only live paid campaigns can be paused or resumed")
    prior = await db.ads_idempotency.find_one({"key": p.idempotency_key})
    if prior and prior.get("ad_id") != aid:
        raise HTTPException(409, "This idempotency key was already used for a different advertisement — generate a new key.")
    if prior:
        return {**_ad_out(d), "idempotent_replay": True}
    target = {"pause": ("PAUSED", "paused"), "resume": ("ACTIVE", "active"), "complete": ("PAUSED", "completed")}[p.action]
    if p.action == "resume" and not _ad_out(d)["approval_valid"]:
        raise HTTPException(409, "Resume requires a valid approval for the current version")
    await _meta_graph("POST", d["meta"]["campaign_id"], data={"status": target[0]}, user=user, idem=p.idempotency_key)
    await db.ads_idempotency.insert_one({"key": p.idempotency_key, "ad_id": aid, "result": {"action": p.action}, "at": now_iso()})
    await db.ad_campaigns.update_one({"_id": d["_id"]}, {"$set": {"status": target[1], "updated_at": now_iso()}, "$push": {"history": {"at": now_iso(), "by": user.get("name", ""), "action": p.action, "details": ""}}})
    await _ads_audit(user, p.action, "ad", aid, "")
    return _ad_out(await _ad_load(aid))


# ---------- performance (provider-reported) + CRM-linked outcomes ----------
def _ads_parse_insights(row: dict) -> dict:
    leads = 0
    for a in row.get("actions") or []:
        if a.get("action_type") in ("lead", "onsite_conversion.lead_grouped", "leadgen_grouped", "onsite_web_lead"):
            leads += int(float(a.get("value") or 0))
    spend = float(row.get("spend") or 0)
    return {"spend": spend, "impressions": int(row.get("impressions") or 0), "reach": int(row.get("reach") or 0), "clicks": int(row.get("clicks") or 0), "leads": leads, "cost_per_lead": round(spend / leads, 2) if leads else None, "date_start": row.get("date_start"), "date_stop": row.get("date_stop")}


@api.post("/ads/drafts/{aid}/sync")
async def ads_sync(aid: str, user: dict = Depends(get_current_user)):
    await _ads_require(user, "view_performance", "activate_campaign")
    d = await _ad_load(aid)
    conn, env = await _ads_conn(), _meta_env()
    meta = d.get("meta") or {}
    if not meta.get("campaign_id") and not meta.get("facebook_post_id"):
        raise HTTPException(409, "Not published to Meta yet — no provider data to sync")
    if not env["token"]:
        raise HTTPException(503, "Meta token not configured")
    sets: dict = {"synced_at": now_iso()}
    if meta.get("campaign_id"):
        st = await _meta_graph("GET", meta["campaign_id"], params={"fields": "status,effective_status,issues_info"}, user=user)
        ad = await _meta_graph("GET", meta["ad_id"], params={"fields": "effective_status,ad_review_feedback,issues_info"}, user=user) if meta.get("ad_id") else {}
        eff = (ad.get("effective_status") or st.get("effective_status") or "").upper()
        mapped = {"ACTIVE": "active", "PAUSED": "paused", "CAMPAIGN_PAUSED": "paused", "ADSET_PAUSED": "paused", "PENDING_REVIEW": "in_review", "IN_PROCESS": "in_review", "DISAPPROVED": "rejected", "WITH_ISSUES": "rejected", "ARCHIVED": "completed", "DELETED": "completed", "COMPLETED": "completed"}.get(eff)
        if mapped:
            sets["status"] = mapped
        sets["meta"] = {**meta, "effective_status": eff, "review_feedback": ad.get("ad_review_feedback"), "issues": ad.get("issues_info") or st.get("issues_info")}
        sch = d.get("schedule") or {}
        since = (sch.get("start") or d.get("created_at") or now_iso())[:10]
        until = _ist_now().date().isoformat()
        ins = await _meta_graph("GET", f"{meta['campaign_id']}/insights", params={"fields": "spend,impressions,reach,clicks,actions,date_start,date_stop", "time_range": json.dumps({"since": since, "until": until})}, user=user)
        rows = ins.get("data") or []
        sets["insights"] = {**(_ads_parse_insights(rows[0]) if rows else {"spend": 0, "impressions": 0, "reach": 0, "clicks": 0, "leads": 0, "cost_per_lead": None}), "currency": conn["currency"], "range": {"since": since, "until": until}, "synced_at": now_iso(), "source": "meta_insights"}
    else:
        sets["insights"] = {**(d.get("insights") or {}), "note": "Organic post — ad insights not applicable", "synced_at": now_iso(), "source": "meta"}
    await db.ad_campaigns.update_one({"_id": d["_id"]}, {"$set": sets})
    await _ads_audit(user, "sync", "ad", aid, sets.get("status", ""))
    return _ad_out(await _ad_load(aid))


@api.get("/ads/performance")
async def ads_performance(user: dict = Depends(get_current_user)):
    await _ads_require(user, "view_performance")
    conn = await _ads_conn()
    docs = await db.ad_campaigns.find({"kind": "paid_campaign"}).sort("updated_at", -1).limit(200).to_list(200)
    out = []
    tot = {"spend": 0.0, "impressions": 0, "reach": 0, "clicks": 0, "leads_meta": 0, "leads_crm": 0, "site_visits": 0, "bookings": 0}
    booked = {"booking", "booked", "sale_agreement", "loan_documentation", "loan_sanction", "loan_disbursement", "key_handover"}
    for d in docs:
        lead_ids = [l["_id"] for l in await db.leads.find({"meta_ad.campaign_ref": str(d["_id"]), "deleted_at": {"$exists": False}}, {"_id": 1, "stage": 1}).to_list(2000)]
        leads = await db.leads.find({"_id": {"$in": lead_ids}}, {"stage": 1}).to_list(2000)
        sv = await db.site_visits.count_documents({"lead_id": {"$in": [str(x) for x in lead_ids]}}) if lead_ids else 0
        bk = sum(1 for l in leads if l.get("stage") in booked)
        ins = d.get("insights") or {}
        row = {"id": str(d["_id"]), "name": d.get("name"), "status": d.get("status"), "property": (d.get("property_snapshot") or {}).get("title"), "budget": d.get("budget"), "meta_reported": ins if ins.get("source") else None, "crm_linked": {"leads": len(lead_ids), "site_visits": sv, "bookings": bk},
               "synced_at": ins.get("synced_at"), "issues": (d.get("meta") or {}).get("issues"), "review_feedback": (d.get("meta") or {}).get("review_feedback"), "last_error": d.get("last_error")}
        out.append(row)
        for k in ("spend", "impressions", "reach", "clicks"):
            tot[k] += ins.get(k) or 0
        tot["leads_meta"] += ins.get("leads") or 0
        tot["leads_crm"] += len(lead_ids)
        tot["site_visits"] += sv
        tot["bookings"] += bk
    tot["spend"] = round(tot["spend"], 2)
    tot["cost_per_lead_meta"] = round(tot["spend"] / tot["leads_meta"], 2) if tot["leads_meta"] else None
    return {"items": out, "totals": tot, "currency": conn["currency"], "test_mode": conn["test_mode"], "generated_at_ist": _ist_now().strftime("%Y-%m-%d %H:%M IST"), "note": "Meta-reported figures come from Meta Insights at the last sync; CRM-linked figures are counted from leads attributed to each campaign in this CRM."}


class AdRecommendIn(BaseModel):
    ad_id: Optional[str] = None


@api.post("/ads/recommendations")
async def ads_recommendations(p: AdRecommendIn, user: dict = Depends(get_current_user)):
    await _ads_require(user, "view_performance")
    perf = await ads_performance(user)
    items = [i for i in perf["items"] if not p.ad_id or i["id"] == p.ad_id]
    if not items:
        raise HTTPException(404, "No campaigns to analyse")
    system = ("You are the Advertising Agent of a real-estate CRM. Using ONLY the campaign metrics provided (Meta-reported spend/impressions/reach/clicks/leads and CRM-linked leads/site visits/bookings), recommend concrete actions per campaign: copy changes, budget changes (with amount), pause/continue. "
              "If a campaign has no Meta-reported data say so and do not estimate. Never promise results. Every recommendation is a suggestion that requires human approval. JSON: {recommendations: [{campaign_id, campaign, action: 'change_copy'|'change_budget'|'pause'|'continue', reason, proposed_change}], summary}")
    out = await _ai_complete("ads", system, json.dumps({"campaigns": items, "totals": perf["totals"], "currency": perf["currency"]}, default=str), user, meta={"kind": "recommendations"})
    return {**out, "requires_approval": True, "generated_at_ist": perf["generated_at_ist"]}


# ---------- Meta leadgen → CRM leads ----------
async def _meta_lead_ingest(value: dict, platform: str = "facebook", details: Optional[dict] = None, signature_ok: bool = False) -> dict:
    """Idempotent: one CRM action per leadgen_id. Dedupe by phone using CRM rules; respect campaign assignment."""
    leadgen_id = str(value.get("leadgen_id") or value.get("id") or "")
    if not leadgen_id:
        return {"ok": False, "reason": "no leadgen_id"}
    if await db.meta_lead_events.find_one({"leadgen_id": leadgen_id}):
        return {"ok": True, "duplicate_event": True, "leadgen_id": leadgen_id}
    await db.meta_lead_events.insert_one({"leadgen_id": leadgen_id, "page_id": value.get("page_id"), "form_id": value.get("form_id"), "ad_id": value.get("ad_id"), "adgroup_id": value.get("adgroup_id"), "created_time": value.get("created_time"), "platform": platform, "signature_ok": signature_ok, "received_at": now_iso(), "status": "received"})
    env = _meta_env()
    if details is None and env["token"]:
        try:
            details = await _meta_graph("GET", leadgen_id, params={"fields": "id,created_time,ad_id,adset_id,campaign_id,form_id,field_data,custom_disclaimer_responses,platform"})
        except HTTPException as e:
            msg = e.detail.get("message") if isinstance(e.detail, dict) else str(e.detail)
            await db.meta_lead_events.update_one({"leadgen_id": leadgen_id}, {"$set": {"status": "retrieval_failed", "error": msg}})
            return {"ok": False, "leadgen_id": leadgen_id, "reason": msg}
    if details is None:
        await db.meta_lead_events.update_one({"leadgen_id": leadgen_id}, {"$set": {"status": "pending_retrieval", "error": "Meta token not configured — lead details not retrieved"}})
        return {"ok": False, "leadgen_id": leadgen_id, "reason": "token not configured"}
    flat = {}
    for f in details.get("field_data") or []:
        vals = f.get("values") or []
        flat[(f.get("name") or "").lower()] = vals[0] if vals else ""
    name = flat.get("full_name") or flat.get("full name") or flat.get("name") or f"{flat.get('first_name', '')} {flat.get('last_name', '')}".strip() or "Meta Lead"
    phone_raw = flat.get("phone_number") or flat.get("phone") or flat.get("mobile") or flat.get("whatsapp_number") or ""
    email = flat.get("email") or None
    try:
        phone = _normalize_mobile(phone_raw, True)
    except ValueError:
        phone = ""
    ad_id = str(details.get("ad_id") or value.get("ad_id") or "")
    camp = await db.ad_campaigns.find_one({"$or": [{"meta.ad_id": ad_id}, {"meta.campaign_id": str(details.get("campaign_id") or "")}]}) if ad_id or details.get("campaign_id") else None
    conn = await _ads_conn()
    consent = {"disclaimer_responses": details.get("custom_disclaimer_responses") or [], "consent_given": any((r.get("is_checked") in (True, "1", 1)) for r in (details.get("custom_disclaimer_responses") or []) if isinstance(r, dict))}
    meta_ad = {"leadgen_id": leadgen_id, "ad_id": ad_id, "adset_id": str(details.get("adset_id") or value.get("adgroup_id") or ""), "campaign_id": str(details.get("campaign_id") or ""), "form_id": str(details.get("form_id") or value.get("form_id") or ""), "page_id": str(value.get("page_id") or ""),
               "platform": details.get("platform") or platform, "campaign_ref": str(camp["_id"]) if camp else "", "campaign_name": (camp or {}).get("name", ""), "property_id": (camp or {}).get("property_id", ""), "property_title": ((camp or {}).get("property_snapshot") or {}).get("title", ""), "consent": consent, "answers": flat, "received_at": now_iso()}
    inquiry = " · ".join(f"{k}: {v}" for k, v in flat.items() if k not in ("full_name", "phone_number", "email", "first_name", "last_name") and v)[:800]
    existing = await db.leads.find_one({"phone": phone, "deleted_at": {"$exists": False}}) if phone else None
    sys_user = {"id": "system", "name": "Meta Ads Agent"}
    if existing:
        await db.leads.update_one({"_id": existing["_id"]}, {"$push": {"meta_ad_history": meta_ad}, "$set": {"updated_at": now_iso(), "last_meta_inquiry_at": now_iso()}})
        await _log_timeline(str(existing["_id"]), "comm", f"New {platform.title()} ad enquiry (existing lead)", f"Campaign: {meta_ad['campaign_name'] or ad_id or '—'} · {inquiry or 'no extra answers'}", sys_user)
        await db.meta_lead_events.update_one({"leadgen_id": leadgen_id}, {"$set": {"status": "attached_existing", "lead_id": str(existing["_id"])}})
        asyncio.create_task(_lead_ai_auto(str(existing["_id"])))
        await _lead_alert_create({**existing, "_id": existing["_id"]}, platform, meta_ad, repeat=True)
        return {"ok": True, "leadgen_id": leadgen_id, "lead_id": str(existing["_id"]), "attached_existing": True}
    assignee = (camp or {}).get("lead_assignee_id") or ""
    doc = {"name": str(name).strip()[:120], "email": email, "phone": phone, "source": "instagram" if (details.get("platform") or platform) == "instagram" else "facebook", "property_id": (camp or {}).get("property_id") or None, "interest": meta_ad["property_title"] or (camp or {}).get("name", "") or "Meta ad lead",
           "stage": "new", "temperature": "warm", "notes": f"[Meta {platform} lead form] {inquiry}".strip(), "city": flat.get("city", ""), "meta_ad": meta_ad, "external_id": leadgen_id, "created_at": now_iso(), "created_by": "system", "created_by_name": "Meta Ads Agent", "reassignment_history": [], "lead_code": await _next_lead_code()}
    if not phone:
        doc["notes"] += f" · phone (unverified): {phone_raw}"
    if assignee:
        try:
            doc.update(await _assignment_fields({"id": assignee, "name": "Meta Ads Agent"}, assignee))
            doc["assignment_type"] = "campaign"
        except Exception as e:  # noqa: BLE001
            logging.warning("meta lead assignment skipped: %s", e)
    else:
        doc = await _apply_routing(doc, "meta", "Meta Ads Agent")
        if not doc.get("assigned_to") and (conn.get("lead_rules") or {}).get("default_assignee_id"):
            try:
                doc.update(await _assignment_fields({"id": conn["lead_rules"]["default_assignee_id"], "name": "Meta Ads Agent"}, conn["lead_rules"]["default_assignee_id"]))
                doc["assignment_type"] = "fallback"
            except Exception as e:  # noqa: BLE001
                logging.warning("meta default assignee skipped: %s", e)
    res = await db.leads.insert_one(doc)
    lid = str(res.inserted_id)
    if doc.get("assigned_to"):
        await _log_timeline(lid, "transfer", f"Auto-assigned to {doc.get('assigned_to_name', '')}", {"round_robin": "Round robin · on-duty staff", "fallback": "Fallback assignee (nobody on duty)", "campaign": "Campaign assignee"}.get(doc.get("assignment_type"), ""), sys_user)
    await _log_timeline(lid, "created", f"Lead created from {platform.title()} ad ({doc['lead_code']})", f"Campaign: {meta_ad['campaign_name'] or ad_id or '—'} · Form {meta_ad['form_id'] or '—'} · Consent: {'yes' if consent['consent_given'] else 'not supplied'}", sys_user)
    await db.meta_lead_events.update_one({"leadgen_id": leadgen_id}, {"$set": {"status": "lead_created", "lead_id": lid}})
    await db.settings.update_one({"_id": "meta_ads"}, {"$set": {"webhook_last_event_at": now_iso()}}, upsert=True)
    asyncio.create_task(_lead_ai_auto(lid))
    await _lead_alert_create({**doc, "_id": res.inserted_id}, platform, meta_ad)
    return {"ok": True, "leadgen_id": leadgen_id, "lead_id": lid, "created": True, "auto_contact": bool((conn.get("lead_rules") or {}).get("auto_contact")) and (consent["consent_given"] or not (conn.get("lead_rules") or {}).get("require_consent_for_auto_contact", True))}


# ---------- WEB PUSH (lead alerts on installed phones, even when the CRM is closed) ----------
class PushSubIn(BaseModel):
    endpoint: str
    keys: dict
    user_agent: Optional[str] = ""


@api.get("/push/vapid-public-key")
async def push_public_key(user: dict = Depends(get_current_user)):
    key = os.environ.get("VAPID_PUBLIC_KEY", "")
    return {"public_key": key, "enabled": bool(key and os.environ.get("VAPID_PRIVATE_KEY"))}


@api.post("/push/subscribe")
async def push_subscribe(p: PushSubIn, user: dict = Depends(get_current_user)):
    if not p.endpoint.startswith("https://") or not p.keys.get("p256dh") or not p.keys.get("auth"):
        raise HTTPException(400, "Invalid push subscription")
    await db.push_subscriptions.update_one({"endpoint": p.endpoint}, {"$set": {"user_id": user["id"], "user_name": user.get("name", ""), "role": user["role"], "keys": {"p256dh": p.keys["p256dh"], "auth": p.keys["auth"]}, "user_agent": (p.user_agent or "")[:200], "updated_at": now_iso()}, "$setOnInsert": {"created_at": now_iso()}}, upsert=True)
    return {"ok": True, "devices": await db.push_subscriptions.count_documents({"user_id": user["id"]})}


@api.delete("/push/subscribe")
async def push_unsubscribe(endpoint: str, user: dict = Depends(get_current_user)):
    await db.push_subscriptions.delete_one({"endpoint": endpoint, "user_id": user["id"]})
    return {"ok": True}


PUSH_MANAGER_ROLES = ("super_admin", "admin", "senior_manager", "manager", "team_leader")


class QuietHoursIn(BaseModel):
    enabled: bool = False
    start: str = "22:00"
    end: str = "07:00"

    @field_validator("start", "end")
    @classmethod
    def _hhmm(cls, v):
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v or ""):
            raise ValueError("Use HH:MM (24h)")
        return v


def _quiet_hours_of(u: dict) -> dict:
    q = (u or {}).get("quiet_hours") or {}
    return {"enabled": bool(q.get("enabled")), "start": q.get("start") or "22:00", "end": q.get("end") or "07:00"}


def _in_quiet_hours(q: dict, hhmm: str) -> bool:
    if not q.get("enabled"):
        return False
    s, e = q["start"], q["end"]
    return (s <= hhmm < e) if s <= e else (hhmm >= s or hhmm < e)


@api.get("/push/status")
async def push_status(endpoint: Optional[str] = None, user: dict = Depends(get_current_user)):
    me = await db.users.find_one({"_id": ObjectId(user["id"])}, {"quiet_hours": 1})
    return {"this_device": bool(endpoint and await db.push_subscriptions.find_one({"endpoint": endpoint, "user_id": user["id"]})), "devices": await db.push_subscriptions.count_documents({"user_id": user["id"]}),
            "quiet_hours": _quiet_hours_of(me), "escalations_always": user["role"] in PUSH_MANAGER_ROLES}


@api.put("/push/quiet-hours")
async def push_quiet_hours_put(p: QuietHoursIn, user: dict = Depends(get_current_user)):
    """Per-user night silence for phone alerts. Managers/admins still get escalation pushes inside quiet hours."""
    await db.users.update_one({"_id": ObjectId(user["id"])}, {"$set": {"quiet_hours": p.model_dump()}})
    return {"quiet_hours": p.model_dump(), "escalations_always": user["role"] in PUSH_MANAGER_ROLES}


def _webpush_send(sub: dict, payload: dict) -> Optional[int]:
    from pywebpush import webpush, WebPushException
    try:
        webpush(subscription_info={"endpoint": sub["endpoint"], "keys": sub["keys"]}, data=json.dumps(payload), vapid_private_key=os.environ["VAPID_PRIVATE_KEY"], vapid_claims={"sub": os.environ.get("VAPID_SUBJECT", "mailto:info.propertyhubgroup@gmail.com")}, ttl=600)
        return 201
    except WebPushException as e:
        return getattr(e.response, "status_code", None) or 500


def _device_label(ua: str) -> str:
    ua = ua or ""
    os_ = "iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else "Android" if "Android" in ua else "Windows" if "Windows" in ua else "Mac" if "Macintosh" in ua else "Linux" if "Linux" in ua else "Device"
    br = "Edge" if "Edg/" in ua else "Samsung Internet" if "SamsungBrowser" in ua else "Chrome" if "Chrome/" in ua else "Firefox" if "Firefox/" in ua else "Safari" if "Safari/" in ua else ""
    return f"{os_} · {br}".strip(" ·")


PUSH_STATUS_REASON = {"delivered": "Delivered to phone", "quiet_hours": "Silenced by staff quiet hours", "no_device": "No phone has alerts turned on", "expired": "Phone registration expired · removed", "failed": "Push service rejected the message"}


async def _push_to_users(user_ids: List[str], payload: dict, ctx: Optional[dict] = None, delivered_to: Optional[set] = None) -> int:
    ids = [u for u in set(user_ids) if u]
    if not ids or not os.environ.get("VAPID_PRIVATE_KEY"):
        return 0
    subs = await db.push_subscriptions.find({"user_id": {"$in": ids}}).to_list(500)
    now = _ist_now()
    hhmm = now.strftime("%H:%M")
    users = {str(u["_id"]): u for u in await db.users.find({"_id": {"$in": [o for o in map(_oid_or_none, ids) if o]}}, {"quiet_hours": 1, "role": 1, "name": 1}).to_list(600)}
    sent, logs = 0, []
    base = {**(ctx or {}), "at": now_iso(), "date_ist": now.date().isoformat(), "kind": payload.get("kind", "")}

    def _log(uid: str, status: str, device: str = "", code: Optional[int] = None):
        u = users.get(uid) or {}
        logs.append({**base, "user_id": uid, "user_name": u.get("name", ""), "role": u.get("role", ""), "device": device, "status": status, "reason": PUSH_STATUS_REASON[status] + (f" (HTTP {code})" if status == "failed" and code else ""), "code": code})

    for uid in ids:
        if not any(sub["user_id"] == uid for sub in subs):
            _log(uid, "no_device")
    for sub in subs:
        u = users.get(sub["user_id"]) or {}
        dev = _device_label(sub.get("user_agent", ""))
        if _in_quiet_hours(_quiet_hours_of(u), hhmm) and not (payload.get("kind") in ("escalation", "undelivered_warning") and u.get("role") in PUSH_MANAGER_ROLES):
            _log(sub["user_id"], "quiet_hours", dev)
            continue
        code = await run_in_threadpool(_webpush_send, sub, payload)
        if code in (404, 410):
            await db.push_subscriptions.delete_one({"_id": sub["_id"]})
            _log(sub["user_id"], "expired", dev, code)
        elif code == 201:
            sent += 1
            if delivered_to is not None:
                delivered_to.add(sub["user_id"])
            _log(sub["user_id"], "delivered", dev, code)
        else:
            _log(sub["user_id"], "failed", dev, code)
    if logs and ctx:
        await db.push_delivery_log.insert_many(logs)
    return sent


PUSH_LOG_STATUSES = ["delivered", "quiet_hours", "no_device", "expired", "failed"]


async def _push_delivery_by_staff(d_from: str, d_to: str) -> List[dict]:
    """Per-staff counts of phone-alert outcomes in an IST date range (used by the daily log and the weekly Excel)."""
    rows = await db.push_delivery_log.aggregate([{"$match": {"date_ist": {"$gte": d_from, "$lte": d_to}}}, {"$group": {"_id": {"u": "$user_id", "s": "$status"}, "n": {"$sum": 1}, "name": {"$last": "$user_name"}, "role": {"$last": "$role"}}}]).to_list(5000)
    out: dict = {}
    for r_ in rows:
        g = out.setdefault(r_["_id"]["u"], {"staff_id": r_["_id"]["u"], "staff_name": r_["name"] or "", "role": r_["role"] or "", **{k: 0 for k in PUSH_LOG_STATUSES}, "total": 0})
        g[r_["_id"]["s"]] = g.get(r_["_id"]["s"], 0) + r_["n"]
        g["total"] += r_["n"]
    return sorted(out.values(), key=lambda g: (-g["quiet_hours"], -g["no_device"], -g["failed"], g["staff_name"]))


@api.get("/push/delivery-log")
async def push_delivery_log(date: Optional[str] = None, date_to: Optional[str] = None, user: dict = Depends(require_role("super_admin", "admin"))):
    """Admin daily report: for each lead alert, which staff phones got the push, were silenced, had no device, or failed — and why."""
    d_from = date or _ist_now().date().isoformat()
    d_to = date_to or d_from
    docs = await db.push_delivery_log.find({"date_ist": {"$gte": d_from, "$lte": d_to}}).sort("at", -1).limit(5000).to_list(5000)
    alerts: dict = {}
    for d in docs:
        a = alerts.setdefault(f"{d.get('alert_id') or d['_id']}:{d.get('kind', '')}", {"alert_id": str(d.get("alert_id") or ""), "lead_id": d.get("lead_id", ""), "lead_code": d.get("lead_code", ""), "lead_name": d.get("lead_name", ""), "kind": d.get("kind", ""), "at": d["at"], "date_ist": d["date_ist"], "recipients": [], **{k: 0 for k in PUSH_LOG_STATUSES}})
        a["recipients"].append({"user_id": d.get("user_id", ""), "user_name": d.get("user_name", ""), "role": d.get("role", ""), "device": d.get("device", ""), "status": d["status"], "reason": d.get("reason", "")})
        a[d["status"]] += 1
    totals = {k: sum(1 for d in docs if d["status"] == k) for k in PUSH_LOG_STATUSES}
    for a in alerts.values():
        a["admin_warned"] = a["kind"] != "undelivered_warning" and any(d.get("kind") == "undelivered_warning" and str(d.get("alert_id") or "") == a["alert_id"] for d in docs)
    totals["unreached"] = sum(1 for a in alerts.values() if a["admin_warned"])
    return {"range": {"from": d_from, "to": d_to}, "totals": {**totals, "alerts": len(alerts)}, "by_staff": await _push_delivery_by_staff(d_from, d_to), "alerts": sorted(alerts.values(), key=lambda a: a["at"], reverse=True)[:200]}


@api.get("/push/delivery-log/export")
async def push_delivery_log_export(date: Optional[str] = None, date_to: Optional[str] = None, user: dict = Depends(require_role("super_admin", "admin"))):
    rep_ = await push_delivery_log(date, date_to, user)
    R = rep_["range"]
    staff = [(s_["staff_name"], s_["role"], s_["delivered"], s_["quiet_hours"], s_["no_device"], s_["expired"], s_["failed"]) for s_ in rep_["by_staff"]]
    rows = [(a["date_ist"], _to_ist_str(a["at"]), a["lead_name"], a["lead_code"], a["kind"], r_["user_name"], r_["role"], r_["device"], r_["status"], r_["reason"]) for a in rep_["alerts"] for r_ in a["recipients"]]
    return _xlsx_response([("Phone alerts by staff", ["Staff", "Role", "Delivered", "Silenced (quiet hours)", "No device", "Expired", "Failed"], staff),
                           ("Alert by alert", ["Date", "When (IST)", "Lead", "Lead code", "Alert", "Staff", "Role", "Device", "Status", "Reason"], rows)], f"push-delivery-log_{R['from']}_to_{R['to']}.xlsx")


async def _push_alert_recipients(alert: dict) -> List[str]:
    """Assignee + managers up the chain; Admin/Super Admin always (same people who see the alert in the CRM)."""
    ids = [str(u["_id"]) for u in await db.users.find({"role": {"$in": ["super_admin", "admin"]}, "active": {"$ne": False}}, {"_id": 1}).to_list(50)]
    uid = alert.get("assigned_to") or ""
    hops = 0
    while uid and hops < 8:
        ids.append(uid)
        u = await db.users.find_one({"_id": _oid_or_none(uid)}, {"reports_to": 1}) if _oid_or_none(uid) else None
        uid, hops = (u or {}).get("reports_to") or "", hops + 1
    return ids


async def _push_alert(alert: dict):
    base = ((await db.settings.find_one({"_id": "lead_routing"}, {"app_base_url": 1})) or {}).get("app_base_url") or ""
    kind = alert.get("kind", "")
    title = f"Escalated lead · unanswered {alert.get('miss_minutes', '')} min" if kind == "escalation" else ("Repeat enquiry" if kind.endswith("_repeat") else f"New {alert.get('platform', 'lead')} lead")
    body = f"{alert.get('name', '')} · {alert.get('phone', '')} · {alert.get('property_title') or alert.get('campaign_name') or ''}".strip(" ·")
    if alert.get("assigned_to_name"):
        body += f" · {alert['assigned_to_name']}"
    payload = {"title": title, "body": body, "tag": f"lead-alert-{alert.get('lead_id', '')}", "url": f"{base}/admin/leads/{alert.get('lead_id', '')}" if base else "/admin", "phone": alert.get("phone", ""), "kind": kind}
    ctx = {"alert_id": str(alert.get("_id") or ""), "lead_id": alert.get("lead_id", ""), "lead_code": alert.get("lead_code", ""), "lead_name": alert.get("name", "")}
    try:
        recipients = await _push_alert_recipients(alert)
        delivered: set = set()
        await _push_to_users(recipients, payload, ctx, delivered)
        if kind != "undelivered_warning":
            await _warn_admins_if_unreached(alert, recipients, delivered, base)
    except Exception as e:  # noqa: BLE001
        logging.warning("push failed: %s", e)


async def _warn_admins_if_unreached(alert: dict, recipients: List[str], delivered: set, base: str):
    """No staff phone (assignee or their manager chain) got the push → warn admins so someone calls the lead manually."""
    admin_ids = {str(u["_id"]) for u in await db.users.find({"role": {"$in": ["super_admin", "admin"]}}, {"_id": 1}).to_list(50)}
    staff = [r for r in recipients if r not in admin_ids]
    if not staff or any(r in delivered for r in staff):
        return
    alert_id = alert.get("_id")
    if alert_id and _oid_or_none(str(alert_id)):
        await db.lead_alerts.update_one({"_id": alert_id}, {"$set": {"phone_unreached": True, "phone_unreached_at": now_iso()}})
    who = alert.get("assigned_to_name") or "the assigned staff"
    payload = {"title": "Nobody's phone got this lead — please call", "body": f"{alert.get('name', '')} · {alert.get('phone', '')} · {who} has no phone alerts on (or quiet hours)".strip(" ·"),
               "tag": f"lead-unreached-{alert.get('lead_id', '')}", "url": f"{base}/admin/leads/{alert.get('lead_id', '')}" if base else "/admin", "phone": alert.get("phone", ""), "kind": "undelivered_warning"}
    ctx = {"alert_id": str(alert_id or ""), "lead_id": alert.get("lead_id", ""), "lead_code": alert.get("lead_code", ""), "lead_name": alert.get("name", "")}
    await _push_to_users(list(admin_ids), payload, ctx)


OFFICES = [
    {"name": "Naigaon Office", "address": "Office No. 03, Woodland Complex Bldg, W-1 Wing, Opp. Don Bosco School, Naigaon East, Maharashtra - 401208", "phone": "+91 92094 63396", "phone_raw": "919209463396",
     "maps": "https://www.google.com/maps/search/?api=1&query=" + quote("Office No. 03, Woodland Complex, W-1 Wing, Opp. Don Bosco School, Naigaon East, Maharashtra 401208")},
    {"name": "Palghar Office", "address": "Office No. 09, Park View Bldg, Near ISKCON Temple, Palghar East, Maharashtra - 401404", "phone": "+91 92253 90911", "phone_raw": "919225390911",
     "maps": "https://www.google.com/maps/search/?api=1&query=" + quote("Office No. 09, Park View Building, Near ISKCON Temple, Palghar East, Maharashtra 401404")},
]


async def _send_inquiry_receipt(lead_id: str, inq: "InquiryIn", lead_code: str, assigned_name: str, force: bool = False):
    """Instant branded confirmation to the website enquirer (recipient = the email they typed into our own form; one per enquiry)."""
    if not inq.email:
        return
    e = _html_escape
    offices = "".join(
        f'<td width="50%" valign="top" style="padding:12px;background:#EAF3FC;border-radius:8px;font-family:Arial,sans-serif;font-size:13px;color:#111827">'
        f'<div style="font-size:10px;letter-spacing:2px;color:#062750;font-weight:bold">{e(o["name"]).upper()}</div><div style="margin:6px 0">{e(o["address"])}</div>'
        f'<div><a href="tel:+{o["phone_raw"]}" style="color:#062750;font-weight:bold;text-decoration:none">{e(o["phone"])}</a></div>'
        f'<div style="margin-top:8px"><a href="{o["maps"]}" style="display:inline-block;background:#062750;color:#ffffff;padding:7px 12px;border-radius:999px;font-size:12px;text-decoration:none">Navigate with Google Maps</a></div></td>'
        for o in OFFICES)
    detail_rows = "".join(f'<tr><td style="padding:5px 10px;color:#475569;font-size:13px;font-family:Arial,sans-serif">{k}</td><td style="padding:5px 10px;font-size:13px;font-family:Arial,sans-serif"><strong>{e(str(v))}</strong></td></tr>'
                          for k, v in [("Reference", lead_code), ("Property", inq.property_title or "General enquiry"), ("Preferred visit", inq.visit_date or "-"), ("Your message", inq.message or "-"), ("Your advisor", assigned_name or "Property Hub team")] if v)
    html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6fa;padding:24px 0"><tr><td align="center">'
        '<table role="presentation" width="620" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:10px;overflow:hidden">'
        '<tr><td style="background:#062750;padding:18px 24px;border-bottom:3px solid #F4C542;font-family:Georgia,serif;color:#ffffff;font-size:20px">Property Hub Group</td></tr>'
        '<tr><td style="padding:22px 24px;font-family:Arial,sans-serif;color:#111827;font-size:15px;line-height:1.6">'
        f'<p style="margin:0 0 10px">Namaste {e(inq.name)} Ji,</p>'
        '<p style="margin:0 0 14px">Thank you for your enquiry. We have received it and one of our property advisors will call you shortly on the number you shared.</p>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e5e7eb;border-radius:8px;margin-bottom:16px">{detail_rows}</table>'
        '<h3 style="font-family:Arial,sans-serif;font-size:12px;letter-spacing:2px;color:#062750;margin:16px 0 8px">VISIT US</h3>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="8"><tr>{offices}</tr></table>'
        f'<p style="margin-top:16px;font-size:13px">Email: <a href="mailto:{e(COMPANY_INFO["email"])}" style="color:#062750">{e(COMPANY_INFO["email"])}</a></p>'
        '<p style="font-size:12px;color:#888;margin-top:20px">Sent by Property Hub Group because you submitted an enquiry on our website. We never ask for your password or card details by email.</p>'
        '</td></tr></table></td></tr></table>'
    )
    try:
        eid = await send_email(to=[inq.email], subject=f"Property Hub Group: we received your enquiry ({lead_code})", html=html, idempotency_key=None if force else f"inquiry-receipt-{lead_id}")
        await db.email_log.insert_one({"kind": "inquiry_receipt", "lead_id": lead_id, "recipient": inq.email, "status": "sent", "email_id": eid, "at": now_iso()})
        await db.leads.update_one({"_id": ObjectId(lead_id)}, {"$set": {"receipt_email_status": "sent", "receipt_email_at": now_iso()}})
    except (HTTPException, ValueError) as ex:
        err = str(getattr(ex, "detail", ex))
        await db.email_log.insert_one({"kind": "inquiry_receipt", "lead_id": lead_id, "recipient": inq.email, "status": "failed", "error": err, "at": now_iso()})
        await db.leads.update_one({"_id": ObjectId(lead_id)}, {"$set": {"receipt_email_status": f"failed: {err}"}})


class LeadEmailIn(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _shape(cls, v):
        v = (v or "").strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", v):
            raise ValueError("Enter a valid email address")
        return v


@api.post("/leads/{lid}/add-email")
async def lead_add_email_and_receipt(lid: str, p: LeadEmailIn, user: dict = Depends(get_current_user)):
    """Staff one-tap: save a missing customer email on the lead and send the enquiry receipt right away."""
    lead = await _get_lead_or_403(lid, user)
    if lead.get("email"):
        raise HTTPException(400, "This lead already has an email address")
    await db.leads.update_one({"_id": lead["_id"]}, {"$set": {"email": p.email, "updated_at": now_iso()}, "$unset": {"receipt_email_status": "", "receipt_email_at": ""}})
    inq = InquiryIn(name=lead.get("name", ""), email=p.email, phone=lead.get("phone", ""), property_title=lead.get("interest") or lead.get("property_title") or "", message=(lead.get("notes") or "").split(" | Visit:")[0], visit_date=None)
    await _send_inquiry_receipt(lid, inq, lead.get("lead_code", ""), lead.get("assigned_to_name", ""), force=True)
    fresh = await db.leads.find_one({"_id": lead["_id"]}, {"receipt_email_status": 1, "receipt_email_at": 1})
    await _log_timeline(lid, "comm", "Email added & enquiry receipt sent", f"to {p.email} · {fresh.get('receipt_email_status', '')}", user)
    return {"email": p.email, "receipt_email_status": fresh.get("receipt_email_status", ""), "receipt_email_at": fresh.get("receipt_email_at", "")}


@api.post("/leads/{lid}/receipt-email")
async def resend_inquiry_receipt(lid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    """Admin resend of the enquiry confirmation to the email stored on the lead."""
    lead = await _get_lead_or_403(lid, user)
    if not lead.get("email"):
        raise HTTPException(400, "This lead has no email address")
    inq = InquiryIn(name=lead.get("name", ""), email=lead["email"], phone=lead.get("phone", ""), property_title=lead.get("interest") or lead.get("property_title") or "", message=(lead.get("notes") or "").split(" | Visit:")[0], visit_date=None)
    await db.leads.update_one({"_id": lead["_id"]}, {"$unset": {"receipt_email_status": "", "receipt_email_at": ""}})
    await _send_inquiry_receipt(lid, inq, lead.get("lead_code", ""), lead.get("assigned_to_name", ""), force=True)
    fresh = await db.leads.find_one({"_id": lead["_id"]}, {"receipt_email_status": 1, "receipt_email_at": 1})
    await _log_timeline(lid, "comm", "Enquiry receipt email re-sent", f"to {lead['email']} · {fresh.get('receipt_email_status', '')}", user)
    return {"receipt_email_status": fresh.get("receipt_email_status", ""), "receipt_email_at": fresh.get("receipt_email_at", "")}


async def _lead_alert_create(lead: dict, platform: str, meta_ad: Optional[dict] = None, repeat: bool = False):
    """Instant-response alert (beep + toast in the CRM) for the assigned staff, their managers and admins."""
    meta_ad = meta_ad or {}
    base = "website_lead" if platform == "website" else "meta_lead"
    doc = {"lead_id": str(lead["_id"]), "lead_code": lead.get("lead_code", ""), "name": lead.get("name", ""), "phone": lead.get("phone", ""), "source": lead.get("source") or platform, "platform": platform,
           "campaign_name": meta_ad.get("campaign_name", ""), "property_title": meta_ad.get("property_title", "") or lead.get("interest", ""), "assigned_to": lead.get("assigned_to") or "", "assigned_to_name": lead.get("assigned_to_name") or "",
           "assignment_type": lead.get("assignment_type", ""), "kind": f"{base}_repeat" if repeat else base, "date_ist": _ist_now().date().isoformat(), "created_at": now_iso(), "acked_by": []}
    await db.lead_alerts.insert_one(doc)
    asyncio.create_task(_push_alert(doc))


# ---------- LEAD ROUTING (round robin across on-duty staff) ----------
LEAD_ROUTING_DEFAULTS = {"round_robin_enabled": True, "pool_roles": ["sales_executive", "telecaller", "team_leader"], "fallback_assignee_id": "", "miss_minutes": 30, "escalation_enabled": True, "require_attendance": False, "escalation_transfer_enabled": False, "escalation_transfer_after": 2, "weekly_report_enabled": True, "weekly_report_recipients": ["info.propertyhubgroup@gmail.com"], "daily_health_enabled": True, "staff_overdue_push_enabled": True, "noon_check_enabled": True, "sources": ["meta", "website"], "rr_last": {}}
ATTENDANCE_PRESENT = ("present", "late", "half_day", "wfh", "work_from_home", "field")
ROUTING_POOL_ROLES = ("sales_executive", "telecaller", "team_leader", "reception")


class LeadRoutingIn(BaseModel):
    round_robin_enabled: Optional[bool] = None
    pool_roles: Optional[List[Literal["sales_executive", "telecaller", "team_leader", "reception"]]] = None
    fallback_assignee_id: Optional[str] = None
    miss_minutes: Optional[Literal[5, 10, 15, 30, 60]] = None
    escalation_enabled: Optional[bool] = None
    require_attendance: Optional[bool] = None
    escalation_transfer_enabled: Optional[bool] = None
    escalation_transfer_after: Optional[Literal[1, 2, 3]] = None
    weekly_report_enabled: Optional[bool] = None
    daily_health_enabled: Optional[bool] = None
    staff_overdue_push_enabled: Optional[bool] = None
    noon_check_enabled: Optional[bool] = None
    weekly_report_recipients: Optional[List[EmailStr]] = Field(None, max_length=20)
    sources: Optional[List[Literal["meta", "website"]]] = None


async def _lead_routing() -> dict:
    return {**LEAD_ROUTING_DEFAULTS, **((await db.settings.find_one({"_id": "lead_routing"})) or {})}


async def _checked_in_today() -> set:
    today = _ist_now().date().isoformat()
    return {a["staff_id"] async for a in db.attendance.find({"date": today, "status": {"$in": list(ATTENDANCE_PRESENT)}}, {"staff_id": 1})}


async def _on_duty_pool(roles: List[str], require_attendance: Optional[bool] = None) -> List[dict]:
    """Staff with an ACTIVE login session right now (single-device rule keeps this accurate), active accounts only; optionally also checked in on Attendance today."""
    recent = (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat()
    sess = await db.auth_sessions.find({"active": True, "role": {"$in": roles}, "$or": [{"last_seen": {"$gte": recent}}, {"login_at": {"$gte": recent}}]}).to_list(2000)
    ids = {s_["user_id"] for s_ in sess}
    if require_attendance is None:
        require_attendance = bool((await _lead_routing()).get("require_attendance"))
    if require_attendance and ids:
        ids &= await _checked_in_today()
    if not ids:
        return []
    users = await db.users.find({"_id": {"$in": [ObjectId(i) for i in ids if _oid_or_none(i)]}, "active": {"$ne": False}, "role": {"$in": roles}}, {"name": 1, "role": 1}).to_list(2000)
    return [{"id": str(u["_id"]), "name": u.get("name", ""), "role": u["role"]} for u in users]


async def _round_robin_assign(source: str) -> Optional[dict]:
    """Pick the on-duty pool member who received a routed lead longest ago; falls back to the configured assignee."""
    r = await _lead_routing()
    if not r["round_robin_enabled"] or source not in r["sources"]:
        return None
    pool = await _on_duty_pool(r["pool_roles"], bool(r.get("require_attendance")))
    if pool:
        last = r.get("rr_last") or {}
        pick = sorted(pool, key=lambda u: (last.get(u["id"], ""), u["name"]))[0]
        await db.settings.update_one({"_id": "lead_routing"}, {"$set": {f"rr_last.{pick['id']}": now_iso(), "last_routed_at": now_iso()}}, upsert=True)
        return {**pick, "reason": "round_robin"}
    fb = r.get("fallback_assignee_id")
    if fb and await db.users.find_one({"_id": _oid_or_none(fb), "active": {"$ne": False}}):
        return {"id": fb, "reason": "fallback"}
    return None


async def _apply_routing(doc: dict, source: str, actor_name: str) -> dict:
    """Mutates a new lead doc with assignment fields chosen by round robin / fallback; marks assignment_type."""
    pick = await _round_robin_assign(source)
    if not pick:
        return doc
    try:
        doc.update(await _assignment_fields({"id": pick["id"], "name": actor_name}, pick["id"]))
        doc["assignment_type"] = pick["reason"]
        doc["assigned_by_name"] = actor_name
    except Exception as e:  # noqa: BLE001
        logging.warning("routing skipped: %s", e)
    return doc


async def _online_manager_for(uid: str) -> Optional[dict]:
    """Walk up reports_to; return the first manager with an active (≤12h) login session."""
    recent = (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat()
    cur, hops = uid, 0
    while cur and hops < 8:
        u = await db.users.find_one({"_id": _oid_or_none(cur)}, {"reports_to": 1, "name": 1, "role": 1}) if _oid_or_none(cur) else None
        mgr_id = (u or {}).get("reports_to") or ""
        if not mgr_id:
            return None
        m = await db.users.find_one({"_id": _oid_or_none(mgr_id), "active": {"$ne": False}}, {"name": 1, "role": 1}) if _oid_or_none(mgr_id) else None
        if m and await db.auth_sessions.find_one({"user_id": mgr_id, "active": True, "$or": [{"last_seen": {"$gte": recent}}, {"login_at": {"$gte": recent}}]}):
            return {"id": mgr_id, "name": m.get("name", ""), "role": m.get("role", "")}
        cur, hops = mgr_id, hops + 1
    return None


async def _escalate_missed_alerts() -> dict:
    """Alerts past the admin-set miss window with no real response → beep the assignee's first LOGGED-IN manager (else Admins)."""
    r = await _lead_routing()
    if not r.get("escalation_enabled", True):
        return {"enabled": False, "escalated": 0}
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=int(r["miss_minutes"]))).isoformat()
    q = {"kind": {"$in": ["meta_lead", "website_lead"]}, "created_at": {"$lte": cutoff}, "escalated_at": {"$exists": False}, "lead_deleted": {"$ne": True}}
    done = 0
    async for a in db.lead_alerts.find(q).sort("created_at", 1).limit(100):
        if any(x.get("action") in ("called", "whatsapp", "opened") for x in (a.get("responses") or [])):
            await db.lead_alerts.update_one({"_id": a["_id"]}, {"$set": {"escalated_at": now_iso(), "escalation": "not_needed"}})
            continue
        mgr = await _online_manager_for(a.get("assigned_to") or "") if a.get("assigned_to") else None
        sys_user = {"id": "system", "name": "Lead Escalation"}
        esc = {**{k: a.get(k, "") for k in ("lead_id", "lead_code", "name", "phone", "source", "platform", "campaign_name", "property_title")}, "kind": "escalation", "parent_alert_id": str(a["_id"]), "miss_minutes": r["miss_minutes"],
               "original_assignee": a.get("assigned_to") or "", "original_assignee_name": a.get("assigned_to_name") or "Unassigned", "assigned_to": (mgr or {}).get("id", ""), "assigned_to_name": (mgr or {}).get("name", "") or "Admin pool",
               "assignment_type": "escalation", "date_ist": _ist_now().date().isoformat(), "created_at": now_iso(), "acked_by": []}
        esc_res = await db.lead_alerts.insert_one(esc)
        asyncio.create_task(_push_alert(esc))
        await db.lead_alerts.update_one({"_id": a["_id"]}, {"$set": {"escalated_at": now_iso(), "escalation": "manager" if mgr else "admins", "escalated_to": (mgr or {}).get("id", ""), "escalated_to_name": (mgr or {}).get("name", "")}})
        await _log_timeline(a["lead_id"], "transfer", f"Escalated · no response in {r['miss_minutes']} min", f"{a.get('assigned_to_name') or 'Unassigned'} did not respond → alerted {(mgr or {}).get('name') or 'Admins (no manager online)'}", sys_user)
        done += 1
        if mgr and a.get("assigned_to") and r.get("escalation_transfer_enabled"):
            misses = await db.lead_alerts.count_documents({"kind": "escalation", "date_ist": esc["date_ist"], "original_assignee": a["assigned_to"]})
            if misses >= int(r.get("escalation_transfer_after") or 2):
                await _escalation_transfer(a, mgr, misses, r, str(esc_res.inserted_id))
    await db.settings.update_one({"_id": "lead_routing"}, {"$set": {"last_escalation_sweep_at": now_iso()}}, upsert=True)
    return {"enabled": True, "escalated": done}


async def _escalation_transfer(alert: dict, mgr: dict, misses: int, r: dict, esc_alert_id: str):
    """Missed N times today → move the lead itself to the online manager (only if still owned by the original assignee)."""
    lead = await db.leads.find_one({"_id": _oid_or_none(alert["lead_id"]), "assigned_to": alert["assigned_to"], "deleted_at": {"$exists": False}}) if _oid_or_none(alert["lead_id"]) else None
    if not lead:
        return
    reason = f"Missed {misses} lead alerts today (no response within {r['miss_minutes']} min) → moved to online manager"
    entry = {"type": "escalation_transfer", "from": lead.get("assigned_to"), "from_name": lead.get("assigned_to_name") or alert.get("assigned_to_name", ""), "to": mgr["id"], "to_name": mgr["name"], "reason": reason, "at": now_iso(), "by": None, "by_name": "System (escalation)"}
    await db.leads.update_one({"_id": lead["_id"]}, {"$set": {"assigned_to": mgr["id"], "assigned_to_name": mgr["name"], "assigned_by": None, "assignment_type": "escalation_transfer", "assigned_at": now_iso(), "updated_at": now_iso()}, "$push": {"reassignment_history": entry}})
    await _log_timeline(str(lead["_id"]), "assigned", f"Escalation transfer: {entry['from_name']} → {mgr['name']}", reason)
    await db.lead_transfer_log.insert_one({**entry, "lead_id": str(lead["_id"]), "lead_name": lead.get("name", ""), "minutes": r["miss_minutes"], "date_ist": _ist_now().date().isoformat()})
    await db.lead_alerts.update_one({"_id": ObjectId(esc_alert_id)}, {"$set": {"transferred": True, "transfer_reason": reason}})
    await db.lead_alerts.update_one({"_id": alert["_id"]}, {"$set": {"transferred_to": mgr["id"]}})



@api.post("/cron/lead-escalation")
async def cron_lead_escalation(request: Request):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    auth = request.headers.get("Authorization", "")
    secret = os.environ.get("WEBHOOK_CRON_SECRET", "")
    if not secret or not auth.startswith("Bearer ") or not _hmac.compare_digest(auth[7:], secret):
        raise HTTPException(401, "Unauthorized")
    run_id = request.headers.get("X-Webhook-Id") or _uuid.uuid4().hex
    if await db.cron_runs.find_one({"run_id": run_id, "job": "lead_escalation"}):
        return {"ok": True, "duplicate": True}
    await db.cron_runs.insert_one({"run_id": run_id, "job": "lead_escalation", "at": now_iso()})
    asyncio.create_task(_escalate_missed_alerts())
    return {"ok": True, "queued": True}


@api.post("/lead-alerts/escalation/run")
async def lead_escalation_run_now(user: dict = Depends(require_role("super_admin", "admin"))):
    return await _escalate_missed_alerts()


REPORT_ROLES = ("super_admin", "admin", "senior_manager", "manager", "team_leader")


@api.get("/lead-transfer-report")
async def lead_transfer_report(date_from: Optional[str] = None, date_to: Optional[str] = None, staff: Optional[str] = None, user: dict = Depends(require_role(*REPORT_ROLES))):
    """Daily list of auto-transfers (timer) and escalation transfers (missed alerts), grouped per staff member who lost the lead."""
    today = _ist_now().date()
    d_from, d_to = date_from or (today - timedelta(days=6)).isoformat(), date_to or today.isoformat()
    q: dict = {"date_ist": {"$gte": d_from, "$lte": d_to}, "type": {"$in": ["auto_transfer", "escalation_transfer"]}}
    if user["role"] not in LEAD_ADMIN_ROLES:
        ids = list(set(await _subtree_ids(user["id"])) | {user["id"]})
        q["$or"] = [{"from": {"$in": ids}}, {"to": {"$in": ids}}]
    if staff:
        q["from"] = staff
    docs = await db.lead_transfer_log.find(q).sort("at", -1).limit(5000).to_list(5000)
    esc_q = {"kind": "escalation", "date_ist": {"$gte": d_from, "$lte": d_to}}
    if user["role"] not in LEAD_ADMIN_ROLES:
        esc_q["original_assignee"] = {"$in": list(set(await _subtree_ids(user["id"])) | {user["id"]})}
    if staff:
        esc_q["original_assignee"] = staff
    escs = await db.lead_alerts.find(esc_q, {"original_assignee": 1, "original_assignee_name": 1, "date_ist": 1, "transferred": 1}).to_list(20000)
    staff_map: dict = {}
    for e in escs:
        g = staff_map.setdefault(e.get("original_assignee") or "", {"staff_id": e.get("original_assignee") or "", "staff_name": e.get("original_assignee_name") or "Unassigned", "escalations": 0, "auto_transfers": 0, "escalation_transfers": 0, "received": 0})
        g["escalations"] += 1
    for d in docs:
        g = staff_map.setdefault(d.get("from") or "", {"staff_id": d.get("from") or "", "staff_name": d.get("from_name") or "Unassigned", "escalations": 0, "auto_transfers": 0, "escalation_transfers": 0, "received": 0})
        g["auto_transfers" if d["type"] == "auto_transfer" else "escalation_transfers"] += 1
        if d.get("to"):
            r_ = staff_map.setdefault(d["to"], {"staff_id": d["to"], "staff_name": d.get("to_name") or "", "escalations": 0, "auto_transfers": 0, "escalation_transfers": 0, "received": 0})
            r_["received"] += 1
    by_staff = sorted(staff_map.values(), key=lambda g: (-(g["auto_transfers"] + g["escalation_transfers"]), -g["escalations"], g["staff_name"]))
    by_day: dict = {}
    for d in docs:
        g = by_day.setdefault(d["date_ist"], {"date_ist": d["date_ist"], "auto_transfers": 0, "escalation_transfers": 0})
        g["auto_transfers" if d["type"] == "auto_transfer" else "escalation_transfers"] += 1
    for e in escs:
        by_day.setdefault(e["date_ist"], {"date_ist": e["date_ist"], "auto_transfers": 0, "escalation_transfers": 0}).setdefault("escalations", 0)
        by_day[e["date_ist"]]["escalations"] = by_day[e["date_ist"]].get("escalations", 0) + 1
    items = [{"id": str(d["_id"]), "lead_id": d.get("lead_id"), "lead_name": d.get("lead_name"), "type": d["type"], "from_name": d.get("from_name") or "Unassigned", "from": d.get("from") or "", "to_name": d.get("to_name") or "", "reason": d.get("reason", ""), "at": d.get("at"), "date_ist": d.get("date_ist"), "minutes": d.get("minutes")} for d in docs]
    totals = {"auto_transfers": sum(1 for d in docs if d["type"] == "auto_transfer"), "escalation_transfers": sum(1 for d in docs if d["type"] == "escalation_transfer"), "escalations": len(escs)}
    return {"range": {"from": d_from, "to": d_to}, "totals": totals, "by_staff": by_staff, "by_day": sorted(by_day.values(), key=lambda g: g["date_ist"]), "items": items[:300]}


@api.get("/lead-alerts/duty-status")
async def lead_duty_status(user: dict = Depends(get_current_user)):
    """Am I in the lead rotation right now? (header badge)"""
    r = await _lead_routing()
    in_pool_role = user["role"] in r["pool_roles"]
    checked_in = user["id"] in await _checked_in_today() if r.get("require_attendance") else True
    on_duty = in_pool_role and r["round_robin_enabled"] and checked_in
    reason = "Round robin is switched off" if not r["round_robin_enabled"] else ("Your role is not in the rotation pool" if not in_pool_role else ("Not checked in on Attendance today" if not checked_in else "Logged in · in the lead rotation"))
    return {"on_duty": on_duty, "in_pool_role": in_pool_role, "checked_in": checked_in, "round_robin_enabled": r["round_robin_enabled"], "require_attendance": bool(r.get("require_attendance")), "reason": reason}


def _xlsx_response(sheets: List[tuple], filename: str) -> Response:
    """sheets = [(title, headers, rows)] → styled .xlsx download."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    for title, headers, rows in sheets:
        ws = wb.create_sheet(title[:31])
        ws.append(headers)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="062750"); c.alignment = Alignment(vertical="center")
        for r_ in rows:
            ws.append(["" if v is None else v for v in r_])
        for i, h in enumerate(headers, start=1):
            ws.column_dimensions[get_column_letter(i)].width = max(12, min(48, max([len(str(h))] + [len(str(r_[i - 1])) for r_ in rows if i - 1 < len(r_)]) + 2))
        ws.freeze_panes = "A2"
    buf = io.BytesIO(); wb.save(buf)
    return Response(content=buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _fmt_secs(s_):
    if s_ is None:
        return ""
    return f"{s_ // 60}m {s_ % 60}s" if s_ >= 60 else f"{s_}s"


@api.get("/lead-response-report/export")
async def lead_response_report_export(date_from: Optional[str] = None, date_to: Optional[str] = None, staff: Optional[str] = None, user: dict = Depends(require_role(*REPORT_ROLES))):
    rep_ = await lead_response_report(date_from, date_to, staff, user)
    tr = await lead_transfer_report(date_from, date_to, staff, user)
    T, R = rep_["totals"], rep_["range"]
    summary = [("Range", f"{R['from']} to {R['to']} (IST)"), ("Miss window (minutes)", rep_["miss_minutes"]), ("Leads alerted", T["leads"]), ("Answered in time", T["answered"]), ("Late", T["late"]), ("Missed", T["missed"]), ("Pending", T["pending"]), ("Average response", _fmt_secs(T["avg_seconds"])),
               ("Escalations", tr["totals"]["escalations"]), ("Escalation transfers", tr["totals"]["escalation_transfers"]), ("Auto-transfers (timer)", tr["totals"]["auto_transfers"]), ("Generated by", user.get("name", "")), ("Generated at (IST)", _ist_now().strftime("%d %b %Y %H:%M"))]
    by_staff = [(s_["assigned_to_name"], s_["leads"], s_["answered"], s_["late"], s_["missed"], s_["pending"], _fmt_secs(s_["avg_seconds"]), f"{s_['answer_rate']}%") for s_ in rep_["by_staff"]]
    by_day = [(d_["date_ist"], d_["leads"], d_["answered"], d_["late"], d_["missed"], d_["pending"], _fmt_secs(d_["avg_seconds"])) for d_ in rep_["by_day"]]
    leads = [(x["date_ist"], _to_ist_str(x["created_at"]), x["name"], x["phone"], x["platform"], x["assigned_to_name"], x["assignment_type"], x["responded_by"], _fmt_secs(x["response_seconds"]), x["status"]) for x in rep_["leads"]]
    tr_staff = [(s_["staff_name"], s_["escalations"], s_["escalation_transfers"], s_["auto_transfers"], s_["received"]) for s_ in tr["by_staff"]]
    tr_items = [(x["date_ist"], _to_ist_str(x["at"]), x["lead_name"], "Auto-transfer" if x["type"] == "auto_transfer" else "Escalation transfer", x["from_name"], x["to_name"] or "Admin pool", x["reason"]) for x in tr["items"]]
    push_staff = [(s_["staff_name"], s_["role"], s_["delivered"], s_["quiet_hours"], s_["no_device"], s_["expired"], s_["failed"]) for s_ in await _push_delivery_by_staff(R["from"], R["to"])] if user["role"] in ("super_admin", "admin") else []
    summary.insert(11, ("Phone alerts silenced by quiet hours", sum(x[3] for x in push_staff)))
    return _xlsx_response([
        ("Summary", ["Metric", "Value"], summary),
        ("Response by staff", ["Staff", "Leads", "Answered", "Late", "Missed", "Pending", "Avg response", "Answer rate"], by_staff),
        ("Response by day", ["Date", "Leads", "Answered", "Late", "Missed", "Pending", "Avg response"], by_day),
        ("Lead by lead", ["Date", "Received (IST)", "Lead", "Phone", "Source", "Assigned to", "Assignment", "Responded by", "Response time", "Status"], leads),
        ("Transfers by staff", ["Staff", "Escalations", "Lost (escalation)", "Lost (timer)", "Received"], tr_staff),
        ("Transfer log", ["Date", "When (IST)", "Lead", "Type", "From", "To", "Reason"], tr_items),
    ] + ([("Phone alerts by staff", ["Staff", "Role", "Delivered", "Silenced (quiet hours)", "No device", "Expired", "Failed"], push_staff)] if user["role"] in ("super_admin", "admin") else []), f"lead-response-report_{R['from']}_to_{R['to']}.xlsx")


async def _weekly_report_recipients() -> List[dict]:
    """Admin-configured recipient list (server-side setting, editable by Admin/Super Admin only — G4/G5)."""
    r = await _lead_routing()
    seen, out = set(), []
    for e in r.get("weekly_report_recipients") or []:
        e = (e or "").strip().lower()
        if e and "@" in e and e not in seen:
            seen.add(e); out.append({"email": e})
    return out


def _email_cell(c, i: int, bold: bool = False) -> str:
    style = "padding:6px 10px;border-bottom:1px solid #e5e7eb;font-family:Arial,sans-serif;font-size:13px;" + ("font-weight:bold;" if bold else "") + ("text-align:right;" if i else "")
    return f'<td style="{style}">{_html_escape(str(c))}</td>'


def _email_row(cells, bold: bool = False) -> str:
    return "<tr>" + "".join(_email_cell(c, i, bold) for i, c in enumerate(cells)) + "</tr>"


async def _send_weekly_report(triggered_by: str = "cron", force: bool = False) -> dict:
    """Last 7 days (IST) response + transfer report -> Excel attachment + HTML summary to admins; idempotent per week."""
    r = await _lead_routing()
    if not r.get("weekly_report_enabled", True) and not force:
        return {"sent": False, "reason": "disabled"}
    today = _ist_now().date()
    d_from, d_to = (today - timedelta(days=7)).isoformat(), (today - timedelta(days=1)).isoformat()
    week_key = f"weekly-lead-report-{d_to}"
    if not force and await db.email_log.find_one({"key": week_key, "status": "sent"}):
        return {"sent": False, "reason": "already sent this week"}
    recipients = await _weekly_report_recipients()
    if not recipients:
        return {"sent": False, "reason": "no admin recipients"}
    sys_admin = {"id": "system", "name": "Weekly report", "role": "super_admin"}
    rep_ = await lead_response_report(d_from, d_to, None, sys_admin)
    tr = await lead_transfer_report(d_from, d_to, None, sys_admin)
    xlsx = await lead_response_report_export(d_from, d_to, None, sys_admin)
    T = rep_["totals"]
    base = (r.get("app_base_url") or os.environ.get("APP_PUBLIC_URL") or "").rstrip("/")
    cards = "".join(f'<td style="padding:10px;background:#EAF3FC;border-radius:6px;text-align:center;font-family:Arial,sans-serif"><div style="font-size:10px;letter-spacing:2px;color:#475569">{l}</div><div style="font-size:20px;font-weight:bold;color:{c}">{_html_escape(str(v))}</div></td>'
                    for l, v, c in [("LEADS", T["leads"], "#062750"), ("ANSWERED", T["answered"], "#15803d"), ("LATE", T["late"], "#b45309"), ("MISSED", T["missed"], "#b91c1c"), ("AVG", _fmt_secs(T["avg_seconds"]) or "-", "#062750")])
    staff_rows = "".join(_email_row([s_["assigned_to_name"], s_["leads"], s_["answered"], s_["late"], s_["missed"], _fmt_secs(s_["avg_seconds"]) or "-", f"{s_['answer_rate']}%"]) for s_ in rep_["by_staff"][:25]) or _email_row(["No lead alerts this week", "", "", "", "", "", ""])
    tr_rows = "".join(_email_row([s_["staff_name"], s_["escalations"], s_["escalation_transfers"], s_["auto_transfers"], s_["received"]]) for s_ in tr["by_staff"][:25]) or _email_row(["No transfers this week", "", "", "", ""])
    push_staff = await _push_delivery_by_staff(d_from, d_to)
    push_rows = "".join(_email_row([s_["staff_name"], s_["delivered"], s_["quiet_hours"], s_["no_device"], s_["failed"] + s_["expired"]]) for s_ in push_staff[:25]) or _email_row(["No phone alerts this week", "", "", "", ""])
    link = (f'<p style="font-family:Arial,sans-serif;font-size:13px"><a href="{base}/admin/lead-response" style="color:#062750;font-weight:bold">Open the Lead Response report in the CRM</a> (sign-in required) to filter by staff or download Excel again.</p>'
            if base.startswith("https://") else "")
    html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6fa;padding:24px 0"><tr><td align="center">'
        '<table role="presentation" width="640" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:10px;overflow:hidden">'
        '<tr><td style="background:#062750;padding:18px 24px;border-bottom:3px solid #F4C542;font-family:Georgia,serif;color:#ffffff;font-size:20px">Property Hub Group &middot; Weekly Lead Response Report</td></tr>'
        '<tr><td style="padding:20px 24px;font-family:Arial,sans-serif;color:#111827;font-size:14px">'
        f'<p style="margin:0 0 12px">Week <strong>{_html_escape(d_from)} to {_html_escape(d_to)}</strong> (IST). Miss window: {int(rep_["miss_minutes"])} min.</p>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 16px"><tr>{cards}</tr></table>'
        '<h3 style="font-family:Arial,sans-serif;font-size:13px;letter-spacing:2px;color:#062750;margin:16px 0 6px">RESPONSE BY STAFF</h3>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{_email_row(["Staff", "Leads", "Answered", "Late", "Missed", "Avg", "Rate"], True)}{staff_rows}</table>'
        '<h3 style="font-family:Arial,sans-serif;font-size:13px;letter-spacing:2px;color:#062750;margin:16px 0 6px">TRANSFERS BY STAFF</h3>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{_email_row(["Staff", "Escalations", "Lost (escalation)", "Lost (timer)", "Received"], True)}{tr_rows}</table>'
        '<h3 style="font-family:Arial,sans-serif;font-size:13px;letter-spacing:2px;color:#062750;margin:16px 0 6px">PHONE ALERTS BY STAFF</h3>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{_email_row(["Staff", "Delivered", "Silenced (quiet hrs)", "No device", "Failed"], True)}{push_rows}</table>'
        f'<p style="font-family:Arial,sans-serif;font-size:13px;margin-top:16px">The full report (7 sheets) is attached as Excel.</p>{link}'
        '<p style="font-size:12px;color:#888;font-family:Arial,sans-serif;margin-top:20px">Sent by Property Hub Group CRM to Admin &amp; Super Admin accounts. We never ask for your password or card details by email.</p>'
        '</td></tr></table></td></tr></table>'
    )
    attachment = {"filename": f"lead-response-report_{d_from}_to_{d_to}.xlsx", "content": xlsx.body}
    results = []
    for u in recipients:  # one send per recipient so a single undeliverable address cannot block the rest
        log = {"key": week_key, "kind": "weekly_lead_report", "range": {"from": d_from, "to": d_to}, "recipient": u["email"], "triggered_by": triggered_by, "at": now_iso()}
        try:
            eid = await send_email(to=[u["email"]], subject=f"Weekly Lead Response Report: {d_from} to {d_to}", html=html, idempotency_key=None if force else f"{week_key}-{u['email']}", attachments=[attachment])
            await db.email_log.insert_one({**log, "status": "sent", "email_id": eid})
            results.append({"email": u["email"], "sent": True})
        except HTTPException as e:
            await db.email_log.insert_one({**log, "status": "failed", "error": str(e.detail)})
            results.append({"email": u["email"], "sent": False, "error": str(e.detail)})
    ok = [x for x in results if x["sent"]]
    status = "sent" if len(ok) == len(results) else (f"partly sent ({len(ok)}/{len(results)}): " + "; ".join(f"{x['email']} – {x['error']}" for x in results if not x["sent"]) if ok else "failed: " + "; ".join(f"{x['email']} – {x['error']}" for x in results))
    await db.settings.update_one({"_id": "lead_routing"}, {"$set": {"weekly_report_last_status": status, **({"weekly_report_last_sent_at": now_iso()} if ok else {})}}, upsert=True)
    return {"sent": bool(ok), "recipients": len(ok), "results": results, "range": {"from": d_from, "to": d_to}, "reason": None if ok else status}


@api.post("/cron/weekly-lead-report")
async def cron_weekly_lead_report(request: Request):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    auth = request.headers.get("Authorization", "")
    secret = os.environ.get("WEBHOOK_CRON_SECRET", "")
    if not secret or not auth.startswith("Bearer ") or not _hmac.compare_digest(auth[7:], secret):
        raise HTTPException(401, "Unauthorized")
    run_id = request.headers.get("X-Webhook-Id") or _uuid.uuid4().hex
    if await db.cron_runs.find_one({"run_id": run_id, "job": "weekly_lead_report"}):
        return {"ok": True, "duplicate": True}
    await db.cron_runs.insert_one({"run_id": run_id, "job": "weekly_lead_report", "at": now_iso()})
    asyncio.create_task(_send_weekly_report("cron"))
    return {"ok": True, "queued": True}


async def _daily_health_data() -> dict:
    """Facts for the morning push-health email: staff with no registered phone, yesterday's unreached leads, overdue (missed) follow-ups."""
    now = _ist_now()
    today, yesterday = now.date().isoformat(), (now.date() - timedelta(days=1)).isoformat()
    r = await _lead_routing()
    roles = list(set(r["pool_roles"]) | {"manager", "senior_manager", "team_leader"})
    with_phone = set(await db.push_subscriptions.distinct("user_id"))
    staff = await db.users.find({"role": {"$in": roles}, "active": {"$ne": False}}, {"name": 1, "role": 1, "phone": 1}).sort("name", 1).to_list(500)
    no_phone = [{"id": str(u["_id"]), "name": u.get("name", ""), "role": u.get("role", ""), "phone": u.get("phone", "")} for u in staff if str(u["_id"]) not in with_phone]
    unreached = []
    async for a in db.lead_alerts.find({"phone_unreached": True, "date_ist": yesterday}).sort("created_at", 1).limit(200):
        responded = any(x.get("action") in ("called", "whatsapp", "opened") for x in (a.get("responses") or []))
        unreached.append({"lead_id": a.get("lead_id", ""), "name": a.get("name", ""), "phone": a.get("phone", ""), "assigned_to_name": a.get("assigned_to_name") or "Unassigned", "kind": a.get("kind", ""), "at": a.get("created_at", ""), "responded": responded})
    missed = []
    async for f in db.follow_ups.find({"status": {"$in": list(FU_OPEN)}, "follow_up_date": {"$lt": today}}).sort([("follow_up_date", 1), ("follow_up_time", 1)]).limit(2000):
        missed.append({"lead_id": f.get("lead_id", ""), "lead_name": f.get("lead_name", ""), "lead_code": f.get("lead_code", ""), "phone": f.get("phone", ""), "assigned_to_name": f.get("assigned_to_name") or "Unassigned", "due": f.get("follow_up_date", ""), "time": f.get("follow_up_time") or "", "type": f.get("type", ""), "stage": f.get("stage", ""), "days_late": (now.date() - date.fromisoformat(f["follow_up_date"][:10])).days if f.get("follow_up_date") else 0})
    missed_by_staff: dict = {}
    for m in missed:
        missed_by_staff[m["assigned_to_name"]] = missed_by_staff.get(m["assigned_to_name"], 0) + 1
    return {"date": today, "yesterday": yesterday, "staff_without_phone": no_phone, "staff_total": len(staff), "unreached_leads": unreached, "missed_followups": missed, "missed_by_staff": sorted(missed_by_staff.items(), key=lambda kv: -kv[1])}


async def _send_daily_push_health(triggered_by: str = "cron", force: bool = False) -> dict:
    """Morning email to admins: staff without a registered phone, yesterday's unreached leads, and overdue follow-ups; idempotent per day."""
    r = await _lead_routing()
    if not r.get("daily_health_enabled", True) and not force:
        return {"sent": False, "reason": "disabled"}
    data = await _daily_health_data()
    day_key = f"daily-push-health-{data['date']}"
    if not force and await db.email_log.find_one({"key": day_key, "status": "sent"}):
        return {"sent": False, "reason": "already sent today"}
    recipients = await _weekly_report_recipients()
    if not recipients:
        return {"sent": False, "reason": "no admin recipients"}
    e = _html_escape
    base = (r.get("app_base_url") or os.environ.get("APP_PUBLIC_URL") or "").rstrip("/")
    lead_link = (lambda lid, txt: f'<a href="{base}/admin/leads/{e(lid)}" style="color:#062750;font-weight:bold">{e(txt)}</a>') if base.startswith("https://") else (lambda lid, txt: f"<b>{e(txt)}</b>")
    h3 = lambda t: f'<h3 style="font-family:Arial,sans-serif;font-size:13px;letter-spacing:2px;color:#062750;margin:18px 0 6px">{t}</h3>'
    np_, un, mf = data["staff_without_phone"], data["unreached_leads"], data["missed_followups"]
    t_np, t_un, t_mf = f"STAFF WITHOUT A REGISTERED PHONE ({len(np_)} of {data['staff_total']})", f"YESTERDAY'S UNREACHED LEADS ({len(un)})", f"MISSED FOLLOW-UPS ({len(mf)})"
    intro = f"Good morning. Here is today's lead-alert health check (IST). Yesterday = <strong>{e(data['yesterday'])}</strong>."
    cards = "".join(f'<td style="padding:10px;background:#EAF3FC;border-radius:6px;text-align:center;font-family:Arial,sans-serif"><div style="font-size:10px;letter-spacing:2px;color:#475569">{l}</div><div style="font-size:22px;font-weight:bold;color:{c}">{v}</div></td>'
                    for l, v, c in [("NO PHONE", len(np_), "#b45309" if np_ else "#15803d"), ("UNREACHED", len(un), "#b91c1c" if un else "#15803d"), ("MISSED F/U", len(mf), "#b91c1c" if mf else "#15803d")])
    np_rows = "".join(_email_row([u["name"], u["role"].replace("_", " ").title(), u["phone"] or "-"]) for u in np_) or _email_row(["Every on-duty staff member has a registered phone", "", ""])
    un_rows = "".join("<tr>" + _email_cell(_to_ist_str(x["at"]), 0) + f'<td style="padding:6px 10px;border-bottom:1px solid #e5e7eb;font-family:Arial,sans-serif;font-size:13px">{lead_link(x["lead_id"], x["name"] or "Lead")}<div style="color:#475569;font-size:12px">{e(x["phone"])}</div></td>' + _email_cell(x["assigned_to_name"], 0) + _email_cell("Answered later" if x["responded"] else "STILL NOT CALLED", 0, bold=not x["responded"]) + "</tr>" for x in un) or _email_row(["No lead went unreached yesterday", "", "", ""])
    mf_rows = "".join("<tr>" + _email_cell(f'{x["due"]} {x["time"]}'.strip(), 0) + f'<td style="padding:6px 10px;border-bottom:1px solid #e5e7eb;font-family:Arial,sans-serif;font-size:13px">{lead_link(x["lead_id"], x["lead_name"] or x["lead_code"] or "Lead")}<div style="color:#475569;font-size:12px">{e(x["phone"])}</div></td>' + _email_cell(x["assigned_to_name"], 0) + _email_cell(x["type"], 0) + _email_cell(f'{x["days_late"]}d', 1, bold=x["days_late"] >= 3) + "</tr>" for x in mf[:40]) or _email_row(["No overdue follow-ups", "", "", "", ""])
    mf_more = f'<p style="font-family:Arial,sans-serif;font-size:12px;color:#475569">Showing 40 of {len(mf)} overdue follow-ups. ' + "".join(f"{e(n)}: {c} · " for n, c in data["missed_by_staff"][:8]).rstrip(" ·") + "</p>" if len(mf) > 40 else ("".join(f'<span style="display:inline-block;margin:4px 6px 0 0;padding:3px 8px;border-radius:999px;background:#fef2f2;color:#b91c1c;font-family:Arial,sans-serif;font-size:12px">{e(n)}: {c}</span>' for n, c in data["missed_by_staff"]) if mf else "")
    link = f'<p style="font-family:Arial,sans-serif;font-size:13px;margin-top:16px"><a href="{base}/admin/lead-response" style="color:#062750;font-weight:bold">Open the Push Delivery Log</a> · <a href="{base}/admin/follow-ups" style="color:#062750;font-weight:bold">Open Follow-ups</a> (sign-in required)</p>' if base.startswith("https://") else ""
    html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6fa;padding:24px 0"><tr><td align="center">'
        '<table role="presentation" width="640" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:10px;overflow:hidden">'
        f'<tr><td style="background:#062750;padding:14px 24px;border-bottom:3px solid #F4C542"><table role="presentation" cellpadding="0" cellspacing="0"><tr><td><img src="{BRAND_LOGO_URL}" alt="" height="36" style="display:block;height:36px"/></td><td style="padding-left:12px;font-family:Georgia,serif;color:#ffffff;font-size:18px">Morning Push Health &middot; {e(data["date"])}</td></tr></table></td></tr>'
        '<tr><td style="padding:20px 24px;font-family:Arial,sans-serif;color:#111827;font-size:14px">'
        f'<p style="margin:0 0 12px">{intro}</p>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="6"><tr>{cards}</tr></table>'
        f'{h3(t_np)}'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{_email_row(["Staff", "Role", "Mobile"], True)}{np_rows}</table>'
        '<p style="font-family:Arial,sans-serif;font-size:12px;color:#475569;margin:6px 0 0">Ask them to tap the bell icon in the CRM header (or the on-duty banner) once on their phone.</p>'
        f'{h3(t_un)}'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{_email_row(["When", "Lead", "Assigned to", "Status"], True)}{un_rows}</table>'
        f'{h3(t_mf)}'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{_email_row(["Due", "Lead", "Staff", "Type", "Late"], True)}{mf_rows}</table>{mf_more}{link}'
        '<p style="font-size:12px;color:#888;font-family:Arial,sans-serif;margin-top:20px">Sent every morning by Property Hub Group CRM to Admin &amp; Super Admin accounts. We never ask for your password or card details by email.</p>'
        '</td></tr></table></td></tr></table>'
    )
    subject = f"Push health {data['date']}: {len(np_)} without phone · {len(un)} unreached · {len(mf)} missed follow-ups"
    results = []
    for u in recipients:
        log = {"key": day_key, "kind": "daily_push_health", "recipient": u["email"], "triggered_by": triggered_by, "at": now_iso()}
        try:
            eid = await send_email(to=[u["email"]], subject=subject, html=html, idempotency_key=None if force else f"{day_key}-{u['email']}")
            await db.email_log.insert_one({**log, "status": "sent", "email_id": eid})
            results.append({"email": u["email"], "sent": True})
        except HTTPException as ex:
            await db.email_log.insert_one({**log, "status": "failed", "error": str(ex.detail)})
            results.append({"email": u["email"], "sent": False, "error": str(ex.detail)})
    ok = [x for x in results if x["sent"]]
    status = "sent" if len(ok) == len(results) else (f"partly sent ({len(ok)}/{len(results)}): " + "; ".join(f"{x['email']} – {x['error']}" for x in results if not x["sent"]) if ok else "failed: " + "; ".join(f"{x['email']} – {x['error']}" for x in results))
    await db.settings.update_one({"_id": "lead_routing"}, {"$set": {"daily_health_last_status": status, **({"daily_health_last_sent_at": now_iso()} if ok else {})}}, upsert=True)
    return {"sent": bool(ok), "recipients": len(ok), "results": results, "counts": {"no_phone": len(np_), "unreached": len(un), "missed_followups": len(mf)}, "reason": None if ok else status}


@api.post("/cron/daily-push-health")
async def cron_daily_push_health(request: Request):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    auth = request.headers.get("Authorization", "")
    secret = os.environ.get("WEBHOOK_CRON_SECRET", "")
    if not secret or not auth.startswith("Bearer ") or not _hmac.compare_digest(auth[7:], secret):
        raise HTTPException(401, "Unauthorized")
    run_id = request.headers.get("X-Webhook-Id") or _uuid.uuid4().hex
    if await db.cron_runs.find_one({"run_id": run_id, "job": "daily_push_health"}):
        return {"ok": True, "duplicate": True}
    await db.cron_runs.insert_one({"run_id": run_id, "job": "daily_push_health", "at": now_iso()})
    asyncio.create_task(_send_daily_push_health("cron"))
    return {"ok": True, "queued": True}


async def _send_staff_overdue_pushes(triggered_by: str = "cron", force: bool = False) -> dict:
    """Morning phone push to each staff member listing THEIR OWN overdue follow-ups (only staff with a registered phone); once per day."""
    r = await _lead_routing()
    if not r.get("staff_overdue_push_enabled", True) and not force:
        return {"sent": False, "reason": "disabled"}
    now = _ist_now()
    today = now.date().isoformat()
    day_key = f"staff-overdue-push-{today}"
    if not force and await db.cron_runs.find_one({"job": "staff_overdue_push_done", "run_id": day_key}):
        return {"sent": False, "reason": "already sent today"}
    with_phone = set(await db.push_subscriptions.distinct("user_id"))
    per_user: dict = {}
    async for f in db.follow_ups.find({"status": {"$in": list(FU_OPEN)}, "follow_up_date": {"$lt": today}, "assigned_to": {"$in": list(with_phone)}}).sort([("follow_up_date", 1), ("follow_up_time", 1)]).limit(5000):
        per_user.setdefault(f["assigned_to"], []).append(f)
    base = (r.get("app_base_url") or os.environ.get("APP_PUBLIC_URL") or "").rstrip("/")
    results, staff_hit = [], 0
    for uid, items in per_user.items():
        n = len(items)
        names = ", ".join(f"{x.get('lead_name') or x.get('lead_code') or 'Lead'} ({x.get('follow_up_date', '')[5:]})" for x in items[:3])
        body = f"{names}{' +' + str(n - 3) + ' more' if n > 3 else ''} · please clear them before 12:00 noon"
        payload = {"title": f"You have {n} overdue follow-up{'s' if n != 1 else ''}", "body": body, "tag": f"overdue-followups-{today}", "url": f"{base}/admin/follow-ups?scope=overdue" if base else "/admin/follow-ups", "phone": "", "kind": "overdue_followups"}
        ctx = {"alert_id": f"overdue-{today}-{uid}", "lead_id": "", "lead_code": "", "lead_name": f"{n} overdue follow-ups"}
        sent = await _push_to_users([uid], payload, ctx)
        staff_hit += 1 if sent else 0
        results.append({"user_id": uid, "overdue": n, "delivered": sent})
    await db.cron_runs.update_one({"job": "staff_overdue_push_done", "run_id": day_key}, {"$set": {"at": now_iso(), "triggered_by": triggered_by, "staff_with_overdue": len(per_user), "staff_delivered": staff_hit}}, upsert=True)
    await db.settings.update_one({"_id": "lead_routing"}, {"$set": {"staff_overdue_push_last": {"at": now_iso(), "staff_with_overdue": len(per_user), "staff_delivered": staff_hit, "followups": sum(len(v) for v in per_user.values())}}}, upsert=True)
    return {"sent": staff_hit > 0, "staff_with_overdue": len(per_user), "staff_delivered": staff_hit, "followups": sum(len(v) for v in per_user.values()), "results": results, "reason": None if per_user else "no staff with a registered phone has overdue follow-ups"}


async def _send_noon_followup_check(triggered_by: str = "cron", force: bool = False) -> dict:
    """12:30 IST: push each manager (and admins) the staff in their team who STILL have overdue follow-ups after the morning reminder."""
    r = await _lead_routing()
    if not r.get("noon_check_enabled", True) and not force:
        return {"sent": False, "reason": "disabled"}
    now = _ist_now()
    today = now.date().isoformat()
    day_key = f"noon-followup-check-{today}"
    if not force and await db.cron_runs.find_one({"job": "noon_check_done", "run_id": day_key}):
        return {"sent": False, "reason": "already sent today"}
    per_staff: dict = {}
    async for f in db.follow_ups.find({"status": {"$in": list(FU_OPEN)}, "follow_up_date": {"$lt": today}}, {"assigned_to": 1, "assigned_to_name": 1}).limit(10000):
        g = per_staff.setdefault(f.get("assigned_to") or "", {"id": f.get("assigned_to") or "", "name": f.get("assigned_to_name") or "Unassigned", "n": 0})
        g["n"] += 1
    base = (r.get("app_base_url") or os.environ.get("APP_PUBLIC_URL") or "").rstrip("/")
    url = f"{base}/admin/follow-ups?scope=overdue" if base else "/admin/follow-ups"
    managers = await db.users.find({"role": {"$in": list(PUSH_MANAGER_ROLES)}, "active": {"$ne": False}}, {"name": 1, "role": 1}).to_list(300)
    results, delivered_mgrs = [], 0
    for mgr in managers:
        mid = str(mgr["_id"])
        if mgr["role"] in ("super_admin", "admin"):
            team = [g for g in per_staff.values() if g["id"]]
        else:
            ids = set(await _subtree_ids(mid))
            team = [g for g in per_staff.values() if g["id"] in ids]
        team = sorted(team, key=lambda g: -g["n"])
        if not team:
            continue
        total = sum(g["n"] for g in team)
        names = ", ".join(f"{g['name']} ({g['n']})" for g in team[:4]) + (f" +{len(team) - 4} more" if len(team) > 4 else "")
        payload = {"title": f"Noon check: {len(team)} staff still have {total} overdue follow-up{'s' if total != 1 else ''}", "body": f"{names} · not cleared after the 9 AM reminder", "tag": f"noon-check-{today}", "url": url, "phone": "", "kind": "noon_followup_check"}
        ctx = {"alert_id": f"noon-{today}-{mid}", "lead_id": "", "lead_code": "", "lead_name": f"Noon check · {len(team)} staff / {total} overdue"}
        sent = await _push_to_users([mid], payload, ctx)
        delivered_mgrs += 1 if sent else 0
        results.append({"manager": mgr.get("name", ""), "role": mgr["role"], "staff": len(team), "overdue": total, "delivered": bool(sent)})
    await db.cron_runs.update_one({"job": "noon_check_done", "run_id": day_key}, {"$set": {"at": now_iso(), "triggered_by": triggered_by, "managers": len(results), "delivered": delivered_mgrs}}, upsert=True)
    await db.settings.update_one({"_id": "lead_routing"}, {"$set": {"noon_check_last": {"at": now_iso(), "managers": len(results), "delivered": delivered_mgrs, "staff_overdue": len([g for g in per_staff.values() if g["id"]]), "followups": sum(g["n"] for g in per_staff.values())}}}, upsert=True)
    return {"sent": delivered_mgrs > 0, "managers": len(results), "delivered": delivered_mgrs, "staff_overdue": len([g for g in per_staff.values() if g["id"]]), "followups": sum(g["n"] for g in per_staff.values()), "results": results, "reason": None if results else "no staff has overdue follow-ups"}


@api.post("/cron/noon-followup-check")
async def cron_noon_followup_check(request: Request):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    auth = request.headers.get("Authorization", "")
    secret = os.environ.get("WEBHOOK_CRON_SECRET", "")
    if not secret or not auth.startswith("Bearer ") or not _hmac.compare_digest(auth[7:], secret):
        raise HTTPException(401, "Unauthorized")
    run_id = request.headers.get("X-Webhook-Id") or _uuid.uuid4().hex
    if await db.cron_runs.find_one({"run_id": run_id, "job": "noon_check"}):
        return {"ok": True, "duplicate": True}
    await db.cron_runs.insert_one({"run_id": run_id, "job": "noon_check", "at": now_iso()})
    asyncio.create_task(_send_noon_followup_check("cron"))
    return {"ok": True, "queued": True}


@api.post("/push/noon-check/send-now")
async def noon_check_send_now(user: dict = Depends(require_role("super_admin", "admin"))):
    return await _send_noon_followup_check(f"manual:{user.get('name', '')}", force=True)


@api.post("/cron/staff-overdue-push")
async def cron_staff_overdue_push(request: Request):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    auth = request.headers.get("Authorization", "")
    secret = os.environ.get("WEBHOOK_CRON_SECRET", "")
    if not secret or not auth.startswith("Bearer ") or not _hmac.compare_digest(auth[7:], secret):
        raise HTTPException(401, "Unauthorized")
    run_id = request.headers.get("X-Webhook-Id") or _uuid.uuid4().hex
    if await db.cron_runs.find_one({"run_id": run_id, "job": "staff_overdue_push"}):
        return {"ok": True, "duplicate": True}
    await db.cron_runs.insert_one({"run_id": run_id, "job": "staff_overdue_push", "at": now_iso()})
    asyncio.create_task(_send_staff_overdue_pushes("cron"))
    return {"ok": True, "queued": True}


@api.post("/push/overdue-followups/send-now")
async def staff_overdue_push_send_now(user: dict = Depends(require_role("super_admin", "admin"))):
    return await _send_staff_overdue_pushes(f"manual:{user.get('name', '')}", force=True)


@api.get("/push/health-report")
async def push_health_report(user: dict = Depends(require_role("super_admin", "admin"))):
    return await _daily_health_data()


@api.post("/push/health-report/send-now")
async def push_health_send_now(user: dict = Depends(require_role("super_admin", "admin"))):
    return await _send_daily_push_health(f"manual:{user.get('name', '')}", force=True)


@api.post("/lead-response-report/send-weekly")
async def send_weekly_now(user: dict = Depends(require_role("super_admin", "admin"))):
    """Admin-triggered send of the current weekly report (recipients come from server-side admin records)."""
    return await _send_weekly_report(f"manual:{user.get('name', '')}", force=True)


def _to_ist_str(iso_: str) -> str:
    try:
        return datetime.fromisoformat(iso_.replace("Z", "+00:00")).astimezone(IST).strftime("%d %b %Y %H:%M")
    except (ValueError, AttributeError):
        return iso_ or ""


@api.get("/settings/lead-routing")
async def lead_routing_get(request: Request, user: dict = Depends(require_role("super_admin", "admin"))):
    base = _public_base_url(request)
    if base.startswith("https://"):
        await db.settings.update_one({"_id": "lead_routing"}, {"$set": {"app_base_url": base}}, upsert=True)
    r = await _lead_routing()
    r["on_duty"] = await _on_duty_pool(r["pool_roles"], bool(r.get("require_attendance")))
    r["logged_in_not_checked_in"] = [u for u in await _on_duty_pool(r["pool_roles"], False) if u["id"] not in {x["id"] for x in r["on_duty"]}] if r.get("require_attendance") else []
    fb = await db.users.find_one({"_id": _oid_or_none(r.get("fallback_assignee_id") or "")}) if r.get("fallback_assignee_id") else None
    r["fallback_assignee_name"] = (fb or {}).get("name", "")
    r["routed_today"] = await db.lead_alerts.count_documents({"date_ist": _ist_now().date().isoformat(), "assignment_type": {"$in": ["round_robin", "fallback"]}})
    r["escalated_today"] = await db.lead_alerts.count_documents({"date_ist": _ist_now().date().isoformat(), "kind": "escalation"})
    r["weekly_report_recipients"] = [u["email"] for u in await _weekly_report_recipients()]
    r["weekly_report_last_sent_at"] = r.get("weekly_report_last_sent_at", "")
    r["weekly_report_last_status"] = r.get("weekly_report_last_status", "")
    r["daily_health_last_sent_at"] = r.get("daily_health_last_sent_at", "")
    r["daily_health_last_status"] = r.get("daily_health_last_status", "")
    r["staff_overdue_push_last"] = r.get("staff_overdue_push_last", {})
    r["noon_check_last"] = r.get("noon_check_last", {})
    for k in ("rr_last", "_id", "last_routed_at", "updated_at", "updated_by", "app_base_url"):
        r.pop(k, None)
    return r


@api.put("/settings/lead-routing")
async def lead_routing_put(p: LeadRoutingIn, request: Request, user: dict = Depends(require_role("super_admin", "admin"))):
    upd = {k: v for k, v in p.model_dump().items() if v is not None}
    if upd.get("fallback_assignee_id") and not await db.users.find_one({"_id": _oid_or_none(upd["fallback_assignee_id"])}):
        raise HTTPException(400, "Fallback assignee not found")
    await db.settings.update_one({"_id": "lead_routing"}, {"$set": {**upd, "updated_at": now_iso(), "updated_by": user.get("name", "")}}, upsert=True)
    return await lead_routing_get(request, user)


@api.get("/lead-response-report")
async def lead_response_report(date_from: Optional[str] = None, date_to: Optional[str] = None, staff: Optional[str] = None, user: dict = Depends(require_role(*REPORT_ROLES))):
    """Per-staff and per-day response speed for Meta/website lead alerts; a 'miss' = no response within miss_minutes (or never)."""
    r = await _lead_routing()
    miss_s = int(r["miss_minutes"]) * 60
    today = _ist_now().date()
    d_from, d_to = date_from or (today - timedelta(days=6)).isoformat(), date_to or today.isoformat()
    q: dict = {"date_ist": {"$gte": d_from, "$lte": d_to}, "kind": {"$in": ["meta_lead", "website_lead"]}}
    if user["role"] not in LEAD_ADMIN_ROLES:
        q["assigned_to"] = {"$in": list(set(await _subtree_ids(user["id"])) | {user["id"]})}
    if staff:
        q["assigned_to"] = staff
    q["lead_deleted"] = {"$ne": True}
    alerts = await db.lead_alerts.find(q).to_list(20000)
    now = datetime.now(timezone.utc)

    def _secs(a):
        """Only a real action counts (call / WhatsApp / opening the lead) — dismissing the toast is not a response."""
        resp = [x for x in (a.get("responses") or []) if x.get("action") in ("called", "whatsapp", "opened")]
        if not resp:
            return None
        first = min(datetime.fromisoformat(x["at"]) for x in resp)
        return max(int((first - datetime.fromisoformat(a["created_at"])).total_seconds()), 0)
    rows = []
    for a in alerts:
        secs = _secs(a)
        age = int((now - datetime.fromisoformat(a["created_at"])).total_seconds())
        status = "answered" if secs is not None and secs <= miss_s else ("late" if secs is not None else ("pending" if age < miss_s else "missed"))
        rows.append({"id": str(a["_id"]), "lead_id": a["lead_id"], "name": a.get("name"), "phone": a.get("phone"), "platform": a.get("platform"), "date_ist": a.get("date_ist"), "created_at": a["created_at"], "assigned_to": a.get("assigned_to") or "", "assigned_to_name": a.get("assigned_to_name") or "Unassigned (Admin pool)", "assignment_type": a.get("assignment_type", ""), "response_seconds": secs, "status": status,
                     "responded_by": next((x.get("by_name") for x in sorted([r_ for r_ in (a.get("responses") or []) if r_.get("action") in ("called", "whatsapp", "opened")], key=lambda x: x["at"])), "")})

    def _agg(key):
        out: dict = {}
        for x in rows:
            g = out.setdefault(x[key], {"leads": 0, "answered": 0, "late": 0, "missed": 0, "pending": 0, "_sum": 0, "_n": 0})
            g["leads"] += 1
            g[x["status"]] += 1
            if x["response_seconds"] is not None:
                g["_sum"] += x["response_seconds"]; g["_n"] += 1
        res = []
        for k, g in out.items():
            n = g.pop("_n"); tot = g.pop("_sum")
            res.append({key: k, **g, "avg_seconds": round(tot / n) if n else None, "answer_rate": round(100 * g["answered"] / g["leads"]) if g["leads"] else 0})
        return res
    by_staff = sorted(_agg("assigned_to_name"), key=lambda g: (-g["leads"], g["assigned_to_name"]))
    for g in by_staff:
        g["assigned_to"] = next((x["assigned_to"] for x in rows if x["assigned_to_name"] == g["assigned_to_name"]), "")
    by_day = sorted(_agg("date_ist"), key=lambda g: g["date_ist"])
    tot = {"leads": len(rows), "answered": sum(1 for x in rows if x["status"] == "answered"), "late": sum(1 for x in rows if x["status"] == "late"), "missed": sum(1 for x in rows if x["status"] == "missed"), "pending": sum(1 for x in rows if x["status"] == "pending")}
    sec = [x["response_seconds"] for x in rows if x["response_seconds"] is not None]
    tot["avg_seconds"] = round(sum(sec) / len(sec)) if sec else None
    return {"range": {"from": d_from, "to": d_to}, "miss_minutes": r["miss_minutes"], "totals": tot, "by_staff": by_staff, "by_day": by_day, "leads": sorted(rows, key=lambda x: x["created_at"], reverse=True)[:300]}


class LeadAlertAck(BaseModel):
    action: Literal["ack", "called", "whatsapp", "opened"] = "ack"


async def _alert_scope(user: dict) -> dict:
    if user["role"] in LEAD_ADMIN_ROLES:
        return {}
    if user["role"] in ("senior_manager", "manager", "team_leader"):
        return {"assigned_to": {"$in": list(set(await _subtree_ids(user["id"])) | {user["id"]})}}
    return {"assigned_to": user["id"]}


@api.get("/lead-alerts")
async def lead_alerts(since: Optional[str] = None, user: dict = Depends(get_current_user)):
    """Un-acknowledged lead alerts visible to this user (assignee, their managers, admins); polled by the CRM header."""
    cutoff = since or (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat()
    last = ((await db.settings.find_one({"_id": "lead_routing"}, {"last_escalation_sweep_at": 1})) or {}).get("last_escalation_sweep_at") or ""
    if last < (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat():
        asyncio.create_task(_escalate_missed_alerts())
    q: dict = {"created_at": {"$gt": cutoff}, "acked_by": {"$ne": user["id"]}, "lead_deleted": {"$ne": True}, **(await _alert_scope(user))}
    docs = await db.lead_alerts.find(q).sort("created_at", -1).limit(20).to_list(20)
    alive = {str(l_["_id"]) for l_ in await db.leads.find({"_id": {"$in": [ObjectId(d["lead_id"]) for d in docs if _oid_or_none(d["lead_id"])]}, "deleted_at": {"$exists": False}}, {"_id": 1}).to_list(50)}
    out = []
    for d in docs:
        if d["lead_id"] not in alive:
            await db.lead_alerts.update_one({"_id": d["_id"]}, {"$set": {"lead_deleted": True}})
            continue
        o = doc_to_out(d)
        o.pop("acked_by", None)
        o["wa_link"] = _ret_wa_link(o["phone"], f"Namaste {o['name']}, Property Hub Group here regarding your enquiry on {o['platform'].title()} for {o['property_title'] or 'our project'}. Is now a good time to talk?") if o.get("phone") else ""
        out.append(o)
    return {"items": out, "server_time": now_iso()}


@api.post("/lead-alerts/{aid}/ack")
async def lead_alert_ack(aid: str, p: LeadAlertAck, user: dict = Depends(get_current_user)):
    oid = _oid_or_none(aid)
    a = await db.lead_alerts.find_one({"_id": oid, **(await _alert_scope(user))}) if oid else None
    if not a:
        raise HTTPException(404, "Alert not found")
    await db.lead_alerts.update_one({"_id": oid}, {"$addToSet": {"acked_by": user["id"]}, "$push": {"responses": {"by": user["id"], "by_name": user.get("name", ""), "role": user["role"], "action": p.action, "at": now_iso()}}})
    if p.action in ("called", "whatsapp"):
        await _log_timeline(a["lead_id"], "comm", f"Instant response · {'call' if p.action == 'called' else 'WhatsApp'} from lead alert", f"{user.get('name', '')} responded within {_lead_alert_age(a['created_at'])}", user)
    return {"ok": True}


def _lead_alert_age(created: str) -> str:
    try:
        secs = int((datetime.now(timezone.utc) - datetime.fromisoformat(created.replace("Z", "+00:00"))).total_seconds())
    except ValueError:
        return "—"
    return f"{secs // 60} min {secs % 60} s" if secs >= 60 else f"{secs} s"


def _meta_signature_ok(raw: bytes, header: str) -> Optional[bool]:
    secret = _meta_env()["app_secret"]
    if not secret:
        return None
    expected = "sha256=" + _hmac.new(secret.encode(), raw, _hashlib.sha256).hexdigest()
    return _hmac.compare_digest(header or "", expected)


@api.post("/webhooks/meta-leads")
async def webhook_meta_leads(request: Request):
    raw = await request.body()
    sig = _meta_signature_ok(raw, request.headers.get("x-hub-signature-256", ""))
    if sig is None:
        await db.ads_integration_log.insert_one({"method": "WEBHOOK", "path": "/webhooks/meta-leads", "ok": False, "code": "not_configured", "message": "META_APP_SECRET missing — unsigned event rejected", "at": now_iso()})
        raise HTTPException(503, "Meta webhook is not configured (META_APP_SECRET required for signature verification)")
    if sig is False:
        await db.ads_integration_log.insert_one({"method": "WEBHOOK", "path": "/webhooks/meta-leads", "ok": False, "code": "bad_signature", "message": "X-Hub-Signature-256 mismatch", "at": now_iso()})
        raise HTTPException(403, "Invalid webhook signature")
    try:
        body = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(400, "Malformed JSON")
    results = []
    for entry in (body.get("entry") or []) if isinstance(body, dict) else []:
        for change in entry.get("changes") or []:
            if change.get("field") != "leadgen":
                continue
            results.append(await _meta_lead_ingest(change.get("value") or {}, "facebook", signature_ok=bool(sig)))
    return {"ok": True, "processed": len(results), "results": results}


class AdsWebhookTestIn(BaseModel):
    leadgen_id: str
    ad_id: Optional[str] = ""
    form_id: Optional[str] = "test_form"
    field_data: dict
    platform: Literal["facebook", "instagram"] = "facebook"
    consent_checked: bool = True


@api.post("/ads/webhook-test")
async def ads_webhook_test(p: AdsWebhookTestIn, user: dict = Depends(require_role("super_admin", "admin"))):
    """Simulates a verified Meta leadgen event end-to-end (test mode only) without calling Meta."""
    conn = await _ads_conn()
    if not conn["test_mode"]:
        raise HTTPException(409, "Webhook simulation is only available in test mode")
    details = {"id": p.leadgen_id, "created_time": now_iso(), "ad_id": p.ad_id, "form_id": p.form_id, "platform": p.platform, "field_data": [{"name": k, "values": [v]} for k, v in p.field_data.items()], "custom_disclaimer_responses": [{"checkbox_key": "consent", "is_checked": "1" if p.consent_checked else "0"}]}
    out = await _meta_lead_ingest({"leadgen_id": p.leadgen_id, "ad_id": p.ad_id, "form_id": p.form_id, "page_id": conn.get("page_id") or "test_page"}, p.platform, details=details, signature_ok=True)
    await _ads_audit(user, "webhook_test", "lead", out.get("lead_id", ""), json.dumps(out, default=str)[:300])
    return out


@api.get("/ads/leads")
async def ads_leads(limit: int = 200, user: dict = Depends(get_current_user)):
    await _ads_require(user, "view_performance", "draft", "review")
    q = _and_q({"$or": [{"meta_ad": {"$exists": True}}, {"source": {"$in": ["facebook", "instagram", "meta"]}}], "deleted_at": {"$exists": False}}, await _lead_scope(user))
    docs = await db.leads.find(q, {"name": 1, "phone": 1, "email": 1, "source": 1, "stage": 1, "assigned_to_name": 1, "created_at": 1, "meta_ad": 1, "lead_code": 1, "interest": 1, "ai_priority": 1}).sort("created_at", -1).limit(max(1, min(limit, 500))).to_list(500)
    events = await db.meta_lead_events.find({}).sort("received_at", -1).limit(50).to_list(50) if user["role"] in ("super_admin", "admin") else []
    return {"items": [doc_to_out(d) for d in docs], "events": [doc_to_out(e) for e in events]}


@api.get("/ads/audit")
async def ads_audit_list(limit: int = 200, user: dict = Depends(get_current_user)):
    await _ads_require(user, "review", "manage_connection", "view_performance")
    docs = await db.ads_audit.find({}).sort("at", -1).limit(max(1, min(limit, 500))).to_list(500)
    ilog = await db.ads_integration_log.find({}).sort("at", -1).limit(50).to_list(50)
    return {"items": [doc_to_out(d) for d in docs], "integration_log": [doc_to_out(d) for d in ilog]}


@api.get("/ads/setup-guide")
async def ads_setup_guide(user: dict = Depends(get_current_user)):
    await _ads_require(user, "manage_connection")
    return {"steps": [
        "1. Meta for Developers → create an app (Business type) linked to the Business Manager that owns the Page, Instagram account and Ad Account. Add products: Marketing API, Webhooks, Facebook Login for Business.",
        "2. Business Settings → System Users → create 'PropertyHub CRM' → assign the Page (tasks: Create content, Manage ads) and the Ad Account (Manage campaigns). Generate a token with: " + ", ".join(META_REQUIRED_SCOPES),
        "3. Add the keys in this CRM (Secrets): META_APP_ID, META_APP_SECRET, META_SYSTEM_USER_TOKEN, META_VERIFY_TOKEN. The token never leaves the backend.",
        "4. Meta Ads Agent → Connection → enter Page ID, Instagram account ID and Ad Account ID (numbers only) → Run connection check. All required permissions must show as granted.",
        "5. Webhooks product → Page → subscribe to 'leadgen' with callback <your-domain>/api/webhooks/meta-leads and the META_VERIFY_TOKEN. Signatures are verified with META_APP_SECRET.",
        "6. Complete Business Verification and App Review (Advanced Access) for the permissions; grant the System User lead access in Leads Access Manager.",
        "7. Run the acceptance tests in test mode (drafts, approvals, simulated webhook). Only then may the Super Admin switch off test mode and enable live publishing."],
        "env_keys": ["META_APP_ID", "META_APP_SECRET", "META_SYSTEM_USER_TOKEN", "META_VERIFY_TOKEN"], "webhook_url": "/api/webhooks/meta-leads", "api_version": META_API_VERSION}





# ==========================================================================
# SALE BILL / INVOICE — EDIT INVOICE, COMPANY & BANK SNAPSHOTS, LINE ITEMS, PDF + DOCX
# ==========================================================================
BILL_PERM_ACTIONS = ["edit_invoice", "edit_company_bank", "manage_company_defaults", "download"]
BILL_PERM_LABEL = {"edit_invoice": "Edit Invoice", "edit_company_bank": "Edit Invoice Company & Bank Details", "manage_company_defaults": "Manage Company & Bank Defaults", "download": "Download PDF / Word"}
BILL_PERM_DEFAULTS = {r: {a: False for a in BILL_PERM_ACTIONS} for r in ROLES}
BILL_PERM_DEFAULTS["super_admin"] = {a: True for a in BILL_PERM_ACTIONS}
BILL_PERM_DEFAULTS["admin"] = {"edit_invoice": True, "edit_company_bank": False, "manage_company_defaults": True, "download": True}
for _r in BILL_ROLES_VIEW:
    BILL_PERM_DEFAULTS[_r]["download"] = True
BILL_COMPANY_FIELDS = ["company_name", "logo_url", "branch", "office_address", "mobile", "email", "website", "gstin", "pan", "rera_number"]
BILL_BANK_FIELDS = ["account_holder", "bank_name", "branch", "account_number", "ifsc", "account_type", "upi_id"]
BILL_SENSITIVE = {"account_number"}


def _bill_perm_matrix(stored: Optional[dict]) -> dict:
    out = {}
    for r in ROLES:
        base = dict(BILL_PERM_DEFAULTS.get(r, {}))
        base.update({k: bool(v) for k, v in ((stored or {}).get(r) or {}).items() if k in BILL_PERM_ACTIONS})
        out[r] = base
    return out


async def _bill_perms(user: dict) -> dict:
    doc = await db.permissions.find_one({"_id": "bills"})
    return dict(_bill_perm_matrix((doc or {}).get("roles")).get(user["role"], {}))


async def _bill_require(user: dict, action: str):
    if not (await _bill_perms(user)).get(action):
        raise HTTPException(403, f"You need the '{BILL_PERM_LABEL[action]}' permission.")


@api.get("/bills-permissions")
async def bills_permissions_get(user: dict = Depends(require_role("super_admin", "admin"))):
    doc = await db.permissions.find_one({"_id": "bills"})
    return {"actions": [{"key": a, "label": BILL_PERM_LABEL[a]} for a in BILL_PERM_ACTIONS], "roles": ROLES, "matrix": _bill_perm_matrix((doc or {}).get("roles"))}


class BillPermsIn(BaseModel):
    matrix: dict


@api.put("/bills-permissions")
async def bills_permissions_put(p: BillPermsIn, user: dict = Depends(require_role("super_admin"))):
    matrix = _bill_perm_matrix({r: v for r, v in p.matrix.items() if r in ROLES})
    matrix["super_admin"] = {a: True for a in BILL_PERM_ACTIONS}
    await db.permission_history.insert_one({"admin_id": user["id"], "admin_name": user.get("name", ""), "section": "bills", "after": matrix, "at": now_iso()})
    await db.permissions.update_one({"_id": "bills"}, {"$set": {"roles": matrix, "updated_at": now_iso(), "updated_by": user["id"]}}, upsert=True)
    return {"ok": True, "matrix": matrix}


@api.get("/bills-me-permissions")
async def bills_me_permissions(user: dict = Depends(get_current_user)):
    return {"permissions": await _bill_perms(user), "labels": BILL_PERM_LABEL, "can_create": user["role"] in BILL_ROLES_EDIT, "can_view": user["role"] in BILL_ROLES_VIEW}


# ---------- amount in words (Indian system) ----------
_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _words_below_1000(n: int) -> str:
    parts = []
    if n >= 100:
        parts.append(f"{_ONES[n // 100]} Hundred")
        n %= 100
    if n >= 20:
        parts.append(_TENS[n // 10] + (f" {_ONES[n % 10]}" if n % 10 else ""))
    elif n:
        parts.append(_ONES[n])
    return " ".join(parts)


def _amount_in_words(amount: float) -> str:
    rupees = int(round(float(amount or 0), 2))
    paise = int(round((float(amount or 0) - rupees) * 100))
    if rupees == 0 and paise == 0:
        return "Rupees Zero Only"
    parts = []
    for div, name in ((10**7, "Crore"), (10**5, "Lakh"), (1000, "Thousand")):
        if rupees >= div:
            parts.append(f"{_words_below_1000(rupees // div)} {name}")
            rupees %= div
    if rupees:
        parts.append(_words_below_1000(rupees))
    text = "Rupees " + " ".join(parts).strip()
    if paise:
        text += f" and {_words_below_1000(paise)} Paise"
    return text + " Only"


def _bill_items_compute(body: dict) -> dict:
    """Line-item mode: subtotal / discount / tax / total derived from items; legacy fields kept consistent for MIS."""
    items = []
    gross = disc = tax = 0.0
    for i, it in enumerate(body.get("items") or []):
        qty, rate, d, tr = _num(it.get("qty") or 1), _num(it.get("rate")), _num(it.get("discount")), _num(it.get("tax_rate"))
        line = max(0.0, round(qty * rate - d, 2))
        ltax = round(line * tr / 100.0, 2)
        items.append({"description": str(it.get("description") or "").strip()[:300], "qty": qty, "rate": rate, "discount": d, "tax_rate": tr, "amount": line, "tax_amount": ltax, "total": round(line + ltax, 2), "order": i})
        gross += qty * rate
        disc += d
        tax += ltax
    body["items"] = items
    if items:
        subtotal = round(gross - disc, 2)
        body.update({"brokerage_pct": 0, "brokerage_amount": round(gross, 2), "documentation_charges": 0, "other_charges": 0, "discount": round(disc, 2), "tax_gst": round(tax, 2), "subtotal": subtotal, "tax_total": round(tax, 2)})
    body = _bill_compute(body)
    body["amount_in_words"] = _amount_in_words(body.get("final_payable") or 0)
    return body


def _bill_qr_data_url(upi_id: str, payee: str, amount: Optional[float] = None) -> str:
    import qrcode
    from urllib.parse import quote
    uri = f"upi://pay?pa={quote(upi_id)}&pn={quote(payee or 'Property Hub Group')}&cu=INR" + (f"&am={amount:.2f}" if amount and amount > 0 else "")
    img = qrcode.make(uri, box_size=6, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _bill_apply_qr(body: dict, previous: Optional[dict]) -> dict:
    bank = body.get("bank") or {}
    upi = (bank.get("upi_id") or "").strip()
    prev_upi = ((previous or {}).get("bank") or {}).get("upi_id") or ""
    if not upi:
        body["qr_data_url"] = ""
    elif upi != prev_upi or not (previous or {}).get("qr_data_url") or body.get("qr_data_url") in (None, ""):
        body["qr_data_url"] = _bill_qr_data_url(upi, bank.get("account_holder") or (body.get("company") or {}).get("company_name") or "")
    else:
        body["qr_data_url"] = previous.get("qr_data_url") if previous else body.get("qr_data_url")
    return body


def _mask_account(v) -> str:
    s = str(v or "")
    return ("•" * max(0, len(s) - 4) + s[-4:]) if len(s) > 4 else ("•" * len(s))


def _bill_diff(old: dict, new: dict) -> list:
    changes = []
    skip = {"updated_at", "updated_by_id", "updated_by_name", "edit_history", "_id", "created_at", "created_by_id", "created_by_name", "qr_data_url", "amount_in_words", "details_verified", "details_verified_by", "details_verified_at", "verification_required"}
    for k in sorted(set(old) | set(new)):
        if k in skip:
            continue
        a, b = old.get(k), new.get(k)
        if isinstance(a, dict) or isinstance(b, dict):
            for sk in sorted(set(a or {}) | set(b or {})):
                av, bv = (a or {}).get(sk), (b or {}).get(sk)
                if (av or "") != (bv or ""):
                    if sk in BILL_SENSITIVE:
                        av, bv = _mask_account(av), _mask_account(bv)
                    changes.append({"field": f"{k}.{sk}", "from": av, "to": bv})
        elif k == "items":
            if json.dumps(a or [], sort_keys=True, default=str) != json.dumps(b or [], sort_keys=True, default=str):
                changes.append({"field": "items", "from": f"{len(a or [])} line(s)", "to": f"{len(b or [])} line(s)"})
        elif (a if a not in (None, "") else "") != (b if b not in (None, "") else ""):
            if isinstance(a, float) or isinstance(b, float):
                if abs(_num(a) - _num(b)) < 0.005:
                    continue
            changes.append({"field": k, "from": a, "to": b})
    return changes


# ---------- Company profiles & bank accounts (defaults for future invoices) ----------
class CompanyProfileFullIn(BaseModel):
    label: Optional[str] = ""
    company_name: str
    logo_url: Optional[str] = ""
    branch: Optional[str] = ""
    office_address: Optional[str] = ""
    mobile: Optional[str] = ""
    email: Optional[str] = ""
    website: Optional[str] = ""
    gstin: Optional[str] = ""
    pan: Optional[str] = ""
    rera_number: Optional[str] = ""
    signatory_name: Optional[str] = ""
    signature_url: Optional[str] = ""
    stamp_url: Optional[str] = ""
    bill_terms: Optional[str] = ""
    is_default: Optional[bool] = False


class BankAccountIn(BaseModel):
    label: Optional[str] = ""
    account_holder: str
    bank_name: Optional[str] = ""
    branch: Optional[str] = ""
    account_number: Optional[str] = ""
    ifsc: Optional[str] = ""
    account_type: Optional[str] = ""
    upi_id: Optional[str] = ""
    is_default: Optional[bool] = False


async def _default_company_snapshot() -> dict:
    prof = await db.company_profiles.find_one({"is_default": True}) or await db.company_profiles.find_one({})
    if prof:
        snap = {k: prof.get(k, "") for k in BILL_COMPANY_FIELDS}
        snap.update({"profile_id": str(prof["_id"]), "signatory_name": prof.get("signatory_name", ""), "signature_url": prof.get("signature_url", ""), "stamp_url": prof.get("stamp_url", "")})
        return snap
    legacy = await _get_company_profile()
    return {**{k: legacy.get(k, "") for k in BILL_COMPANY_FIELDS}, "profile_id": "", "signatory_name": "", "signature_url": "", "stamp_url": ""}


async def _default_bank_snapshot() -> dict:
    acc = await db.bank_accounts.find_one({"is_default": True}) or await db.bank_accounts.find_one({})
    if not acc:
        return {}
    return {**{k: acc.get(k, "") for k in BILL_BANK_FIELDS}, "account_id": str(acc["_id"])}


@api.get("/settings/company-profiles")
async def company_profiles_list(user: dict = Depends(require_role(*BILL_ROLES_EDIT))):
    docs = await db.company_profiles.find({}).sort("created_at", 1).to_list(50)
    banks = await db.bank_accounts.find({}).sort("created_at", 1).to_list(50)
    return {"profiles": [doc_to_out(d) for d in docs], "bank_accounts": [doc_to_out(d) for d in banks], "legacy_company": await _get_company_profile(), "can_manage": (await _bill_perms(user)).get("manage_company_defaults", False)}


@api.post("/settings/company-profiles")
async def company_profile_create(p: CompanyProfileFullIn, user: dict = Depends(get_current_user)):
    await _bill_require(user, "manage_company_defaults")
    doc = {**p.model_dump(), "created_at": now_iso(), "created_by": user.get("name", "")}
    if doc["is_default"] or await db.company_profiles.count_documents({}) == 0:
        await db.company_profiles.update_many({}, {"$set": {"is_default": False}})
        doc["is_default"] = True
    res = await db.company_profiles.insert_one(doc)
    return doc_to_out(await db.company_profiles.find_one({"_id": res.inserted_id}))


@api.put("/settings/company-profiles/{pid}")
async def company_profile_update(pid: str, p: CompanyProfileFullIn, user: dict = Depends(get_current_user)):
    await _bill_require(user, "manage_company_defaults")
    oid = _oid_or_none(pid)
    if not oid or not await db.company_profiles.find_one({"_id": oid}):
        raise HTTPException(404, "Profile not found")
    upd = {**p.model_dump(), "updated_at": now_iso(), "updated_by": user.get("name", "")}
    if upd["is_default"]:
        await db.company_profiles.update_many({"_id": {"$ne": oid}}, {"$set": {"is_default": False}})
    await db.company_profiles.update_one({"_id": oid}, {"$set": upd})
    return doc_to_out(await db.company_profiles.find_one({"_id": oid}))


@api.delete("/settings/company-profiles/{pid}")
async def company_profile_delete(pid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    await _bill_require(user, "manage_company_defaults")
    oid = _oid_or_none(pid)
    r = await db.company_profiles.delete_one({"_id": oid}) if oid else None
    if not r or r.deleted_count == 0:
        raise HTTPException(404, "Profile not found")
    return {"ok": True}


@api.post("/settings/bank-accounts")
async def bank_account_create(p: BankAccountIn, user: dict = Depends(get_current_user)):
    await _bill_require(user, "manage_company_defaults")
    doc = {**p.model_dump(), "created_at": now_iso(), "created_by": user.get("name", "")}
    if doc["is_default"] or await db.bank_accounts.count_documents({}) == 0:
        await db.bank_accounts.update_many({}, {"$set": {"is_default": False}})
        doc["is_default"] = True
    res = await db.bank_accounts.insert_one(doc)
    return doc_to_out(await db.bank_accounts.find_one({"_id": res.inserted_id}))


@api.put("/settings/bank-accounts/{aid}")
async def bank_account_update(aid: str, p: BankAccountIn, user: dict = Depends(get_current_user)):
    await _bill_require(user, "manage_company_defaults")
    oid = _oid_or_none(aid)
    if not oid or not await db.bank_accounts.find_one({"_id": oid}):
        raise HTTPException(404, "Bank account not found")
    upd = {**p.model_dump(), "updated_at": now_iso(), "updated_by": user.get("name", "")}
    if upd["is_default"]:
        await db.bank_accounts.update_many({"_id": {"$ne": oid}}, {"$set": {"is_default": False}})
    await db.bank_accounts.update_one({"_id": oid}, {"$set": upd})
    return doc_to_out(await db.bank_accounts.find_one({"_id": oid}))


@api.delete("/settings/bank-accounts/{aid}")
async def bank_account_delete(aid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    await _bill_require(user, "manage_company_defaults")
    oid = _oid_or_none(aid)
    r = await db.bank_accounts.delete_one({"_id": oid}) if oid else None
    if not r or r.deleted_count == 0:
        raise HTTPException(404, "Bank account not found")
    return {"ok": True}


@api.post("/bills/assets")
async def bill_asset_upload(request: Request, file: UploadFile = File(...), kind: str = Form("logo"), user: dict = Depends(require_role(*BILL_ROLES_EDIT))):
    """Logo / signature / stamp / payment-QR image for invoices (object storage)."""
    ctype = (file.content_type or "").lower()
    if ctype not in ADS_IMG_TYPES or kind not in ("logo", "signature", "stamp", "qr"):
        raise HTTPException(400, "Upload a JPG/PNG/WEBP image for logo, signature, stamp or qr")
    data = await file.read()
    if len(data) > 4 * 1024 * 1024:
        raise HTTPException(400, "Image must be ≤ 4 MB")
    token = _uuid.uuid4().hex
    result = await run_in_threadpool(_put_object, f"{_STORAGE_APP}/bills/{token}{ADS_IMG_TYPES[ctype]}", data, ctype)
    await db.listing_media.insert_one({"token": token, "storage_path": result["path"], "content_type": ctype, "size": len(data), "uploaded_by": user["id"], "created_at": now_iso(), "kind": f"bill_{kind}"})
    return {"url": f"{_public_base_url(request)}/api/listings/media/{token}", "kind": kind}


@api.get("/bills/{bid}/history")
async def bill_history(bid: str, user: dict = Depends(require_role(*BILL_ROLES_VIEW))):
    oid = _oid_or_none(bid)
    d = await db.bills.find_one({"_id": oid}, {"edit_history": 1, "created_by_name": 1, "created_at": 1}) if oid else None
    if not d:
        raise HTTPException(404, "Not found")
    return {"history": list(reversed(d.get("edit_history") or [])), "created_by_name": d.get("created_by_name"), "created_at": d["created_at"].isoformat() if isinstance(d.get("created_at"), datetime) else d.get("created_at")}


# ---------- Word (.docx) export ----------
async def _bill_image_bytes(url: str) -> Optional[bytes]:
    if not url:
        return None
    if url.startswith("data:image"):
        try:
            return base64.b64decode(url.split(",", 1)[1])
        except Exception:  # noqa: BLE001
            return None
    m = re.search(r"/api/listings/media/([a-f0-9]{32})", url)
    if m:
        media = await db.listing_media.find_one({"token": m.group(1)})
        if media:
            try:
                data, _ct = await run_in_threadpool(_get_object, media["storage_path"])
                return data
            except Exception:  # noqa: BLE001
                return None
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(url)
            return r.content if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/") else None
    except Exception:  # noqa: BLE001
        return None


def _bill_rows(bill: dict, company: dict) -> dict:
    """Shared, blank-field-aware content for PDF and DOCX."""
    def rows(pairs):
        return [(k, v) for k, v in pairs if v not in (None, "", 0, 0.0, "—")]
    bank = bill.get("bank") or {}
    out = {
        "company": rows([("GSTIN", company.get("gstin")), ("PAN", company.get("pan")), ("MahaRERA Reg. No.", company.get("rera_number")), ("Branch", company.get("branch"))]),
        "meta": rows([("Invoice No", bill.get("bill_no")), ("Invoice Date", bill.get("bill_date")), ("Due Date", bill.get("due_date")), ("Reference No", bill.get("reference_number"))]),
        "customer": rows([("Customer Name", bill.get("customer_name")), ("Joint Purchaser", bill.get("joint_purchaser_name")), ("Mobile", bill.get("customer_mobile")), ("Email", bill.get("customer_email")), ("PAN", bill.get("customer_pan")), ("GSTIN", bill.get("customer_gstin")), ("Billing Address", bill.get("customer_address"))]),
        "builder": rows([("Builder Name", bill.get("builder_name")), ("Company", bill.get("builder_company")), ("Builder RERA", bill.get("builder_rera")), ("Mobile", bill.get("builder_mobile")), ("Email", bill.get("builder_email")), ("GST No.", bill.get("builder_gst")), ("Office Address", bill.get("builder_address"))]),
        "property": rows([("Project", bill.get("project_name")), ("Building / Wing", bill.get("building_wing")), ("Flat / Shop No.", bill.get("flat_number")), ("Floor", bill.get("floor")), ("Flat Type", bill.get("flat_type")), ("Carpet Area", f"{_num(bill.get('carpet_area')):g} sq. mtr" if _num(bill.get("carpet_area")) else ""), ("Project RERA", bill.get("project_rera")), ("Property Address", bill.get("property_address"))]),
        "transaction": rows([("Sale / Booking Date", bill.get("sale_booking_date")), ("Agreement Date", bill.get("agreement_date")), ("Agreement Regn. No.", bill.get("agreement_regn_number")), ("Bank / Loan Provider", bill.get("bank_name")),
                             ("Total Agreement Value", _num(bill.get("total_agreement_value")) and f"Rs. {_num(bill.get('total_agreement_value')):,.2f}"), ("Booking Amount", _num(bill.get("booking_amount")) and f"Rs. {_num(bill.get('booking_amount')):,.2f}"),
                             ("Down Payment", _num(bill.get("down_payment")) and f"Rs. {_num(bill.get('down_payment')):,.2f}"), ("Loan Amount", _num(bill.get("loan_amount")) and f"Rs. {_num(bill.get('loan_amount')):,.2f}"), ("Balance (Agreement)", _num(bill.get("balance_amount")) and f"Rs. {_num(bill.get('balance_amount')):,.2f}")]),
        "payment": rows([("Amount Received", f"Rs. {_num(bill.get('amount_received')):,.2f}"), ("Payment Date", bill.get("payment_date")), ("Payment Mode", bill.get("payment_mode")), ("Transaction / UTR / Cheque No.", bill.get("transaction_ref")), ("Balance Due", f"Rs. {_num(bill.get('balance_due')):,.2f}"),
                         ("Payment Status", {"paid": "PAID", "partially_paid": "PARTIALLY PAID", "unpaid": "UNPAID"}.get(bill.get("payment_status"), "UNPAID"))]),
        "bank": rows([("Account Holder", bank.get("account_holder")), ("Bank", bank.get("bank_name")), ("Branch", bank.get("branch")), ("Account No.", bank.get("account_number")), ("IFSC", bank.get("ifsc")), ("Account Type", bank.get("account_type")), ("UPI ID", bank.get("upi_id"))]),
    }
    if bill.get("items"):
        out["charges"] = [(it["description"] or "Service", f"{it['qty']:g}", f"{it['rate']:,.2f}", f"{it['discount']:,.2f}" if it["discount"] else "", f"{it['tax_rate']:g}%" if it["tax_rate"] else "", f"{it['total']:,.2f}") for it in bill["items"]]
        out["totals"] = rows([("Subtotal", f"Rs. {_num(bill.get('subtotal')):,.2f}"), ("Tax / GST", _num(bill.get("tax_total")) and f"Rs. {_num(bill.get('tax_total')):,.2f}")]) + [("FINAL PAYABLE AMOUNT", f"Rs. {_num(bill.get('final_payable')):,.2f}")]
    else:
        ch = [(f"Brokerage ({_num(bill.get('brokerage_pct')):g}% of agreement value)" if _num(bill.get("brokerage_pct")) else "Brokerage / Service Charges", _num(bill.get("brokerage_amount"))), ("Documentation Charges", _num(bill.get("documentation_charges"))), ("Other Charges", _num(bill.get("other_charges"))), ("Tax / GST", _num(bill.get("tax_gst")))]
        out["charges"] = [(k, f"Rs. {v:,.2f}") for k, v in ch if v or k.startswith("Brokerage")]
        if _num(bill.get("discount")):
            out["charges"].append(("Discount", f"- Rs. {_num(bill.get('discount')):,.2f}"))
        out["totals"] = [("FINAL PAYABLE AMOUNT", f"Rs. {_num(bill.get('final_payable')):,.2f}")]
    out["amount_in_words"] = bill.get("amount_in_words") or _amount_in_words(bill.get("final_payable") or 0)
    return out


async def _generate_bill_docx(bill: dict, company: dict) -> bytes:
    from docx import Document
    from docx.shared import Pt, Mm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    def shade(cell, hex_color):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hex_color)
        tcPr.append(shd)

    R = _bill_rows(bill, company)
    doc = Document()
    for s in doc.sections:
        s.left_margin = s.right_margin = Mm(14); s.top_margin = s.bottom_margin = Mm(12)
    style = doc.styles["Normal"]; style.font.name = "Calibri"; style.font.size = Pt(9.5)

    hdr = doc.add_table(rows=1, cols=2); hdr.alignment = WD_TABLE_ALIGNMENT.CENTER
    logo = await _bill_image_bytes(company.get("logo_url") or "") or await run_in_threadpool(_brand_logo_bytes)
    if logo:
        try:
            hdr.cell(0, 0).paragraphs[0].add_run().add_picture(io.BytesIO(logo), width=Mm(30))
        except Exception:  # noqa: BLE001
            pass
    c = hdr.cell(0, 1); shade(c, "0F4C81")
    p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(company.get("company_name") or "PROPERTY HUB"); r.bold = True; r.font.size = Pt(18); r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    sub = c.add_paragraph("Real Estate & Legal Consultancy"); sub.alignment = WD_ALIGN_PARAGRAPH.CENTER; sub.runs[0].font.color.rgb = RGBColor(0xD4, 0xAF, 0x37)
    line = "  ·  ".join(x for x in [company.get("office_address"), f"Mob: {company.get('mobile')}" if company.get("mobile") else "", company.get("email"), company.get("website")] if x)
    cp = c.add_paragraph(line); cp.alignment = WD_ALIGN_PARAGRAPH.CENTER; cp.runs[0].font.size = Pt(8); cp.runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    if R["company"]:
        cp2 = c.add_paragraph("  |  ".join(f"{k}: {v}" for k, v in R["company"])); cp2.alignment = WD_ALIGN_PARAGRAPH.CENTER; cp2.runs[0].font.size = Pt(8); cp2.runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tr = t.add_run("SALE BILL / INVOICE"); tr.bold = True; tr.font.size = Pt(14); tr.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)
    mp = doc.add_paragraph("    ".join(f"{k}: {v}" for k, v in R["meta"])); mp.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def section(title, pairs):
        if not pairs:
            return
        tbl = doc.add_table(rows=1, cols=2); tbl.style = "Table Grid"
        hc = tbl.cell(0, 0).merge(tbl.cell(0, 1)); shade(hc, "0F4C81")
        hr = hc.paragraphs[0].add_run(title); hr.bold = True; hr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for k, v in pairs:
            row = tbl.add_row().cells
            kr = row[0].paragraphs[0].add_run(k); kr.bold = True; kr.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)
            row[1].paragraphs[0].add_run(str(v))
            row[0].width = Mm(55); row[1].width = Mm(127)
        doc.add_paragraph()

    section("CUSTOMER / PURCHASER DETAILS", R["customer"])
    section("BUILDER / DEVELOPER DETAILS", R["builder"])
    section("PROPERTY DETAILS", R["property"])
    section("TRANSACTION DETAILS", R["transaction"])

    if bill.get("items"):
        tbl = doc.add_table(rows=1, cols=6); tbl.style = "Table Grid"
        for i, h in enumerate(["Description", "Qty", "Rate (Rs.)", "Discount", "Tax", "Amount (Rs.)"]):
            cell = tbl.cell(0, i); shade(cell, "0F4C81"); rr = cell.paragraphs[0].add_run(h); rr.bold = True; rr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for rowvals in R["charges"]:
            cells = tbl.add_row().cells
            for i, v in enumerate(rowvals):
                cells[i].paragraphs[0].add_run(str(v))
                if i:
                    cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    else:
        tbl = doc.add_table(rows=1, cols=2); tbl.style = "Table Grid"
        for i, h in enumerate(["PARTICULARS", "AMOUNT (Rs.)"]):
            cell = tbl.cell(0, i); shade(cell, "0F4C81"); rr = cell.paragraphs[0].add_run(h); rr.bold = True; rr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for k, v in R["charges"]:
            cells = tbl.add_row().cells; cells[0].paragraphs[0].add_run(k); cells[1].paragraphs[0].add_run(v); cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for k, v in R["totals"]:
        cells = tbl.add_row().cells
        tgt = cells[0].merge(cells[-2]) if len(cells) > 2 else cells[0]
        kr = tgt.paragraphs[0].add_run(k); kr.bold = True
        vr = cells[-1].paragraphs[0].add_run(v); vr.bold = True; cells[-1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if k.startswith("FINAL"):
            shade(tgt, "D4AF37"); shade(cells[-1], "D4AF37")
    wp = doc.add_paragraph(); wr = wp.add_run(f"Amount in words: {R['amount_in_words']}"); wr.italic = True
    doc.add_paragraph()
    section("PAYMENT DETAILS", R["payment"])
    if R["bank"] or bill.get("qr_data_url"):
        section("COMPANY BANK / PAYMENT DETAILS", R["bank"])
        qr = await _bill_image_bytes(bill.get("qr_data_url") or "")
        if qr:
            qp = doc.add_paragraph(); qp.add_run().add_picture(io.BytesIO(qr), width=Mm(28)); qp.add_run("  Scan to pay via UPI")
    terms_lines = [ln.strip() for ln in (bill.get("terms") or "").split("\n") if ln.strip()]
    if terms_lines:
        section("TERMS & CONDITIONS", [(f"{i + 1}.", ln.lstrip("0123456789. ")) for i, ln in enumerate(terms_lines)])
    if bill.get("remarks"):
        section("NOTES", [("Remarks", bill.get("remarks"))])
    sig = doc.add_table(rows=1, cols=3)
    sig.cell(0, 0).paragraphs[0].add_run(f"Customer Signature\n\n\n___________________\n{bill.get('customer_name') or ''}")
    stamp = await _bill_image_bytes((bill.get("company") or {}).get("stamp_url") or "")
    sc = sig.cell(0, 1); sc.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    if stamp:
        try:
            sc.paragraphs[0].add_run().add_picture(io.BytesIO(stamp), width=Mm(25))
        except Exception:  # noqa: BLE001
            pass
    sc.add_paragraph("Company Stamp").alignment = WD_ALIGN_PARAGRAPH.CENTER
    ac = sig.cell(0, 2); ac.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    sign = await _bill_image_bytes((bill.get("company") or {}).get("signature_url") or "")
    if sign:
        try:
            ac.paragraphs[0].add_run().add_picture(io.BytesIO(sign), width=Mm(30))
        except Exception:  # noqa: BLE001
            pass
    ap = ac.add_paragraph(f"Authorized Signatory\n{(bill.get('company') or {}).get('signatory_name') or ''}\nFor {company.get('company_name') or 'PROPERTY HUB'}"); ap.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    buf = io.BytesIO(); doc.save(buf)
    return buf.getvalue()


def _bill_company_for_output(d: dict) -> dict:
    if not d.get("company"):
        raise HTTPException(409, {"code": "verification_required", "message": "This invoice has no saved company / bank details. Open Edit Invoice, verify the details and save before regenerating."})
    return d["company"]


@api.get("/bills/{bid}/docx")
async def download_bill_docx(bid: str, user: dict = Depends(require_role(*BILL_ROLES_VIEW))):
    await _bill_require(user, "download")
    oid = _oid_or_none(bid)
    d = await db.bills.find_one({"_id": oid}) if oid else None
    if not d:
        raise HTTPException(404, "Not found")
    data = await _generate_bill_docx(d, _bill_company_for_output(d))
    filename = f"Sale_Invoice_{(d.get('bill_no') or bid).replace('/', '-')}.docx"
    return StreamingResponse(iter([data]), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": f'attachment; filename="{filename}"'})





# ---------- Quotation Settings → Bank Account Details (Super Admin / Admin) ----------
class QuotationBankIn(BaseModel):
    account_holder: str = "Shree Samarth Consultancy"
    bank_name: Optional[str] = ""
    account_number: Optional[str] = ""
    confirm_account_number: Optional[str] = ""
    ifsc: Optional[str] = ""
    branch_name: Optional[str] = ""
    account_type: Optional[Literal["Current", "Savings", ""]] = ""
    upi_id: Optional[str] = ""
    qr_url: Optional[str] = ""
    is_default: Optional[bool] = False
    is_active: Optional[bool] = True


def _qbank_out(d: dict) -> dict:
    o = doc_to_out(dict(d))
    o["account_number_masked"] = _mask_account(o.get("account_number"))
    return o


@api.get("/legal/quotation-settings/bank-accounts")
async def quotation_banks_list(user: dict = Depends(require_role("super_admin", "admin", "senior_manager", "manager", "legal", "document_executive", "accountant"))):
    docs = await db.quotation_bank_accounts.find({}).sort("created_at", 1).to_list(50)
    full = user["role"] in ("super_admin", "admin")
    return {"items": [(_qbank_out(d) if full else {**_qbank_out(d), "account_number": _mask_account(d.get("account_number"))}) for d in docs], "can_manage": full}


async def _qbank_validate(p: QuotationBankIn) -> dict:
    body = p.model_dump()
    if not (body["bank_name"] or "").strip() or not (body["account_number"] or "").strip():
        raise HTTPException(400, "Bank name and account number are required")
    if body["account_number"] != (body["confirm_account_number"] or ""):
        raise HTTPException(400, "Account number and confirmation do not match")
    if body["is_default"] and body["is_active"] is False:
        raise HTTPException(400, "An inactive account cannot be the default")
    if body["account_number"] and not re.fullmatch(r"[0-9]{6,20}", body["account_number"]):
        raise HTTPException(400, "Account number must be 6–20 digits")
    if body["ifsc"] and not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", body["ifsc"].upper()):
        raise HTTPException(400, "IFSC must look like HDFC0001234")
    body["ifsc"] = body["ifsc"].upper()
    body.pop("confirm_account_number", None)
    return body


@api.post("/legal/quotation-settings/bank-accounts")
async def quotation_bank_create(p: QuotationBankIn, user: dict = Depends(require_role("super_admin", "admin"))):
    body = await _qbank_validate(p)
    body.update({"created_at": now_iso(), "created_by": user.get("name", "")})
    if body["is_default"] or await db.quotation_bank_accounts.count_documents({}) == 0:
        await db.quotation_bank_accounts.update_many({}, {"$set": {"is_default": False}})
        body["is_default"] = True
    res = await db.quotation_bank_accounts.insert_one(body)
    return _qbank_out(await db.quotation_bank_accounts.find_one({"_id": res.inserted_id}))


@api.put("/legal/quotation-settings/bank-accounts/{aid}")
async def quotation_bank_update(aid: str, p: QuotationBankIn, user: dict = Depends(require_role("super_admin", "admin"))):
    oid = _oid_or_none(aid)
    if not oid or not await db.quotation_bank_accounts.find_one({"_id": oid}):
        raise HTTPException(404, "Bank account not found")
    body = await _qbank_validate(p)
    body.update({"updated_at": now_iso(), "updated_by": user.get("name", "")})
    if body["is_default"]:
        await db.quotation_bank_accounts.update_many({"_id": {"$ne": oid}}, {"$set": {"is_default": False}})
    await db.quotation_bank_accounts.update_one({"_id": oid}, {"$set": body})
    return _qbank_out(await db.quotation_bank_accounts.find_one({"_id": oid}))


@api.patch("/legal/quotation-settings/bank-accounts/{aid}/active")
async def quotation_bank_toggle(aid: str, user: dict = Depends(require_role("super_admin", "admin"))):
    oid = _oid_or_none(aid)
    d = await db.quotation_bank_accounts.find_one({"_id": oid}) if oid else None
    if not d:
        raise HTTPException(404, "Bank account not found")
    turning_off = d.get("is_active", True)
    sets = {"is_active": not turning_off, "updated_at": now_iso()}
    if turning_off and d.get("is_default"):
        sets["is_default"] = False
        other = await db.quotation_bank_accounts.find_one({"_id": {"$ne": oid}, "is_active": {"$ne": False}}, sort=[("created_at", 1)])
        if other:
            await db.quotation_bank_accounts.update_one({"_id": other["_id"]}, {"$set": {"is_default": True}})
    await db.quotation_bank_accounts.update_one({"_id": oid}, {"$set": sets})
    return _qbank_out(await db.quotation_bank_accounts.find_one({"_id": oid}))




# ==========================================================================
# WHATSAPP CLIENT RETENTION & AUTOMATION
# ==========================================================================
RET_MANAGE_ROLES = ("super_admin", "admin")
RET_VIEW_ROLES = ("super_admin", "admin", "senior_manager", "manager", "team_leader", "telecaller", "sales_executive", "reception")
RET_EVENTS = {"registration": ("Registration Day", 0, "registration_date"), "possession": ("Possession Day", 0, "possession_date"), "post7": ("7 Days After Possession", 7, "possession_date"), "post30": ("30 Days After Possession", 30, "possession_date"),
              "post90": ("90 Days Feedback", 90, "possession_date"), "post180": ("180 Days Local Updates", 180, "possession_date"), "home_anniversary": ("Home Anniversary", 365, "possession_date"), "birthday": ("Birthday", 0, "date_of_birth"), "marriage_anniversary": ("Marriage Anniversary", 0, "marriage_anniversary"), "festival": ("Festival Greeting", 0, None), "referral": ("Referral Request", 0, None)}
RET_YEARLY = {"home_anniversary", "birthday", "marriage_anniversary"}
RET_DEFAULT_TEMPLATES = {
    "registration": "Dear {{customer_name}} Ji,\nNaye ghar ki bahut bahut badhai!\n{{company_name}} par bharosa karne ke liye dhanyavaad. Registration se possession tak kisi bhi sahayata ke liye hum aapke saath hain.\nRegards,\n{{company_name}}",
    "possession": "Dear {{customer_name}} Ji,\nAapke naye ghar aur Griha Pravesh ki hardik shubhkamnayein. Aapka ghar sada khushiyon se bhara rahe.\nRegards,\n{{company_name}}",
    "post7": "Dear {{customer_name}} Ji,\nAap apne naye ghar mein settle ho gaye? Society, bijli, pani ya kisi bhi documentation ke liye sahayata chahiye toh humein batayein.\nRegards,\n{{company_name}}",
    "post30": "Dear {{customer_name}} Ji,\nSociety name transfer, share certificate, electricity bill name transfer aur property tax update ke liye agar sahayata chahiye toh {{company_name}} se sampark karein.",
    "post90": "Dear {{customer_name}} Ji,\n{{company_name}} ke saath aapka experience kaisa raha? Aapka feedback hamare liye bahut mahatvapurna hai.",
    "post180": "Dear {{customer_name}} Ji,\n{{property_name}} ke aas-paas ke naye developments ki jaankari: [admin verifies & edits before sending].\nRegards,\n{{company_name}}",
    "birthday": "Happy Birthday {{customer_name}} Ji!\n{{company_name}} ki taraf se aapko janamdin ki hardik shubhkamnayein.",
    "marriage_anniversary": "Dear {{customer_name}} Ji,\nAapki shaadi ki saalgirah par {{company_name}} ki taraf se hardik shubhkamnayein.",
    "home_anniversary": "Dear {{customer_name}} Ji,\nAapke naye ghar ko ek saal poora hone par hardik badhai!\nRegards,\n{{company_name}}",
    "festival": "Dear {{customer_name}} Ji,\n{{festival_name}} ki hardik shubhkamnayein! Aapka ghar khushiyon aur samriddhi se bhara rahe.\nRegards,\n{{company_name}}",
    "referral": "Dear {{customer_name}} Ji,\nAgar aapke kisi dost ya parivar mein koi property kharidna, bechna ya rent par lena chahta hai, toh {{company_name}} unki sahayata karne ke liye taiyar hai.\nAapke bharose ke liye dhanyavaad.",
}
RET_DEFAULT_FESTIVALS = ["New Year", "Makar Sankranti", "Holi", "Gudi Padwa", "Eid", "Raksha Bandhan", "Ganesh Chaturthi", "Navratri", "Dussehra", "Dhanteras", "Diwali", "Christmas"]
RET_REFERRAL_STATUSES = ["new", "contacted", "follow_up", "site_visit", "booking", "converted", "closed"]
RET_MSG_OPEN = ("scheduled", "needs_review", "pending_manual")


def _ret_can_manage(user: dict) -> bool:
    return user["role"] in RET_MANAGE_ROLES


def _ret_require_view(user: dict):
    if user["role"] not in RET_VIEW_ROLES:
        raise HTTPException(403, "No access to Client Retention")


async def _ret_settings() -> dict:
    d = await db.settings.find_one({"_id": "retention"}) or {}
    base = {"automation_enabled": True, "paused": False, "email_enabled": True, "send_start": "09:30", "send_end": "20:00", "min_gap_days": 2, "company_name": "Property Hub Group", "company_mobile": COMPANY_INFO.get("phone", ""), "api": {"phone_number_id": "", "waba_id": "", "template_map": {}}, "referral_requires_feedback": True}
    return {**base, **{k: v for k, v in d.items() if k in base}}


def _ret_api_env() -> dict:
    return {"token": (os.environ.get("WHATSAPP_ACCESS_TOKEN") or "").strip(), "app_secret": (os.environ.get("WHATSAPP_APP_SECRET") or "").strip(), "verify": (os.environ.get("WHATSAPP_VERIFY_TOKEN") or "").strip()}


async def _ret_scope(user: dict) -> dict:
    alive = {"deleted_at": {"$exists": False}}
    if _ret_can_manage(user):
        return alive
    if user["role"] in ("senior_manager", "manager", "team_leader"):
        ids = set(await _subtree_ids(user["id"])) | {user["id"]}
        return _and_q(alive, {"$or": [{"assigned_staff_id": {"$in": list(ids)}}, {"created_by": user["id"]}]})
    return _and_q(alive, {"$or": [{"assigned_staff_id": user["id"]}, {"created_by": user["id"]}]})


async def _ret_customer_in_scope(cid: str, user: dict) -> dict:
    oid = _oid_or_none(cid)
    c = await db.retention_customers.find_one(_and_q({"_id": oid}, await _ret_scope(user))) if oid else None
    if not c:
        raise HTTPException(404, "Customer not found")
    return c


async def _ret_audit(user: Optional[dict], action: str, target: str, details: str = ""):
    await db.retention_audit.insert_one({"user_id": (user or {}).get("id"), "user_name": (user or {}).get("name", "system"), "action": action, "target": str(target), "details": details[:500], "at": now_iso(), "at_ist": _ist_now().strftime("%Y-%m-%d %H:%M IST")})


def _ret_render(body: str, cust: dict, settings: dict, extra: Optional[dict] = None) -> str:
    v = {"customer_name": cust.get("name", ""), "property_name": cust.get("property_name", ""), "flat_number": cust.get("flat_number", ""), "staff_name": cust.get("assigned_staff_name", ""), "company_name": settings.get("company_name", ""), "company_mobile": settings.get("company_mobile", ""), "possession_date": cust.get("possession_date", ""), **(extra or {})}
    out = body or ""
    for k, val in v.items():
        out = out.replace("{{" + k + "}}", str(val or ""))
    return out


async def _ret_template(key: str) -> dict:
    t = await db.retention_templates.find_one({"key": key})
    return {"email_subject": "", "email_hero_url": "", **(t or {"key": key, "name": RET_EVENTS.get(key, (key,))[0], "body": RET_DEFAULT_TEMPLATES.get(key, ""), "enabled": True, "api_template_name": ""})}


def _ret_next_yearly(date_str: str, today: date) -> Optional[str]:
    try:
        d = date.fromisoformat(date_str[:10])
    except (TypeError, ValueError):
        return None
    for yr in (today.year, today.year + 1):
        try:
            cand = d.replace(year=yr)
        except ValueError:
            cand = d.replace(year=yr, day=28)
        if cand >= today:
            return cand.isoformat()
    return None


async def _ret_build_schedule(cust: dict, user: Optional[dict] = None) -> int:
    """Create future (never past) scheduled messages for a customer; idempotent per (customer, event, date)."""
    today = _ist_now().date()
    settings = await _ret_settings()
    plan = []
    for key, (label, offset, field) in RET_EVENTS.items():
        if key in ("festival", "referral") or not field or not cust.get(field):
            continue
        if key in RET_YEARLY:
            base = cust[field]
            floor_day = today
            if key == "home_anniversary":
                try:
                    first = date.fromisoformat(cust[field][:10]) + timedelta(days=365)
                except ValueError:
                    continue
                base, floor_day = first.isoformat(), max(today, first)
            nxt = _ret_next_yearly(base, floor_day)
            if nxt:
                plan.append((key, nxt))
        else:
            try:
                d = date.fromisoformat(cust[field][:10]) + timedelta(days=offset)
            except ValueError:
                continue
            if d >= today:
                plan.append((key, d.isoformat()))
    for f in await db.retention_festivals.find({"enabled": {"$ne": False}}).to_list(100):
        if f.get("date") and f["date"] >= today.isoformat() and (not cust.get("preferred_festivals") or f["name"] in cust["preferred_festivals"]):
            plan.append(("festival", f["date"], f))
    created = 0
    photo = await _ret_property_photo(cust) if plan else ""
    for item in plan:
        key, d = item[0], item[1]
        if await db.retention_messages.find_one({"customer_id": cust["id"], "event": key, "date": d, "status": {"$nin": ["cancelled"]}}):
            continue
        tpl = await _ret_template(key)
        if not tpl.get("enabled", True):
            continue
        extra = {"festival_name": item[2]["name"]} if key == "festival" else {}
        body_tpl = (item[2].get("message") or tpl["body"]) if key == "festival" else tpl["body"]
        await db.retention_messages.insert_one({"customer_id": cust["id"], "customer_name": cust.get("name"), "mobile": cust.get("whatsapp_mobile"), "event": key, "event_label": RET_EVENTS[key][0] if key != "festival" else f"Festival: {item[2]['name']}", "date": d, "time": settings["send_start"],
                                                "body": _ret_render(body_tpl, cust, settings, extra), "image_url": (item[2].get("image_url") or photo) if key == "festival" else photo, "image_source": "festival" if key == "festival" and item[2].get("image_url") else ("property" if photo else ""), "status": "needs_review" if key == "post180" else "scheduled", "channel": None, "assigned_staff_id": cust.get("assigned_staff_id", ""), "assigned_staff_name": cust.get("assigned_staff_name", ""),
                                                "property_name": cust.get("property_name", ""), "branch": cust.get("branch", ""), "created_at": now_iso(), "created_by": (user or {}).get("id", "system"), "attempts": 0})
        created += 1
    return created


async def _ret_resync_festival_schedules():
    """Festival added/changed/disabled: cancel stale festival greetings and (re)build for consented customers."""
    today = _ist_now().date().isoformat()
    fests = {(f["name"], f["date"]): f for f in await db.retention_festivals.find({"enabled": {"$ne": False}}).to_list(200) if f.get("date")}
    settings = await _ret_settings()
    tpl = await _ret_template("festival")
    async for m in db.retention_messages.find({"event": "festival", "status": "scheduled", "date": {"$gte": today}}):
        name = (m.get("event_label") or "").replace("Festival: ", "", 1)
        f = fests.get((name, m["date"]))
        if not f:
            await db.retention_messages.update_one({"_id": m["_id"]}, {"$set": {"status": "cancelled", "cancel_reason": "festival changed/disabled"}})
            continue
        c = await db.retention_customers.find_one({"_id": _oid_or_none(m["customer_id"])})
        if c and not m.get("edited_at"):
            body = _ret_render(f.get("message") or tpl["body"], {**c, "id": m["customer_id"]}, settings, {"festival_name": name})
            img = f.get("image_url") or (m.get("image_url") if m.get("image_source") == "property" else "") or ""
            if body != m.get("body") or img != (m.get("image_url") or ""):
                await db.retention_messages.update_one({"_id": m["_id"]}, {"$set": {"body": body, "image_url": img, "image_source": "festival" if f.get("image_url") else m.get("image_source", "")}})
    async for c in db.retention_customers.find({"deleted_at": {"$exists": False}, "consent": "granted", "do_not_contact": {"$ne": True}}):
        await _ret_build_schedule({**c, "id": str(c["_id"])})


def _ret_customer_out(d: dict) -> dict:
    o = doc_to_out(dict(d))
    o["can_message"] = o.get("consent") == "granted" and not o.get("do_not_contact")
    return o


class RetCustomerIn(BaseModel):
    name: str
    whatsapp_mobile: Mobile
    email: Optional[str] = ""
    email_enabled: Optional[bool] = True
    property_name: Optional[str] = ""
    property_image_url: Optional[str] = ""

    @field_validator("property_image_url")
    @classmethod
    def _img_shape(cls, v):
        v = (v or "").strip()
        if v and not v.startswith("https://"):
            raise ValueError("Photo link must start with https://")
        return v

    @field_validator("email")
    @classmethod
    def _email_shape(cls, v):
        v = (v or "").strip().lower()
        if v and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", v):
            raise ValueError("Enter a valid email address")
        return v
    flat_number: Optional[str] = ""
    assigned_staff_id: Optional[str] = ""
    booking_date: Optional[str] = ""
    registration_date: Optional[str] = ""
    possession_date: Optional[str] = ""
    date_of_birth: Optional[str] = ""
    marriage_anniversary: Optional[str] = ""
    preferred_language: Literal["hindi", "marathi", "english"] = "hindi"
    preferred_festivals: List[str] = []
    consent: Literal["granted", "not_asked", "opted_out"] = "not_asked"
    do_not_contact: Optional[bool] = False
    branch: Optional[str] = ""
    lead_id: Optional[str] = ""
    feedback: Optional[str] = ""
    feedback_rating: Optional[int] = None
    referral_status: Optional[str] = "not_asked"
    next_contact_date: Optional[str] = ""
    notes: Optional[str] = ""


async def _ret_staff_name(uid: str) -> str:
    oid = _oid_or_none(uid)
    u = await db.users.find_one({"_id": oid}, {"name": 1}) if oid else None
    return (u or {}).get("name", "")


@api.get("/retention/customers")
async def ret_customers(q: Optional[str] = None, limit: int = 300, user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    query = await _ret_scope(user)
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        query = _and_q(query, {"$or": [{"name": rx}, {"whatsapp_mobile": rx}, {"property_name": rx}, {"flat_number": rx}]})
    docs = await db.retention_customers.find(query).sort("created_at", -1).limit(max(1, min(limit, 1000))).to_list(1000)
    return {"items": [_ret_customer_out(d) for d in docs], "can_manage": _ret_can_manage(user)}


@api.post("/retention/customers")
async def ret_customer_create(p: RetCustomerIn, user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    if await db.retention_customers.find_one({"whatsapp_mobile": p.whatsapp_mobile, "deleted_at": {"$exists": False}}):
        raise HTTPException(409, "A retention customer with this WhatsApp number already exists")
    doc = {**p.model_dump(), "assigned_staff_name": await _ret_staff_name(p.assigned_staff_id) if p.assigned_staff_id else "", "last_contact_date": "", "created_at": now_iso(), "created_by": user["id"], "consent_history": [{"status": p.consent, "at": now_iso(), "by": user.get("name", "")}]}
    res = await db.retention_customers.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    n = await _ret_build_schedule(doc, user)
    await _ret_audit(user, "customer_create", doc["id"], f"{p.name} · {n} messages scheduled")
    return {**_ret_customer_out(await db.retention_customers.find_one({"_id": res.inserted_id})), "scheduled": n}


@api.put("/retention/customers/{cid}")
async def ret_customer_update(cid: str, p: RetCustomerIn, user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    oid = _oid_or_none(cid)
    d = await db.retention_customers.find_one(_and_q({"_id": oid}, await _ret_scope(user))) if oid else None
    if not d:
        raise HTTPException(404, "Customer not found")
    upd = {**p.model_dump(), "assigned_staff_name": await _ret_staff_name(p.assigned_staff_id) if p.assigned_staff_id else "", "updated_at": now_iso()}
    push = {}
    if p.consent != d.get("consent"):
        push["consent_history"] = {"status": p.consent, "at": now_iso(), "by": user.get("name", "")}
    await db.retention_customers.update_one({"_id": oid}, {"$set": upd, **({"$push": push} if push else {})})
    photos_refreshed = 0
    if (p.property_image_url or "") != (d.get("property_image_url") or "") or (p.property_name or "") != (d.get("property_name") or "") or (p.lead_id or "") != (d.get("lead_id") or ""):
        new_photo = await _ret_property_photo({**d, **upd})
        r_ = await db.retention_messages.update_many({"customer_id": cid, "status": {"$in": ["scheduled", "needs_review", "pending_manual"]}, "$or": [{"image_source": "property"}, {"image_url": {"$in": ["", None]}}]},
                                                     {"$set": {"image_url": new_photo, "image_source": "property" if new_photo else ""}})
        photos_refreshed = r_.modified_count
    cancelled = 0
    if p.consent == "opted_out" or p.do_not_contact:
        r = await db.retention_messages.update_many({"customer_id": cid, "status": {"$in": list(RET_MSG_OPEN)}}, {"$set": {"status": "cancelled", "cancel_reason": "consent withdrawn / do not contact", "updated_at": now_iso()}})
        cancelled = r.modified_count
    else:
        # dates may have changed → drop future untouched auto-schedules and rebuild
        await db.retention_messages.update_many({"customer_id": cid, "status": "scheduled", "manual": {"$ne": True}, "date": {"$gte": _ist_now().date().isoformat()}}, {"$set": {"status": "cancelled", "cancel_reason": "customer dates updated — rescheduled"}})
        doc = {**d, **upd, "id": cid}
        await _ret_build_schedule(doc, user)
    await _ret_audit(user, "customer_update", cid, f"consent={p.consent} cancelled={cancelled} photos_refreshed={photos_refreshed}")
    return {**_ret_customer_out(await db.retention_customers.find_one({"_id": oid})), "photos_refreshed": photos_refreshed}


@api.delete("/retention/customers/{cid}")
async def ret_customer_delete(cid: str, user: dict = Depends(require_role(*RET_MANAGE_ROLES))):
    oid = _oid_or_none(cid)
    if not oid or not await db.retention_customers.find_one({"_id": oid}):
        raise HTTPException(404, "Customer not found")
    await db.retention_customers.update_one({"_id": oid}, {"$set": {"deleted_at": now_iso(), "deleted_by": user["id"]}})
    await db.retention_messages.update_many({"customer_id": cid, "status": {"$in": list(RET_MSG_OPEN)}}, {"$set": {"status": "cancelled", "cancel_reason": "customer removed"}})
    await _ret_audit(user, "customer_delete", cid)
    return {"ok": True}


@api.post("/retention/customers/import-leads")
async def ret_import_leads(user: dict = Depends(require_role(*RET_MANAGE_ROLES))):
    """Booked / sold leads → retention customers (consent 'not_asked' until confirmed; no historical messages)."""
    booked = ["booking", "booked", "sale_agreement", "loan_documentation", "loan_sanction", "loan_disbursement", "key_handover", "handover_key", "closed_won", "won"]
    leads = await db.leads.find({"stage": {"$in": booked}, "deleted_at": {"$exists": False}}).to_list(5000)
    created = 0
    for l in leads:
        phone = l.get("phone") or ""
        if not phone or await db.retention_customers.find_one({"$or": [{"whatsapp_mobile": phone}, {"lead_id": str(l["_id"])}]}):
            continue
        doc = {"name": l.get("name", ""), "whatsapp_mobile": phone, "property_name": l.get("interest") or "", "flat_number": "", "assigned_staff_id": l.get("assigned_to") or "", "assigned_staff_name": l.get("assigned_to_name") or "", "booking_date": (l.get("booked_at") or l.get("updated_at") or "")[:10], "registration_date": "", "possession_date": "",
               "date_of_birth": "", "marriage_anniversary": "", "preferred_language": "hindi", "preferred_festivals": [], "consent": "not_asked", "do_not_contact": False, "branch": l.get("branch", ""), "lead_id": str(l["_id"]), "feedback": "", "referral_status": "not_asked", "next_contact_date": "", "notes": "Imported from CRM lead", "created_at": now_iso(), "created_by": user["id"], "consent_history": []}
        res = await db.retention_customers.insert_one(doc)
        doc["id"] = str(res.inserted_id)
        await _ret_build_schedule(doc, user)
        created += 1
    await _ret_audit(user, "import_leads", "", f"{created} customers created from {len(leads)} booked leads")
    return {"created": created, "scanned": len(leads)}


@api.post("/retention/customers/import-file")
async def ret_import_file(file: UploadFile = File(...), user: dict = Depends(require_role(*RET_MANAGE_ROLES))):
    rows = await _load_rows_from_upload(file, None)
    created, skipped = 0, []
    for i, r in enumerate(rows, start=2):
        g = {str(k).strip().lower().replace(" ", "_"): (str(v).strip() if v is not None else "") for k, v in r.items()}
        name, mob = g.get("customer_name") or g.get("name"), g.get("whatsapp_mobile") or g.get("mobile") or g.get("phone")
        try:
            mob = _normalize_mobile(mob or "", True)
        except ValueError:
            skipped.append(f"row {i}: invalid mobile"); continue
        if not name or await db.retention_customers.find_one({"whatsapp_mobile": mob, "deleted_at": {"$exists": False}}):
            skipped.append(f"row {i}: missing name or duplicate"); continue
        doc = {"name": name, "whatsapp_mobile": mob, "property_name": g.get("property_name", ""), "flat_number": g.get("flat_number", ""), "assigned_staff_id": "", "assigned_staff_name": g.get("assigned_staff", ""), "booking_date": g.get("booking_date", "")[:10], "registration_date": g.get("registration_date", "")[:10], "possession_date": g.get("possession_date", "")[:10],
               "date_of_birth": g.get("date_of_birth", "")[:10], "marriage_anniversary": g.get("marriage_anniversary", "")[:10], "preferred_language": (g.get("preferred_language") or "hindi").lower() if (g.get("preferred_language") or "hindi").lower() in ("hindi", "marathi", "english") else "hindi", "preferred_festivals": [x.strip() for x in g.get("preferred_festivals", "").split(",") if x.strip()],
               "consent": "granted" if g.get("whatsapp_consent", "").lower() in ("yes", "granted", "true", "1") else "not_asked", "do_not_contact": False, "branch": g.get("branch", ""), "lead_id": "", "feedback": "", "referral_status": "not_asked", "next_contact_date": "", "notes": "Imported from file", "created_at": now_iso(), "created_by": user["id"], "consent_history": []}
        res = await db.retention_customers.insert_one(doc)
        doc["id"] = str(res.inserted_id)
        await _ret_build_schedule(doc, user)
        created += 1
    await _ret_audit(user, "import_file", "", f"{created} created, {len(skipped)} skipped")
    return {"created": created, "skipped": skipped[:50]}


# ---------- messages ----------
def _ret_wa_link(mobile: str, body: str) -> str:
    from urllib.parse import quote
    return f"https://wa.me/91{mobile}?text={quote(body or '')}"


@api.get("/retention/messages")
async def ret_messages(status: Optional[str] = None, event: Optional[str] = None, date_from: Optional[str] = None, date_to: Optional[str] = None, staff: Optional[str] = None, property_name: Optional[str] = None, branch: Optional[str] = None, limit: int = 300, user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    q: dict = {}
    if status:
        q["status"] = {"$in": status.split(",")}
    if event:
        q["event"] = event
    if date_from or date_to:
        q["date"] = {**({"$gte": date_from} if date_from else {}), **({"$lte": date_to} if date_to else {})}
    if staff:
        q["assigned_staff_id"] = staff
    if property_name:
        q["property_name"] = {"$regex": re.escape(property_name), "$options": "i"}
    if branch:
        q["branch"] = branch
    if not _ret_can_manage(user):
        ids = [str(c["_id"]) for c in await db.retention_customers.find(await _ret_scope(user), {"_id": 1}).to_list(5000)]
        q["customer_id"] = {"$in": ids}
    docs = await db.retention_messages.find(q).sort([("date", 1), ("time", 1)]).limit(max(1, min(limit, 1000))).to_list(1000)
    out = []
    for d in docs:
        o = doc_to_out(d)
        o["wa_link"] = _ret_wa_link(o.get("mobile", ""), o.get("body", "")) if o.get("mobile") else ""
        out.append(o)
    return {"items": out}


class RetMsgIn(BaseModel):
    customer_id: str
    body: str
    date: Optional[str] = ""
    time: Optional[str] = ""
    event: Optional[str] = "manual"
    image_url: Optional[str] = ""
    pdf_url: Optional[str] = ""


@api.post("/retention/messages")
async def ret_message_create(p: RetMsgIn, user: dict = Depends(get_current_user)):
    """Schedule Message (date given) or Send Now (no date → pending_manual with wa.me link / API send)."""
    _ret_require_view(user)
    oid = _oid_or_none(p.customer_id)
    c = await db.retention_customers.find_one(_and_q({"_id": oid, "deleted_at": {"$exists": False}}, await _ret_scope(user))) if oid else None
    if not c:
        raise HTTPException(404, "Customer not found")
    if c.get("consent") != "granted" or c.get("do_not_contact"):
        raise HTTPException(409, "Customer has not given WhatsApp consent (or is marked Do Not Contact)")
    settings = await _ret_settings()
    body = _ret_render(p.body, {**c, "id": p.customer_id}, settings)
    today = _ist_now().date().isoformat()
    photo = p.image_url or await _ret_property_photo(c)
    doc = {"customer_id": p.customer_id, "customer_name": c.get("name"), "mobile": c.get("whatsapp_mobile"), "event": p.event or "manual", "event_label": RET_EVENTS.get(p.event, (p.event or "Manual message",))[0], "date": p.date or today, "time": p.time or _ist_now().strftime("%H:%M"), "body": body, "image_url": photo or "", "image_source": "upload" if p.image_url else ("property" if photo else ""), "pdf_url": p.pdf_url or "",
           "status": "scheduled" if p.date and p.date > today else "pending_manual", "manual": True, "channel": None, "assigned_staff_id": c.get("assigned_staff_id", ""), "assigned_staff_name": c.get("assigned_staff_name", ""), "property_name": c.get("property_name", ""), "branch": c.get("branch", ""), "created_at": now_iso(), "created_by": user["id"], "attempts": 0}
    res = await db.retention_messages.insert_one(doc)
    await _ret_audit(user, "message_create", str(res.inserted_id), f"{doc['status']} {doc['date']}")
    if doc["status"] == "pending_manual":
        await _ret_email_copy({**doc, "_id": res.inserted_id}, c, settings)
    o = doc_to_out(await db.retention_messages.find_one({"_id": res.inserted_id}))
    o["wa_link"] = _ret_wa_link(o["mobile"], o["body"])
    return o


class RetMsgAction(BaseModel):
    action: Literal["preview", "edit", "cancel", "reschedule", "mark_sent", "approve", "retry", "send_api"]
    body: Optional[str] = None
    date: Optional[str] = None
    time: Optional[str] = None
    note: Optional[str] = ""


async def _ret_send_api(m: dict, settings: dict) -> dict:
    env = _ret_api_env()
    pid = (settings.get("api") or {}).get("phone_number_id")
    if not env["token"] or not pid:
        raise HTTPException(503, "WhatsApp Business API is not configured — add WHATSAPP_ACCESS_TOKEN and the phone number ID in Retention Settings")
    tmap = (settings.get("api") or {}).get("template_map") or {}
    tname = tmap.get(m.get("event"))
    payload: dict = {"messaging_product": "whatsapp", "to": f"91{m['mobile']}"}
    if tname:
        payload.update({"type": "template", "template": {"name": tname, "language": {"code": "en"}, "components": [{"type": "body", "parameters": [{"type": "text", "text": m.get("customer_name") or ""}]}]}})
    elif m.get("image_url"):
        payload.update({"type": "image", "image": {"link": m["image_url"], "caption": m.get("body", "")[:1024]}})
    elif m.get("pdf_url"):
        payload.update({"type": "document", "document": {"link": m["pdf_url"], "caption": m.get("body", "")[:1024]}})
    else:
        payload.update({"type": "text", "text": {"body": m.get("body", "")[:4096]}})
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{META_GRAPH_URL}/{META_API_VERSION}/{pid}/messages", json=payload, headers={"Authorization": f"Bearer {env['token']}"})
    body = r.json() if r.content else {}
    if r.is_error or "error" in body:
        err = (body.get("error") or {}).get("message", r.text[:200])
        return {"ok": False, "error": err, "code": (body.get("error") or {}).get("code")}
    return {"ok": True, "wamid": ((body.get("messages") or [{}])[0]).get("id", "")}


@api.post("/retention/messages/{mid}/action")
async def ret_message_action(mid: str, p: RetMsgAction, user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    oid = _oid_or_none(mid)
    m = await db.retention_messages.find_one({"_id": oid}) if oid else None
    if not m:
        raise HTTPException(404, "Message not found")
    if not _ret_can_manage(user) and m.get("created_by") != user["id"]:
        try:
            await _ret_customer_in_scope(m["customer_id"], user)
        except HTTPException:
            raise HTTPException(403, "Not your customer")
    settings = await _ret_settings()
    sets: dict = {"updated_at": now_iso()}
    if p.action == "preview":
        return {"body": m.get("body"), "wa_link": _ret_wa_link(m["mobile"], m.get("body", "")), "image_url": m.get("image_url"), "pdf_url": m.get("pdf_url")}
    if m["status"] in ("sent_manual", "sent_api", "delivered", "read") and p.action not in ("preview",):
        raise HTTPException(409, "Message already sent")
    if p.action == "edit":
        sets["body"] = p.body or m.get("body")
        sets["edited_at"] = now_iso()
        if m["status"] == "needs_review":
            sets["status"] = "needs_review"
    elif p.action == "approve":
        if not _ret_can_manage(user):
            raise HTTPException(403, "Only Admin can approve local-update messages")
        sets.update({"status": "scheduled", "approved_by": user.get("name", ""), "approved_at": now_iso(), **({"body": p.body} if p.body else {})})
    elif p.action == "cancel":
        sets.update({"status": "cancelled", "cancel_reason": p.note or "cancelled by staff"})
    elif p.action == "reschedule":
        if not p.date:
            raise HTTPException(400, "date required")
        sets.update({"date": p.date, "time": p.time or m.get("time"), "status": "scheduled", "task_id": None})
    elif p.action == "mark_sent":
        sets.update({"status": "sent_manual", "channel": "click_to_chat", "sent_at": now_iso(), "sent_by": user.get("name", ""), "note": p.note or ""})
        await db.retention_customers.update_one({"_id": ObjectId(m["customer_id"])}, {"$set": {"last_contact_date": _ist_now().date().isoformat()}})
        if m.get("task_id"):
            await db.tasks.update_one({"_id": _oid_or_none(m["task_id"])}, {"$set": {"status": "completed", "completed_at": now_iso()}})
    elif p.action in ("send_api", "retry"):
        c = await db.retention_customers.find_one({"_id": ObjectId(m["customer_id"])})
        if not c or c.get("consent") != "granted" or c.get("do_not_contact"):
            raise HTTPException(409, "Customer consent missing")
        res = await _ret_send_api(m, settings)
        if res["ok"]:
            sets.update({"status": "sent_api", "channel": "api", "wamid": res["wamid"], "sent_at": now_iso(), "sent_by": user.get("name", "")})
            await db.retention_customers.update_one({"_id": c["_id"]}, {"$set": {"last_contact_date": _ist_now().date().isoformat()}})
        else:
            sets.update({"status": "failed", "error": res["error"], "attempts": int(m.get("attempts", 0)) + 1})
    await db.retention_messages.update_one({"_id": oid}, {"$set": sets})
    await _ret_audit(user, f"message_{p.action}", mid, json.dumps({k: v for k, v in sets.items() if k in ("status", "date", "error")}))
    o = doc_to_out(await db.retention_messages.find_one({"_id": oid}))
    o["wa_link"] = _ret_wa_link(o["mobile"], o.get("body", ""))
    return o


def _ret_email_ok(c: dict, settings: dict) -> bool:
    return bool(settings.get("email_enabled", True) and c.get("email") and c.get("email_enabled", True) and c.get("consent") == "granted" and not c.get("do_not_contact"))


def _first_https(imgs) -> str:
    return next((i for i in (imgs or []) if isinstance(i, str) and i.startswith("https://")), "")


async def _ret_property_photo(c: dict) -> str:
    """Photo of the customer's own property: admin-picked photo → property/listing linked to their lead → title match on the property name."""
    if (c.get("property_image_url") or "").startswith("https://"):
        return c["property_image_url"]
    lead = await db.leads.find_one({"_id": _oid_or_none(c.get("lead_id"))}, {"property_id": 1}) if _oid_or_none(c.get("lead_id")) else None
    pid = _oid_or_none((lead or {}).get("property_id"))
    if pid:
        p = await db.properties.find_one({"_id": pid}, {"images": 1})
        if p and _first_https(p.get("images")):
            return _first_https(p["images"])
        l_ = await db.listings.find_one({"_id": pid}, {"photos": 1})
        if l_ and _first_https(l_.get("photos")):
            return _first_https(l_["photos"])
    if c.get("property_name"):
        rx = {"$regex": re.escape(c["property_name"][:60]), "$options": "i"}
        p = await db.properties.find_one({"title": rx}, {"images": 1})
        if p and _first_https(p.get("images")):
            return _first_https(p["images"])
        l_ = await db.listings.find_one({"title": rx}, {"photos": 1})
        if l_ and _first_https(l_.get("photos")):
            return _first_https(l_["photos"])
    return ""


@api.get("/retention/property-photos")
async def ret_property_photos(q: Optional[str] = None, user: dict = Depends(require_role(*RET_MANAGE_ROLES))):
    """Photo picker source: every property / website listing with its photos (optionally filtered by title)."""
    flt = {"title": {"$regex": re.escape(q.strip()[:60]), "$options": "i"}} if q and q.strip() else {}
    out = []
    for d in await db.properties.find(flt, {"title": 1, "images": 1, "location": 1, "city": 1}).sort("title", 1).limit(60).to_list(60):
        photos = [i for i in d.get("images") or [] if isinstance(i, str) and i.startswith("https://")]
        if photos:
            out.append({"source": "property", "id": str(d["_id"]), "title": d.get("title", ""), "subtitle": d.get("location") or d.get("city") or "", "photos": photos[:12]})
    for d in await db.listings.find(flt, {"title": 1, "photos": 1, "locality": 1, "city": 1}).sort("title", 1).limit(60).to_list(60):
        photos = [i for i in d.get("photos") or [] if isinstance(i, str) and i.startswith("https://")]
        if photos:
            out.append({"source": "listing", "id": str(d["_id"]), "title": d.get("title", ""), "subtitle": d.get("locality") or d.get("city") or "", "photos": photos[:12]})
    return {"items": out}


@api.get("/retention/customers/{cid}/email-preview", response_class=HTMLResponse)
async def ret_customer_email_preview(cid: str, event: str = "possession", user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    c = await _ret_customer_in_scope(cid, user)
    if event not in RET_DEFAULT_TEMPLATES:
        raise HTTPException(404, "Unknown template")
    settings = await _ret_settings()
    tpl = await _ret_template(event)
    extra = {"festival_name": "Diwali"} if event == "festival" else {}
    m = {"_id": "preview", "event": event, "event_label": tpl.get("name") or RET_EVENTS[event][0], "body": _ret_render(tpl["body"], c, settings, extra), "image_url": ""}
    subject, html = await _ret_email_build(m, c, settings, tpl, extra)
    photo = await _ret_property_photo(c)
    note = "Admin-picked photo" if (c.get("property_image_url") or "").startswith("https://") else ("Auto from linked property / listing" if photo else "No property photo found — template fallback image (if any)")
    return HTMLResponse(f'<div style="font-family:Arial,sans-serif;font-size:13px;padding:8px 12px;background:#fff;border-bottom:1px solid #e5e7eb"><b>To:</b> {_html_escape(c.get("email") or "(no email)")} &nbsp; <b>Subject:</b> {_html_escape(subject)}<div style="color:#475569;font-size:12px">Photo: {note}</div></div>{html}')


async def _ret_email_build(m: dict, c: dict, settings: dict, tpl: dict, extra: Optional[dict] = None) -> tuple:
    """Branded retention email: custom subject, property photo (or template hero), message, property card, offices with map links."""
    e = _html_escape
    company = settings.get("company_name") or "Property Hub Group"
    wa_digits = re.sub(r"\D", "", settings.get("company_mobile") or "")[-10:]
    subject = _ret_render(tpl.get("email_subject") or "", c, settings, extra).strip() or f"{company}: {m.get('event_label') or 'Update'}"
    hero = (m.get("image_url") or "") if (m.get("image_url") or "").startswith("https://") else (await _ret_property_photo(c) or tpl.get("email_hero_url") or "")
    hero_html = f'<tr><td><img src="{e(hero)}" alt="{e(c.get("property_name") or "")}" width="600" style="display:block;width:100%;max-height:300px;object-fit:cover"/></td></tr>' if hero else ""
    body_html = e(m.get("body", "")).replace("\n", "<br/>")
    prop_rows = "".join(f'<tr><td style="padding:4px 10px;color:#475569;font-size:12px;font-family:Arial,sans-serif">{k}</td><td style="padding:4px 10px;font-size:13px;font-family:Arial,sans-serif"><strong>{e(str(v))}</strong></td></tr>'
                        for k, v in [("Property", c.get("property_name")), ("Flat / Unit", c.get("flat_number")), ("Possession", c.get("possession_date")), ("Your advisor", c.get("assigned_staff_name"))] if v)
    prop_html = f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e5e7eb;border-radius:8px;margin:16px 0;background:#fafbfd">{prop_rows}</table>' if prop_rows else ""
    offices = "".join(
        f'<td width="50%" valign="top" style="padding:12px;background:#EAF3FC;border-radius:8px;font-family:Arial,sans-serif;font-size:12px;color:#111827">'
        f'<div style="font-size:10px;letter-spacing:2px;color:#062750;font-weight:bold">{e(o["name"]).upper()}</div><div style="margin:6px 0">{e(o["address"])}</div>'
        f'<div><a href="tel:+{o["phone_raw"]}" style="color:#062750;font-weight:bold;text-decoration:none">{e(o["phone"])}</a></div>'
        f'<div style="margin-top:8px"><a href="{o["maps"]}" style="display:inline-block;background:#062750;color:#ffffff;padding:6px 12px;border-radius:999px;font-size:12px;text-decoration:none">Navigate with Google Maps</a></div></td>'
        for o in OFFICES)
    html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6fa;padding:24px 0"><tr><td align="center">'
        '<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:10px;overflow:hidden">'
        f'<tr><td style="background:#062750;padding:14px 24px;border-bottom:3px solid #F4C542"><table role="presentation" cellpadding="0" cellspacing="0"><tr><td><img src="{BRAND_LOGO_URL}" alt="" height="36" style="display:block;height:36px"/></td><td style="padding-left:12px;font-family:Georgia,serif;color:#ffffff;font-size:18px">{e(company)}</td></tr></table></td></tr>'
        f'{hero_html}'
        f'<tr><td style="padding:22px 24px;font-family:Arial,sans-serif;color:#111827;font-size:15px;line-height:1.6">'
        f'<div style="font-size:10px;letter-spacing:2px;color:#F4C542;font-weight:bold;margin-bottom:8px">{e((m.get("event_label") or "").upper())}</div>{body_html}{prop_html}'
        '<h3 style="font-family:Arial,sans-serif;font-size:12px;letter-spacing:2px;color:#062750;margin:16px 0 8px">VISIT US</h3>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="8"><tr>{offices}</tr></table>'
        f'<p style="margin-top:16px;font-size:13px;color:#475569">Call / WhatsApp: <a href="https://wa.me/91{wa_digits}" style="color:#062750;font-weight:bold;text-decoration:none">{e(settings.get("company_mobile") or "")}</a> · <a href="mailto:{e(COMPANY_INFO["email"])}" style="color:#062750">{e(COMPANY_INFO["email"])}</a></p>'
        f'<p style="font-size:12px;color:#888;margin-top:20px">Sent by {e(company)} because you are a valued customer. Reply to this email or message us on WhatsApp if you prefer not to receive these updates.</p>'
        '</td></tr></table></td></tr></table>'
    )
    return subject, html


async def _ret_send_email(m: dict, c: dict, settings: dict) -> dict:
    """Email copy of a retention message with the event's custom subject and rich layout."""
    tpl = await _ret_template(m.get("event") or "")
    extra = {"festival_name": (m.get("event_label") or "").replace("Festival: ", "", 1)} if m.get("event") == "festival" else {}
    subject, html = await _ret_email_build(m, c, settings, tpl, extra)
    try:
        eid = await send_email(to=[c["email"]], subject=subject, html=html, idempotency_key=f"ret-{m['_id']}")
        return {"ok": True, "email_id": eid}
    except HTTPException as e:
        return {"ok": False, "error": str(e.detail)}
    except ValueError as e:  # content guard
        return {"ok": False, "error": str(e)}


async def _ret_email_copy(m: dict, c: dict, settings: dict):
    if not _ret_email_ok(c, settings) or m.get("email_status") == "sent":
        return
    res = await _ret_send_email(m, c, settings)
    await db.retention_messages.update_one({"_id": m["_id"]}, {"$set": ({"email_status": "sent", "email_sent_at": now_iso(), "email_to": c["email"]} if res["ok"] else {"email_status": "failed", "email_error": res["error"], "email_to": c["email"]})})


async def _ret_dispatch_due(run_id: str):
    """Background dispatcher: due messages → API send (if configured) or staff task + pending_manual."""
    settings = await _ret_settings()
    now = _ist_now()
    today = now.date().isoformat()
    hhmm = now.strftime("%H:%M")
    if settings["paused"] or not settings["automation_enabled"] or not (settings["send_start"] <= hhmm <= settings["send_end"]):
        return
    env = _ret_api_env()
    api_ready = bool(env["token"] and (settings.get("api") or {}).get("phone_number_id"))
    due = await db.retention_messages.find({"status": "scheduled", "date": {"$lte": today}}).to_list(500)
    for m in due:
        if m["date"] < today and not m.get("manual"):
            await db.retention_messages.update_one({"_id": m["_id"]}, {"$set": {"status": "expired", "note": "past date — not sent in bulk"}})
            continue
        c = await db.retention_customers.find_one({"_id": _oid_or_none(m["customer_id"])})
        if not c or c.get("deleted_at") or c.get("consent") != "granted" or c.get("do_not_contact"):
            await db.retention_messages.update_one({"_id": m["_id"]}, {"$set": {"status": "skipped_consent"}})
            continue
        last = c.get("last_contact_date") or ""
        if last and (date.fromisoformat(today) - date.fromisoformat(last)).days < int(settings.get("min_gap_days", 2)) and m.get("event") in ("festival", "referral"):
            await db.retention_messages.update_one({"_id": m["_id"]}, {"$set": {"date": (date.fromisoformat(today) + timedelta(days=int(settings.get("min_gap_days", 2)))).isoformat(), "note": "spaced out to avoid frequent messages"}})
            continue
        if api_ready:
            res = await _ret_send_api(m, settings)
            sets = {"status": "sent_api", "channel": "api", "wamid": res["wamid"], "sent_at": now_iso(), "run_id": run_id} if res["ok"] else {"status": "failed", "error": res["error"], "attempts": int(m.get("attempts", 0)) + 1, "run_id": run_id}
            if res["ok"]:
                await db.retention_customers.update_one({"_id": c["_id"]}, {"$set": {"last_contact_date": today}})
        else:
            tid = ""
            if not m.get("task_id"):
                t = {"title": f"WhatsApp: {m.get('event_label')} — {c.get('name')}", "description": f"Open the Client Retention module → Messages → Send via WhatsApp.\n\n{m.get('body', '')}", "category": "WhatsApp Retention", "related_type": "customer", "related_id": m["customer_id"], "related_name": c.get("name", ""), "due_date": today, "due_time": m.get("time") or settings["send_start"],
                     "priority": "high", "status": "delegated" if c.get("assigned_staff_id") else "not_started", "assigned_to": c.get("assigned_staff_id") or "", "assigned_to_name": c.get("assigned_staff_name") or "", "created_by": "system", "created_by_name": "Retention Automation", "created_at": now_iso(), "retention_message_id": str(m["_id"])}
                r = await db.tasks.insert_one(t)
                tid = str(r.inserted_id)
            sets = {"status": "pending_manual", "task_id": m.get("task_id") or tid, "run_id": run_id}
        await db.retention_messages.update_one({"_id": m["_id"]}, {"$set": sets})
        if sets.get("status") in ("sent_api", "pending_manual"):
            await _ret_email_copy(m, c, settings)
        if sets.get("status") in ("sent_api",) and m.get("event") in RET_YEARLY:
            await _ret_build_schedule({**c, "id": str(c["_id"])})
    # retry eligible failures (max 3 attempts, 1h apart)
    for m in await db.retention_messages.find({"status": "failed", "attempts": {"$lt": 3}, "date": today}).to_list(200):
        if api_ready:
            res = await _ret_send_api(m, settings)
            await db.retention_messages.update_one({"_id": m["_id"]}, {"$set": ({"status": "sent_api", "channel": "api", "wamid": res["wamid"], "sent_at": now_iso()} if res["ok"] else {"error": res["error"], "attempts": int(m.get("attempts", 0)) + 1})})


@api.post("/cron/retention-dispatch")
async def cron_retention_dispatch(request: Request):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    auth = request.headers.get("Authorization", "")
    secret = os.environ.get("WEBHOOK_CRON_SECRET", "")
    if not secret or not auth.startswith("Bearer ") or not _hmac.compare_digest(auth[7:], secret):
        raise HTTPException(401, "Unauthorized")
    run_id = request.headers.get("X-Webhook-Id") or _uuid.uuid4().hex
    if await db.cron_runs.find_one({"run_id": run_id, "job": "retention"}):
        return {"ok": True, "duplicate": True}
    await db.cron_runs.insert_one({"run_id": run_id, "job": "retention", "at": now_iso()})
    asyncio.create_task(_ret_dispatch_due(run_id))
    return {"ok": True, "queued": True}


@api.post("/webhooks/whatsapp-status")
async def webhook_whatsapp_status(request: Request):
    raw = await request.body()
    secret = _ret_api_env()["app_secret"]
    if not secret:
        raise HTTPException(503, "WHATSAPP_APP_SECRET not configured")
    expected = "sha256=" + _hmac.new(secret.encode(), raw, _hashlib.sha256).hexdigest()
    if not _hmac.compare_digest(request.headers.get("x-hub-signature-256", ""), expected):
        raise HTTPException(403, "Invalid signature")
    body = json.loads(raw or b"{}")
    n = 0
    for entry in body.get("entry") or []:
        for ch in entry.get("changes") or []:
            for st in (ch.get("value") or {}).get("statuses") or []:
                mapped = {"sent": "sent_api", "delivered": "delivered", "read": "read", "failed": "failed"}.get(st.get("status"))
                if mapped and st.get("id"):
                    await db.retention_messages.update_one({"wamid": st["id"]}, {"$set": {"status": mapped, "status_at": now_iso(), **({"error": json.dumps(st.get("errors"))[:300]} if st.get("errors") else {})}})
                    n += 1
    return {"ok": True, "updated": n}


# ---------- templates / festivals / settings / referrals / dashboard ----------
class RetTemplateIn(BaseModel):
    name: Optional[str] = ""
    body: str
    enabled: Optional[bool] = True
    api_template_name: Optional[str] = ""
    email_subject: Optional[str] = ""
    email_hero_url: Optional[str] = ""

    @field_validator("email_hero_url")
    @classmethod
    def _hero(cls, v):
        v = (v or "").strip()
        if v and not v.startswith("https://"):
            raise ValueError("Image link must start with https://")
        return v


@api.post("/retention/assets")
async def ret_asset_upload(request: Request, file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    """Greeting image or PDF attachment for retention messages (object storage)."""
    _ret_require_view(user)
    ctype = (file.content_type or "").lower()
    exts = {**ADS_IMG_TYPES, "application/pdf": ".pdf"}
    if ctype not in exts:
        raise HTTPException(400, "Upload a JPG/PNG/WEBP image or a PDF")
    data = await file.read()
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(400, "File must be ≤ 8 MB")
    token = _uuid.uuid4().hex
    result = await run_in_threadpool(_put_object, f"{_STORAGE_APP}/retention/{token}{exts[ctype]}", data, ctype)
    await db.listing_media.insert_one({"token": token, "storage_path": result["path"], "content_type": ctype, "size": len(data), "uploaded_by": user["id"], "created_at": now_iso(), "kind": "retention_asset"})
    return {"url": f"{_public_base_url(request)}/api/listings/media/{token}", "content_type": ctype}


@api.get("/retention/templates")
async def ret_templates(user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    items = []
    for k in RET_DEFAULT_TEMPLATES:
        t = await _ret_template(k)
        items.append(doc_to_out(dict(t)) if "_id" in t else {**t, "id": k})
    return {"items": items, "variables": ["customer_name", "property_name", "flat_number", "staff_name", "company_name", "company_mobile", "possession_date", "festival_name"], "default_subject": "{{company_name}}: <event name>"}


@api.put("/retention/templates/{key}")
async def ret_template_put(key: str, p: RetTemplateIn, user: dict = Depends(require_role(*RET_MANAGE_ROLES))):
    if key not in RET_DEFAULT_TEMPLATES:
        raise HTTPException(404, "Unknown template")
    await db.retention_templates.update_one({"key": key}, {"$set": {"key": key, "name": p.name or RET_EVENTS[key][0], "body": p.body, "enabled": p.enabled, "api_template_name": p.api_template_name, "email_subject": (p.email_subject or "").strip()[:150], "email_hero_url": p.email_hero_url, "updated_at": now_iso(), "updated_by": user.get("name", "")}}, upsert=True)
    await _ret_audit(user, "template_update", key)
    return doc_to_out(await db.retention_templates.find_one({"key": key}))


RET_PREVIEW_CUSTOMER = {"name": "Rahul Sharma", "property_name": "Shree Samarth Residency", "flat_number": "A-402", "assigned_staff_name": "Your advisor", "possession_date": "2026-01-15", "email": "preview@example.com", "whatsapp_mobile": "9999999999"}


@api.get("/retention/templates/{key}/email-preview", response_class=HTMLResponse)
async def ret_template_email_preview(key: str, user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    if key not in RET_DEFAULT_TEMPLATES:
        raise HTTPException(404, "Unknown template")
    settings = await _ret_settings()
    tpl = await _ret_template(key)
    extra = {"festival_name": "Diwali"} if key == "festival" else {}
    m = {"_id": "preview", "event": key, "event_label": tpl.get("name") or RET_EVENTS[key][0], "body": _ret_render(tpl["body"], RET_PREVIEW_CUSTOMER, settings, extra), "image_url": ""}
    subject, html = await _ret_email_build(m, RET_PREVIEW_CUSTOMER, settings, tpl, extra)
    return HTMLResponse(f'<div style="font-family:Arial,sans-serif;font-size:13px;padding:8px 12px;background:#fff;border-bottom:1px solid #e5e7eb"><b>Subject:</b> {_html_escape(subject)}</div>{html}')


class RetFestivalIn(BaseModel):
    name: str
    date: str
    message: Optional[str] = ""
    image_url: Optional[str] = ""
    enabled: Optional[bool] = True


@api.get("/retention/festivals")
async def ret_festivals(user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    if await db.retention_festivals.count_documents({}) == 0:
        await db.retention_festivals.insert_many([{"name": n, "date": "", "message": "", "image_url": "", "enabled": False, "created_at": now_iso()} for n in RET_DEFAULT_FESTIVALS])
    return {"items": [doc_to_out(d) for d in await db.retention_festivals.find({}).sort("date", 1).to_list(100)]}


@api.post("/retention/festivals")
async def ret_festival_create(p: RetFestivalIn, user: dict = Depends(require_role(*RET_MANAGE_ROLES))):
    res = await db.retention_festivals.insert_one({**p.model_dump(), "created_at": now_iso()})
    await _ret_audit(user, "festival_create", str(res.inserted_id), f"{p.name} {p.date}")
    await _ret_resync_festival_schedules()
    return doc_to_out(await db.retention_festivals.find_one({"_id": res.inserted_id}))


@api.put("/retention/festivals/{fid}")
async def ret_festival_update(fid: str, p: RetFestivalIn, user: dict = Depends(require_role(*RET_MANAGE_ROLES))):
    oid = _oid_or_none(fid)
    if not oid or not await db.retention_festivals.find_one({"_id": oid}):
        raise HTTPException(404, "Festival not found")
    await db.retention_festivals.update_one({"_id": oid}, {"$set": {**p.model_dump(), "updated_at": now_iso()}})
    await _ret_audit(user, "festival_update", fid, f"{p.name} {p.date}")
    await _ret_resync_festival_schedules()
    return doc_to_out(await db.retention_festivals.find_one({"_id": oid}))


@api.delete("/retention/festivals/{fid}")
async def ret_festival_delete(fid: str, user: dict = Depends(require_role(*RET_MANAGE_ROLES))):
    oid = _oid_or_none(fid)
    r = await db.retention_festivals.delete_one({"_id": oid}) if oid else None
    if not r or r.deleted_count == 0:
        raise HTTPException(404, "Festival not found")
    await _ret_audit(user, "festival_delete", fid)
    await _ret_resync_festival_schedules()
    return {"ok": True}


class RetSettingsIn(BaseModel):
    automation_enabled: Optional[bool] = None
    paused: Optional[bool] = None
    email_enabled: Optional[bool] = None
    send_start: Optional[str] = None
    send_end: Optional[str] = None
    min_gap_days: Optional[int] = None
    company_name: Optional[str] = None
    company_mobile: Optional[str] = None
    api: Optional[dict] = None
    referral_requires_feedback: Optional[bool] = None


@api.get("/retention/settings")
async def ret_settings_get(user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    s = await _ret_settings()
    env = _ret_api_env()
    return {**s, "api_status": {"token": bool(env["token"]), "app_secret": bool(env["app_secret"]), "verify_token": bool(env["verify"]), "configured": bool(env["token"] and s["api"].get("phone_number_id")), "webhook_url": "/api/webhooks/whatsapp-status"}, "can_manage": _ret_can_manage(user)}


@api.put("/retention/settings")
async def ret_settings_put(p: RetSettingsIn, user: dict = Depends(require_role(*RET_MANAGE_ROLES))):
    upd = {k: v for k, v in p.model_dump().items() if v is not None}
    if "api" in upd:
        cur = (await _ret_settings())["api"]
        upd["api"] = {**cur, **{k: v for k, v in upd["api"].items() if k in cur}}
    await db.settings.update_one({"_id": "retention"}, {"$set": {**upd, "updated_at": now_iso()}}, upsert=True)
    await _ret_audit(user, "settings_update", "retention", json.dumps(upd, default=str)[:300])
    return await ret_settings_get(user)


class RetReferralIn(BaseModel):
    customer_id: str
    referred_name: str
    referred_mobile: Mobile
    requirement: Optional[str] = ""
    budget: Optional[str] = ""
    assigned_staff_id: Optional[str] = ""
    referral_date: Optional[str] = ""
    follow_up_date: Optional[str] = ""
    status: Literal["new", "contacted", "follow_up", "site_visit", "booking", "converted", "closed"] = "new"
    notes: Optional[str] = ""


@api.get("/retention/referrals")
async def ret_referrals(user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    q = {} if _ret_can_manage(user) else {"$or": [{"assigned_staff_id": user["id"]}, {"created_by": user["id"]}]}
    return {"items": [doc_to_out(d) for d in await db.retention_referrals.find(q).sort("created_at", -1).to_list(1000)], "statuses": RET_REFERRAL_STATUSES}


@api.post("/retention/referrals")
async def ret_referral_create(p: RetReferralIn, user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    c = await _ret_customer_in_scope(p.customer_id, user)
    doc = {**p.model_dump(), "customer_name": c.get("name"), "assigned_staff_name": await _ret_staff_name(p.assigned_staff_id) if p.assigned_staff_id else "", "referral_date": p.referral_date or _ist_now().date().isoformat(), "lead_id": "", "created_at": now_iso(), "created_by": user["id"]}
    res = await db.retention_referrals.insert_one(doc)
    await db.retention_customers.update_one({"_id": c["_id"]}, {"$set": {"referral_status": "referred"}})
    return doc_to_out(await db.retention_referrals.find_one({"_id": res.inserted_id}))


@api.put("/retention/referrals/{rid}")
async def ret_referral_update(rid: str, p: RetReferralIn, user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    oid = _oid_or_none(rid)
    r = await db.retention_referrals.find_one({"_id": oid}) if oid else None
    if not r:
        raise HTTPException(404, "Referral not found")
    await _ret_customer_in_scope(r["customer_id"], user)
    if p.customer_id != r["customer_id"]:
        await _ret_customer_in_scope(p.customer_id, user)
    await db.retention_referrals.update_one({"_id": oid}, {"$set": {**p.model_dump(), "assigned_staff_name": await _ret_staff_name(p.assigned_staff_id) if p.assigned_staff_id else "", "updated_at": now_iso()}})
    return doc_to_out(await db.retention_referrals.find_one({"_id": oid}))


@api.post("/retention/referrals/{rid}/convert")
async def ret_referral_convert(rid: str, user: dict = Depends(get_current_user)):
    """Referral → CRM lead without duplicates (existing lead with same phone is linked instead)."""
    _ret_require_view(user)
    oid = _oid_or_none(rid)
    r = await db.retention_referrals.find_one({"_id": oid}) if oid else None
    if not r:
        raise HTTPException(404, "Referral not found")
    await _ret_customer_in_scope(r["customer_id"], user)
    if r.get("lead_id"):
        return {"lead_id": r["lead_id"], "existing": True}
    existing = await db.leads.find_one({"phone": r["referred_mobile"], "deleted_at": {"$exists": False}})
    if existing:
        lid = str(existing["_id"])
        await _log_timeline(lid, "note", "Referral linked", f"Referred by retention customer {r.get('customer_name')}", user)
    else:
        doc = {"name": r["referred_name"], "phone": r["referred_mobile"], "email": None, "source": "referral", "interest": r.get("requirement") or "", "budget": r.get("budget") or "", "stage": "new", "temperature": "warm", "notes": f"Referred by {r.get('customer_name')} (Client Retention)", "referral_ref": rid, "created_at": now_iso(), "created_by": user["id"], "created_by_name": user.get("name", ""), "reassignment_history": [], "lead_code": await _next_lead_code()}
        if r.get("assigned_staff_id"):
            try:
                doc.update(await _assignment_fields(user, r["assigned_staff_id"]))
            except Exception as e:  # noqa: BLE001
                logging.warning("referral assignment skipped: %s", e)
        res = await db.leads.insert_one(doc)
        lid = str(res.inserted_id)
        await _log_timeline(lid, "created", f"Lead created from referral ({doc['lead_code']})", f"Referred by {r.get('customer_name')}", user)
    await db.retention_referrals.update_one({"_id": oid}, {"$set": {"lead_id": lid, "status": "contacted" if r.get("status") == "new" else r.get("status"), "converted_at": now_iso()}})
    await _ret_audit(user, "referral_convert", rid, lid)
    return {"lead_id": lid, "existing": bool(existing)}


@api.post("/retention/customers/{cid}/request-referral")
async def ret_request_referral(cid: str, user: dict = Depends(get_current_user)):
    """Queue the referral template only if feedback is positive or staff approves (staff action itself is the approval)."""
    _ret_require_view(user)
    c = await _ret_customer_in_scope(cid, user)
    s = await _ret_settings()
    positive = (c.get("feedback_rating") or 0) >= 4
    if s.get("referral_requires_feedback") and not positive and not (c.get("assigned_staff_id") == user["id"] or _ret_can_manage(user)):
        raise HTTPException(409, "Referral request needs positive feedback (4★+) or approval by the assigned staff / admin")
    tpl = await _ret_template("referral")
    return await ret_message_create(RetMsgIn(customer_id=cid, body=tpl["body"], event="referral"), user)


@api.get("/retention/dashboard")
async def ret_dashboard(date_from: Optional[str] = None, date_to: Optional[str] = None, staff: Optional[str] = None, branch: Optional[str] = None, property_name: Optional[str] = None, event: Optional[str] = None, user: dict = Depends(get_current_user)):
    _ret_require_view(user)
    today = _ist_now().date()
    t, tm = today.isoformat(), (today + timedelta(days=1)).isoformat()
    cq = _and_q({"deleted_at": {"$exists": False}}, await _ret_scope(user))
    if staff:
        cq = _and_q(cq, {"assigned_staff_id": staff})
    if branch:
        cq = _and_q(cq, {"branch": branch})
    if property_name:
        cq = _and_q(cq, {"property_name": {"$regex": re.escape(property_name), "$options": "i"}})
    custs = await db.retention_customers.find(cq).to_list(5000)
    cids = [str(c["_id"]) for c in custs]
    mq: dict = {"customer_id": {"$in": cids}}
    if event:
        mq["event"] = event
    rng = {"$gte": date_from or t, "$lte": date_to or (today + timedelta(days=30)).isoformat()}
    msgs = await db.retention_messages.find({**mq, "$or": [{"date": rng}, {"status": {"$in": ["sent_manual", "sent_api", "delivered", "read", "failed"]}}]}).to_list(10000)
    cnt = lambda pred: sum(1 for m in msgs if pred(m))  # noqa: E731
    in_window = lambda d: bool(d) and _ret_next_yearly(d, today) is not None and _ret_next_yearly(d, today) <= (today + timedelta(days=30)).isoformat()  # noqa: E731
    refs = await db.retention_referrals.find({"customer_id": {"$in": cids}}).to_list(5000)
    return {"range": {"from": rng["$gte"], "to": rng["$lte"]}, "today_ist": t,
            "cards": {"total_customers": len(custs), "consented": sum(1 for c in custs if c.get("consent") == "granted"), "today_scheduled": cnt(lambda m: m["date"] == t and m["status"] in RET_MSG_OPEN), "tomorrow_scheduled": cnt(lambda m: m["date"] == tm and m["status"] in RET_MSG_OPEN),
                      "upcoming_birthdays": sum(1 for c in custs if in_window(c.get("date_of_birth"))), "upcoming_anniversaries": sum(1 for c in custs if in_window(c.get("marriage_anniversary"))), "upcoming_possessions": sum(1 for c in custs if (c.get("possession_date") or "") >= t and (c.get("possession_date") or "") <= rng["$lte"]),
                      "pending": cnt(lambda m: m["status"] in RET_MSG_OPEN and rng["$gte"] <= m["date"] <= rng["$lte"]), "sent": cnt(lambda m: m["status"] in ("sent_manual", "sent_api")), "delivered": cnt(lambda m: m["status"] in ("delivered", "read")), "failed": cnt(lambda m: m["status"] == "failed"),
                      "feedback_pending": sum(1 for c in custs if not c.get("feedback") and (c.get("possession_date") or "9999") <= (today - timedelta(days=90)).isoformat()), "referrals_received": len(refs), "referral_conversions": sum(1 for r in refs if r.get("status") in ("booking", "converted") or r.get("lead_id"))},
            "today": [doc_to_out(m) for m in msgs if m["date"] == t and m["status"] in RET_MSG_OPEN][:50], "tomorrow": [doc_to_out(m) for m in msgs if m["date"] == tm and m["status"] in RET_MSG_OPEN][:50], "can_manage": _ret_can_manage(user), "events": {k: v[0] for k, v in RET_EVENTS.items()}}



# ---------- Router registration (must be last, after all endpoints) ----------
app.include_router(api)
