import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { PageLoader } from "@/components/ui/Feedback";

/**
 * Wraps a route element; redirects to /login (or /admin/login) if not
 * authenticated, or if `role` is specified and doesn't match the current
 * session's role (e.g. a student trying to hit an /admin/* route).
 */
export function ProtectedRoute({ children, role }) {
  const { isAuthenticated, role: currentRole, loading } = useAuth();
  const location = useLocation();

  if (loading) return <PageLoader label="Checking your session..." />;

  if (!isAuthenticated) {
    const loginPath = role === "admin" ? "/admin/login" : "/login";
    return <Navigate to={loginPath} state={{ from: location }} replace />;
  }

  if (role && currentRole !== role) {
    return <Navigate to={currentRole === "admin" ? "/admin" : "/dashboard"} replace />;
  }

  return children;
}
