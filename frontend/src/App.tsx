import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate, useParams } from "react-router-dom";
import { StitchFrame } from "./components/StitchFrame";
import { GriidAppShell, activeFromPath } from "./design-system";
import { AppProviders } from "./app/providers/AppProviders";
import { AppErrorBoundary } from "./app/errors/AppErrorBoundary";
import { RequireAuth } from "./app/guards/RouteGuards";
import { NotificationBanners } from "./features/notifications/NotificationBanners";
import { GlobalPullToRefresh } from "./features/pull-to-refresh/GlobalPullToRefresh";
import { UpdateBanner } from "./features/updates/UpdateBanner";
import { HomePage } from "./features/home/HomePage";
import { AuthPage, NewPasswordScreen, PasswordResetSuccessScreen, VerifyCodeScreen } from "./pages/Auth";
import { NotFoundPage } from "./features/not-found/NotFoundPage";
import { rememberReferral } from "./lib/referral";
import {
  consumeScrollRestore,
  readLastRoute,
  readRouteScroll,
  rememberLastRoute,
  rememberRouteScroll,
  requestScrollRestore
} from "./lib/routeMemory";
import { startNativeLinkListener } from "./lib/nativeLink";
import { PermissionGate } from "./components/PermissionGate";
import { prefetchAppRoutes } from "./lib/prefetch";
import { api, asset } from "./lib/api";
import { useIsFetching, useQueryClient } from "@tanstack/react-query";

