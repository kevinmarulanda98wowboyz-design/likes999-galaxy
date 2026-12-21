import type { User } from "../../lib/api";

export type NavItem = {
  to: string;
  label: string;
  icon: string;
  end?: boolean;
  requiresAuth?: boolean;
  profile?: boolean;
};

export const PRIMARY_NAV: NavItem[] = [
  { to: "/", label: "Inicio", icon: "sports_esports", end: true },
  { to: "/explorar", label: "Explorar", icon: "explore" },
  { to: "/crear", label: "Crear", icon: "add", requiresAuth: true },
  { to: "/comunidad", label: "Comunidad", icon: "groups" },
  { to: "/perfil", label: "Perfil", icon: "person", profile: true }
];

export const SECONDARY_NAV: NavItem[] = [
  { to: "/chat", label: "Mensajes", icon: "chat_bubble", requiresAuth: true },
  { to: "/notificaciones", label: "Notificaciones", icon: "notifications", requiresAuth: true },
  { to: "/directorio", label: "Directorio", icon: "person_search" },
  { to: "/recompensas", label: "Recompensas", icon: "redeem" },
  { to: "/cuenta", label: "Cuenta", icon: "settings", requiresAuth: true }
];

export type AdminSection = "overview" | "users" | "reports" | "audit" | "config";

export const ADMIN_NAV: Array<{ section: AdminSection; label: string; icon: string; group: string }> = [
  { section: "overview", label: "Panel de control", icon: "grid_view", group: "Resumen" },
  { section: "users", label: "Usuarios", icon: "badge", group: "Comunidad" },
  { section: "reports", label: "Moderación", icon: "gavel", group: "Comunidad" },
  { section: "audit", label: "Auditoría", icon: "manage_history", group: "Control" },
  { section: "config", label: "Contenido remoto", icon: "tune", group: "Control" }
];

export function navPath(item: NavItem, user: User | null): string {
  if (item.profile) return user ? `/u/${user.id}` : "/entrar";
  return item.to;
}

export function isNavActive(pathname: string, item: NavItem, user: User | null): boolean {
  if (item.profile) {
    return pathname.startsWith("/u/");
  }
  if (item.end || item.to === "/") return pathname === item.to;
  if (item.to === "/comunidad") {
    return pathname === "/comunidad" || pathname.startsWith("/comunidad/") || pathname.startsWith("/grupos") || pathname.startsWith("/clanes");
  }
  return pathname === item.to || pathname.startsWith(`${item.to}/`);
}
