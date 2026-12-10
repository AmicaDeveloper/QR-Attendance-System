/** What can stop a browser camera scan? Checked before asking for permission so the message is specific. */
export function cameraSupport() {
  const secure = typeof window !== "undefined" && (window.isSecureContext || ["localhost", "127.0.0.1"].includes(window.location.hostname));
  if (!secure) return { ok: false, reason: "insecure" };
  if (!navigator.mediaDevices?.getUserMedia) return { ok: false, reason: "unsupported" };
  return { ok: true };
}

/** html5-qrcode rejects with Errors or plain strings; normalise them to a few actionable kinds. */
export function classifyCameraError(err) {
  const text = String(err?.name || "") + " " + String(err?.message || err || "");
  const t = text.toLowerCase();
  if (t.includes("notallowed") || t.includes("permission") || t.includes("denied")) return "denied";
  if (t.includes("notfound") || t.includes("requested device not found") || t.includes("no camera")) return "no_camera";
  if (t.includes("notreadable") || t.includes("in use") || t.includes("could not start video")) return "in_use";
  if (t.includes("secure") || t.includes("https")) return "insecure";
  return "unknown";
}

export const CAMERA_MESSAGES = {
  denied: "Camera access was blocked. Allow the camera for this site in your browser settings, then press Start camera again.",
  no_camera: "No camera was found on this device.",
  in_use: "The camera is being used by another app. Close it and try again.",
  insecure: "The camera only works on a secure (HTTPS) connection. Open the site using its https:// address.",
  unsupported: "This browser cannot use the camera for scanning. Try a current version of Chrome, Edge, Firefox or Safari.",
  unknown: "The camera could not be started. Try again, or ask your lecturer to record your attendance manually.",
};

export const newKey = () => (globalThis.crypto?.randomUUID ? globalThis.crypto.randomUUID() : `k-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`);
