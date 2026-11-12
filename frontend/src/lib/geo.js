export const GPS_MSG = "GPS Location Permission is Mandatory. Please Enable Location Access to Continue.";

export function gpsSupported() {
  return typeof navigator !== "undefined" && !!navigator.geolocation;
}

async function reverseGeocode(lat, lng) {
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 4000);
    const r = await fetch(`https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lng}&format=jsonv2&zoom=17`, { signal: ctrl.signal, headers: { Accept: "application/json" } });
    clearTimeout(t);
    if (!r.ok) return "";
    const j = await r.json();
    return j.display_name || "";
  } catch { return ""; }
}

export function gpsErrorMessage(err) {
  if (!gpsSupported()) return "This browser does not support GPS location.";
  if (!err) return GPS_MSG;
  if (err.code === 1) return "Location access is blocked for this site. Allow location in your browser settings, then retry.";
  if (err.code === 2) return "Location unavailable — turn ON device GPS / location services and retry.";
  if (err.code === 3) return "Timed out waiting for GPS. Move to an open area or enable high-accuracy mode, then retry.";
  return GPS_MSG;
}

/** Resolves {lat,lng,accuracy,address}; rejects with the GeolocationPositionError (or {code:0}) */
export function getGpsFix({ geocode = true, timeout = 15000 } = {}) {
  return new Promise((resolve, reject) => {
    if (!gpsSupported()) return reject({ code: 0, message: "unsupported" });
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const { latitude: lat, longitude: lng, accuracy } = pos.coords;
        const address = geocode ? await reverseGeocode(lat, lng) : "";
        resolve({ lat, lng, accuracy: accuracy ?? null, address });
      },
      (err) => reject(err),
      { enableHighAccuracy: true, timeout, maximumAge: 0 },
    );
  });
}

export async function gpsPermissionState() {
  try {
    if (!navigator.permissions?.query) return "unknown";
    const st = await navigator.permissions.query({ name: "geolocation" });
    return st.state; // granted | prompt | denied
  } catch { return "unknown"; }
}

export function deviceLabel() {
  const ua = navigator.userAgent || "";
  const mobile = /Mobi|Android|iPhone|iPad/i.test(ua);
  const os = /Android/i.test(ua) ? "Android" : /iPhone|iPad/i.test(ua) ? "iOS" : /Windows/i.test(ua) ? "Windows" : /Mac OS/i.test(ua) ? "macOS" : /Linux/i.test(ua) ? "Linux" : "Unknown OS";
  const br = /Edg\//.test(ua) ? "Edge" : /Chrome\//.test(ua) ? "Chrome" : /Firefox\//.test(ua) ? "Firefox" : /Safari\//.test(ua) ? "Safari" : "Browser";
  return `${mobile ? "Mobile" : "Desktop"} · ${os} · ${br}`;
}
