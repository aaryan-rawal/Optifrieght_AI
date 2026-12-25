import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "./AuthProvider";

interface Props {
  roles: string[];
}

export function RequireRole({ roles }: Props) {
  const { user } = useAuth();
  return user && roles.includes(user.role) ? <Outlet /> : <Navigate to="/" replace />;
}
