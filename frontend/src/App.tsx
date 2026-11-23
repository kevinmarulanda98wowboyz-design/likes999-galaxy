import { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout, RequireAuth } from "./components/Layout";
import { SessionProvider } from "./lib/session";
import { ToastProvider } from "./lib/toast";
import { HomePage } from "./pages/Home";
import { CommunityPage } from "./pages/Community";
import { ExplorePage } from "./pages/Explore";
import { ProfilesPage } from "./pages/Profiles";
import { ProfilePage } from "./pages/Profile";
import { RewardsPage } from "./pages/Rewards";
import { PlansPage } from "./pages/Plans";
import { NotificationsPage } from "./pages/Notifications";
import { SettingsPage } from "./pages/Settings";
import { AccountPage } from "./pages/Account";
import { ToolsPage } from "./pages/Tools";
import { ServicesPage } from "./pages/Services";
import { DirectoryPage } from "./pages/Directory";
import { MissionsPage } from "./pages/Missions";
import { TournamentsPage } from "./pages/Tournaments";
import { SupportPage } from "./pages/Support";
import { AdminPage } from "./pages/Admin";
import { ChatPage } from "./pages/Chat";
import { AuthPage } from "./pages/Auth";
import { NotFoundPage } from "./pages/NotFound";
import "./styles/app.css";

function ScrollToTop() {
  const location = useLocation();
  useEffect(() => { window.scrollTo({ top: 0, behavior: "smooth" }); }, [location.pathname]);
  return null;
}

export default function App() {
  return (
    <BrowserRouter basename="/v2">
      <SessionProvider>
        <ToastProvider>
          <ScrollToTop />
          <Routes>
            <Route path="/entrar" element={<AuthPage />} />
            <Route element={<Layout />}>
              <Route index element={<HomePage />} />
              <Route path="comunidad" element={<CommunityPage />} />
              <Route path="explorar" element={<ExplorePage />} />
              <Route path="perfiles" element={<ProfilesPage />} />
              <Route path="u/:id" element={<ProfilePage />} />
              <Route path="recompensas" element={<RewardsPage />} />
              <Route path="planes" element={<PlansPage />} />
              <Route path="notificaciones" element={<NotificationsPage />} />
              <Route path="herramientas" element={<ToolsPage />} />
              <Route path="servicios" element={<ServicesPage />} />
              <Route path="directorio" element={<DirectoryPage />} />
              <Route path="misiones" element={<MissionsPage />} />
              <Route path="torneos" element={<TournamentsPage />} />
              <Route path="soporte" element={<SupportPage />} />
              <Route path="admin" element={<AdminPage />} />
              <Route path="chat" element={<RequireAuth><ChatPage /></RequireAuth>} />
              <Route path="chat/:id" element={<RequireAuth><ChatPage /></RequireAuth>} />
              <Route path="cuenta" element={<RequireAuth><AccountPage /></RequireAuth>} />
              <Route path="ajustes" element={<RequireAuth><SettingsPage /></RequireAuth>} />
              <Route path="posts/:id" element={<Navigate to="/comunidad" replace />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Routes>
        </ToastProvider>
      </SessionProvider>
    </BrowserRouter>
  );
}
