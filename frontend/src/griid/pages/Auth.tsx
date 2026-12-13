import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useSession } from "../../lib/session";
import { Button, Ms } from "../ui";

function safeNext(value: string | null) {
  if (!value || !value.startsWith("/") || value.startsWith("//")) return "/";
  return value;
}

export function AuthPage() {
  const { user, login, register } = useSession();
  const location = useLocation();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [mode, setMode] = useState<"login" | "register">(location.pathname.endsWith("/registro") || params.get("mode") === "register" ? "register" : "login");
  const [form, setForm] = useState({ email: "", password: "", display_name: "", first_name: "", last_name: "", terms: false });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (user) return <Navigate to={next} replace />;

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!form.email.trim() || form.password.length < 8) { setError("Escribe tu email y una contraseña de al menos 8 caracteres."); return; }
    if (mode === "register" && !form.terms) { setError("Debes aceptar las normas de convivencia."); return; }
    setBusy(true);
    try {
      if (mode === "login") await login(form.email.trim(), form.password);
      else await register({ email: form.email.trim(), password: form.password, display_name: form.display_name.trim(), first_name: form.first_name.trim(), last_name: form.last_name.trim() });
      navigate(next, { replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo completar el acceso.");
    } finally { setBusy(false); }
  };

  return (
    <div className="auth-wrap">
      <div className="auth-logo"><Ms name="military_tech" fill /></div>
      <h1 className="auth-title">GRIID <span style={{ color: "var(--money-strong)" }}>2.0</span></h1>
      <p className="auth-sub">La comunidad competitiva de Free Fire</p>
      <div className="card auth-card">
        <div className="auth-switch"><button type="button" className={mode === "login" ? "active" : ""} onClick={() => { setMode("login"); setError(""); }}>Iniciar sesión</button><button type="button" className={mode === "register" ? "active" : ""} onClick={() => { setMode("register"); setError(""); }}>Crear cuenta</button></div>
        <form className="stack" onSubmit={submit}>
          {mode === "register" ? <div className="form-grid"><div className="field"><label>Nombre</label><input className="input" value={form.first_name} onChange={(event) => setForm({ ...form, first_name: event.target.value })} autoComplete="given-name" /></div><div className="field"><label>Apellido</label><input className="input" value={form.last_name} onChange={(event) => setForm({ ...form, last_name: event.target.value })} autoComplete="family-name" /></div></div> : null}
          {mode === "register" ? <div className="field"><label>Nombre público</label><input className="input" value={form.display_name} onChange={(event) => setForm({ ...form, display_name: event.target.value })} placeholder="Tu nick en GRIID" maxLength={40} /></div> : null}
          <div className="field"><label>Email</label><input className="input" type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} autoComplete="email" required /></div>
          <div className="field"><label>Contraseña</label><input className="input" type="password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={8} required /></div>
          {mode === "register" ? <label className="row" style={{ fontSize: 11, color: "var(--muted)" }}><input type="checkbox" checked={form.terms} onChange={(event) => setForm({ ...form, terms: event.target.checked })} /> Acepto las normas de convivencia y la política antifraude.</label> : null}
          {error ? <div className="error"><Ms name="error" size={18} /><span>{error}</span></div> : null}
          <Button type="submit" loading={busy} size="lg">{mode === "login" ? "Entrar a GRIID" : "Crear mi cuenta"}</Button>
        </form>
        <div className="between" style={{ marginTop: 12 }}><Link className="small" style={{ color: "var(--money)" }} to="/recuperar">¿Olvidaste tu contraseña?</Link><Link className="small" style={{ color: "var(--muted-2)" }} to="/">Volver al inicio</Link></div>
      </div>
      <p className="tiny" style={{ textAlign: "center", color: "var(--muted-2)", marginTop: 16 }}>Sesión segura · datos reales · sin credenciales de demostración</p>
    </div>
  );
}

export function RecoverPage() {
  return (
    <div className="auth-wrap">
      <Link className="icon-btn" to="/entrar" style={{ marginBottom: 20 }}><Ms name="arrow_back_ios_new" size={18} /></Link>
      <h1 className="auth-title" style={{ textAlign: "left" }}>Recuperar acceso</h1>
      <p className="lead">La recuperación automática por email todavía no está configurada en este entorno. No vamos a simular un envío que no existe.</p>
      <div className="alert alert-warn" style={{ marginTop: 16 }}><strong>Qué puedes hacer ahora:</strong><br />Abre un ticket de soporte desde una cuenta activa o escribe al equipo de administración con el email de tu cuenta. El equipo verificará tu identidad antes de restaurar el acceso.</div>
      <Link className="btn btn-primary btn-lg" to="/soporte" style={{ marginTop: 16 }}>Ir a soporte</Link>
      <Link className="btn btn-ghost" to="/entrar" style={{ marginTop: 8 }}>Volver a iniciar sesión</Link>
    </div>
  );
}
