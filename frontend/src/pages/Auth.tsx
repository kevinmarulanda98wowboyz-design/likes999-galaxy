import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Button, Card, Field, Input } from "../components/UI";

export function AuthPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { login, register } = useSession();
  const { push } = useToast();
  const [mode, setMode] = useState<"login" | "register">(params.get("mode") === "register" ? "register" : "login");
  const [form, setForm] = useState({ email: "", password: "", display_name: "" });
  const [busy, setBusy] = useState(false);
  const next = params.get("next") || "/";

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      if (mode === "login") await login(form.email, form.password);
      else await register({ email: form.email, password: form.password, display_name: form.display_name });
      push(mode === "login" ? "Bienvenido de vuelta." : "Cuenta creada. Tienes 20 creditos de bienvenida.", "success");
      navigate(next, { replace: true });
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo completar.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-art">
        <img src={`${import.meta.env.BASE_URL}assets/stitch/original/24599ac3baba.jpg`} alt="GRIID" />
        <h1>La comunidad competitiva<br /><em>que estabas esperando.</em></h1>
        <p>Perfil, ranking, torneos, creditos y un feed sin ruido. Tu identidad de Free Fire, conectada.</p>
        <div className="auth-points">
          <span><Icon name="shield" size={17} /> Cuenta real, sin datos inventados</span>
          <span><Icon name="flame" size={17} /> Misiones que pagan creditos</span>
          <span><Icon name="target" size={17} /> Torneos y ranking</span>
        </div>
      </div>
      <Card className="auth-card">
        <div className="auth-tabs"><button type="button" className={mode === "login" ? "active" : ""} onClick={() => setMode("login")}>Entrar</button><button type="button" className={mode === "register" ? "active" : ""} onClick={() => setMode("register")}>Crear cuenta</button></div>
        <h2>{mode === "login" ? "Bienvenido de vuelta" : "Empieza tu historia"}</h2>
        <p className="muted">{mode === "login" ? "Entra con tu cuenta de GRIID." : "Crea tu cuenta y recibe 20 creditos de bienvenida."}</p>
        <form className="stack" onSubmit={submit}>
          {mode === "register" ? <Field label="Nombre publico"><Input value={form.display_name} onChange={(event) => setForm((current) => ({ ...current, display_name: event.target.value }))} placeholder="Como te conocen en el lobby" maxLength={40} required /></Field> : null}
          <Field label="Email"><Input type="email" value={form.email} onChange={(event) => setForm((current) => ({ ...current, email: event.target.value }))} autoComplete="email" required /></Field>
          <Field label="Contrasena"><Input type="password" value={form.password} onChange={(event) => setForm((current) => ({ ...current, password: event.target.value }))} autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={8} required /></Field>
          <Button type="submit" loading={busy} size="lg">{mode === "login" ? "Entrar a GRIID" : "Crear mi cuenta"}</Button>
        </form>
        <p className="auth-legal">Al continuar aceptas las normas de convivencia de GRIID. No publicamos datos inventados ni vendemos tu perfil.</p>
        <Link to="/" className="back-link"><Icon name="arrow" size={15} style={{ transform: "rotate(180deg)" }} /> Volver al inicio</Link>
      </Card>
    </div>
  );
}
