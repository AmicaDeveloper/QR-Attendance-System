import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { apiGet } from "../api/client";

const CACHE_KEY = "kuqr.branding.v1";
const DEFAULT_LOGO = "/images/ku-logo-clean.png";
const DEFAULT_LOADING_TEXT = "QR Attendance system loading, please wait...";
const DEFAULT_LAUNCHING_TEXT = "QR Attendance system for Kampala University launching, please wait...";

const DEFAULT_BRANDING = {
  logo: "",
  has_custom_logo: false,
  loading_text: DEFAULT_LOADING_TEXT,
  launching_text: DEFAULT_LAUNCHING_TEXT,
  slide_interval_seconds: 6,
  slides: [],
};

function readCachedBranding() {
  if (typeof window === "undefined") return DEFAULT_BRANDING;
  try {
    const raw = window.localStorage.getItem(CACHE_KEY);
    if (!raw) return DEFAULT_BRANDING;
    const parsed = JSON.parse(raw);
    return { ...DEFAULT_BRANDING, ...parsed };
  } catch {
    return DEFAULT_BRANDING;
  }
}

function writeCachedBranding(data) {
  if (typeof window === "undefined") return;
  try {
    // Cache logo and texts for instant reload/launch splash; omit heavy slide base64 blobs if quota is tight.
    const light = {
      logo: data.logo || "",
      has_custom_logo: Boolean(data.has_custom_logo),
      loading_text: data.loading_text || DEFAULT_LOADING_TEXT,
      launching_text: data.launching_text || DEFAULT_LAUNCHING_TEXT,
      slide_interval_seconds: data.slide_interval_seconds || 6,
    };
    window.localStorage.setItem(CACHE_KEY, JSON.stringify(light));
  } catch {
    /* ignore storage quota errors */
  }
}

export function isInstalledPwa() {
  if (typeof window === "undefined") return false;
  try {
    if (window.matchMedia?.("(display-mode: standalone)")?.matches) return true;
    if (window.matchMedia?.("(display-mode: window-controls-overlay)")?.matches) return true;
    if (window.navigator?.standalone === true) return true;
    if (new URLSearchParams(window.location.search).get("source") === "pwa") return true;
  } catch {
    return false;
  }
  return false;
}

const BrandingContext = createContext({
  branding: DEFAULT_BRANDING,
  logoUrl: DEFAULT_LOGO,
  reloadBranding: async () => DEFAULT_BRANDING,
});

export function BrandingProvider({ children }) {
  const [branding, setBranding] = useState(() => readCachedBranding());
  const [launchHold, setLaunchHold] = useState(() => {
    if (import.meta.env.MODE === "test" || typeof window === "undefined") return false;
    if (!isInstalledPwa()) return false;
    try {
      if (window.sessionStorage.getItem("kuqr.launched") === "1") return false;
      window.sessionStorage.setItem("kuqr.launched", "1");
      return true;
    } catch {
      return false;
    }
  });

  useEffect(() => {
    if (!launchHold) return undefined;
    const timer = window.setTimeout(() => setLaunchHold(false), 900);
    return () => window.clearTimeout(timer);
  }, [launchHold]);

  const reloadBranding = useCallback(async () => {
    try {
      const { data } = await apiGet("/branding/");
      if (data && typeof data === "object") {
        const next = { ...DEFAULT_BRANDING, ...data, slides: Array.isArray(data.slides) ? data.slides : [] };
        setBranding(next);
        writeCachedBranding(next);
        return next;
      }
    } catch {
      /* keep cached/default branding when offline or in unit tests without /branding/ mock */
    }
    return DEFAULT_BRANDING;
  }, []);

  useEffect(() => {
    reloadBranding();
  }, [reloadBranding]);

  // Sync browser favicon, Apple touch icon, and dynamic PWA manifest when admin sets a custom logo.
  useEffect(() => {
    if (typeof document === "undefined") return;
    const custom = Boolean(branding.has_custom_logo && branding.logo);
    const iconHref = custom ? branding.logo : "/icons/favicon-64.png";
    const appleHref = custom ? "/api/v1/branding/icon-192.png/" : "/icons/apple-touch-icon.png";
    const manifestHref = custom ? "/api/v1/branding/manifest.webmanifest/" : "/manifest.webmanifest";

    document.querySelectorAll('link[rel="icon"]').forEach((el) => {
      if (custom || el.getAttribute("type") === "image/png") el.setAttribute("href", iconHref);
    });
    const apple = document.querySelector('link[rel="apple-touch-icon"]');
    if (apple) apple.setAttribute("href", appleHref);
    const manifest = document.querySelector('link[rel="manifest"]');
    if (manifest) manifest.setAttribute("href", manifestHref);
  }, [branding.has_custom_logo, branding.logo]);

  const logoUrl = branding.logo || DEFAULT_LOGO;
  const value = useMemo(() => ({ branding, logoUrl, reloadBranding }), [branding, logoUrl, reloadBranding]);

  return (
    <BrandingContext.Provider value={value}>
      {launchHold ? <AppSplash mode="launch" /> : children}
    </BrandingContext.Provider>
  );
}

export function useBranding() {
  return useContext(BrandingContext);
}

/**
 * Branded splash screen shown:
 * - On page reload/refresh: shows admin logo + "QR Attendance system loading, please wait..."
 * - On installed PWA launch: shows admin logo + "QR Attendance system for Kampala University launching, please wait..."
 */
export function AppSplash({ mode }) {
  const { branding, logoUrl } = useBranding();
  const installed = mode ? mode === "launch" : isInstalledPwa();
  const message = installed
    ? branding.launching_text || DEFAULT_LAUNCHING_TEXT
    : branding.loading_text || DEFAULT_LOADING_TEXT;

  return (
    <div className="app-splash" role="status" aria-live="polite" aria-label="Loading">
      <div className="app-splash-card">
        <div className="app-splash-logo-wrap">
          <span className="app-splash-ring" aria-hidden="true" />
          <img src={logoUrl} alt="Kampala University Logo" className="app-splash-logo" />
        </div>
        <p className="app-splash-text">{message}</p>
      </div>
    </div>
  );
}
