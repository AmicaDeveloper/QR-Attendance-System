import { useEffect, useRef } from "react";
import { Html5Qrcode } from "html5-qrcode";
import { classifyCameraError } from "../utils/camera";

/**
 * Camera lifecycle only: starts when `active` becomes true, stops when it becomes false or the component unmounts.
 * The page decides what a decoded value means; nothing here talks to the server.
 */
export default function QrScanner({ active, onDecode, onFailure }) {
  const decodeRef = useRef(onDecode);
  const failRef = useRef(onFailure);
  decodeRef.current = onDecode;
  failRef.current = onFailure;

  useEffect(() => {
    if (!active) return undefined;
    let cancelled = false;
    let scanner = null;
    let starting = null;
    try {
      scanner = new Html5Qrcode("qr-reader", { verbose: false });
      starting = scanner
        .start(
          { facingMode: "environment" },
          { fps: 10, qrbox: (w, h) => { const s = Math.max(180, Math.floor(Math.min(w, h) * 0.7)); return { width: s, height: s }; } },
          (text) => { if (!cancelled) decodeRef.current(text); },
          () => {}, // per-frame "no code found" noise
        )
        .then(() => true);
    } catch (e) {
      starting = Promise.reject(e);
    }
    starting.catch((e) => { if (!cancelled) failRef.current(classifyCameraError(e)); });
    return () => {
      cancelled = true;
      // Wait for a pending start, then release the camera so the browser's recording indicator goes off.
      Promise.resolve(starting)
        .then(() => scanner?.stop())
        .catch(() => {})
        .then(() => { try { scanner?.clear(); } catch { /* already cleared */ } });
    };
  }, [active]);

  return <div id="qr-reader" className="scanner-box" role="region" aria-label="Camera view for scanning the QR code" />;
}
