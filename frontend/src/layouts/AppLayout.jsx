import { Suspense, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Menu, QrCode, Repeat, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useBranding } from "../context/BrandingContext";
import { useUnreadCount } from "../hooks/useNotifications";
import { ErrorBoundary } from "../components/ErrorBoundary";
import InstallAppButton from "../components/InstallAppButton";
import { SkeletonBlock } from "../components/ui";
import { initials } from "../utils/format";
import { rolesWithHomes } from "../utils/roles";
import { AREAS } from "./nav";
import MobileBottomNav from "./MobileBottomNav";

/** Account block at the bottom of the side navigation: identity (links to Profile settings) and role switch. */
function SideAccount({ area }) {
  const { user } = useAuth();
  const others = rolesWithHomes(user).filter((r) => r.home !== area.base);
  return (
    <div className="side-account">
      <Link to={`${area.base}/profile`} className="side-user" aria-label="Open profile settings">
        {user.avatar ? (
          <img src={user.avatar} alt="" className="avatar avatar-img" />
        ) : (
          <span className="avatar" aria-hidden="true">{initials(user.full_name)}</span>
        )}
        <span className="side-user-text"><strong>{user.full_name}</strong><small>{user.username ? `@${user.username}` : user.email}</small></span>
      </Link>
      {others.length > 0 && (
        <div className="side-switch">
          <div className="label">Switch role</div>
          {others.map((r) => <Link key={r.code} to={r.home}><Repeat size={16} aria-hidden="true" />{r.label}</Link>)}
        </div>
      )}
    </div>
  );
}

export default function AppLayout({ areaKey }) {
  const area = AREAS[areaKey];
  const { branding } = useBranding();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [unread] = useUnreadCount();
  useEffect(() => { setMenuOpen(false); }, [location.pathname]);
  useEffect(() => {
    if (!menuOpen) return undefined;
    const onKey = (e) => { if (e.key === "Escape") setMenuOpen(false); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  return (
    <div className="app">
      <a className="skip-link" href="#main">Skip to main content</a>
      <aside className={`app-side ${menuOpen ? "open" : ""}`} id="sidebar" aria-label="Main navigation">
        <Link to={area.base} className="brand">
          {branding.has_custom_logo && branding.logo ? (
            <img src={branding.logo} alt="" className="brand-logo-img" />
          ) : (
            <QrCode size={26} aria-hidden="true" />
          )}
          <span>QR Attendance<small>{area.title}</small></span>
        </Link>
        <nav aria-label={`${area.title} menu`}>
          <ul className="nav">
            {area.nav.map(({ to, label, icon: Icon, end }) => {
              const isBell = to.endsWith("/notifications");
              return (
                <li key={to}>
                  <NavLink to={to} end={end} aria-label={isBell && unread ? `${label}, ${unread} unread` : undefined}>
                    <Icon size={18} aria-hidden="true" />{label}
                    {isBell && unread > 0 && <span className="bell-count side-bell-count" aria-hidden="true">{unread > 99 ? "99+" : unread}</span>}
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </nav>
        <InstallAppButton />
        <SideAccount area={area} />
      </aside>
      <div className={`overlay ${menuOpen ? "open" : ""}`} onClick={() => setMenuOpen(false)} aria-hidden="true" />
      <header className="app-header">
        <button type="button" className="icon-btn menu-btn" aria-label={menuOpen ? "Close menu" : "Open menu"} aria-expanded={menuOpen} aria-controls="sidebar" onClick={() => setMenuOpen(!menuOpen)}>
          {menuOpen ? <X size={22} aria-hidden="true" /> : <Menu size={22} aria-hidden="true" />}
        </button>
        <span className="header-title">{area.title}</span>
      </header>
      <main id="main" className="app-main" tabIndex={-1}>
        <ErrorBoundary resetKey={location.pathname}>
          <Suspense fallback={<SkeletonBlock lines={6} label="Loading page" />}>
            <div key={location.pathname} className="page-transition">
              <Outlet />
            </div>
          </Suspense>
        </ErrorBoundary>
      </main>
      <MobileBottomNav areaKey={areaKey} unread={unread} />
    </div>
  );
}
