import { useLayoutEffect, useRef, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation, useParams } from "react-router-dom";
import { StitchFrame } from "./components/StitchFrame";
import { GriidAppShell, activeFromPath } from "./design-system";
import { AppProviders } from "./app/providers/AppProviders";
import { AppErrorBoundary } from "./app/errors/AppErrorBoundary";
import { RequireAuth } from "./app/guards/RouteGuards";
import { AdminPage } from "./features/admin/AdminPage";
import { HomePage } from "./features/home/HomePage";
import { VideoExplorePage } from "./features/explore/VideoExplorePage";
import { CommunityPage } from "./features/community/CommunityPage";
import { CreateChooserPage } from "./features/create/CreateChooserPage";
import { ProfilePage, ProfileConnectionsPage } from "./features/profile/ProfilePage";
import { EditProfilePage } from "./features/profile/EditProfilePage";
import { StoriesPage } from "./features/stories/StoriesPage";
import { StoryPicker } from "./features/stories/StoryPicker";
import { StoryStudio } from "./features/stories/StoryStudio";
import { SettingsPage } from "./features/settings/SettingsPage";
import { ServicesHubPage } from "./features/services/ServicesHubPage";
import { MessagesPage, SpaceChatPage } from "./features/messages/MessagesPage";
import { SpacesDirectoryPage } from "./features/spaces/SpacesDirectoryPage";
import { SpaceDetailPage } from "./features/spaces/SpaceDetailPage";
import { SpaceAdminPage } from "./features/spaces/SpaceAdminPage";
import { CreateSpacePage } from "./features/spaces/CreateSpacePage";
import { TournamentsDirectoryPage } from "./features/tournaments/TournamentsDirectoryPage";
import { TournamentDetailPage } from "./features/tournaments/TournamentDetailPage";
import { TournamentRegisterPage } from "./features/tournaments/TournamentRegisterPage";
import { TournamentLobbyPage } from "./features/tournaments/TournamentLobbyPage";
import { NotFoundPage } from "./features/not-found/NotFoundPage";
import { AuthPage, NewPasswordScreen, PasswordResetSuccessScreen, VerifyCodeScreen } from "./pages/Auth";
import { CreatePage } from "./griid/pages/Create";
import { RightsPage } from "./griid/pages/Rights";
import { PostDetailPage } from "./griid/pages/PostDetail";
import { DesignSystemShowcase } from "./features/design-system/ShowcasePage";
import { WalletPage } from "./features/wallet/WalletPage";
import { PromoPage } from "./features/promo/PromoPage";
import { PromoDetailPage } from "./features/promo/PromoDetailPage";
import { PromoAdminPage } from "./features/promo/PromoAdminPage";
import { WalletCoin } from "./features/wallet/WalletCoin";
import { useSession } from "./lib/session";
import "./styles/app.css";

function Shell({ children }: { children: ReactNode }) {
  const location = useLocation();
  return <GriidAppShell active={activeFromPath(location.pathname)}>{children}</GriidAppShell>;
}

