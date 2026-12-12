import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError, api } from "../../lib/api";
import { GriidAppShell, GriidButton, GriidCard } from "../../design-system";
import styles from "./LinkReturnPage.module.css";

type Phase = "working" | "error";

export function LinkReturnPage() {
  const navigate = useNavigate();
  const [phase, setPhase] = useState<Phase>("working");
  const [message, setMessage] = useState("Estamos vinculando tu cuenta de likesffx…");
  const ran = useRef(false);

  useEffect(() => {
    if (ran.current) return;
    ran.current = true;

    const hash = new URLSearchParams(window.location.hash.slice(1));
    const token = hash.get("refresh_token") || "";
    const providerError = hash.get("error_description") || hash.get("error") || "";
    // El token nunca se queda en el historial ni se registra.
    window.history.replaceState(null, "", "/v2/vincular/retorno");

    if (!token) {
      setPhase("error");
      setMessage(
        providerError
          ? `Google devolvió: ${providerError}`
          : "El enlace no trajo una sesión de likesffx. Vuelve a intentarlo."
      );
      return;
    }

    api
      .publicLikeLinkRefresh(token)
      .then(() => {
        navigate("/perfil/potenciador?vinculado=1", { replace: true });
      })
      .catch((error) => {
        setPhase("error");
        if (error instanceof ApiError && error.status === 401) {
          setMessage("Tu sesión de GRIID caducó. Inicia sesión y vuelve a vincular.");
        } else {
          setMessage(
            error instanceof Error ? error.message : "No se pudo vincular la cuenta."
          );
        }
      });
  }, [navigate]);

  return (
    <GriidAppShell headerVariant="stack" title="Vincular cuenta" showBottomNav={false}>
      <GriidCard className={styles.card}>
        <h1>{phase === "error" ? "No se pudo vincular" : "Vinculando tu cuenta"}</h1>
        <p>{message}</p>
        {phase === "working" ? (
          <p className={styles.hint}>No cierres esta pestaña.</p>
        ) : (
          <div className={styles.actions}>
            <GriidButton onClick={() => navigate("/perfil/potenciador", { replace: true })}>
              Volver a Potenciar
            </GriidButton>
            <Link className={styles.link} to="/entrar">
              Iniciar sesión
            </Link>
          </div>
        )}
      </GriidCard>
    </GriidAppShell>
  );
}
