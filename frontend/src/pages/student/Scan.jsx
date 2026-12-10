import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Camera, ClipboardPaste, RefreshCw, WifiOff } from "lucide-react";
import { apiPost } from "../../api/client";
import { Alert, Badge, Button, Card, PageHeader } from "../../components/ui";
import QrScanner from "../../components/QrScanner";
import { CAMERA_MESSAGES, cameraSupport, newKey } from "../../utils/camera";
import { getDeviceId, getDeviceInfo } from "../../utils/device";
import { formatDateTime } from "../../utils/format";

const PREFIX = "KUQR1."; // UX check only: the server decides whether a code is valid

export default function Scan() {
  // phase: idle | scanning | submitting | success | failed
  const [phase, setPhase] = useState("idle");
  const [result, setResult] = useState(null);
  const [problem, setProblem] = useState(null); // { message, tone, retryable }
  const [cameraIssue, setCameraIssue] = useState(null);
  const [hint, setHint] = useState("");
  const [online, setOnline] = useState(typeof navigator === "undefined" ? true : navigator.onLine !== false);
  const [pasted, setPasted] = useState("");
  const attempt = useRef(null); // { token, key } kept so a retry of the SAME scan reuses the same idempotency key

  useEffect(() => {
    const up = () => setOnline(true);
    const down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => { window.removeEventListener("online", up); window.removeEventListener("offline", down); };
  }, []);

  const start = () => {
    setProblem(null); setResult(null); setHint("");
    const support = cameraSupport();
    if (!support.ok) { setCameraIssue(support.reason); return; }
    setCameraIssue(null);
    setPhase("scanning");
  };

  const submit = async (token) => {
    if (!attempt.current || attempt.current.token !== token) attempt.current = { token, key: newKey() };
    setPhase("submitting");
    setProblem(null);
    try {
      const device_id = getDeviceId();
      const device_info = getDeviceInfo();
      const { data } = await apiPost(
        "/attendance/check-in/",
        { token },
        { headers: { "Idempotency-Key": attempt.current.key, "X-Device-Id": device_id, "X-Device-Info": device_info } }
      );
      attempt.current = null;
      navigator.vibrate?.(120);
      setResult(data);
      setPhase("success");
    } catch (e) {
      if (e.code === "duplicate_attendance") {
        attempt.current = null;
        setProblem({ tone: "info", message: e.message, detail: e.details?.recorded_at ? `Recorded ${formatDateTime(e.details.recorded_at)}` : "", retryable: false });
      } else if (e.code === "device_in_use" || e.code === "device_mismatch") {
        attempt.current = null;
        setProblem({ tone: "error", message: `Device Security Error: ${e.message}`, retryable: false });
      } else if (e.code === "network" || e.code === "timeout") {
        setProblem({ tone: "error", message: `${e.message} Your scan is kept: press Try again when you are back online. It cannot be counted twice.`, retryable: true });
      } else {
        attempt.current = null;
        setProblem({ tone: "error", message: e.message, retryable: false });
      }
      setPhase("failed");
    }
  };

  const onDecode = (text) => {
    if (!text?.startsWith(PREFIX)) { setHint("That QR code is not an attendance code. Point the camera at the code shown by your lecturer."); return; }
    setPhase("submitting"); // stops the camera (QrScanner is only mounted while scanning)
    submit(text);
  };

  const onCameraFailure = (kind) => { setCameraIssue(kind); setPhase("idle"); };
  const reset = () => { attempt.current = null; setProblem(null); setResult(null); setPhase("idle"); setHint(""); };
  const retry = () => submit(attempt.current.token);
  const submitPasted = (e) => {
    e.preventDefault();
    const text = pasted.trim();
    if (!text.startsWith(PREFIX)) { setHint("Paste the full code text. It starts with KUQR1."); return; }
    setHint(""); setPasted(""); submit(text);
  };

  return (
    <>
      <PageHeader title="Record attendance" subtitle="Scan the QR code your lecturer is showing in class." />
      <div className="grid cols-2">
        <Card title="Scan">
          {!online && <Alert type="warn"><WifiOff size={18} aria-hidden="true" /> You are offline. Reconnect to record your attendance.</Alert>}
          {cameraIssue && <Alert type="error">{CAMERA_MESSAGES[cameraIssue]}</Alert>}
          {phase === "idle" && (
            <div className="stack">
              <p className="muted">Your browser will ask to use the camera when you press the button. The camera image stays on your phone: nothing is recorded or uploaded.</p>
              <Button icon={Camera} block onClick={start} disabled={!online}>Start camera</Button>
            </div>
          )}
          {phase === "scanning" && (
            <div className="stack">
              <QrScanner active onDecode={onDecode} onFailure={onCameraFailure} />
              <p role="status" className="muted" style={{ textAlign: "center" }}>{hint || "Point the camera at the QR code."}</p>
              <Button variant="secondary" block onClick={reset}>Stop camera</Button>
            </div>
          )}
          {phase === "submitting" && <p role="status" style={{ textAlign: "center" }}><span className="spinner" aria-hidden="true" /> Recording your attendance…</p>}
          {phase === "success" && result && (
            <div className="stack" role="status" style={{ textAlign: "center" }}>
              <CheckCircle2 size={56} color="#15803d" aria-hidden="true" />
              <h2>{result.message}</h2>
              <p><strong>{result.record.course}</strong> · {result.record.course_title}</p>
              <p><Badge value={result.record.status} /> <span className="muted">{formatDateTime(result.record.recorded_at)}</span></p>
              <div className="row" style={{ justifyContent: "center" }}>
                <Link className="btn" to="/student">Back to dashboard</Link>
                <Button variant="secondary" onClick={reset}>Scan another</Button>
              </div>
            </div>
          )}
          {phase === "failed" && problem && (
            <div className="stack">
              <Alert type={problem.tone}>{problem.message}{problem.detail ? ` ${problem.detail}` : ""}</Alert>
              <div className="row">
                {problem.retryable && <Button icon={RefreshCw} onClick={retry}>Try again</Button>}
                {!problem.retryable && <Button icon={Camera} onClick={start}>Scan again</Button>}
                <Button variant="secondary" onClick={reset}>Cancel</Button>
              </div>
            </div>
          )}
        </Card>
        <Card title="Having trouble?">
          <ul>
            <li>Ask your lecturer to record your attendance manually. This is always available if you have no smartphone, the camera fails, or you cannot use QR scanning. It counts exactly the same.</li>
            <li>The code changes every few seconds. If it says expired, scan the code that is on screen now.</li>
          </ul>
          <details>
            <summary><ClipboardPaste size={16} aria-hidden="true" /> Enter the code text instead</summary>
            <form onSubmit={submitPasted} style={{ marginTop: "0.75rem" }}>
              <div className="field">
                <label htmlFor="pasted-code">Code text</label>
                <input id="pasted-code" className="input" value={pasted} onChange={(e) => setPasted(e.target.value)} autoComplete="off" spellCheck="false" disabled={phase === "submitting"} />
                <span className="hint">Use this if you were given the code as text, for example with a screen reader.</span>
              </div>
              <Button type="submit" variant="secondary" disabled={!pasted.trim() || !online} loading={phase === "submitting"}>Submit code</Button>
            </form>
          </details>
          <p className="muted" style={{ marginTop: "0.75rem" }}>A scan shows your account submitted a valid code. It is not proof of physical presence.</p>
        </Card>
      </div>
    </>
  );
}
