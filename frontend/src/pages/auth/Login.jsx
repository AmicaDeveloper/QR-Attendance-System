import { useEffect, useState } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useForm } from "react-hook-form";
import { Mail, Lock, Eye, EyeOff } from "lucide-react";
import { Alert } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useBranding } from "../../context/BrandingContext";
import { hasAnyRole, homePath, ROLES } from "../../utils/roles";

const allowedTarget = (user, path) =>
  path && Object.entries(ROLES).some(([code, r]) => hasAnyRole(user, [code]) && path.startsWith(r.home));

export default function Login() {
  const { status, user, login, sessionExpired } = useAuth();
  const { branding, logoUrl } = useBranding();
  const location = useLocation();
  const [error, setError] = useState(null);
  const [showPassword, setShowPassword] = useState(false);
  const [slideIdx, setSlideIdx] = useState(0);

  const activeSlides = (branding.slides || []).filter((s) => s.is_active !== false && s.image);
  const intervalMs = Math.max(3, Number(branding.slide_interval_seconds) || 6) * 1000;

  useEffect(() => {
    if (activeSlides.length <= 1) return undefined;
    const timer = window.setInterval(() => {
      setSlideIdx((prev) => (prev + 1) % activeSlides.length);
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [activeSlides.length, intervalMs]);

  const currentIdx = activeSlides.length > 0 ? slideIdx % activeSlides.length : 0;

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm({ defaultValues: { email: "", password: "" } });

  // One place decides where an authenticated user goes: back to the page they asked for, else their dashboard.
  if (status === "authenticated") {
    const from = location.state?.from?.pathname;
    return <Navigate to={allowedTarget(user, from) ? from : homePath(user)} replace />;
  }

  const onSubmit = async ({ email, password }) => {
    setError(null);
    try {
      await login(email.trim(), password);
    } catch (e) {
      setError(e);
    }
  };

  return (
    <div className="login-page-container">
      {/* Background Slideshow Layer (strictly behind overlay & glass card; never affects login container) */}
      {activeSlides.length > 0 && (
        <div className="login-bg-slides" aria-hidden="true">
          {activeSlides.map((slide, idx) => (
            <div
              key={slide.id || idx}
              className={`login-bg-slide ${idx === currentIdx ? "active" : ""}`}
              style={{ backgroundImage: `url("${slide.image}")` }}
            />
          ))}
        </div>
      )}
      <div className="login-bg-overlay" aria-hidden="true" />

      {/* Accessible heading for assistive technology and test suites */}
      <h1 className="sr-only">Sign in</h1>

      <main className="login-glass-card">
        {/* Brand Header */}
        <div className="login-brand-header">
          <img
            src={logoUrl}
            alt="Kampala University"
            className="login-logo-img"
          />
          <h2 className="login-app-title">
            <span className="title-gold">QR Attendance</span> <span className="title-white">MS</span>
          </h2>
        </div>

        {/* Status Alerts */}
        {sessionExpired && !error && (
          <Alert type="info">Your session expired. Please sign in again.</Alert>
        )}
        {error && (
          <Alert type="error">
            {error.code === "network" || error.code === "timeout" || error.status === 429
              ? error.message
              : error.status === 401
              ? "Username, registration number, Staff ID, email, or password is incorrect, or the account is temporarily locked."
              : error.message}
          </Alert>
        )}

        {/* Authentication Form */}
        <form onSubmit={handleSubmit(onSubmit)} className="login-form" noValidate>
          <div className="login-field">
            <label htmlFor="email" className="sr-only">
              Username / Email / Registration Number (Reg. No. / Staff ID / Email)
            </label>
            <div className={`login-input-wrapper ${errors.email ? "has-error" : ""}`}>
              <Mail size={18} className="login-input-icon" aria-hidden="true" />
              <input
                id="email"
                type="text"
                className="login-input"
                placeholder="Username / Email / Reg. No"
                autoComplete="username"
                {...register("email", { required: "Enter your Reg. No., Staff ID, or Email." })}
              />
            </div>
            {errors.email && (
              <span className="login-error-msg" role="alert">
                {errors.email.message}
              </span>
            )}
          </div>

          <div className="login-field">
            <label htmlFor="password" className="sr-only">
              Password
            </label>
            <div className={`login-input-wrapper ${errors.password ? "has-error" : ""}`}>
              <Lock size={18} className="login-input-icon" aria-hidden="true" />
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                className="login-input"
                placeholder="Password"
                autoComplete="current-password"
                {...register("password", { required: "Enter your password." })}
              />
              <button
                type="button"
                className="login-pwd-toggle-btn"
                onClick={() => setShowPassword((s) => !s)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                title={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
              </button>
            </div>
            {errors.password && (
              <span className="login-error-msg" role="alert">
                {errors.password.message}
              </span>
            )}
          </div>

          <button
            type="submit"
            className="login-btn-green login-btn-golden"
            disabled={isSubmitting}
            aria-busy={isSubmitting || undefined}
          >
            {isSubmitting ? "Signing in..." : "Sign in"}
          </button>
        </form>

        {/* QR Code Scanner Illustration */}
        <div className="login-qr-section">
          <p className="login-qr-hint">Take attendance with the QR code</p>
          <div className="login-qr-viewfinder" aria-hidden="true">
            <span className="login-qr-corner tl" />
            <span className="login-qr-corner tr" />
            <span className="login-qr-corner bl" />
            <span className="login-qr-corner br" />
            <img
              src="/images/ku-qr-clean.png"
              alt="QR Attendance Scanner"
              className="login-qr-img"
            />
            <div className="login-qr-laser" />
          </div>
        </div>

        {/* Bottom Carousel Indicator Dots */}
        <div className="login-dots" aria-hidden="true">
          {(activeSlides.length > 0 ? activeSlides : [0, 1, 2]).map((item, idx) => (
            <button
              key={item?.id || idx}
              type="button"
              tabIndex={-1}
              className={`login-dot ${idx === (activeSlides.length > 0 ? currentIdx : 0) ? "active" : ""}`}
              onClick={() => activeSlides.length > 1 && setSlideIdx(idx)}
            />
          ))}
        </div>
      </main>

      {/* Footer Links & Institutional Disclaimer */}
      <div className="login-card-footer">
        <Link to="/forgot-password" className="login-forgot-link">
          Forgot password?
        </Link>
      </div>

      <p className="login-disclaimer">
        Kampala University (Proposed QR-Code Attendance System). Not an officially approved university system.{" "}
        <Link to="/privacy">Privacy notice</Link>
      </p>
    </div>
  );
}
