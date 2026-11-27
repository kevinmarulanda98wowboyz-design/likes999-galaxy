import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { GriidButton } from "../../design-system";
import { Icon } from "../../components/foundation/Icon";
import { AuthShell } from "./AuthShell";
import { safeNext, withNext } from "./auth-utils";
import styles from "./auth.module.css";

export function RecoveryScreen() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));

  return (
    <AuthShell backTo={withNext("/entrar", next)} backLabel="Volver a iniciar sesión">
      <header className={styles.cardHead}>
        <span className={styles.eyebrow}>RECUPERACIÓN DE ACCESO</span>
        <h1>¿Olvidaste tu contraseña?</h1>
        <p>La recuperación automática por correo todavía no está disponible en este entorno.</p>
      </header>

      <div className={styles.securityBox}>
        <span className={styles.securityIcon}><Icon name="shield" size={22} /></span>
        <div>
          <strong>Recuperación asistida por soporte</strong>
          <p>Para proteger tu cuenta, el equipo verifica tu identidad antes de ayudarte. No enviamos códigos ni correos que el sistema todavía no puede generar.</p>
        </div>
      </div>

      <div className={styles.recoverySteps}>
        <div className={styles.step}>
          <span>1</span>
          <div>
            <strong>Abre un ticket de soporte</strong>
            <p>Escribe desde el correo asociado a tu cuenta para que el equipo pueda verificar tu identidad.</p>
          </div>
        </div>
        <div className={styles.step}>
          <span>2</span>
          <div>
            <strong>El equipo revisa tu caso</strong>
            <p>La recuperación se hace de forma asistida. Nunca te pediremos tu contraseña actual.</p>
          </div>
        </div>
      </div>

      <div className={styles.form}>
        <GriidButton
          type="button"
          size="lg"
          fullWidth
          onClick={() => navigate("/soporte")}
          icon={<Icon name="support_agent" size={19} />}
        >
          Ir a soporte
        </GriidButton>
        <Link className={styles.secondaryCta} to={withNext("/entrar", next)}>
          <span>Volver a iniciar sesión</span>
          <Icon name="login" size={18} />
        </Link>
      </div>

      <p className={styles.legal}>
        Si recuerdas tu contraseña, puedes <Link to={withNext("/entrar", next)}>iniciar sesión</Link> y cambiarla desde Ajustes → Seguridad.
      </p>
    </AuthShell>
  );
}
