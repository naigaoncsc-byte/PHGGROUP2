import { api } from "@/lib/api";

const toKey = (b64) => { const pad = "=".repeat((4 - (b64.length % 4)) % 4); const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/")); return Uint8Array.from([...raw].map((c) => c.charCodeAt(0))); };

export const pushSupported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

export async function pushStatus() {
  const { data } = await api.get("/push/vapid-public-key");
  if (!data.enabled) return { enabled: false };
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.getSubscription();
  const st = await api.get("/push/status", { params: sub ? { endpoint: sub.endpoint } : {} });
  return { enabled: true, ...st.data, permission: Notification.permission };
}

export async function subscribeThisDevice() {
  const perm = await Notification.requestPermission();
  if (perm !== "granted") throw new Error("permission");
  const reg = await navigator.serviceWorker.ready;
  const { data } = await api.get("/push/vapid-public-key");
  const sub = (await reg.pushManager.getSubscription()) || (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: toKey(data.public_key) }));
  const j = sub.toJSON();
  await api.post("/push/subscribe", { endpoint: j.endpoint, keys: j.keys, user_agent: navigator.userAgent });
}

export async function unsubscribeThisDevice() {
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.getSubscription();
  if (sub) { await api.delete("/push/subscribe", { params: { endpoint: sub.endpoint } }); await sub.unsubscribe(); }
}

export const pushErrorMessage = (e) => e?.message === "permission" ? "Allow notifications in your browser to receive lead alerts" : (e.response?.data?.detail || (e?.message?.includes("incognito") ? "Push alerts are not available in private/incognito windows" : `Could not change phone alerts${e?.message ? `: ${e.message}` : ""}`));
