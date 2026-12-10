import { useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { ArrowLeft, ArrowRight, Eye, EyeOff, Plus, Trash2, Upload } from "lucide-react";
import { apiDelete, apiPatch, apiUpload } from "../api/client";
import { Alert, Badge, Button, Card } from "./ui";
import { InputField } from "./Fields";
import { useBranding } from "../context/BrandingContext";
import { useToast } from "../context/ToastContext";
import { errorMessage } from "../utils/format";

/** Super-administrator controls for the system logo, splash messages and the login background slides. */
export default function BrandingManager() {
  const toast = useToast();
  const { branding, logoUrl, reloadBranding } = useBranding();
  const logoInputRef = useRef(null);
  const slidesInputRef = useRef(null);
  const [logoBusy, setLogoBusy] = useState(false);
  const [slideBusy, setSlideBusy] = useState(false);

  const form = useForm({
    values: {
      loading_text: branding.loading_text || "QR Attendance system loading, please wait...",
      launching_text: branding.launching_text || "QR Attendance system for Kampala University launching, please wait...",
      slide_interval_seconds: branding.slide_interval_seconds ?? 6,
    },
  });

  const saveBrandingText = async (values) => {
    try {
      await apiPatch("/branding/", {
        loading_text: values.loading_text.trim(),
        launching_text: values.launching_text.trim(),
        slide_interval_seconds: Number(values.slide_interval_seconds) || 6,
      });
      await reloadBranding();
      toast.success("Branding and launch messages saved.");
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };

  const uploadLogo = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setLogoBusy(true);
    try {
      const fd = new FormData();
      fd.append("image", file);
      await apiUpload("/branding/logo/", fd);
      await reloadBranding();
      toast.success("System logo updated across login, splash screen, and app icon.");
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setLogoBusy(false);
    }
  };

  const clearLogo = async () => {
    setLogoBusy(true);
    try {
      await apiDelete("/branding/logo/");
      await reloadBranding();
      toast.success("Reverted to default institutional logo.");
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setLogoBusy(false);
    }
  };

  const uploadSlides = async (e) => {
    const files = Array.from(e.target.files || []);
    e.target.value = "";
    if (!files.length) return;
    setSlideBusy(true);
    try {
      const fd = new FormData();
      files.forEach((f) => fd.append("images", f));
      await apiUpload("/branding/slides/", fd);
      await reloadBranding();
      toast.success(`${files.length} background slide(s) uploaded.`);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setSlideBusy(false);
    }
  };

  const slides = branding.slides || [];

  const moveSlide = async (index, dir) => {
    const targetIdx = index + dir;
    if (targetIdx < 0 || targetIdx >= slides.length) return;
    const a = slides[index];
    const b = slides[targetIdx];
    setSlideBusy(true);
    try {
      await apiPatch(`/branding/slides/${a.id}/`, { sort_order: targetIdx });
      await apiPatch(`/branding/slides/${b.id}/`, { sort_order: index });
      await reloadBranding();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setSlideBusy(false);
    }
  };

  const toggleSlide = async (slide) => {
    setSlideBusy(true);
    try {
      await apiPatch(`/branding/slides/${slide.id}/`, { is_active: !slide.is_active });
      await reloadBranding();
      toast.success(slide.is_active ? "Slide hidden from login page." : "Slide enabled on login page.");
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setSlideBusy(false);
    }
  };

  const removeSlide = async (slide) => {
    setSlideBusy(true);
    try {
      await apiDelete(`/branding/slides/${slide.id}/`);
      await reloadBranding();
      toast.success("Slide removed.");
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setSlideBusy(false);
    }
  };

  return (
    <div className="stack">
      <div className="grid cols-2">
        <Card title="Institutional Logo & App Icon">
          <p className="muted">
            This logo appears on the Login page, SideNav, browser reload screen, and as the app icon &amp; launch screen when installed on Android, iOS, Windows, or macOS.
          </p>
          <div className="branding-logo-box">
            <div className="branding-logo-preview">
              <img src={logoUrl} alt="Current system logo" />
            </div>
            <div className="stack" style={{ flex: 1, minWidth: 180 }}>
              <input
                ref={logoInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="sr-only"
                aria-label="Upload system logo"
                onChange={uploadLogo}
              />
              <div className="row" style={{ gap: "0.5rem" }}>
                <Button icon={Upload} loading={logoBusy} onClick={() => logoInputRef.current?.click()}>
                  {branding.has_custom_logo ? "Change logo" : "Upload logo"}
                </Button>
                {branding.has_custom_logo && (
                  <Button variant="secondary" icon={Trash2} disabled={logoBusy} onClick={clearLogo}>
                    Reset default
                  </Button>
                )}
              </div>
              <span className="muted" style={{ fontSize: "0.82rem" }}>
                PNG (transparent recommended), JPEG, or WebP up to 8 MB. Automatically generates 192×192 and 512×512 PWA icons.
              </span>
            </div>
          </div>

          <div className="branding-splash-previews">
            <div className="splash-mini-preview">
              <span className="splash-mini-tag">Browser Reload / Refresh</span>
              <img src={logoUrl} alt="" />
              <p>{form.watch("loading_text")}</p>
            </div>
            <div className="splash-mini-preview">
              <span className="splash-mini-tag">Installed App Launch</span>
              <img src={logoUrl} alt="" />
              <p>{form.watch("launching_text")}</p>
            </div>
          </div>
        </Card>

        <Card title="Loading, Launch & Slideshow Settings">
          <form onSubmit={form.handleSubmit(saveBrandingText)} noValidate>
            <InputField
              label="Reloading / Refreshing message"
              name="loading_text"
              hint="Shown alongside your logo when reloading or refreshing in the browser."
              register={(n) => form.register(n, { required: "Enter a loading message.", maxLength: { value: 160, message: "Max 160 characters." } })}
              error={form.formState.errors.loading_text?.message}
            />
            <InputField
              label="Installed device launch message"
              name="launching_text"
              hint="Shown alongside your logo when opening the installed PWA app on phones or laptops."
              register={(n) => form.register(n, { required: "Enter a launch message.", maxLength: { value: 160, message: "Max 160 characters." } })}
              error={form.formState.errors.launching_text?.message}
            />
            <InputField
              label="Login background slide interval (seconds)"
              name="slide_interval_seconds"
              type="number"
              hint="Seconds before smoothly cross-fading to the next background slide (3 to 60 s)."
              register={(n) => form.register(n, { min: { value: 3, message: "Min 3s" }, max: { value: 60, message: "Max 60s" } })}
              error={form.formState.errors.slide_interval_seconds?.message}
            />
            <div className="form-actions">
              <Button type="submit" loading={form.formState.isSubmitting}>
                Save branding settings
              </Button>
            </div>
          </form>
        </Card>
      </div>

      <Card
        title="Login Page Background Slides"
        actions={
          <div className="row" style={{ gap: "0.6rem" }}>
            <Badge tone={slides.length >= 5 ? "good" : "info"}>
              {slides.length} / 5+ slides
            </Badge>
            <input
              ref={slidesInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              multiple
              className="sr-only"
              aria-label="Upload login background slides"
              onChange={uploadSlides}
            />
            <Button icon={Plus} loading={slideBusy} onClick={() => slidesInputRef.current?.click()}>
              Add background slides
            </Button>
          </div>
        }
      >
        <p className="muted">
          Upload <strong>at least 5 campus or institutional photos</strong> (up to 12). Slides cross-fade smoothly behind the glassmorphic login card without moving or affecting the login container. You can select 5 or more images at once.
        </p>

        {slides.length < 5 && (
          <Alert type="info">
            {slides.length === 0
              ? "No custom slides uploaded yet (currently showing the default campus panorama). Select 5 or more photos to enable the multi-slide background."
              : `You have uploaded ${slides.length} slide(s). Add ${5 - slides.length} more to reach at least 5 background slides.`}
          </Alert>
        )}

        {slides.length > 0 && (
          <div className="branding-slides-grid">
            {slides.map((slide, idx) => (
              <div key={slide.id} className={`branding-slide-card ${slide.is_active ? "" : "inactive"}`}>
                <div className="branding-slide-thumb">
                  <img src={slide.image} alt={slide.title || `Slide ${idx + 1}`} />
                  <span className="branding-slide-num">#{idx + 1}</span>
                  {!slide.is_active && <span className="branding-slide-hidden">Hidden</span>}
                </div>
                <div className="branding-slide-controls">
                  <div className="row" style={{ gap: "0.25rem" }}>
                    <Button
                      variant="ghost"
                      size="small"
                      icon={ArrowLeft}
                      disabled={slideBusy || idx === 0}
                      onClick={() => moveSlide(idx, -1)}
                      aria-label={`Move slide ${idx + 1} earlier`}
                    />
                    <Button
                      variant="ghost"
                      size="small"
                      icon={ArrowRight}
                      disabled={slideBusy || idx === slides.length - 1}
                      onClick={() => moveSlide(idx, 1)}
                      aria-label={`Move slide ${idx + 1} later`}
                    />
                  </div>
                  <div className="row" style={{ gap: "0.25rem" }}>
                    <Button
                      variant="ghost"
                      size="small"
                      icon={slide.is_active ? Eye : EyeOff}
                      disabled={slideBusy}
                      onClick={() => toggleSlide(slide)}
                      aria-label={slide.is_active ? `Hide slide ${idx + 1}` : `Show slide ${idx + 1}`}
                    />
                    <Button
                      variant="ghost"
                      size="small"
                      icon={Trash2}
                      disabled={slideBusy}
                      onClick={() => removeSlide(slide)}
                      aria-label={`Delete slide ${idx + 1}`}
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
