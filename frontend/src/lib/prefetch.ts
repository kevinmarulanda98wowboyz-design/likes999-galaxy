// Prefetch on intent: the chunk starts downloading when the pointer touches a
// navigation target, not when the route is already mounted.
const ROUTE_LOADERS: Record<string, () => Promise<unknown>> = {
  "/": () => import("../features/home/HomePage"),
  "/explorar": () => import("../features/explore/VideoExplorePage"),
  "/comunidad": () => import("../features/community/CommunityPage"),
  "/comunidad/usuarios": () => import("../features/community/UsersDirectoryPage"),
  "/comunidad/herramientas": () => import("../features/community-tools/CommunityToolsPage"),
  "/directorio": () => import("../features/community/UsersDirectoryPage"),
  "/crear": () => import("../features/create/CreateChooserPage"),
  "/planes/vip": () => import("../features/services/ServicesHubPage"),
  "/servicios": () => import("../features/services/ServicesHubPage"),
  "/wallet": () => import("../features/wallet/WalletPage"),
  "/chat": () => import("../features/messages/MessagesPage"),
  "/ajustes": () => import("../features/settings/SettingsPage"),
  "/historias": () => import("../features/stories/StoriesPage"),
  "/notificaciones": () => import("../griid/pages/Notifications"),
  "/herramientas": () => import("../features/tools/ToolsHubPage"),
  "/grupos": () => import("../features/spaces/SpacesDirectoryPage"),
  "/clanes": () => import("../features/spaces/SpacesDirectoryPage"),
  "/buscar": () => import("../features/search/SearchPage"),
  "/u": () => import("../features/profile/ProfilePage"),
  "/p": () => import("../griid/pages/PostDetail"),
  "/crear/publicacion": () => import("../griid/pages/Create"),
  "/cuenta/editar": () => import("../features/profile/EditProfilePage")
};

function keyFor(path: string): string {
  const clean = path.split("?")[0].replace(/\/+$/, "") || "/";
  if (ROUTE_LOADERS[clean]) return clean;
  return Object.keys(ROUTE_LOADERS)
    .filter((route) => route !== "/" && clean.startsWith(`${route}/`))
    .sort((a, b) => b.length - a.length)[0] ?? "";
}

export function prefetchRoute(path: string): void {
  const key = keyFor(path);
  if (!key) return;
  void ROUTE_LOADERS[key]().catch(() => undefined);
}

export function prefetchAppRoutes(): void {
  for (const load of Object.values(ROUTE_LOADERS)) {
    void load().catch(() => undefined);
  }
}