function ScrollRestoration() {
  const location = useLocation();
  const previous = useRef({ key: location.key, path: `${location.pathname}${location.search}` });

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
    }
    previous.current = { key: location.key, path: `${location.pathname}${location.search}` };
    let saved = 0;
    try {
      saved = Number(sessionStorage.getItem(`griid:scroll:${location.key}`) || 0);
    } catch {
      saved = 0;
    }
    const frame = window.requestAnimationFrame(() => {
      window.scrollTo({ top: Number.isFinite(saved) ? saved : 0, behavior: "auto" });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [location.key, location.pathname, location.search]);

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

export default function App() {
  return (
    <BrowserRouter basename={import.meta.env.VITE_ROUTER_BASE ?? "/v2"}>
      <AppProviders>
        <AppErrorBoundary>
          <ScrollRestoration />
          <WalletCoin />
          <Routes>
            <Route path="entrar" element={<AuthPage />} />
            <Route path="registro" element={<AuthPage />} />
            <Route path="recuperar" element={<AuthPage />} />
            <Route path="recuperar/verificar" element={<VerifyCodeScreen />} />
            <Route path="recuperar/nueva" element={<NewPasswordScreen />} />
            <Route path="recuperar/completado" element={<PasswordResetSuccessScreen />} />
            <Route path="login-tactico" element={<RedirectWithSearch to="/entrar" />} />

            <Route index element={<HomePage />} />
            <Route path="comunidad" element={<CommunityPage />} />
            <Route path="comunidad/personas" element={<RedirectWithSearch to="/directorio" />} />
            <Route path="historias" element={<StoriesPage />} />
            <Route path="explorar" element={<VideoExplorePage />} />
            <Route path="explorar/buscar" element={<VideoExplorePage />} />
            <Route path="explorar/publicaciones" element={<Navigate to="/explorar" replace />} />
            <Route path="explorar/videos" element={<VideoExplorePage />} />
            <Route path="explorar/videos/:id/comentarios" element={<StitchFrame page="explorar-comentarios" />} />
            <Route path="perfiles" element={<RedirectWithSearch to="/directorio" />} />
            <Route path="u/:id" element={<ProfilePage />} />
            <Route path="u/:id/conexiones" element={<ProfileConnectionsPage />} />
            <Route path="u/:id/trofeos" element={<StitchFrame page="perfil-trofeos" />} />
            <Route path="directorio" element={<StitchFrame page="directorio" />} />
            <Route path="directorio/ranking" element={<StitchFrame page="directorio-ranking" />} />
            <Route path="perfil/potenciador" element={<StitchFrame page="perfil-potenciador" />} />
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
            <Route path="promociones" element={<PromoPage />} />
            <Route path="promociones/admin" element={<PromoAdminPage />} />
            <Route path="promociones/:id" element={<PromoDetailPage />} />
            <Route path="billetera" element={<Navigate to="/wallet" replace />} />
            <Route path="wallet/retiro" element={<Navigate to="/wallet?tab=info" replace />} />
            <Route path="historial" element={<Navigate to="/wallet?tab=history" replace />} />
            <Route path="notificaciones" element={<RequireAuth><StitchFrame page="notificaciones" /></RequireAuth>} />
            <Route path="notificaciones/centro" element={<RedirectWithSearch to="/notificaciones" />} />
            <Route path="novedades" element={<StitchFrame page="novedades" />} />
            <Route path="herramientas" element={<StitchFrame page="herramientas" />} />
            <Route path="herramientas/uid" element={<StitchFrame page="verificador-uid" />} />
            <Route path="herramientas/nick" element={<StitchFrame page="generador-nicks" />} />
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

            <Route path="torneos" element={<TournamentsDirectoryPage />} />
            <Route path="torneos/:slug" element={<TournamentDetailPage />} />
            <Route path="torneos/:slug/inscripcion" element={<RequireAuth><TournamentRegisterPage /></RequireAuth>} />
            <Route path="torneos/:slug/lobby" element={<RequireAuth><TournamentLobbyPage /></RequireAuth>} />

            <Route path="api-reventa" element={<RequireAuth><StitchFrame page="api-reventa" /></RequireAuth>} />
            <Route path="vendedores" element={<Navigate to="/api-reventa" replace />} />
            <Route path="responsive" element={<StitchFrame page="responsive" />} />
            <Route path="design-system" element={<DesignSystemShowcase />} />

            <Route path="admin" element={<AdminPage />} />
            <Route path="admin/*" element={<Navigate to="/admin" replace />} />
            <Route path="crear" element={<RequireAuth><CreateChooserPage /></RequireAuth>} />
            <Route path="p/:id" element={<PostDetailPage />} />
            <Route path="posts/:id" element={<RedirectPostAlias />} />
            <Route path="perfil" element={<ProfileAlias />} />
            <Route path="monedas" element={<RedirectWithSearch to="/wallet" />} />
            <Route path="cuenta/feed" element={<RedirectWithSearch to="/comunidad" />} />
            <Route path="cuenta/perfil" element={<RedirectWithSearch to="/cuenta" />} />
            <Route path="buscar" element={<RedirectWithSearch to="/explorar/buscar" />} />
            <Route path="videos" element={<RedirectWithSearch to="/explorar/videos" />} />
            <Route path="publicaciones" element={<RedirectWithSearch to="/explorar/publicaciones" />} />
            <Route path="*" element={<Shell><NotFoundPage /></Shell>} />
          </Routes>
        </AppErrorBoundary>
      </AppProviders>
    </BrowserRouter>
  );
}
