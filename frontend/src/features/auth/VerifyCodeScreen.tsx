import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api } from "../../lib/api";
import { GriidButton } from "../../design-system";
import { Icon } from "../../components/foundation/Icon";
import { AuthShell } from "./AuthShell";
import { authErrorMessage, withNext } from "./auth-utils";
import styles from "./auth.module.css";

type ResetState = {
  email?: string;
  expiresIn?: number;
  resendAfter?: number;
  next?: string;
};

function secondsLabel(total: number): string {
  const safe = Math.max(0, total);
  return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, "0")}`;
}

export function VerifyCodeScreen() {
  const location = useLocation();
  const navigate = useNavigate();
  const state = (location.state || {}) as ResetState;
  const email = state.email || "";
  const next = state.next || "/";
  const [digits, setDigits] = useState<string[]>(() => Array(6).fill(""));
  const [deadline, setDeadline] = useState(() => Date.now() + (state.expiresIn || 600) * 1000);
  const [resendAt, setResendAt] = useState(() => Date.now() + (state.resendAfter || 60) * 1000);
  const [now, setNow] = useState(Date.now());
  const [busy, setBusy] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const refs = useRef<Array<HTMLInputElement | null>>([]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const code = digits.join("");
  const remaining = Math.max(0, Math.ceil((deadline - now) / 1000));
  const resendRemaining = Math.max(0, Math.ceil((resendAt - now) / 1000));
  const expired = remaining <= 0;

  if (!email) return <Navigate to="/recuperar" replace />;

  const fillFrom = (start: number, raw: string) => {
    const clean = raw.replace(/\D/g, "").slice(0, 6 - start);
    if (!clean) return;
    setDigits((current) => {
      const nextDigits = [...current];
      for (let offset = 0; offset < clean.length; offset += 1) {
        nextDigits[start + offset] = clean[offset];
      }
      return nextDigits;
    });
    const target = Math.min(5, start + clean.length);
    window.setTimeout(() => refs.current[target]?.focus(), 0);
  };

  const changeDigit = (index: number, raw: string) => {
    const clean = raw.replace(/\D/g, "");
    if (clean.length > 1) {
      fillFrom(index, clean);
      return;
    }
    setDigits((current) => {
      const nextDigits = [...current];
      nextDigits[index] = clean;
      return nextDigits;
    });
    if (clean && index < 5) refs.current[index + 1]?.focus();
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setError("");
    setNotice("");
    if (expired) {
      setError("El código venció. Solicita uno nuevo.");
      return;
    }
    if (code.length !== 6) {
      setError("Escribe los seis dígitos del código.");
      return;
    }
    setBusy(true);
    try {
      const data = await api.verifyPasswordReset({ email, code });
      navigate("/recuperar/nueva", {
        replace: true,
        state: { resetToken: data.token, email, next }
      });
    } catch (reason) {
      setError(authErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    if (resending || resendRemaining > 0) return;
    setError("");
    setNotice("");
    setResending(true);
    try {
      const data = await api.requestPasswordReset(email);
      const start = Date.now();
      setDeadline(start + data.expires_in * 1000);
      setResendAt(start + data.resend_after * 1000);
      setNow(start);
      setDigits(Array(6).fill(""));
      setNotice("Enviamos un código nuevo. Revisa tu correo.");
      refs.current[0]?.focus();
    } catch (reason) {
      setError(authErrorMessage(reason));
    } finally {
      setResending(false);
    }
  };

  return (
    <AuthShell backTo={withNext("/recuperar", next)} backLabel="Volver a recuperación">
      <header className={styles.cardHead}>
        <span className={styles.eyebrow}>VERIFICACIÓN EN DOS PASOS</span>
        <h1>Revisa tu correo</h1>
        <p>
          Enviamos un código de seis dígitos a <strong>{email}</strong>. Vence en {secondsLabel(remaining)}.
        </p>
      </header>

      <div className={styles.securityBox}>
        <span className={styles.securityIcon}><Icon name="mark_email_read" size={22} /></span>
        <div>
          <strong>El código es de un solo uso</strong>
          <p>Puedes pegar el código completo. Si no llega, revisa spam o reenvíalo cuando termine el contador.</p>
        </div>
      </div>

      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.otpGroup} role="group" aria-label="Código de seis dígitos">
          <span className={styles.otpLabel}>Código de verificación</span>
          <div className={styles.otpGrid}>
            {digits.map((digit, index) => (
              <input
                key={index}
                ref={(node) => { refs.current[index] = node; }}
                className={styles.otpInput}
                value={digit}
                onChange={(event) => changeDigit(index, event.target.value)}
                onPaste={(event) => {
                  event.preventDefault();
                  fillFrom(index, event.clipboardData.getData("text"));
                }}
                onKeyDown={(event) => {
                  if (event.key === "Backspace" && !digit && index > 0) {
                    event.preventDefault();
                    setDigits((current) => {
                      const nextDigits = [...current];
                      nextDigits[index - 1] = "";
                      return nextDigits;
                    });
                    refs.current[index - 1]?.focus();
                  } else if (event.key === "ArrowLeft" && index > 0) {
                    event.preventDefault();
                    refs.current[index - 1]?.focus();
                  } else if (event.key === "ArrowRight" && index < 5) {
                    event.preventDefault();
                    refs.current[index + 1]?.focus();
                  } else if (event.key === "Home") {
                    event.preventDefault();
                    refs.current[0]?.focus();
                  } else if (event.key === "End") {
                    event.preventDefault();
                    refs.current[5]?.focus();
                  }
                }}
                type="text"
                inputMode="numeric"
                pattern="[0-9]*"
                maxLength={1}
                autoComplete={index === 0 ? "one-time-code" : "off"}
                aria-label={`Dígito ${index + 1} de 6`}
                aria-invalid={error ? true : undefined}
                disabled={expired}
                required
              />
            ))}
          </div>
        </div>

        {notice ? <div className={styles.successNote} role="status">{notice}</div> : null}
        {error ? (
          <div className={styles.error} role="alert">
            <Icon name="error" size={18} />
            <span>{error}</span>
          </div>
        ) : null}

        <GriidButton
          type="submit"
          size="lg"
          fullWidth
          loading={busy}
          disabled={expired || code.length !== 6}
          icon={<Icon name="verified" size={19} />}
        >
          Verificar código
        </GriidButton>
      </form>

      <div className={styles.resendRow}>
        <span>{expired ? "El código venció." : `Reenvío disponible en ${secondsLabel(resendRemaining)}`}</span>
        <button
          type="button"
          className={styles.resendButton}
          onClick={resend}
          disabled={resending || resendRemaining > 0}
        >
          {resending ? "Enviando..." : "Reenviar código"}
        </button>
      </div>

      <Link className={styles.secondaryCta} to={withNext("/recuperar", next)}>
        <span>Usar otro correo</span>
        <Icon name="arrow_back" size={18} />
      </Link>
    </AuthShell>
  );
}
