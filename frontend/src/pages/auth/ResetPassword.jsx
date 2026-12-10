import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { apiPost } from "../../api/client";
import { Alert, Button } from "../../components/ui";
import { TextField } from "../../components/Fields";
import { errorMessage } from "../../utils/format";
import AuthShell from "./AuthShell";

export default function ResetPassword() {
  const [params] = useSearchParams();
  const uid = params.get("uid");
  const token = params.get("token");
  const [done, setDone] = useState(false);
  const [error, setError] = useState(null);
  const { register, handleSubmit, getValues, formState: { errors, isSubmitting } } = useForm({ defaultValues: { password: "", confirm: "" } });

  if (!uid || !token) {
    return (
      <AuthShell title="Reset link problem">
        <Alert type="error">This link is incomplete. Request a new one.</Alert>
        <Link to="/forgot-password">Request a new reset link</Link>
      </AuthShell>
    );
  }
  const onSubmit = async ({ password }) => {
    setError(null);
    try { await apiPost("/auth/password-reset/confirm/", { uid, token, new_password: password }); setDone(true); } catch (e) { setError(e); }
  };
  return (
    <AuthShell title="Choose a new password" subtitle="Use at least 10 characters. Avoid common passwords.">
      {done ? (
        <>
          <Alert type="success">Password updated. You can now sign in.</Alert>
          <Link className="btn block" to="/login">Go to sign in</Link>
        </>
      ) : (
        <>
          {error && <Alert type="error">{errorMessage(error)} {["token", "uid"].some((k) => error.details?.[k]) && <Link to="/forgot-password">Request a new link</Link>}</Alert>}
          <form onSubmit={handleSubmit(onSubmit)} noValidate>
            <TextField label="New password" type="password" name="password" autoComplete="new-password"
              register={(n) => register(n, { required: "Enter a new password.", minLength: { value: 10, message: "Use at least 10 characters." } })} error={errors.password?.message} />
            <TextField label="Confirm new password" type="password" name="confirm" autoComplete="new-password"
              register={(n) => register(n, { required: "Confirm the new password.", validate: (v) => v === getValues("password") || "The passwords do not match." })} error={errors.confirm?.message} />
            <Button type="submit" block loading={isSubmitting}>Save password</Button>
          </form>
        </>
      )}
    </AuthShell>
  );
}
