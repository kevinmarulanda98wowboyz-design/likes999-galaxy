import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { asset, BACKEND_ORIGIN, NATIVE_APP } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useTheme } from "../../lib/theme";
import { Icon } from "../../components/foundation/Icon";
import { authErrorMessage, safeNext, withNext } from "./auth-utils";
import styles from "./login.module.css";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function BackIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
      <path d="M10.5 19.5 3 12m0 0 7.5-7.5M3 12h18" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ChevronIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
      <path d="m19 9-7 7-7-7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function InfoIcon() {
  return (
    <svg className={styles.syncIcon} width="16" height="16" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
      <path clipRule="evenodd" d="M10 18a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm.75-11.25a.75.75 0 0 0-1.5 0v4.5a.75.75 0 0 0 1.5 0v-4.5Zm0 7.5a.75.75 0 1 0-1.5 0 .75.75 0 0 0 1.5 0Z" fillRule="evenodd" />
    </svg>
  );
}

function EyeIcon({ hidden }: { hidden: boolean }) {
  return hidden ? (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M13.875 18.825A10.05 10.05 0 0 1 12 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 0 1 1.563-3.029m5.858.908a3 3 0 1 1 4.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532 3.29 3.29M3 3l18 18" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ) : (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7Z" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ErrorIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
      <path clipRule="evenodd" d="M10 18a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm.75-11.25a.75.75 0 0 0-1.5 0v4.5a.75.75 0 0 0 1.5 0v-4.5Zm0 7.5a.75.75 0 1 0-1.5 0 .75.75 0 0 0 1.5 0Z" fillRule="evenodd" />
    </svg>
  );
}

export function LoginScreen() {
  const { user, login } = useSession();
  const { theme, setPreference } = useTheme();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (user) return <Navigate to={next} replace />;

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setError("");
    const cleanEmail = email.trim();
    if (!cleanEmail) {
      setError("Escribe tu correo electrónico.");
      return;
    }
    if (!EMAIL_RE.test(cleanEmail)) {
      setError("Ingresa un correo electrónico válido.");
      return;
    }
    if (password.length < 8) {
      setError("La contraseña debe tener al menos 8 caracteres.");
      return;
    }
    setBusy(true);
    try {
      await login(cleanEmail, password);
      navigate(next, { replace: true });
    } catch (reason) {
      setError(authErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={styles.page}>
      <div className={styles.shell}>
        <header className={styles.topbar}>
          <Link to="/" className={styles.backButton} aria-label="Volver">
            <BackIcon />
          </Link>
          <span className={styles.language}>
            Español
            <ChevronIcon />
          </span>
          <button
            type="button"
            className={styles.themeToggle}
            onClick={() => setPreference(theme === "dark" ? "light" : "dark")}
            aria-label={theme === "dark" ? "Cambiar a tema claro" : "Cambiar a tema oscuro"}
          >
            <Icon name={theme === "dark" ? "light_mode" : "dark_mode"} size={19} />
          </button>
        </header>

        <main className={styles.main}>
          <div>
            <section className={styles.brand} data-purpose="brand-identity">
              <img
                src={asset("griid-mark.png?v=20261213c")}
                alt="GRIID Logo"
                className={styles.brandLogo}
                loading="eager"
              />
              <h1 className={styles.brandTitle}>
                GRIID<span className={styles.brandOnline}>.online</span>
              </h1>
              <p className={styles.brandSubtitle}>
                Inicia sesión en tu cuenta para acceder a la comunidad de Free Fire
              </p>
            </section>

            <aside className={styles.sync} data-purpose="sync-notice">
              <InfoIcon />
              <div className={styles.syncText}>
                <span>GRIID sincroniza de forma segura tu perfil y credenciales competitivas.</span>
                <a className={styles.syncLink} href={NATIVE_APP ? `${BACKEND_ORIGIN}/privacidad` : "/privacidad"}>Más información</a>
              </div>
            </aside>

            <form className={styles.form} onSubmit={submit} noValidate data-purpose="login-form">
              <div className={styles.inputGroup} data-purpose="credential-input-group">
                <label className={styles.fieldLabel} htmlFor="login-email">Correo electrónico</label>
                <input
                  id="login-email"
                  name="email"
                  className={styles.input}
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="Ingresa tu correo electrónico"
                  autoComplete="email"
                  autoCapitalize="none"
                  spellCheck={false}
                  inputMode="email"
                  required
                />
              </div>

              <div className={`${styles.inputGroup} ${styles.passwordGroup}`} data-purpose="password-input-group">
                <div className={styles.passwordField}>
                  <label className={styles.fieldLabel} htmlFor="login-password">Contraseña</label>
                  <input
                    id="login-password"
                    name="password"
                    className={styles.input}
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    placeholder="Ingresa tu contraseña"
                    autoComplete="current-password"
                    minLength={8}
                    required
                  />
                </div>
                <button
                  type="button"
                  className={styles.eyeButton}
                  onClick={() => setShowPassword((current) => !current)}
                  aria-label="Alternar visibilidad de contraseña"
                  aria-pressed={showPassword}
                  data-purpose="password-toggle"
                >
                  <EyeIcon hidden={showPassword} />
                </button>
              </div>

              {error ? (
                <div className={styles.error} role="alert">
                  <ErrorIcon />
                  <span>{error}</span>
                </div>
              ) : null}

              <button className={styles.submit} type="submit" disabled={busy} data-purpose="submit-login-button">
                {busy ? "Iniciando sesión..." : "Iniciar sesión"}
              </button>

              <div className={styles.forgotRow}>
                <Link className={styles.forgotLink} to={withNext("/recuperar", next)} data-purpose="forgot-password-link">
                  ¿Olvidaste tu contraseña?
                </Link>
              </div>
            </form>
          </div>

          <footer className={styles.footer} data-purpose="footer-actions">
            <Link className={styles.registerButton} to={withNext("/registro", next)} data-purpose="register-new-account-button">
              Crear cuenta nueva
            </Link>
            <div className={styles.institutional} data-purpose="institutional-info">
              <div className={styles.ecosystem}>
                <span className={styles.ecosystemDot} aria-hidden="true" />
                <span>GRIID Esports &amp; Gaming Ecosystem</span>
              </div>
              <div className={styles.legalLinks}>
                <a href={NATIVE_APP ? `${BACKEND_ORIGIN}/terminos` : "/terminos"}>Términos</a>
                <span aria-hidden="true">•</span>
                <a href={NATIVE_APP ? `${BACKEND_ORIGIN}/privacidad` : "/privacidad"}>Privacidad</a>
                <span aria-hidden="true">•</span>
                <Link to="/soporte">Soporte</Link>
              </div>
            </div>
          </footer>
        </main>
      </div>
    </div>
  );
}
