import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { Camera, Laptop, LogOut, Moon, Sun, Trash2 } from "lucide-react";
import { apiDelete, apiPatch, apiPost, apiUpload, tokenStore } from "../../api/client";
import { Badge, Button, Card, PageHeader } from "../../components/ui";
import { TextAreaField, TextField } from "../../components/Fields";
import BrandingManager from "../../components/BrandingManager";
import { ConfirmDialog } from "../../components/Modal";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
import { useToast } from "../../context/ToastContext";
import { errorMessage, fieldErrors, initials } from "../../utils/format";
import { ROLES, roleCodes } from "../../utils/roles";

function applyServerErrors(err, setError) {
  const fields = fieldErrors(err);
  Object.entries(fields).forEach(([k, v]) => setError(k, { message: v }));
  return Object.keys(fields).length > 0;
}

export default function Profile() {
  const { user, reloadProfile, logout } = useAuth();
  const navigate = useNavigate();
  const [confirmingSignOut, setConfirmingSignOut] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const { theme, setTheme } = useTheme();
  const toast = useToast();
  const fileRef = useRef(null);
  const [avatarBusy, setAvatarBusy] = useState(false);

  const roles = roleCodes(user);
  const isSuperAdmin = roles.includes("SUPER_ADMIN");
  const isAnyAdmin = roles.some((r) => ["SUPER_ADMIN", "ACADEMIC_ADMIN"].includes(r));

  const profile = useForm({
    defaultValues: {
      full_name: user.full_name || "",
      phone: user.phone || "",
      bio: user.bio || "",
      username: user.username || "",
      email: user.email || "",
    },
  });
  const pw = useForm({ defaultValues: { old_password: "", new_password: "", confirm: "" } });

  const saveProfile = async (values) => {
    const payload = {
      full_name: values.full_name.trim(),
      phone: values.phone.trim(),
    };
    const nextBio = (values.bio || "").trim();
    if (nextBio !== (user.bio || "")) {
      payload.bio = nextBio;
    }
    if (isSuperAdmin) {
      payload.username = (values.username || "").trim();
      payload.email = (values.email || "").trim();
    }
    try {
      await apiPatch("/auth/profile/", payload);
      await reloadProfile();
      toast.success("Profile updated.");
    } catch (e) {
      if (!applyServerErrors(e, profile.setError)) toast.error(errorMessage(e));
    }
  };

  const uploadAvatar = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      toast.error("The photo must be 5 MB or smaller.");
      return;
    }
    setAvatarBusy(true);
    try {
      const formData = new FormData();
      formData.append("image", file);
      await apiUpload("/auth/profile/avatar/", formData);
      await reloadProfile();
      toast.success("Profile photo updated.");
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setAvatarBusy(false);
    }
  };

  const removeAvatar = async () => {
    setAvatarBusy(true);
    try {
      await apiDelete("/auth/profile/avatar/");
      await reloadProfile();
      toast.success("Profile photo removed.");
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setAvatarBusy(false);
    }
  };

  const signOut = async () => {
    setSigningOut(true);
    try { await logout(); } finally { setSigningOut(false); setConfirmingSignOut(false); }
    navigate("/login", { replace: true });
  };

  const changePassword = async (values) => {
    try {
      const { data } = await apiPost("/auth/change-password/", { old_password: values.old_password, new_password: values.new_password });
      tokenStore.set(data.access); // the server rotated the session; other devices are signed out
      pw.reset();
      toast.success("Password changed. Other devices have been signed out.");
    } catch (e) {
      if (!applyServerErrors(e, pw.setError)) toast.error(errorMessage(e));
    }
  };

  return (
    <>
      <PageHeader title="Profile settings" subtitle={user.username ? `@${user.username} · ${user.email}` : user.email} />
      <div className="grid cols-2">
        <Card title="Your details">
          <div className="profile-avatar-row">
            <div className="profile-avatar-preview">
              {user.avatar ? (
                <img src={user.avatar} alt={user.full_name} className="profile-avatar-img" />
              ) : (
                <span className="profile-avatar-fallback" aria-hidden="true">{initials(user.full_name)}</span>
              )}
            </div>
            <div className="profile-avatar-actions">
              <input
                ref={fileRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="sr-only"
                aria-label="Upload profile photo"
                onChange={uploadAvatar}
              />
              <div className="row" style={{ gap: "0.5rem" }}>
                <Button variant="secondary" size="small" icon={Camera} loading={avatarBusy} onClick={() => fileRef.current?.click()}>
                  {user.avatar ? "Change photo" : "Upload photo"}
                </Button>
                {user.avatar && (
                  <Button variant="ghost" size="small" icon={Trash2} disabled={avatarBusy} onClick={removeAvatar}>
                    Remove
                  </Button>
                )}
              </div>
              <span className="muted" style={{ fontSize: "0.8rem" }}>JPEG, PNG or WebP · max 5 MB</span>
            </div>
          </div>

          <p className="row">{roles.map((r) => <Badge key={r} tone="info">{ROLES[r]?.label || r}</Badge>)}</p>
          {user.student_registration_number && (
            <div className="profile-identity-card">
              <div className="item-row"><span><strong>Registration No:</strong></span> <span>{user.student_registration_number}</span></div>
              {user.student_number && <div className="item-row"><span><strong>Student No:</strong></span> <span>{user.student_number}</span></div>}
            </div>
          )}
          {user.lecturer_staff_id && (
            <div className="profile-identity-card">
              <div className="item-row"><span><strong>Staff ID:</strong></span> <span>{user.lecturer_staff_id}</span></div>
            </div>
          )}
          {isAnyAdmin && !user.student_registration_number && !user.lecturer_staff_id && (
            <div className="profile-identity-card">
              <div className="item-row">
                <span><strong>Administrator Role:</strong></span>
                <span>{isSuperAdmin ? "System Super Administrator" : "Academic Administrator"}</span>
              </div>
              {user.username && (
                <div className="item-row"><span><strong>Sign-in Username:</strong></span> <span>@{user.username}</span></div>
              )}
              <div className="item-row"><span><strong>Scope:</strong></span> <span>Kampala University</span></div>
            </div>
          )}

          <form onSubmit={profile.handleSubmit(saveProfile)} noValidate>
            {isSuperAdmin && (
              <>
                <TextField
                  label="Username"
                  name="username"
                  autoComplete="username"
                  placeholder="e.g. admin.dree"
                  hint="3–30 characters (letters, numbers, dots, dashes, underscores). You can sign in using this username."
                  register={(n) =>
                    profile.register(n, {
                      maxLength: { value: 30, message: "Use 30 characters or fewer." },
                      validate: (v) => {
                        const s = (v || "").trim();
                        if (!s) return true;
                        if (s.length < 3) return "Use at least 3 characters.";
                        if (!/^[a-zA-Z0-9._-]+$/.test(s)) return "Use letters, numbers, dots, dashes and underscores only.";
                        return true;
                      },
                    })
                  }
                  error={profile.formState.errors.username?.message}
                />
                <TextField
                  label="Email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  register={(n) => profile.register(n, { required: "Enter your email address." })}
                  error={profile.formState.errors.email?.message}
                />
              </>
            )}
            <TextField label="Full name" name="full_name" autoComplete="name" register={(n) => profile.register(n, { required: "Enter your name.", maxLength: { value: 150, message: "Too long." } })} error={profile.formState.errors.full_name?.message} />
            <TextField label="Telephone" name="phone" type="tel" autoComplete="tel" hint="Optional" register={(n) => profile.register(n, { maxLength: { value: 30, message: "Too long." } })} error={profile.formState.errors.phone?.message} />
            <TextAreaField
              label="Bio"
              name="bio"
              placeholder="Write a short bio, office details, or profile note..."
              hint="Optional · up to 500 characters"
              register={(n) => profile.register(n, { maxLength: { value: 500, message: "Keep your bio under 500 characters." } })}
              error={profile.formState.errors.bio?.message}
            />
            <div className="form-actions"><Button type="submit" loading={profile.formState.isSubmitting}>Save changes</Button></div>
          </form>
        </Card>
        <Card title="Change password">
          <form onSubmit={pw.handleSubmit(changePassword)} noValidate>
            <TextField label="Current password" type="password" name="old_password" autoComplete="current-password" register={(n) => pw.register(n, { required: "Enter your current password." })} error={pw.formState.errors.old_password?.message} />
            <TextField label="New password" type="password" name="new_password" autoComplete="new-password" hint="At least 10 characters; avoid common passwords."
              register={(n) => pw.register(n, { required: "Enter a new password.", minLength: { value: 10, message: "Use at least 10 characters." } })} error={pw.formState.errors.new_password?.message} />
            <TextField label="Confirm new password" type="password" name="confirm" autoComplete="new-password"
              register={(n) => pw.register(n, { required: "Confirm the new password.", validate: (v) => v === pw.getValues("new_password") || "The passwords do not match." })} error={pw.formState.errors.confirm?.message} />
            <div className="form-actions"><Button type="submit" loading={pw.formState.isSubmitting}>Change password</Button></div>
          </form>
        </Card>
        <Card title="Appearance & theme">
          <p className="muted" style={{ marginBottom: "1rem" }}>
            Choose your preferred theme for the attendance management system. Preferences are remembered across sessions.
          </p>
          <div className="row" style={{ gap: "0.6rem" }}>
            <Button
              variant={theme === "light" ? "primary" : "secondary"}
              onClick={() => setTheme("light")}
              icon={Sun}
            >
              Light
            </Button>
            <Button
              variant={theme === "system" ? "primary" : "secondary"}
              onClick={() => setTheme("system")}
              icon={Laptop}
            >
              System Default
            </Button>
            <Button
              variant={theme === "dark" ? "primary" : "secondary"}
              onClick={() => setTheme("dark")}
              icon={Moon}
            >
              Dark
            </Button>
          </div>
        </Card>
      </div>
      {isSuperAdmin && (
        <section aria-label="Logo and login slides" style={{ marginTop: "1.25rem" }}>
          <h2>Logo &amp; login page slides</h2>
          <BrandingManager />
        </section>
      )}
      <Card title="Sign out" className="signout-card">
        <p className="muted">Sign out of QR Attendance on this device. You will be asked to confirm first.</p>
        <Button variant="danger" icon={LogOut} onClick={() => setConfirmingSignOut(true)}>Sign out</Button>
      </Card>
      {confirmingSignOut && (
        <ConfirmDialog
          title="Sign out?"
          message="Do you want to sign out of QR Attendance on this device?"
          confirmLabel="Yes, sign out"
          danger
          loading={signingOut}
          onConfirm={signOut}
          onClose={() => setConfirmingSignOut(false)}
        />
      )}
      <p className="muted" style={{ marginTop: "1rem" }}>See how your data is handled in the <Link to="/privacy">privacy notice</Link>.</p>
    </>
  );
}