const AdminPage = lazy(() => import("./features/admin/AdminPage").then((m) => ({ default: m.AdminPage })));
const VideoExplorePage = lazy(() => import("./features/explore/VideoExplorePage").then((m) => ({ default: m.VideoExplorePage })));
const SearchPage = lazy(() => import("./features/search/SearchPage").then((m) => ({ default: m.SearchPage })));
const CommunityPage = lazy(() => import("./features/community/CommunityPage").then((m) => ({ default: m.CommunityPage })));
const UsersDirectoryPage = lazy(() => import("./features/community/UsersDirectoryPage").then((m) => ({ default: m.UsersDirectoryPage })));
const CommunityToolsPage = lazy(() => import("./features/community-tools/CommunityToolsPage").then((m) => ({ default: m.CommunityToolsPage })));
const CommunityToolDetailPage = lazy(() => import("./features/community-tools/CommunityToolDetailPage").then((m) => ({ default: m.CommunityToolDetailPage })));
const CommunityToolFormPage = lazy(() => import("./features/community-tools/CommunityToolFormPage").then((m) => ({ default: m.CommunityToolFormPage })));
const CreateChooserPage = lazy(() => import("./features/create/CreateChooserPage").then((m) => ({ default: m.CreateChooserPage })));
const CreateCommandPage = lazy(() => import("./features/commands/CreateCommandPage").then((m) => ({ default: m.CreateCommandPage })));
const ProfilePage = lazy(() => import("./features/profile/ProfilePage").then((m) => ({ default: m.ProfilePage })));
const ProfileConnectionsPage = lazy(() => import("./features/profile/ProfilePage").then((m) => ({ default: m.ProfileConnectionsPage })));
const EditProfilePage = lazy(() => import("./features/profile/EditProfilePage").then((m) => ({ default: m.EditProfilePage })));
const StoriesPage = lazy(() => import("./features/stories/StoriesPage").then((m) => ({ default: m.StoriesPage })));
const StoryArchivePage = lazy(() => import("./features/stories/StoryArchivePage").then((m) => ({ default: m.StoryArchivePage })));
const StoryPicker = lazy(() => import("./features/stories/StoryPicker").then((m) => ({ default: m.StoryPicker })));
const StoryStudio = lazy(() => import("./features/stories/StoryStudio").then((m) => ({ default: m.StoryStudio })));
const SettingsPage = lazy(() => import("./features/settings/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const ServicesHubPage = lazy(() => import("./features/services/ServicesHubPage").then((m) => ({ default: m.ServicesHubPage })));
const MessagesPage = lazy(() => import("./features/messages/MessagesPage").then((m) => ({ default: m.MessagesPage })));
const SpaceChatPage = lazy(() => import("./features/messages/MessagesPage").then((m) => ({ default: m.SpaceChatPage })));
const SpacesDirectoryPage = lazy(() => import("./features/spaces/SpacesDirectoryPage").then((m) => ({ default: m.SpacesDirectoryPage })));
const SpaceDetailPage = lazy(() => import("./features/spaces/SpaceDetailPage").then((m) => ({ default: m.SpaceDetailPage })));
const SpaceAdminPage = lazy(() => import("./features/spaces/SpaceAdminPage").then((m) => ({ default: m.SpaceAdminPage })));
const CreateSpacePage = lazy(() => import("./features/spaces/CreateSpacePage").then((m) => ({ default: m.CreateSpacePage })));
const CreatePage = lazy(() => import("./griid/pages/Create").then((m) => ({ default: m.CreatePage })));
const RightsPage = lazy(() => import("./griid/pages/Rights").then((m) => ({ default: m.RightsPage })));
const PostDetailPage = lazy(() => import("./griid/pages/PostDetail").then((m) => ({ default: m.PostDetailPage })));
const NotificationsPage = lazy(() => import("./griid/pages/Notifications").then((m) => ({ default: m.NotificationsPage })));
const PhotoViewerPage = lazy(() => import("./features/photo-viewer/PhotoViewerPage").then((m) => ({ default: m.PhotoViewerPage })));
const DesignSystemShowcase = lazy(() => import("./features/design-system/ShowcasePage").then((m) => ({ default: m.DesignSystemShowcase })));
const BoostPage = lazy(() => import("./features/boost/BoostPage").then((m) => ({ default: m.BoostPage })));
const WalletPage = lazy(() => import("./features/wallet/WalletPage").then((m) => ({ default: m.WalletPage })));
const ToolsHubPage = lazy(() => import("./features/tools/ToolsHubPage").then((m) => ({ default: m.ToolsHubPage })));
const NickToolPage = lazy(() => import("./features/tools/NickToolPage").then((m) => ({ default: m.NickToolPage })));
const FpsToolPage = lazy(() => import("./features/tools/FpsToolPage").then((m) => ({ default: m.FpsToolPage })));
const CacheToolPage = lazy(() => import("./features/tools/CacheToolPage").then((m) => ({ default: m.CacheToolPage })));
import { useSession } from "./lib/session";
import "./styles/app.css";

function RouteFallback() {
  const location = useLocation();
  return (
    <GriidAppShell active={activeFromPath(location.pathname)}>
      <div className="route-fallback" role="status" aria-live="polite">
        <span className="route-fallback-sr">Cargando sección…</span>
        <div className="route-fallback-line route-fallback-line-wide" />
        <div className="route-fallback-line" />
        <div className="route-fallback-card" />
        <div className="route-fallback-card route-fallback-card-short" />
      </div>
    </GriidAppShell>
  );
}

function Shell({ children }: { children: ReactNode }) {
  const location = useLocation();
  return <GriidAppShell active={activeFromPath(location.pathname)}>{children}</GriidAppShell>;
}

function ScrollRestoration() {
  const location = useLocation();
  const currentPath = `${location.pathname}${location.search}${location.hash}`;
  const previous = useRef({ key: location.key, path: currentPath });
  const initial = useRef(true);
  const hydrated = useRef(false);

  useLayoutEffect(() => {
    if (typeof window === "undefined") return;
    if ("scrollRestoration" in window.history) window.history.scrollRestoration = "manual";
    const previousEntry = previous.current;
    if (previousEntry.key !== location.key) {
      try {
        sessionStorage.setItem(`griid:scroll:${previousEntry.key}`, String(window.scrollY));
      } catch {
        // Private mode can reject storage; navigation still works.
      }
      rememberRouteScroll(previousEntry.path, window.scrollY);
    }
    previous.current = { key: location.key, path: currentPath };
    let saved = 0;
    try {
      saved = Number(sessionStorage.getItem(`griid:scroll:${location.key}`) || 0);
    } catch {
      saved = 0;
    }
    if ((!Number.isFinite(saved) || saved <= 0) && (initial.current || consumeScrollRestore(currentPath))) {
      saved = readRouteScroll(currentPath);
    }
    initial.current = false;
    hydrated.current = false;
    const target = Number.isFinite(saved) ? saved : 0;
    let frame = 0;
    let stopped = false;
    const started = performance.now();
    const root = document.documentElement;
    const previousScrollBehavior = root.style.scrollBehavior;
    // `scroll-behavior: smooth` global haría que cada reintento reinicie la
    // animación; durante la restauración se fuerza salto inmediato.
    root.style.scrollBehavior = "auto";

    const stop = () => {
      stopped = true;
      if (frame) window.cancelAnimationFrame(frame);
      hydrated.current = true;
      root.style.scrollBehavior = previousScrollBehavior;
      window.removeEventListener("wheel", stop);
      window.removeEventListener("touchstart", stop);
      window.removeEventListener("keydown", stop);
    };

    // La ruta restaurada se monta en diferido y las imágenes alargan la página.
    // Reintentar unos instantes evita que el navegador recorte el scroll a 0.
    const apply = () => {
      frame = 0;
      if (stopped) return;
      window.scrollTo({ top: target, behavior: "auto" });
      const reached = Math.abs(window.scrollY - target) <= 2;
      if (target > 0 && !reached && performance.now() - started < 2500) {
        frame = window.requestAnimationFrame(apply);
      } else {
        stop();
      }
    };

    window.addEventListener("wheel", stop, { passive: true });
    window.addEventListener("touchstart", stop, { passive: true });
    window.addEventListener("keydown", stop);
    frame = window.requestAnimationFrame(apply);
    return stop;
  }, [currentPath, location.key]);

  useEffect(() => {
    let frame = 0;
    const save = () => {
      frame = 0;
      if (hydrated.current) rememberRouteScroll(currentPath, window.scrollY);
    };
    const onScroll = () => {
      if (!hydrated.current || frame) return;
      frame = window.requestAnimationFrame(save);
    };
    const onHide = () => {
      if (hydrated.current) rememberRouteScroll(currentPath, window.scrollY);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("pagehide", onHide);
    document.addEventListener("visibilitychange", onHide);
    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("pagehide", onHide);
      document.removeEventListener("visibilitychange", onHide);
    };
  }, [currentPath]);

  return null;
}

function RouteMemory() {
  const location = useLocation();
  const navigate = useNavigate();
  const restored = useRef(false);

  useLayoutEffect(() => {
    const current = `${location.pathname}${location.search}${location.hash}`;
    if (!restored.current) {
      restored.current = true;
      const saved = readLastRoute();
      const atRoot = location.pathname === "/" && !location.search && !location.hash;
      if (atRoot && saved && saved !== current) {
        requestScrollRestore(saved);
        navigate(saved, { replace: true });
        return;
      }
    }
    rememberLastRoute(current);
  }, [location, navigate]);

  return null;
}

function RedirectWithSearch({ to }: { to: string }) {
  const { search } = useLocation();
  return <Navigate to={{ pathname: to, search }} replace />;
}

function RedirectPostAlias() {
  const { id } = useParams();
  const { search } = useLocation();
  return <Navigate to={{ pathname: `/p/${id ?? ""}`, search }} replace />;
}

function ProfileAlias() {
  const { user } = useSession();
  return <Navigate to={user ? `/u/${user.id}` : "/entrar"} replace />;
}

function ReferralCapture() {
  const { search } = useLocation();
  useEffect(() => {
    const code = new URLSearchParams(search).get("ref");
    if (code) rememberReferral(code);
  }, [search]);
  return null;
}

function ReferralEntry() {
  const { code = "" } = useParams();
  const navigate = useNavigate();
  useEffect(() => {
    rememberReferral(code);
    navigate(`/registro?ref=${encodeURIComponent(code)}`, { replace: true });
  }, [code, navigate]);
  return null;
}

const PUBLIC_ROUTE_PREFIXES = [
  "/entrar",
  "/registro",
  "/recuperar",
  "/r/",
  "/login-tactico",
  "/admin",
  "/design-system",
  "/responsive",
  "/soporte",
  "/derechos",
  "/historias"
];

function isPublicRoute(pathname: string) {
  return PUBLIC_ROUTE_PREFIXES.some((prefix) =>
    prefix.endsWith("/") ? pathname.startsWith(prefix) : pathname === prefix || pathname.startsWith(`${prefix}/`)
  );
}

function BootScreen({ hint = "Comprobando tu sesión…" }: { hint?: string }) {
  return (
    <div className="boot-screen" role="status" aria-live="polite">
      <img src={asset("griid-mark.png?v=20261213c")} alt="" />
      <span>{hint}</span>
    </div>
  );
}

function ContentGate({ children }: { children: ReactNode }) {
  const fetching = useIsFetching();
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (ready) return;
    let cancelled = false;
    const fallback = window.setTimeout(() => setReady(true), 6000);
    const run = async () => {
      // Deja que las consultas iniciales arranquen antes de mirar si están activas.
      await new Promise((resolve) => window.setTimeout(resolve, 280));
      if (cancelled || fetching > 0) return;
      try {
        await document.fonts?.ready;
      } catch {
        // La fuente no debe bloquear la entrada.
      }
      const images = Array.from(document.querySelectorAll<HTMLImageElement>("#root img")).filter((image) => {
        const rect = image.getBoundingClientRect();
        return rect.bottom > -32 && rect.top < window.innerHeight + 32;
      });
      await Promise.all(
        images.map(
          (image) =>
            new Promise<void>((resolve) => {
              if (image.complete) return resolve();
              image.addEventListener("load", () => resolve(), { once: true });
              image.addEventListener("error", () => resolve(), { once: true });
            })
        )
      );
      if (!cancelled) setReady(true);
    };
    void run();
    return () => {
      cancelled = true;
      window.clearTimeout(fallback);
    };
  }, [fetching, ready]);

  return (
    <>
      {children}
      {ready ? null : <BootScreen hint="Cargando contenido…" />}
    </>
  );
}

