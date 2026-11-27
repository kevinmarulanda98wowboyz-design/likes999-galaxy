import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useSession } from "../lib/session";
import { useTheme } from "../lib/theme";
import { useToast } from "../lib/toast";
import { asset } from "../lib/api";
import { Icon } from "../components/Icon";
import { GriidButton, GriidInput } from "../design-system";
import styles from "./Auth.module.css";

type Mode = "login" | "register" | "recover";

function safeNext(value: string | null): string {
  if (!value || !value.startsWith("/") || value.startsWith("//")) return "/";
  return value;
}

function modeFromPath(pathname: string, requested: string | null): Mode {
  if (pathname.endsWith("/recuperar")) return "recover";
  if (pathname.endsWith("/registro") || requested === "register") return "register";
  return "login";
}

export function AuthPage() {
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { user, login, register } = useSession();
  const { theme, setPreference } = useTheme();
  const { push } = useToast();
  const next = safeNext(params.get("next"));
  const [mode, setMode] = useState<Mode>(() => modeFromPath(location.pathname, params.get("mode")));
  const [form, setForm] = useState({ display_name: "", email: "", password: "", terms: false });
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setMode(modeFromPath(location.pathname, params.get("mode")));
    setError("");
  }, [location.pathname, params]);

  useEffect(() => {
    if (user) navigate(next, { replace: true });
  }, [navigate, next, user]);

  const changeMode = (value: Mode) => {
    setMode(value);
    setError("");
    const search = next !== "/" ? `?next=${encodeURIComponent(next)}` : "";
    if (value === "recover") navigate(`/recuperar${search}`, { replace: true });
    else navigate(`${value === "register" ? "/registro" : "/entrar"}${search}`, { replace: true });
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    const email = form.email.trim();
    if (!email || form.password.length < 8) {
      setError("Escribe un correo válido y una contraseña de al menos 8 caracteres.");
      return;
    }
    if (mode === "register" && !form.display_name.trim()) {
      setError("Escribe el nombre público con el que te verá la comunidad.");
      return;
    }
    if (mode === "register" && !form.terms) {
      setError("Debes aceptar las normas de convivencia para crear tu cuenta.");
      return;
    }
    setBusy(true);
    try {
      if (mode === "login") {
        await login(email, form.password);
        push("Bienvenido de vuelta a GRIID.", "success");
      } else {
        await register({
          email,
          password: form.password,
          display_name: form.display_name.trim()
        });
        push("Cuenta creada. Ya puedes empezar en GRIID.", "success");
      }
      navigate(next, { replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo completar el acceso.");
    } finally {
      setBusy(false);
    }
  };

  const title = mode === "login" ? "Bienvenido de vuelta" : mode === "register" ? "Crea tu identidad" : "Recupera tu acceso";
  const subtitle = mode === "login"
    ? "Entra con tu cuenta real de GRIID. Tu perfil, tus torneos y tu comunidad siguen aquí."
    : mode === "register"
      ? "Tu nombre público, tu escuadra y tus clips. Todo conectado a datos reales."
      : "La recuperación automática por correo todavía no está habilitada en este entorno.";

  return (
    <div className={styles.page}>
      <aside className={styles.brandPanel} aria-label="GRIID">
        <div className={styles.brand}>
          <img src={asset("original/24599ac3baba.jpg")} alt="" />
          <span>
            <strong>GRIID.ONLINE</strong>
            <small>Tu comunidad Free Fire</small>
          </span>
        </div>
        <div className={styles.brandCopy}>
          <h1>Tu comunidad competitiva, <em>sin ruido.</em></h1>
          <p>Perfil, ranking, torneos, clips y conversaciones reales. Tu identidad de Free Fire, conectada.</p>
          <div className={styles.brandPoints}>
            <span><Icon name="shield" size={16} /> Cuenta real</span>
            <span><Icon name="emoji_events" size={16} /> Torneos</span>
            <span><Icon name="videocam" size={16} /> Clips</span>
          </div>
        </div>
        <span className={styles.brandFoot}>Datos reales · sin cuentas de demostración</span>
      </aside>

      <main className={styles.formPanel}>
        <div className={styles.formTop}>
          <Link to="/" className={styles.mobileBrand} aria-label="Volver al inicio de GRIID">
            <img src={asset("original/24599ac3baba.jpg")} alt="" />
            GRIID.ONLINE
          </Link>
          <button
            type="button"
            className={styles.themeToggle}
            onClick={() => setPreference(theme === "dark" ? "light" : "dark")}
            aria-label={theme === "dark" ? "Cambiar a tema claro" : "Cambiar a tema oscuro"}
          >
            <Icon name={theme === "dark" ? "light_mode" : "dark_mode"} size={20} />
          </button>
        </div>

        <div className={styles.form}>
          <header className={styles.formHead}>
            <span className={styles.eyebrow}>{mode === "recover" ? "Acceso GRIID" : "Comunidad GRIID"}</span>
            <h2>{title}</h2>
            <p>{subtitle}</p>
          </header>

          {mode !== "recover" ? (
            <div className={styles.modes} role="tablist" aria-label="Acceso o registro">
              <button
                type="button"
                role="tab"
                aria-selected={mode === "login"}
                className={`${styles.mode} ${mode === "login" ? styles.modeActive : ""}`.trim()}
                onClick={() => changeMode("login")}
              >
                Entrar
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "register"}
                className={`${styles.mode} ${mode === "register" ? styles.modeActive : ""}`.trim()}
                onClick={() => changeMode("register")}
              >
                Crear cuenta
              </button>
            </div>
          ) : null}

          {mode === "recover" ? (
            <div className={styles.recover}>
              <div className={styles.recoverBox}>
                <strong>¿Qué puedes hacer ahora?</strong>
                <span>Abre un ticket de soporte desde una cuenta activa o escribe al equipo de administración con el correo de tu cuenta. El equipo verificará tu identidad antes de restaurar el acceso.</span>
              </div>
              <div className={styles.recoverActions}>
                <GriidButton fullWidth size="lg" onClick={() => navigate("/soporte")} icon={<Icon name="support_agent" size={19} />}>Ir a soporte</GriidButton>
                <GriidButton fullWidth variant="secondary" size="lg" onClick={() => changeMode("login")} icon={<Icon name="arrow_back" size={19} />}>
                  Volver a iniciar sesión
                </GriidButton>
              </div>
            </div>
          ) : (
            <form className={styles.fields} onSubmit={submit}>
              {mode === "register" ? (
                <GriidInput
                  label="Nombre público"
                  value={form.display_name}
                  onChange={(event) => setForm((current) => ({ ...current, display_name: event.target.value }))}
                  placeholder="Como te conoce tu escuadra"
                  autoComplete="nickname"
                  maxLength={40}
                  leadingIcon={<Icon name="person" size={18} />}
                  required
                />
              ) : null}
              <GriidInput
                label="Correo"
                type="email"
                value={form.email}
                onChange={(event) => setForm((current) => ({ ...current, email: event.target.value }))}
                placeholder="tu@correo.com"
                autoComplete="email"
                inputMode="email"
                leadingIcon={<Icon name="mail" size={18} />}
                required
              />
              <GriidInput
                label="Contraseña"
                type={showPassword ? "text" : "password"}
                value={form.password}
                onChange={(event) => setForm((current) => ({ ...current, password: event.target.value }))}
                placeholder="Mínimo 8 caracteres"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                minLength={8}
                leadingIcon={<Icon name="lock" size={18} />}
                trailing={(
                  <button
                    type="button"
                    className={styles.passwordToggle}
                    onClick={() => setShowPassword((current) => !current)}
                    aria-label={showPassword ? "Ocultar contraseña" : "Mostrar contraseña"}
                  >
                    <Icon name={showPassword ? "visibility_off" : "visibility"} size={18} />
                  </button>
                )}
                required
              />
              {mode === "register" ? (
                <label className={styles.terms}>
                  <input
                    type="checkbox"
                    checked={form.terms}
                    onChange={(event) => setForm((current) => ({ ...current, terms: event.target.checked }))}
                  />
                  Acepto las normas de convivencia y la política antifraude de GRIID.
                </label>
              ) : null}
              {error ? (
                <div className={styles.error} role="alert">
                  <Icon name="error" size={18} />
                  <span>{error}</span>
                </div>
              ) : null}
              <GriidButton type="submit" fullWidth size="lg" loading={busy} icon={<Icon name="login" size={19} />}>
                {mode === "login" ? "Entrar a GRIID" : "Crear mi cuenta"}
              </GriidButton>
              <p className={styles.legal}>
                Al continuar aceptas las normas de convivencia de GRIID. No publicamos datos inventados ni vendemos tu perfil.
              </p>
              <div className={styles.links}>
                {mode === "login" ? (
                  <>
                    <button type="button" onClick={() => changeMode("recover")}>¿Olvidaste tu contraseña?</button>
                    <button type="button" onClick={() => changeMode("register")}>Crear cuenta</button>
                  </>
                ) : (
                  <>
                    <button type="button" onClick={() => changeMode("login")}>Ya tengo cuenta</button>
                    <Link to="/">Volver al inicio</Link>
                  </>
                )}
              </div>
            </form>
          )}
        </div>
      </main>
    </div>
  );
}
