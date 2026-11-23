import { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout, RequireAuth } from "./components/Layout";
import { StitchFrame } from "./components/StitchFrame";
import { SessionProvider } from "./lib/session";
import { ToastProvider } from "./lib/toast";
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
            <Route index element={<StitchFrame page="inicio" />} />
            <Route path="comunidad" element={<StitchFrame page="comunidad" />} />
            <Route path="explorar" element={<StitchFrame page="explorar" />} />
            <Route path="perfiles" element={<StitchFrame page="perfiles" />} />
            <Route path="u/:id" element={<StitchFrame page="perfil-publico" />} />
            <Route path="recompensas" element={<StitchFrame page="recompensas" />} />
            <Route path="planes" element={<StitchFrame page="planes" />} />
            <Route path="notificaciones" element={<StitchFrame page="notificaciones" />} />
            <Route path="herramientas" element={<StitchFrame page="herramientas" />} />
            <Route path="servicios" element={<StitchFrame page="servicios" />} />
            <Route path="directorio" element={<StitchFrame page="directorio" />} />
            <Route path="misiones" element={<StitchFrame page="misiones" />} />
            <Route path="torneos" element={<StitchFrame page="torneos" />} />
            <Route path="soporte" element={<StitchFrame page="soporte" />} />
            <Route path="admin" element={<StitchFrame page="admin" />} />
            <Route path="cuenta" element={<StitchFrame page="cuenta" />} />
            <Route path="ajustes" element={<StitchFrame page="ajustes" />} />
            <Route element={<Layout />}>
              <Route path="chat" element={<RequireAuth><ChatPage /></RequireAuth>} />
              <Route path="chat/:id" element={<RequireAuth><ChatPage /></RequireAuth>} />
              <Route path="posts/:id" element={<Navigate to="/comunidad" replace />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Routes>
        </ToastProvider>
      </SessionProvider>
    </BrowserRouter>
  );
}