function AuthGate({ children }: { children: ReactNode }) {
  const { user, loading } = useSession();
  const location = useLocation();
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!user) return;
    const timer = window.setTimeout(() => {
      prefetchAppRoutes();
      void queryClient.prefetchQuery({
        queryKey: ["explore", "videos", "foryou", user.id],
        queryFn: () => api.feed(60, "videos"),
        staleTime: 30_000
      });
      void queryClient.prefetchQuery({
        queryKey: ["home", "following", user.id],
        queryFn: () => api.feed(40, "following"),
        staleTime: 45_000
      });
      void queryClient.prefetchQuery({
        queryKey: ["community", "spaces"],
        queryFn: () => api.spaces(),
        staleTime: 20_000
      });
      void queryClient.prefetchQuery({
        queryKey: ["community", "invitations"],
        queryFn: () => api.spaceInvitations(),
        staleTime: 20_000
      });
      void queryClient.prefetchQuery({
        queryKey: ["spaces", "directory", "all", "all", ""],
        queryFn: () => api.spaces(),
        staleTime: 15_000
      });
      void queryClient.prefetchQuery({
        queryKey: ["conversations", ""],
        queryFn: () => api.conversations(""),
        staleTime: 20_000
      });
      void queryClient.prefetchQuery({
        queryKey: ["notifications"],
        queryFn: () => api.notifications(),
        staleTime: 20_000
      });
    }, 1800);
    return () => window.clearTimeout(timer);
  }, [user, queryClient]);

  if (loading) return <BootScreen />;
  if (!user && !isPublicRoute(location.pathname)) {
    const next = encodeURIComponent(`${location.pathname}${location.search}`);
    return <Navigate to={`/entrar?next=${next}`} replace />;
  }
  return (
    <>
      <ContentGate>{children}</ContentGate>
      <NotificationBanners />
    </>
  );
}

