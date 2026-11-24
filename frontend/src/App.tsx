import { useEffect, type ReactNode } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { SessionProvider } from "./lib/session";
import { ToastProvider } from "./lib/toast";
import { AppShell, RequireAuth } from "./griid/ui";
import { AuthPage, RecoverPage } from "./griid/pages/Auth";
import { HomePage } from "./griid/pages/Home";
import { ExplorePage, PublicationsPage, VideosPage } from "./griid/pages/Explore";
import { PostDetailPage } from "./griid/pages/PostDetail";
import { CreatePage, SpaceSelectorPage } from "./griid/pages/Create";
import { AccountPage, EditProfilePage } from "./griid/pages/Account";
import { AppearancePage, NotificationPrefsPage, PrivacyPage, SecurityPage, SettingsPage } from "./griid/pages/Settings";
import { CommunityPage, CreateSpacePage, SpaceChatPage, SpaceDetailPage, SpacesPage } from "./griid/pages/Community";
import { ChatPage } from "./griid/pages/Chat";
import { NotificationsPage } from "./griid/pages/Notifications";
import { ConnectionsPage, DirectoryPage, ProfilePage, ProfilesPage } from "./griid/pages/Profiles";
import { HistoryPage, PlanDetailPage, PlansPage, ResellerPage, WalletPage } from "./griid/pages/Money";
import { MissionsPage, RewardsPage, ServicesPage, SupportPage, ToolsPage, TournamentDetailPage, TournamentsPage } from "./griid/pages/Activity";
import { AdminPage } from "./griid/pages/Admin";
import { NotFoundPage } from "./griid/pages/NotFound";
import "./styles/griid.css";

function ScrollToTop() {
  const location = useLocation();
  useEffect(() => { window.scrollTo({ top: 0, behavior: "smooth" }); }, [location.pathname]);
  return null;
}

function ShellLayout() {
  return <AppShell><Outlet /></AppShell>;
}

function Guarded({ children }: { children: ReactNode }) {
  return <RequireAuth>{children}</RequireAuth>;
}

export default function App() {
  return (
    <BrowserRouter basename="/v2">
      <SessionProvider>
        <ToastProvider>
          <ScrollToTop />
          <Routes>
            <Route path="entrar" element={<AuthPage />} />
            <Route path="registro" element={<AuthPage />} />
            <Route path="recuperar" element={<RecoverPage />} />
            <Route element={<ShellLayout />}>
              <Route index element={<HomePage />} />
              <Route path="comunidad" element={<CommunityPage />} />
              <Route path="comunidad/personas" element={<DirectoryPage />} />
              <Route path="explorar" element={<ExplorePage />} />
              <Route path="buscar" element={<ExplorePage />} />
              <Route path="videos" element={<VideosPage />} />
              <Route path="publicaciones" element={<PublicationsPage />} />
              <Route path="posts/:id" element={<PostDetailPage />} />
              <Route path="p/:id" element={<PostDetailPage />} />
              <Route path="crear" element={<Guarded><CreatePage /></Guarded>} />
              <Route path="crear/espacio" element={<Guarded><SpaceSelectorPage /></Guarded>} />
              <Route path="publicar" element={<Navigate to="/crear" replace />} />
              <Route path="perfiles" element={<ProfilesPage />} />
              <Route path="u/:id" element={<ProfilePage />} />
              <Route path="u/:id/conexiones" element={<ConnectionsPage />} />
              <Route path="directorio" element={<DirectoryPage />} />
              <Route path="recompensas" element={<RewardsPage />} />
              <Route path="misiones" element={<MissionsPage />} />
              <Route path="torneos" element={<TournamentsPage />} />
              <Route path="torneos/:slug" element={<TournamentDetailPage />} />
              <Route path="planes" element={<PlansPage />} />
              <Route path="planes/:code" element={<PlanDetailPage />} />
              <Route path="wallet" element={<Guarded><WalletPage /></Guarded>} />
              <Route path="billetera" element={<Navigate to="/wallet" replace />} />
              <Route path="monedas" element={<Navigate to="/wallet" replace />} />
              <Route path="historial" element={<Guarded><HistoryPage /></Guarded>} />
              <Route path="notificaciones" element={<Guarded><NotificationsPage /></Guarded>} />
              <Route path="herramientas" element={<ToolsPage />} />
              <Route path="servicios" element={<ServicesPage />} />
              <Route path="soporte" element={<Guarded><SupportPage /></Guarded>} />
              <Route path="chat" element={<Guarded><ChatPage /></Guarded>} />
              <Route path="chat/:id" element={<Guarded><ChatPage /></Guarded>} />
              <Route path="api-reventa" element={<Guarded><ResellerPage /></Guarded>} />
              <Route path="vendedores" element={<Navigate to="/api-reventa" replace />} />
              <Route path="grupos" element={<SpacesPage kind="group" />} />
              <Route path="clanes" element={<SpacesPage kind="clan" />} />
              <Route path="comunidad/grupos" element={<Navigate to="/grupos" replace />} />
              <Route path="grupos/crear" element={<Guarded><CreateSpacePage kind="group" /></Guarded>} />
              <Route path="clanes/crear" element={<Guarded><CreateSpacePage kind="clan" /></Guarded>} />
              <Route path="grupos/:id" element={<SpaceDetailPage kind="group" />} />
              <Route path="clanes/:id" element={<SpaceDetailPage kind="clan" />} />
              <Route path="grupos/:id/chat" element={<Guarded><SpaceChatPage kind="group" /></Guarded>} />
              <Route path="clanes/:id/chat" element={<Guarded><SpaceChatPage kind="clan" /></Guarded>} />
              <Route path="cuenta" element={<Guarded><AccountPage /></Guarded>} />
              <Route path="cuenta/editar" element={<Guarded><EditProfilePage /></Guarded>} />
              <Route path="cuenta/entrar" element={<Navigate to="/entrar" replace />} />
              <Route path="cuenta/registro" element={<Navigate to="/registro" replace />} />
              <Route path="ajustes" element={<Guarded><SettingsPage /></Guarded>} />
              <Route path="ajustes/privacidad" element={<Guarded><PrivacyPage /></Guarded>} />
              <Route path="ajustes/notificaciones" element={<Guarded><NotificationPrefsPage /></Guarded>} />
              <Route path="ajustes/apariencia" element={<Guarded><AppearancePage /></Guarded>} />
              <Route path="seguridad" element={<Guarded><SecurityPage /></Guarded>} />
              <Route path="admin" element={<AdminPage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Routes>
        </ToastProvider>
      </SessionProvider>
    </BrowserRouter>
  );
}
