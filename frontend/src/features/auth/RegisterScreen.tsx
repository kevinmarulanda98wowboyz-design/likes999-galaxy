import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useSession } from "../../lib/session";
import { rememberReferral, storedReferral } from "../../lib/referral";
import { GriidButton, GriidInput } from "../../design-system";
import { Icon } from "../../components/foundation/Icon";
import { AuthShell } from "./AuthShell";
import { authErrorMessage, safeNext, withNext } from "./auth-utils";
import styles from "./auth.module.css";

export function RegisterScreen() {
  const { user, register } = useSession();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const referralParam = params.get("ref");
  const [referralCode, setReferralCode] = useState(() => rememberReferral(referralParam) || storedReferral());
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [terms, setTerms] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (referralParam) setReferralCode(rememberReferral(referralParam));
  }, [referralParam]);

  if (user) return <Navigate to={next} replace />;

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setError("");
    const cleanEmail = email.trim();
    if (!displayName.trim()) {
      setError("Escribe el nombre público con el que te verá la comunidad.");
      return;
    }
    if (!cleanEmail) {
      setError("Escribe un correo válido.");
      return;
    }
    if (password.length < 8) {
      setError("La contraseña debe tener al menos 8 caracteres.");
      return;
    }
    if (!terms) {
      setError("Debes aceptar las normas de convivencia para crear tu cuenta.");
      return;
    }
    setBusy(true);
    try {
      await register({
        email: cleanEmail,
        password,
        display_name: displayName.trim(),
        ...(referralCode ? { referral_code: referralCode } : {})
      });
      navigate(next, { replace: true });
    } catch (reason) {
      setError(authErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell backTo={withNext("/entrar", next)} backLabel="Volver a iniciar sesión">
      <header className={styles.cardHead}>
        <span className={styles.eyebrow}>NUEVA CUENTA</span>
        <h1>Crea tu identidad</h1>
        <p>Tu nombre público, tu escuadra y tus clips. Todo conectado a datos reales.</p>
      </header>

      <form className={styles.form} onSubmit={submit} noValidate>
        <GriidInput
          label="Nombre público"
          value={displayName}
          onChange={(event) => setDisplayName(event.target.value)}
          placeholder="Como te conoce tu escuadra"
          autoComplete="nickname"
          maxLength={40}
          leadingIcon={<Icon name="person" size={18} />}
          required
        />
        <GriidInput
          label="Correo electrónico"
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          placeholder="tu@correo.com"
          autoComplete="email"
          inputMode="email"
          leadingIcon={<Icon name="mail" size={18} />}
          required
        />
        <GriidInput
          label="Contraseña"
          type={showPassword ? "text" : "password"}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          placeholder="Mínimo 8 caracteres"
          autoComplete="new-password"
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
        <label className={styles.terms}>
          <input type="checkbox" checked={terms} onChange={(event) => setTerms(event.target.checked)} />
          <span>Acepto las normas de convivencia y la política antifraude de GRIID.</span>
        </label>
        {error ? (
          <div className={styles.error} role="alert">
            <Icon name="error" size={18} />
            <span>{error}</span>
          </div>
        ) : null}
        <GriidButton type="submit" size="lg" fullWidth loading={busy} icon={<Icon name="person_add" size={19} />}>
          Crear mi cuenta
        </GriidButton>
      </form>

      <p className={styles.legal}>
        ¿Ya tienes cuenta? <Link to={withNext("/entrar", next)}>Inicia sesión</Link>.
      </p>
    </AuthShell>
  );
}
