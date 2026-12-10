import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { AppSplash } from "../context/BrandingContext";
import { hasAnyRole, homePath } from "../utils/roles";

export const FullPageLoader = () => <AppSplash />;

/** Role gate for a route tree. This is a convenience: the API enforces permissions on every request. */
export function RequireRole({ roles }) {
  const { status, user } = useAuth();
  const location = useLocation();
  if (status === "loading") return <FullPageLoader />;
  if (status !== "authenticated") return <Navigate to="/login" replace state={{ from: location }} />;
  if (!hasAnyRole(user, roles)) return <Navigate to="/unauthorized" replace />;
  return <Outlet />;
}

export function RootRedirect() {
  const { status, user } = useAuth();
  if (status === "loading") return <FullPageLoader />;
  return <Navigate to={status === "authenticated" ? homePath(user) : "/login"} replace />;
}
