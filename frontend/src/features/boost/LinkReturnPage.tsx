import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError, api } from "../../lib/api";
import { useSession } from "../../lib/session";
import { GriidAppShell, GriidButton, GriidCard } from "../../design-system";
import styles from "./LinkReturnPage.module.css";

type Phase = "working" | "error";

export function LinkReturnPage() {
  const navigate = useNavigate();
  const { loading, csrf } = useSession();
  const [phase, setPhase] = useState<Phase>("working");
  const [message, setMessage] = useState("Estamos vinculando tu cuenta de likesffx…");
  const tokenRef = useRef<string | null>(null);
  const providerErrorRef = useRef("");
  const ran = useRef(false);

  useEffect(() => {
    if (tokenRef.current !== null) return;
    const hash = new URLSearchParams(window.location.hash.slice(1));
    tokenRef.current = hash.get("refresh_token") || "";
    providerErrorRef.current =
      hash.get("error_description") || hash.get("error") || "";
    // El token nunca se queda en el historial ni se registra.
    window.history.replaceState(null, "", "/v2/vincular/retorno");
  }, []);

  useEffect(() => {
    if (loading || ran.current) return;
    ran.current = true;

    const token = tokenRef.current || "";
    if (!token) {
      setPhase("error");
      setMessage(
        providerErrorRef.current
          ? `Google devolvió: ${providerErrorRef.current}`
          : "El enlace no trajo una sesión de likesffx. Vuelve a intentarlo."
      );
      return;
    }
    if (!csrf) {
      setPhase("error");
      setMessage("Tu sesión de GRIID no está activa. Inicia sesión y vuelve a vincular.");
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
  }, [loading, csrf, navigate]);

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
