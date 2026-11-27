import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useSession } from "../../lib/session";
import { GriidButton, GriidInput } from "../../design-system";
import { Icon } from "../../components/foundation/Icon";
import { AuthShell } from "./AuthShell";
import { authErrorMessage, safeNext, withNext } from "./auth-utils";
import styles from "./auth.module.css";

export function LoginScreen() {
  const { user, login } = useSession();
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
      setError("Escribe el correo de tu cuenta GRIID.");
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
    <AuthShell>
      <header className={styles.cardHead}>
        <span className={styles.eyebrow}>ACCESO GRIID</span>
        <h1>GRIID<span>.online</span></h1>
        <p>Inicia sesión en tu cuenta para acceder a la comunidad y torneos de Free Fire.</p>
      </header>

      <div className={styles.notice}>
        <Icon name="shield" size={18} />
        <span>Tu sesión se guarda en una cookie firmada. Nunca guardamos tu contraseña en el navegador.</span>
      </div>

      <form className={styles.form} onSubmit={submit} noValidate>
        <GriidInput
          label="Correo electrónico"
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          placeholder="tu@correo.com"
          autoComplete="username"
          inputMode="email"
          leadingIcon={<Icon name="mail" size={18} />}
          hint="Usa el correo con el que creaste tu cuenta."
          required
        />

        <GriidInput
          label="Contraseña"
          type={showPassword ? "text" : "password"}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          placeholder="Mínimo 8 caracteres"
          autoComplete="current-password"
          minLength={8}
          leadingIcon={<Icon name="lock" size={18} />}
          trailing={(
            <button
              type="button"
              className={styles.eye}
              onClick={() => setShowPassword((current) => !current)}
              aria-label={showPassword ? "Ocultar contraseña" : "Mostrar contraseña"}
            >
              <Icon name={showPassword ? "visibility_off" : "visibility"} size={18} />
            </button>
          )}
          required
        />

        {error ? (
          <div className={styles.error} role="alert">
            <Icon name="error" size={18} />
            <span>{error}</span>
          </div>
        ) : null}

        <GriidButton type="submit" size="lg" fullWidth loading={busy} icon={<Icon name="login" size={19} />}>
          Iniciar sesión
        </GriidButton>
      </form>

      <div className={styles.forgot}>
        <Link to={withNext("/recuperar", next)}>¿Olvidaste tu contraseña?</Link>
      </div>

      <Link className={styles.secondaryCta} to={withNext("/registro", next)}>
        <span>Crear cuenta nueva</span>
        <Icon name="arrow_forward" size={18} />
      </Link>

      <p className={styles.legal}>
        Al continuar aceptas las normas de convivencia de GRIID. Si necesitas ayuda, visita{" "}
        <Link to="/soporte">Soporte</Link>.
      </p>
    </AuthShell>
  );
}
