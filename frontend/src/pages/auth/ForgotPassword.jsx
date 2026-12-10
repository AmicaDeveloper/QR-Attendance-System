import { useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { apiPost } from "../../api/client";
import { Alert, Button } from "../../components/ui";
import { TextField } from "../../components/Fields";
import AuthShell from "./AuthShell";

export default function ForgotPassword() {
  const [done, setDone] = useState(false);
  const [error, setError] = useState(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({ defaultValues: { email: "" } });
  const onSubmit = async ({ email }) => {
    setError(null);
    try { await apiPost("/auth/password-reset/", { email: email.trim() }); setDone(true); } catch (e) { setError(e); }
  };
  return (
    <AuthShell title="Reset your password" subtitle="Enter your email and we will send a reset link if the account exists.">
      {done ? <Alert type="success">If that account exists, a reset link has been sent. Check your inbox.</Alert> : (
        <>
          {error && <Alert type="error">{error.message}</Alert>}
          <form onSubmit={handleSubmit(onSubmit)} noValidate>
            <TextField label="Email" type="email" name="email" autoComplete="email" register={(n) => register(n, { required: "Enter your email address.", pattern: { value: /^\S+@\S+\.\S+$/, message: "Enter a valid email address." } })} error={errors.email?.message} />
            <Button type="submit" block loading={isSubmitting}>Send reset link</Button>
          </form>
        </>
      )}
      <p style={{ marginTop: "1rem", textAlign: "center" }}><Link to="/login">Back to sign in</Link></p>
    </AuthShell>
  );
}
