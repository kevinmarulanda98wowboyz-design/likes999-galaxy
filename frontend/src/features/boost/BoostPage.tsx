import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, asset, type GarenaPoolOrder, type GarenaPoolOrderStatus } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { FullBleedBanner } from "../../components/foundation/FullBleedBanner";
import {
  GriidAppShell,
  GriidBadge,
  GriidButton,
  GriidCard,
  GriidSkeleton
} from "../../design-system";
import styles from "./Boost.module.css";
import { LikesReceiptCard } from "./LikesReceiptCard";

function errorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message;
}

function GarenaPoolCard() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const { user } = useSession();
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["garena-pool-status"],
    queryFn: api.garenaPoolStatus,
    retry: false
  });
  const [callback, setCallback] = useState("");
  const [alias, setAlias] = useState("");
  const [uid, setUid] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showLink, setShowLink] = useState(false);
  const [receipt, setReceipt] = useState<{
    order: GarenaPoolOrder;
    status: GarenaPoolOrderStatus | null;
  } | null>(null);

  useEffect(() => {
    if (!receipt) return;
    if (receipt.status && receipt.status.estado !== "cola") return;
    let cancelled = false;
    let timer = 0;
    const poll = async () => {
      try {
        const status = await api.garenaPoolOrderStatus(receipt.order.order_id);
        if (cancelled) return;
        setReceipt((current) =>
          current && current.order.order_id === receipt.order.order_id
            ? { ...current, status }
            : current
        );
        if (status.estado === "cola") timer = window.setTimeout(poll, 2500);
      } catch {
        if (!cancelled) timer = window.setTimeout(poll, 4000);
      }
    };
    timer = window.setTimeout(poll, 1500);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [receipt?.order.order_id, receipt?.status?.estado]);

  const linked = Boolean(data?.vinculado);
  const maxPerTarget = Math.max(0, data?.capacidad_objetivo ?? 0);
  const cost = Math.max(0, data?.cost ?? 0);
  const balance = Math.max(0, data?.balance ?? 0);
  const canPay = balance >= cost;

  async function vincular() {
    const value = callback.trim();
    if (!value) {
      setError("Pega la URL final de Garena con eat=...");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await api.garenaPoolLink(value, alias.trim());
      setCallback("");
      setAlias("");
      setShowLink(false);
      await queryClient.invalidateQueries({ queryKey: ["garena-pool-status"] });
      toast.push(
        `Cuenta ${result.alias} (UID ${result.uid}, nivel ${result.nivel ?? "?"}) vinculada.`,
        "success"
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function quitar(accountAlias: string) {
    setBusy(true);
    setError("");
    try {
      await api.garenaPoolDelete(accountAlias);
      await queryClient.invalidateQueries({ queryKey: ["garena-pool-status"] });
      toast.push(`Cuenta ${accountAlias} retirada del pool.`, "success");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function pedir() {
    const target = uid.trim();
    if (!target) {
      setError("Escribe el UID que recibirá los likes.");
      return;
    }
    if (maxPerTarget < 1) {
      setError("No hay cuentas disponibles para este objetivo hoy.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await api.garenaPoolOrder({ uid: target });
      setUid("");
      setReceipt({ order: result, status: null });
      await queryClient.invalidateQueries({ queryKey: ["garena-pool-status"] });
      toast.push(
        `Pedido #${result.order_id}: ${result.objetivo} cuenta(s) en cola. ` +
          `Se cobraron ${result.cost} GRIID. Saldo: ${result.balance}.`,
        "info"
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (isLoading) {
    return (
      <GriidCard className={styles.card} data-testid="garena-pool-card">
        <GriidSkeleton height={140} />
      </GriidCard>
    );
  }

  if (isError || !data) {
    return (
      <GriidCard className={styles.card} data-testid="garena-pool-card">
        <div className={styles.cardHead}>
          <h2>Likes por pool</h2>
          <GriidBadge tone="danger">Sin estado</GriidBadge>
        </div>
        <p className={styles.hint}>No se pudo consultar la capacidad del pool.</p>
        <GriidButton variant="secondary" size="sm" onClick={() => void refetch()}>
          Reintentar
        </GriidButton>
      </GriidCard>
    );
  }

  return (
    <GriidCard className={styles.card} data-testid="garena-pool-card">
      <div className={styles.cardHead}>
        <div>
          <span className={styles.eyebrow}>Pool de cuentas</span>
          <h2>Likes para tu UID</h2>
        </div>
        <GriidBadge tone={linked ? "gold" : "neutral"}>
          {linked ? `${data.cuentas_usuario} cuenta(s)` : "Sin vincular"}
        </GriidBadge>
      </div>
      <p className={styles.hint}>
        Un like por cuenta y perfil, por día. Tu cuenta no puede recibir sus
        propios likes.
      </p>

      <div className={styles.poolSummary}>
        <div className={styles.poolSummaryItem}>
          <span>Saldo</span>
          <strong>{balance} G</strong>
        </div>
        <div className={styles.poolSummaryItem}>
          <span>Cuentas activas</span>
          <strong>{data.cuentas}</strong>
        </div>
        <div className={styles.poolSummaryItem}>
          <span>Costo por pedido</span>
          <strong>{cost} G</strong>
        </div>
      </div>

      {!canPay ? (
        <p className={styles.poolNotice} role="status">
          Necesitas {cost} GRIID para pedir. Te faltan {Math.max(0, cost - balance)}.{" "}
          <Link className={styles.poolLink} to="/wallet">
            Ver billetera
          </Link>
        </p>
      ) : null}

      {linked ? (
        <p className={styles.hint}>
          Cuenta vinculada: {data.uid} ({data.region || "región desconocida"}).
          {data.sospechosas > 0
            ? ` ${data.sospechosas} cuenta(s) sospechosa(s) fuera de capacidad.`
            : ""}
        </p>
      ) : null}

      {data.accounts.length > 0 ? (
        <div className={styles.poolAccounts}>
          {data.accounts.map((account) => (
            <div key={account.alias} className={styles.poolAccount}>
              <div className={styles.poolAccountInfo}>
                <strong>{account.alias}</strong>
                <span>
                  UID {account.uid} · nivel {account.nivel ?? "?"} ·{" "}
                  {account.region || "región desconocida"} · {account.status}
                </span>
              </div>
              <button
                type="button"
                className={styles.poolRemove}
                disabled={busy}
                onClick={() => void quitar(account.alias)}
              >
                Quitar
              </button>
            </div>
          ))}
        </div>
      ) : null}

      {!linked || showLink ? (
        <>
          <ol className={styles.steps}>
            <li>
              Entra a{" "}
              <a href="/sso/start" target="_blank" rel="noopener noreferrer">
                conectar mi cuenta
              </a>{" "}
              e inicia con Garena, Facebook o Google.
            </li>
            <li>
              Cuando llegues a la página final de Garena, copia la barra de
              direcciones completa (contiene <code>eat=...</code>) y vuelve aquí.
            </li>
            <li>Listo: tu cuenta queda conectada y suma al pool.</li>
          </ol>
          <label className={styles.field}>
            <span>Nombre de la cuenta (opcional)</span>
            <input
              className={styles.input}
              autoComplete="off"
              placeholder="Ej. cuenta-1"
              value={alias}
              onChange={(event) => setAlias(event.target.value)}
            />
          </label>
          <label className={styles.field}>
            <span>URL final de Garena</span>
            <input
              className={styles.input}
              autoComplete="off"
              spellCheck={false}
              placeholder="Pega la URL final con eat=..."
              value={callback}
              onChange={(event) => setCallback(event.target.value)}
            />
          </label>
          <div className={styles.poolActions}>
            <GriidButton loading={busy} disabled={!callback.trim()} onClick={() => void vincular()}>
              Vincular cuenta
            </GriidButton>
            {linked ? (
              <GriidButton variant="ghost" size="sm" onClick={() => setShowLink(false)}>
                Cancelar
              </GriidButton>
            ) : null}
          </div>
        </>
      ) : (
        <>
          <label className={styles.field}>
            <span>UID de tu perfil</span>
            <input
              className={styles.input}
              inputMode="numeric"
              pattern="[0-9]*"
              autoComplete="off"
              placeholder="UID que recibirá los likes"
              value={uid}
              onChange={(event) => setUid(event.target.value.replace(/\D/g, ""))}
            />
          </label>
          <p className={styles.hint}>
            Se usarán todas las cuentas disponibles para este UID: hasta{" "}
            <strong>{maxPerTarget}</strong> like(s) por {cost} GRIID.
          </p>
          <GriidButton
            loading={busy}
            disabled={!uid.trim() || maxPerTarget < 1 || !canPay}
            onClick={() => void pedir()}
          >
            {canPay ? `Pedir ${maxPerTarget} like(s)` : "Saldo insuficiente"}
          </GriidButton>
          <GriidButton variant="ghost" size="sm" onClick={() => setShowLink(true)}>
            Vincular otra cuenta
          </GriidButton>
        </>
      )}

      {error ? (
        <p className={styles.error} role="alert">
          {error}
        </p>
      ) : null}

      {receipt ? (
        <LikesReceiptCard
          userName={user?.display_name || "Jugador"}
          order={receipt.order}
          status={receipt.status}
        />
      ) : null}
    </GriidCard>
  );
}

export function BoostPage() {
  return (
    <GriidAppShell title="Potenciar cuenta">
      <div className={styles.page} data-testid="boost-page">
        <FullBleedBanner
          src={asset("boost/griid-potenciar-cuenta-banner.webp")}
          alt="Potenciar cuenta GRIID: vincula tu cuenta, administra tus créditos, solicita tus likes y consulta tu estado."
          width={1672}
          height={470}
          bleed
          priority
        />

        <header className={styles.head}>
          <span className={styles.eyebrow}>Likes para tu cuenta</span>
          <h1>Potenciar cuenta</h1>
          <p>
            Conecta tu cuenta de Garena y pide likes para tu UID. Cada cuenta
            vinculada suma capacidad al pool y puede dar un like por perfil al día.
          </p>
        </header>

        <GarenaPoolCard />

        <p className={styles.hint}>
          Cada pedido usa el máximo de cuentas disponibles y cobra GRIID una sola
          vez. Si alguna cuenta no entrega, la parte proporcional se devuelve.
        </p>
      </div>
    </GriidAppShell>
  );
}
