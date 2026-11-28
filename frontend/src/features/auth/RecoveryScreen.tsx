import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { GriidButton, GriidInput } from "../../design-system";
import { Icon } from "../../components/foundation/Icon";
import { AuthShell } from "./AuthShell";
import { authErrorMessage, safeNext, withNext } from "./auth-utils";
import styles from "./auth.module.css";

export function RecoveryScreen() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setError("");
    const cleanEmail = email.trim();
    if (!cleanEmail) {
      setError("Escribe el correo asociado a tu cuenta GRIID.");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setError("Escribe un correo con un formato válido.");
      return;
    }
    setBusy(true);
    try {
      const data = await api.requestPasswordReset(cleanEmail);
      navigate("/recuperar/verificar", {
        state: {
          email: cleanEmail,
          expiresIn: data.expires_in,
          resendAfter: data.resend_after,
          next
        }
      });
    } catch (reason) {
      setError(authErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell backTo={withNext("/entrar", next)} backLabel="Volver a iniciar sesión">
      <header className={styles.cardHead}>
        <span className={styles.eyebrow}>RECUPERACIÓN DE ACCESO</span>
        <h1>¿Olvidaste tu contraseña?</h1>
        <p>Te enviaremos un código de seis dígitos al correo de tu cuenta.</p>
      </header>

      <div className={styles.securityBox}>
        <span className={styles.securityIcon}><Icon name="shield" size={22} /></span>
        <div>
          <strong>No revelamos si el correo existe</strong>
          <p>Si la cuenta está registrada, recibirás un código. Si no llega, revisa spam o contacta a soporte.</p>
        </div>
      </div>

      <form className={styles.form} onSubmit={submit} noValidate>
        <GriidInput
          label="Correo electrónico"
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          placeholder="tu@correo.com"
          autoComplete="email"
          inputMode="email"
          leadingIcon={<Icon name="mail" size={18} />}
          hint="Usa el mismo correo con el que creaste tu cuenta."
          required
        />

        {error ? (
          <div className={styles.error} role="alert">
            <Icon name="error" size={18} />
            <span>{error}</span>
          </div>
        ) : null}

        <GriidButton type="submit" size="lg" fullWidth loading={busy} icon={<Icon name="send" size={19} />}>
          Enviar código
        </GriidButton>
      </form>

      <Link className={styles.secondaryCta} to={withNext("/entrar", next)}>
        <span>Volver a iniciar sesión</span>
        <Icon name="login" size={18} />
      </Link>

      <p className={styles.legal}>
        ¿No puedes acceder a tu correo? <Link to="/soporte">Contactar soporte</Link>.
      </p>
    </AuthShell>
  );
}
