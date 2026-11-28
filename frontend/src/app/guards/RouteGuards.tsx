import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useSession } from "../../lib/session";
import { Button } from "../../components/foundation/Button";
import { ErrorState } from "../../components/feedback/Feedback";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useSession();
  const location = useLocation();

  if (loading) return <div aria-busy="true" style={{ minHeight: 180 }} />;
  if (!user) {
    const next = encodeURIComponent(`${location.pathname}${location.search}`);
    return <Navigate to={`/entrar?next=${next}`} replace />;
  }
  return <>{children}</>;
}

export function RequireRole({
  roles,
  children
}: {
  roles: string[];
  children: ReactNode;
}) {
  const { user, loading } = useSession();
  const location = useLocation();

  if (loading) return <div aria-busy="true" style={{ minHeight: 180 }} />;
  if (!user) {
    const next = encodeURIComponent(`${location.pathname}${location.search}`);
    return <Navigate to={`/entrar?next=${next}`} replace />;
  }

  const role = (user as typeof user & { role?: string }).role;
  if (!role || !roles.includes(role)) {
    return (
      <div style={{ display: "grid", gap: 12 }}>
        <ErrorState message="No tienes permiso para abrir esta sección." />
        <Link to="/">
          <Button variant="secondary">Volver al inicio</Button>
        </Link>
      </div>
    );
  }

  return <>{children}</>;
}
