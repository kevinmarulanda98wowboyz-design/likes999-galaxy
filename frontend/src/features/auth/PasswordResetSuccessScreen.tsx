import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { GriidButton } from "../../design-system";
import { useSession } from "../../lib/session";
import { Icon } from "../../components/foundation/Icon";
import { AuthShell } from "./AuthShell";
import styles from "./auth.module.css";

type SuccessState = {
  passwordChanged?: boolean;
  recovery?: boolean;
};

export function PasswordResetSuccessScreen() {
  const { user, logout } = useSession();
  const location = useLocation();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const state = location.state as SuccessState | null;
  const recoveryRoute = location.pathname.endsWith("/recuperar/completado");
  const recovery = Boolean(state?.recovery || recoveryRoute);

  if (!state?.passwordChanged) {
    return <Navigate to={recoveryRoute ? "/recuperar" : "/ajustes/seguridad"} replace />;
  }
  if (!recovery && !user && !leaving) {
    return <Navigate to="/ajustes/seguridad" replace />;
  }

  const loginAgain = async () => {
    if (recovery) {
      navigate("/entrar", { replace: true });
      return;
    }
    setBusy(true);
    setLeaving(true);
    try {
      await logout();
    } finally {
      navigate("/entrar", { replace: true });
    }
  };

  return (
    <AuthShell backTo={recovery ? "/entrar" : "/ajustes/seguridad"} backLabel={recovery ? "Ir a iniciar sesión" : "Volver a seguridad"}>
      <div className={styles.successHero}>
        <span className={styles.successMark}><Icon name="check" size={34} /></span>
        <span className={styles.eyebrow}>CAMBIO CONFIRMADO</span>
        <h1>Contraseña actualizada</h1>
        <p>
          {recovery
            ? "El servidor confirmó el cambio. Inicia sesión con tu nueva contraseña."
            : "El servidor confirmó el cambio. Ya puedes usar tu nueva contraseña para volver a entrar."}
        </p>
      </div>

      <div className={styles.success}>
        <Icon name="verified_user" size={22} />
        <div>
          <strong>Tu cuenta quedó protegida con la nueva clave</strong>
          <p>
            {recovery
              ? "El código y el token de recuperación ya se consumieron. No se puede reutilizar este enlace."
              : "La sesión actual sigue activa hasta que salgas. No mostramos correos, IP ni cierres de sesión que no se hayan producido."}
          </p>
        </div>
      </div>

      <div className={styles.form}>
        <GriidButton
          type="button"
          size="lg"
          fullWidth
          loading={busy}
          onClick={() => void loginAgain()}
          icon={<Icon name="login" size={19} />}
        >
          {recovery ? "Iniciar sesión con la nueva clave" : "Entrar con la nueva clave"}
        </GriidButton>
        <Link className={styles.secondaryCta} to={recovery ? "/" : "/ajustes/seguridad"}>
          <span>{recovery ? "Volver al inicio" : "Volver a seguridad"}</span>
          <Icon name="arrow_back" size={18} />
        </Link>
      </div>

      <div className={styles.securityNote}>
        <Icon name="support_agent" size={20} />
        <p>¿No reconoces este cambio? <Link to="/soporte">Reportar a soporte</Link>.</p>
      </div>

      <p className={styles.legal}>
        GRIID no te pedirá tu contraseña por correo ni por mensaje.
      </p>
    </AuthShell>
  );
}
