import { useState } from "react";
import { Download, Share } from "lucide-react";
import { usePwaInstall } from "../hooks/usePwaInstall";

/** "Install app" entry for the side navigation. Renders nothing when the app is already installed or not installable. */
export default function InstallAppButton() {
  const { canInstall, iosHint, install } = usePwaInstall();
  const [showIos, setShowIos] = useState(false);
  if (!canInstall && !iosHint) return null;
  return (
    <div className="side-install">
      {canInstall && (
        <button type="button" className="side-install-btn" onClick={install}>
          <Download size={18} aria-hidden="true" />Install app
        </button>
      )}
      {!canInstall && iosHint && (
        <>
          <button type="button" className="side-install-btn" aria-expanded={showIos} onClick={() => setShowIos((s) => !s)}>
            <Download size={18} aria-hidden="true" />Install on this iPhone / iPad
          </button>
          {showIos && (
            <p className="side-install-hint">
              In Safari tap <Share size={14} aria-hidden="true" /> <strong>Share</strong>, then <strong>Add to Home Screen</strong>.
            </p>
          )}
        </>
      )}
    </div>
  );
}
