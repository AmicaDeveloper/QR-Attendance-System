import { Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { homePath } from "../../utils/roles";
import AuthShell from "./AuthShell";

export function Unauthorized() {
  const { status, user } = useAuth();
  return (
    <AuthShell title="Access not permitted" subtitle="Your account does not have access to that page.">
      <Link className="btn block" to={status === "authenticated" ? homePath(user) : "/login"}>{status === "authenticated" ? "Go to my dashboard" : "Sign in"}</Link>
    </AuthShell>
  );
}

export function NotFound() {
  const { status, user } = useAuth();
  return (
    <AuthShell title="Page not found" subtitle="The page you are looking for does not exist or has moved.">
      <Link className="btn block" to={status === "authenticated" ? homePath(user) : "/login"}>{status === "authenticated" ? "Go to my dashboard" : "Go to sign in"}</Link>
    </AuthShell>
  );
}
