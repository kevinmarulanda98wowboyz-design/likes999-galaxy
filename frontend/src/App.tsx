import { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout, RequireAuth } from "./components/Layout";
import { StitchFrame } from "./components/StitchFrame";
import { SessionProvider } from "./lib/session";
import { ToastProvider } from "./lib/toast";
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
            <Route path="registro" element={<AuthPage />} />
            <Route index element={<StitchFrame page="inicio" />} />
            <Route path="comunidad" element={<StitchFrame page="comunidad" />} />
            <Route path="explorar" element={<StitchFrame page="explorar" />} />
            <Route path="perfiles" element={<StitchFrame page="perfiles" />} />
            <Route path="u/:id" element={<StitchFrame page="perfil-publico" />} />
            <Route path="recompensas" element={<StitchFrame page="recompensas" />} />
            <Route path="billetera" element={<RequireAuth><StitchFrame page="billetera" /></RequireAuth>} />
            <Route path="planes" element={<StitchFrame page="planes" />} />
            <Route path="notificaciones" element={<StitchFrame page="notificaciones" />} />
            <Route path="herramientas" element={<StitchFrame page="herramientas" />} />
            <Route path="servicios" element={<StitchFrame page="servicios" />} />
            <Route path="directorio" element={<StitchFrame page="directorio" />} />
            <Route path="misiones" element={<StitchFrame page="misiones" />} />
            <Route path="torneos" element={<StitchFrame page="torneos" />} />
            <Route path="soporte" element={<StitchFrame page="soporte" />} />
            <Route path="admin" element={<RequireAuth><StitchFrame page="admin" /></RequireAuth>} />
            <Route path="responsive" element={<StitchFrame page="responsive" />} />
            <Route path="cuenta" element={<RequireAuth><StitchFrame page="cuenta" /></RequireAuth>} />
            <Route path="historial" element={<RequireAuth><StitchFrame page="historial" /></RequireAuth>} />
            <Route path="api-reventa" element={<RequireAuth><StitchFrame page="api-reventa" /></RequireAuth>} />
            <Route path="vendedores" element={<RequireAuth><StitchFrame page="api-reventa" /></RequireAuth>} />
            <Route path="ajustes" element={<RequireAuth><StitchFrame page="ajustes" /></RequireAuth>} />
            <Route path="chat" element={<RequireAuth><StitchFrame page="chat-inbox" /></RequireAuth>} />
            <Route path="chat/:id" element={<RequireAuth><StitchFrame page="chat" /></RequireAuth>} />
            <Route path="grupos" element={<StitchFrame page="spaces" />} />
            <Route path="clanes" element={<StitchFrame page="spaces" />} />
            <Route path="comunidad/grupos" element={<StitchFrame page="spaces" />} />
            <Route path="crear" element={<RequireAuth><StitchFrame page="space-create-selector" /></RequireAuth>} />
            <Route path="grupos/crear" element={<RequireAuth><StitchFrame page="space-create-group" /></RequireAuth>} />
            <Route path="clanes/crear" element={<RequireAuth><StitchFrame page="space-create-clan" /></RequireAuth>} />
            <Route path="grupos/:id" element={<StitchFrame page="space-group" />} />
            <Route path="clanes/:id" element={<StitchFrame page="space-clan" />} />
            <Route path="grupos/:id/chat" element={<RequireAuth><StitchFrame page="space-chat" /></RequireAuth>} />
            <Route path="clanes/:id/chat" element={<RequireAuth><StitchFrame page="space-chat" /></RequireAuth>} />
            <Route element={<Layout />}>
              <Route path="posts/:id" element={<Navigate to="/comunidad" replace />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Routes>
        </ToastProvider>
      </SessionProvider>
    </BrowserRouter>
  );
}
