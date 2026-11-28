import { useMemo, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api } from "../../lib/api";
import { useSession } from "../../lib/session";
import { GriidButton, GriidInput } from "../../design-system";
import { Icon } from "../../components/foundation/Icon";
import { AuthShell } from "./AuthShell";
import { authErrorMessage } from "./auth-utils";
import styles from "./auth.module.css";

type Checks = {
  min: boolean;
  number: boolean;
  special: boolean;
  mixedCase: boolean;
};

type ResetState = {
  resetToken?: string;
  email?: string;
  next?: string;
};

function passwordChecks(value: string): Checks {
  return {
    min: value.length >= 8,
    number: /\d/.test(value),
    special: /[^A-Za-z0-9]/.test(value),
    mixedCase: /[a-z]/.test(value) && /[A-Z]/.test(value)
  };
}

function strengthLabel(score: number): string {
  if (score <= 1) return "Débil";
  if (score === 2) return "Media";
  if (score === 3) return "Fuerte";
  return "Blindada";
}

export function NewPasswordScreen() {
  const { user } = useSession();
  const location = useLocation();
  const navigate = useNavigate();
  const state = (location.state || {}) as ResetState;
  const resetToken = state.resetToken || "";
  const recovery = Boolean(resetToken);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNext, setShowNext] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const checks = useMemo(() => passwordChecks(next), [next]);
  const score = Object.values(checks).filter(Boolean).length;
  const matches = Boolean(next && confirm && next === confirm);
  const mismatch = Boolean(confirm && next !== confirm);

  if (!user && !recovery) {
    return <Navigate to="/entrar?next=%2Fajustes%2Fseguridad%2Fcontrasena" replace />;
  }

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setError("");
    if (!recovery && !current) {
      setError("Escribe tu contraseña actual para confirmar tu identidad.");
      return;
    }
    if (!Object.values(checks).every(Boolean)) {
      setError("La nueva contraseña debe cumplir las cuatro reglas de seguridad.");
      return;
    }
    if (!matches) {
      setError("La confirmación no coincide con la nueva contraseña.");
      return;
    }
    setBusy(true);
    try {
      if (recovery) {
        await api.confirmPasswordReset({ token: resetToken, new_password: next });
        navigate("/recuperar/completado", {
          replace: true,
          state: { passwordChanged: true, recovery: true }
        });
      } else {
        await api.changePassword({ current_password: current, new_password: next });
        navigate("/ajustes/seguridad/contrasena/cambiada", {
          replace: true,
          state: { passwordChanged: true }
        });
      }
    } catch (reason) {
      setError(authErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell backTo={recovery ? "/recuperar" : "/ajustes/seguridad"} backLabel={recovery ? "Volver a recuperación" : "Volver a seguridad"}>
      <header className={styles.cardHead}>
        <span className={styles.eyebrow}>{recovery ? "RECUPERACIÓN VERIFICADA" : "SEGURIDAD DE LA CUENTA"}</span>
        <h1>Crea una nueva contraseña</h1>
        <p>Protege tu cuenta con una contraseña que solo tú conozcas.</p>
      </header>

      <div className={styles.securityBox}>
        <span className={styles.securityIcon}><Icon name={recovery ? "verified_user" : "lock"} size={22} /></span>
        <div>
          <strong>{recovery ? "Código verificado" : "Cambio autenticado"}</strong>
          <p>
            {recovery
              ? "El código es válido. Al guardar, el token de recuperación se consume y no puede reutilizarse."
              : "Para cambiar la contraseña necesitas tu contraseña actual. La sesión actual seguirá activa."}
          </p>
        </div>
      </div>

      <form className={styles.form} onSubmit={submit} noValidate>
        {!recovery ? (
          <GriidInput
            label="Contraseña actual"
            type={showCurrent ? "text" : "password"}
            value={current}
            onChange={(event) => setCurrent(event.target.value)}
            placeholder="Tu contraseña actual"
            autoComplete="current-password"
            leadingIcon={<Icon name="lock" size={18} />}
            trailing={(
              <button
                type="button"
                className={styles.eye}
                onClick={() => setShowCurrent((value) => !value)}
                aria-label={showCurrent ? "Ocultar contraseña actual" : "Mostrar contraseña actual"}
              >
                <Icon name={showCurrent ? "visibility_off" : "visibility"} size={18} />
              </button>
            )}
            required
          />
        ) : null}

        <GriidInput
          label="Nueva contraseña"
          type={showNext ? "text" : "password"}
          value={next}
          onChange={(event) => setNext(event.target.value)}
          placeholder="Mínimo 8 caracteres"
          autoComplete="new-password"
          minLength={8}
          leadingIcon={<Icon name="key" size={18} />}
          trailing={(
            <button
              type="button"
              className={styles.eye}
              onClick={() => setShowNext((value) => !value)}
              aria-label={showNext ? "Ocultar nueva contraseña" : "Mostrar nueva contraseña"}
            >
              <Icon name={showNext ? "visibility_off" : "visibility"} size={18} />
            </button>
          )}
          required
        />

        <div className={styles.strength} aria-live="polite">
          <div className={styles.strengthHead}>
            <span>Nivel de fortaleza</span>
            <strong>{next ? strengthLabel(score) : "Sin evaluar"}</strong>
          </div>
          <div className={styles.strengthTrack} aria-hidden="true">
            <span className={styles.strengthFill} style={{ width: `${(score / 4) * 100}%` }} />
          </div>
        </div>

        <ul className={styles.rules}>
          <li className={checks.min ? styles.ruleOk : ""}><Icon name={checks.min ? "check_circle" : "radio_button_unchecked"} size={16} /> Mínimo 8 caracteres</li>
          <li className={checks.number ? styles.ruleOk : ""}><Icon name={checks.number ? "check_circle" : "radio_button_unchecked"} size={16} /> Al menos 1 número</li>
          <li className={checks.special ? styles.ruleOk : ""}><Icon name={checks.special ? "check_circle" : "radio_button_unchecked"} size={16} /> Carácter especial (@#$)</li>
          <li className={checks.mixedCase ? styles.ruleOk : ""}><Icon name={checks.mixedCase ? "check_circle" : "radio_button_unchecked"} size={16} /> Mayúsculas y minúsculas</li>
        </ul>

        <GriidInput
          label="Confirmar contraseña"
          type={showConfirm ? "text" : "password"}
          value={confirm}
          onChange={(event) => setConfirm(event.target.value)}
          placeholder="Repite la nueva contraseña"
          autoComplete="new-password"
          leadingIcon={<Icon name="verified_user" size={18} />}
          hint={matches ? "Las contraseñas coinciden." : mismatch ? "Las contraseñas no coinciden." : undefined}
          trailing={(
            <button
              type="button"
              className={styles.eye}
              onClick={() => setShowConfirm((value) => !value)}
              aria-label={showConfirm ? "Ocultar confirmación" : "Mostrar confirmación"}
            >
              <Icon name={showConfirm ? "visibility_off" : "visibility"} size={18} />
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

        <GriidButton type="submit" size="lg" fullWidth loading={busy} icon={<Icon name="arrow_forward" size={19} />}>
          {recovery ? "Guardar nueva contraseña" : "Actualizar contraseña"}
        </GriidButton>
      </form>

      <div className={styles.securityNote}>
        <Icon name="verified_user" size={20} />
        <p>
          {recovery
            ? "El token de recuperación caduca y se invalida al guardar. Si vence, solicita un código nuevo."
            : "Tu contraseña se guarda con hash PBKDF2-SHA256. El backend no expone cierre de otras sesiones, así que no mostramos esa opción."}
        </p>
      </div>

      <p className={styles.legal}>
        {recovery ? "¿El código ya no sirve? " : "¿Problemas con el acceso? "}
        <Link to={recovery ? "/recuperar" : "/soporte"}>{recovery ? "Solicitar otro código" : "Contactar soporte"}</Link>.
      </p>
    </AuthShell>
  );
}
