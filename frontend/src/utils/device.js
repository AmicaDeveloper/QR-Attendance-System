/**
 * Persistent device identification for student QR attendance check-in.
 * Enforces single-device locking and prevents proxy scanning.
 */

const DEVICE_STORAGE_KEY = "ku_qr_attendance_device_uuid";

export function getDeviceId() {
  if (typeof window === "undefined" || !window.localStorage) {
    return "dev-node-" + Math.random().toString(36).substring(2, 12);
  }
  let deviceId = localStorage.getItem(DEVICE_STORAGE_KEY);
  if (!deviceId) {
    if (typeof crypto !== "undefined" && crypto.randomUUID) {
      deviceId = "ku-dev-" + crypto.randomUUID();
    } else {
      deviceId = "ku-dev-" + Math.random().toString(36).substring(2, 12) + "-" + Date.now().toString(36);
    }
    localStorage.setItem(DEVICE_STORAGE_KEY, deviceId);
  }
  return deviceId;
}

export function getDeviceInfo() {
  if (typeof navigator === "undefined") {
    return "Unknown Browser/OS";
  }
  const ua = navigator.userAgent || "";
  const platform = navigator.userAgentData?.platform || navigator.platform || "Device";
  return `${platform} · ${ua.substring(0, 180)}`;
}