export default function App() {
  useEffect(() => {
    startNativeLinkListener();
  }, []);

  return (
    <BrowserRouter basename={import.meta.env.VITE_ROUTER_BASE ?? "/v2"}>
      <AppProviders>
        <PermissionGate />
        <GlobalPullToRefresh />
        <RouteMemory />
        <ReferralCapture />
        <UpdateBanner />
        <AppErrorBoundary>
          <ScrollRestoration />
          <Suspense fallback={<RouteFallback />}>
            <AuthGate>
            <Routes>
            <Route path="entrar" element={<AuthPage />} />
            <Route path="registro" element={<AuthPage />} />
            <Route path="r/:code" element={<ReferralEntry />} />
            <Route path="recuperar" element={<AuthPage />} />
            <Route path="recuperar/verificar" element={<VerifyCodeScreen />} />
            <Route path="recuperar/nueva" element={<NewPasswordScreen />} />
            <Route path="recuperar/completado" element={<PasswordResetSuccessScreen />} />
            <Route path="login-tactico" element={<RedirectWithSearch to="/entrar" />} />

            <Route index element={<HomePage />} />
            <Route path="comunidad" element={<CommunityPage />} />
            <Route path="comunidad/herramientas" element={<CommunityToolsPage />} />
            <Route path="comunidad/herramientas/subir" element={<RequireAuth><CommunityToolFormPage mode="create" /></RequireAuth>} />
            <Route path="comunidad/herramientas/:id" element={<CommunityToolDetailPage />} />
            <Route path="comunidad/herramientas/:id/editar" element={<RequireAuth><CommunityToolFormPage mode="edit" /></RequireAuth>} />
            <Route path="comunidad/personas" element={<RedirectWithSearch to="/directorio" />} />
            <Route path="comunidad/usuarios" element={<UsersDirectoryPage />} />
            <Route path="historias" element={<StoriesPage />} />
            <Route path="historias/archivo" element={<RequireAuth><StoryArchivePage /></RequireAuth>} />
            <Route path="explorar" element={<VideoExplorePage />} />
            <Route path="explorar/buscar" element={<RedirectWithSearch to="/buscar" />} />
            <Route path="explorar/publicaciones" element={<Navigate to="/explorar" replace />} />
            <Route path="explorar/videos" element={<VideoExplorePage />} />
            <Route path="explorar/videos/:id/comentarios" element={<StitchFrame page="explorar-comentarios" />} />
            <Route path="perfiles" element={<RedirectWithSearch to="/directorio" />} />
            <Route path="u/:id" element={<ProfilePage />} />
            <Route path="u/:id/conexiones" element={<ProfileConnectionsPage />} />
            <Route path="u/:id/trofeos" element={<StitchFrame page="perfil-trofeos" />} />
            <Route path="directorio" element={<UsersDirectoryPage />} />
            <Route path="directorio/ranking" element={<StitchFrame page="directorio-ranking" />} />
            <Route path="perfil/potenciador" element={<RequireAuth><BoostPage /></RequireAuth>} />
            <Route path="perfil/referidos" element={<StitchFrame page="perfil-referidos" />} />
            <Route path="perfil/referidos/:id" element={<StitchFrame page="detalle-referido" />} />

            <Route path="recompensas" element={<Navigate to="/wallet?tab=rewards" replace />} />
            <Route path="recompensas/catalogo" element={<Navigate to="/wallet?tab=rewards" replace />} />
            <Route path="misiones" element={<Navigate to="/wallet?tab=earn" replace />} />
            <Route path="planes" element={<RedirectWithSearch to="/planes/vip" />} />
            <Route path="planes/vip" element={<ServicesHubPage initialTab="vip" />} />
            <Route path="planes/elite/checkout" element={<StitchFrame page="checkout-elite" />} />
            <Route path="planes/elite/confirmacion" element={<StitchFrame page="pago-vip" />} />
            <Route path="wallet" element={<RequireAuth><WalletPage /></RequireAuth>} />
            <Route path="billetera" element={<Navigate to="/wallet" replace />} />
            <Route path="wallet/retiro" element={<Navigate to="/wallet?tab=info" replace />} />
            <Route path="historial" element={<Navigate to="/wallet?tab=history" replace />} />
            <Route path="notificaciones" element={<RequireAuth><NotificationsPage /></RequireAuth>} />
            <Route path="notificaciones/centro" element={<RedirectWithSearch to="/notificaciones" />} />
            <Route path="novedades" element={<StitchFrame page="novedades" />} />
            <Route path="herramientas" element={<ToolsHubPage />} />
            <Route path="herramientas/uid" element={<Navigate to="/herramientas" replace />} />
            <Route path="herramientas/nick" element={<NickToolPage />} />
            <Route path="herramientas/fps" element={<FpsToolPage />} />
            <Route path="herramientas/cache" element={<CacheToolPage />} />
            <Route path="servicios" element={<ServicesHubPage />} />
            <Route path="servicios/likes" element={<ServicesHubPage initialTab="likes" />} />
            <Route path="servicios/reapi" element={<ServicesHubPage initialTab="reapi" />} />
            <Route path="servicios/marketplace" element={<StitchFrame page="servicios-marketplace" />} />
            <Route path="derechos" element={<RightsPage />} />
            <Route path="soporte" element={<StitchFrame page="soporte" />} />
            <Route path="soporte/arbitraje" element={<StitchFrame page="soporte-arbitraje" />} />
            <Route path="seguridad" element={<RedirectWithSearch to="/ajustes/seguridad" />} />
            <Route path="cuenta" element={<RequireAuth><StitchFrame page="cuenta" /></RequireAuth>} />
            <Route path="cuenta/editar" element={<RequireAuth><EditProfilePage /></RequireAuth>} />
            <Route path="cuenta/entrar" element={<Navigate to="/entrar" replace />} />
            <Route path="cuenta/registro" element={<Navigate to="/registro" replace />} />
            <Route path="ajustes" element={<RequireAuth><SettingsPage /></RequireAuth>} />
            <Route path="ajustes/cuenta" element={<RequireAuth><SettingsPage /></RequireAuth>} />
            <Route path="ajustes/privacidad" element={<RequireAuth><SettingsPage /></RequireAuth>} />
            <Route path="ajustes/notificaciones" element={<RequireAuth><SettingsPage /></RequireAuth>} />
            <Route path="ajustes/apariencia" element={<RequireAuth><SettingsPage /></RequireAuth>} />
            <Route path="ajustes/seguridad" element={<RequireAuth><SettingsPage /></RequireAuth>} />
            <Route path="ajustes/seguridad/contrasena" element={<RequireAuth><NewPasswordScreen /></RequireAuth>} />
            <Route path="ajustes/seguridad/contrasena/cambiada" element={<PasswordResetSuccessScreen />} />
            <Route path="ajustes/servicios" element={<RequireAuth><SettingsPage /></RequireAuth>} />

            <Route path="chat" element={<RequireAuth><MessagesPage /></RequireAuth>} />
            <Route path="chat/:id" element={<RequireAuth><MessagesPage /></RequireAuth>} />
            <Route path="grupos" element={<SpacesDirectoryPage kind="group" />} />
            <Route path="clanes" element={<SpacesDirectoryPage kind="clan" />} />
            <Route path="comunidad/grupos" element={<Navigate to="/grupos" replace />} />
            <Route path="crear/espacio" element={<RequireAuth><StitchFrame page="space-create-selector" /></RequireAuth>} />
            <Route path="crear/publicacion" element={<RequireAuth><CreatePage initialMode="post" /></RequireAuth>} />
            <Route path="crear/video" element={<RequireAuth><CreatePage initialMode="clip" /></RequireAuth>} />
            <Route path="crear/comando" element={<RequireAuth><CreateCommandPage /></RequireAuth>} />
            <Route path="crear/historia" element={<RequireAuth><StoryPicker /></RequireAuth>} />
            <Route path="crear/historia/editar" element={<RequireAuth><StoryStudio /></RequireAuth>} />
            <Route path="crear/contenido" element={<Navigate to="/crear/publicacion" replace />} />
            <Route path="crear/exito" element={<Navigate to="/comunidad" replace />} />
            <Route path="publicar" element={<Navigate to="/crear/publicacion" replace />} />
            <Route path="grupos/crear" element={<RequireAuth><CreateSpacePage kind="group" /></RequireAuth>} />
            <Route path="clanes/crear" element={<RequireAuth><CreateSpacePage kind="clan" /></RequireAuth>} />
            <Route path="grupos/:id" element={<SpaceDetailPage kind="group" />} />
            <Route path="clanes/:id" element={<SpaceDetailPage kind="clan" />} />
            <Route path="grupos/:id/configuracion" element={<RequireAuth><SpaceAdminPage /></RequireAuth>} />
            <Route path="clanes/:id/configuracion" element={<RequireAuth><SpaceAdminPage /></RequireAuth>} />
            <Route path="grupos/:id/chat" element={<RequireAuth><SpaceChatPage /></RequireAuth>} />
            <Route path="clanes/:id/chat" element={<RequireAuth><SpaceChatPage /></RequireAuth>} />
            <Route path="grupos/:id/panel" element={<RequireAuth><SpaceAdminPage /></RequireAuth>} />
            <Route path="clanes/:id/panel" element={<RequireAuth><SpaceAdminPage /></RequireAuth>} />

            <Route path="torneos/*" element={<Navigate to="/comunidad" replace />} />

            <Route path="api-reventa" element={<RequireAuth><StitchFrame page="api-reventa" /></RequireAuth>} />
            <Route path="vendedores" element={<Navigate to="/api-reventa" replace />} />
            <Route path="responsive" element={<StitchFrame page="responsive" />} />
            <Route path="design-system" element={<DesignSystemShowcase />} />

            <Route path="admin" element={<AdminPage />} />
            <Route path="admin/*" element={<Navigate to="/admin" replace />} />
            <Route path="crear" element={<RequireAuth><CreateChooserPage /></RequireAuth>} />
            <Route path="p/:postId/:index" element={<PhotoViewerPage />} />
            <Route path="p/:id" element={<PostDetailPage />} />
            <Route path="posts/:id" element={<RedirectPostAlias />} />
            <Route path="perfil" element={<ProfileAlias />} />
            <Route path="monedas" element={<RedirectWithSearch to="/wallet" />} />
            <Route path="cuenta/feed" element={<RedirectWithSearch to="/comunidad" />} />
            <Route path="cuenta/perfil" element={<RedirectWithSearch to="/cuenta" />} />
            <Route path="buscar" element={<SearchPage />} />
            <Route path="videos" element={<RedirectWithSearch to="/explorar/videos" />} />
            <Route path="publicaciones" element={<RedirectWithSearch to="/explorar/publicaciones" />} />
            <Route path="*" element={<Shell><NotFoundPage /></Shell>} />
            </Routes>
            </AuthGate>
          </Suspense>
        </AppErrorBoundary>
      </AppProviders>
    </BrowserRouter>
  );
}
