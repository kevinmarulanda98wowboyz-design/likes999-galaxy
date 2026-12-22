import { useEffect, useRef, useState, type MouseEvent } from "react";
import { Link } from "react-router-dom";
import { Browser } from "@capacitor/browser";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, asset, BACKEND_ORIGIN, NATIVE_APP, type GarenaPoolOrder, type GarenaPoolOrderStatus } from "../../lib/api";
import { useToast } from "../../lib/toast";
import { useSession } from "../../lib/session";
import { FullBleedBanner } from "../../components/foundation/FullBleedBanner";
import {
  GriidAppShell,
  GriidBadge,
  GriidButton,
  GriidCard,
  GriidSkeleton
} from "../../design-system";
import { useBack } from "../../lib/useBack";
import styles from "./Boost.module.css";
import { boostLinkNotice } from "./boostLink";
import {
  boostOrderState,
  boostStateLabel,
  boostStateTone,
  capacityMeter,
  formatBoostNumber
} from "./boostMath";
import { LikesReceiptCard, LikesSendingCard } from "./LikesReceiptCard";
import { extractCode } from "./ssoCode";
import { SSO_CODE_EVENT } from "../../lib/nativeLink";

const SSO_START = `${NATIVE_APP ? BACKEND_ORIGIN : ""}/sso/start?flow=pagostore`;

function openSso(event: MouseEvent<HTMLAnchorElement>) {
  if (!NATIVE_APP) return;
  event.preventDefault();
  void Browser.open({ url: SSO_START }).catch(() => {
    window.location.href = SSO_START;
  });
}

const SSO_BOOKMARKLET =
  "javascript:(()=>{const u=location.href;navigator.clipboard.writeText(u).then(()=>{document.title='COPIADO';alert('Copiado. Vuelve a GRIID y pega la URL.')}).catch(()=>prompt('Copia esta URL:',u))})()";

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
    queryKey: ["garena-pool-status", user?.id ?? "anon"],
    queryFn: api.garenaPoolStatus,
    enabled: Boolean(user),
    retry: false
  });
  const [callback, setCallback] = useState("");
  const [pendingRedirect, setPendingRedirect] = useState("");
  const [alias, setAlias] = useState("");
  const [uid, setUid] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const linkBlockRef = useRef<HTMLDivElement | null>(null);
  const [error, setError] = useState("");
  const [showLink, setShowLink] = useState(false);
  const [receipt, setReceipt] = useState<{
    order: GarenaPoolOrder;
    status: GarenaPoolOrderStatus | null;
  } | null>(null);
  const [sending, setSending] = useState<string | null>(null);
  const feedbackRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!sending && !receipt) return;
    feedbackRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [sending, receipt?.order.order_id]);

  useEffect(() => {
    let raw = "";
    try {
      raw = window.localStorage.getItem("sso:pending") ?? "";
    } catch {
      return;
    }
    if (!raw) return;
    try {
      const pending = JSON.parse(raw) as {
        code?: unknown;
        redirect?: unknown;
        at?: unknown;
      };
      const code = typeof pending.code === "string" ? pending.code.trim() : "";
      const at = typeof pending.at === "number" ? pending.at : 0;
      if (!code || Date.now() - at > 10 * 60_000) {
        window.localStorage.removeItem("sso:pending");
        return;
      }
      setCallback(code);
      setPendingRedirect(
        typeof pending.redirect === "string" ? pending.redirect : ""
      );
      setShowLink(true);
      window.localStorage.removeItem("sso:pending");
    } catch {
      window.localStorage.removeItem("sso:pending");
    }
  }, []);

  useEffect(() => {
    const onCode = (event: Event) => {
      const detail = (event as CustomEvent<{ code?: string }>).detail;
      if (!detail?.code) return;
      setCallback(detail.code);
      setPendingRedirect("");
      setError("");
      setShowLink(true);
      window.setTimeout(scrollToLinkSection, 80);
    };
    window.addEventListener(SSO_CODE_EVENT, onCode);
    return () => window.removeEventListener(SSO_CODE_EVENT, onCode);
  }, []);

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

  const maxPerTarget = Math.max(0, data?.capacidad_objetivo ?? 0);
  const cost = Math.max(0, data?.cost ?? 0);
  const balance = Math.max(0, data?.balance ?? 0);
  const canPay = balance >= cost;
  const activeAccounts = Math.max(
    0,
    data?.cuentas_usuario_activas ?? data?.cuentas_activas ?? data?.cuentas ?? 0
  );
  const linked = activeAccounts > 0;
  const canSend = linked;
  const poolTotal = Math.max(0, data?.cuentas_totales ?? 0, data?.cuentas ?? 0);
  const poolActive = Math.max(0, data?.cuentas_activas ?? data?.cuentas ?? 0);
  const availableForTarget = Math.max(0, Math.min(maxPerTarget, poolActive));
  const totalCapacity = Math.max(0, data?.capacidad_hoy ?? 0);
  const perAccountCap = Math.max(0, data?.limite_diario ?? 0);
  const queued = receipt?.status?.estado === "cola";
  const state = boostOrderState({ linked: canSend, available: availableForTarget, cost, balance, queued });
  const meter = capacityMeter(availableForTarget, poolActive);
  const eliteAlias =
    data?.accounts.find((account) => /activo/i.test(account.status))?.alias ?? "";
  const relinkAccounts = (data?.accounts ?? []).filter(
    (account) => account.status !== "activo"
  );
  const relinkCount = Math.max(
    0,
    data?.cuentas_usuario_relink ?? relinkAccounts.length
  );
  const relinkAliases = relinkAccounts.map((account) => account.alias).filter(Boolean);
  const relinkSummary = relinkAliases.slice(0, 3).join(" · ");
  const relinkExtra = Math.max(0, relinkAliases.length - 3);
  const nowSeconds = Math.floor(Date.now() / 1000);
  const expiringAccounts = (data?.accounts ?? []).filter(
    (account) =>
      account.status === "activo" &&
      account.state !== "stale" &&
      Number(account.jwt_exp || 0) > nowSeconds &&
      Number(account.jwt_exp) - nowSeconds < 45 * 60
  );
  const expiringAliases = expiringAccounts.map((account) => account.alias).filter(Boolean);
  const expiringCount = expiringAccounts.length;

  async function vincular() {
    if (busyRef.current) return;
    const value = callback.trim();
    if (!extractCode(value)) {
      setError("Pega el enlace, el JSON o solo el code de Garena.");
      return;
    }
    busyRef.current = true;
    setBusy(true);
    setError("");
    try {
      let preflight = null;
      try {
        preflight = await api.garenaPoolPreflight(value);
      } catch {
        // El preflight es una ayuda, no un requisito: si falla o está limitado,
        // la vinculación real sigue y aplica sus propias validaciones.
      }
      if (preflight?.verdict === "cuenta_ya_en_pool") {
        setError("Esa cuenta ya pertenece a otro usuario de GRIID.");
        return;
      }
      const result = await api.garenaPoolLink(
        value,
        alias.trim(),
        value.startsWith("http") ? "" : pendingRedirect
      );
      setCallback("");
      setPendingRedirect("");
      setAlias("");
      setShowLink(false);
      await queryClient.invalidateQueries({ queryKey: ["garena-pool-status"] });
      const notice = boostLinkNotice(result);
      toast.push(notice.message, notice.tone);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  function scrollToLinkSection() {
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const run = () =>
      linkBlockRef.current?.scrollIntoView({
        behavior: reduce ? "auto" : "smooth",
        block: "start"
      });
    requestAnimationFrame(() => requestAnimationFrame(run));
  }

  async function copyCode() {
    const value = extractCode(callback) || callback.trim();
    if (!value) return;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(value);
      } else {
        const area = document.createElement("textarea");
        area.value = value;
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();
        document.execCommand("copy");
        area.remove();
      }
      toast.push("Código de Garena copiado.", "success");
    } catch {
      toast.push("No se pudo copiar. Selecciona el texto y cópialo a mano.", "error");
    }
  }

  function revincular(accountAlias: string) {
    setAlias(accountAlias);
    setCallback("");
    setPendingRedirect("");
    setError("");
    setShowLink(true);
    scrollToLinkSection();
  }

  async function quitar(accountAlias: string) {
    busyRef.current = true;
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
    if (!canSend) {
      setError("Primero vincula una cuenta de Garena.");
      return;
    }
    const target = uid.trim();
    if (!target) {
      setError("Escribe el UID que recibirá los likes.");
      return;
    }
    if (maxPerTarget < 1) {
      setError("No hay cuentas disponibles para este objetivo hoy.");
      return;
    }
    busyRef.current = true;
    setBusy(true);
    setError("");
    setReceipt(null);
    setSending(target);
    try {
      const started = Date.now();
      const result = await api.garenaPoolOrder({ uid: target });
      const wait = Math.max(0, 1100 - (Date.now() - started));
      if (wait) await new Promise((resolve) => window.setTimeout(resolve, wait));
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
      setSending(null);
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
    <GriidCard
      className={`${styles.card} ${styles.boostCard} ${linked ? styles.featured : ""}`.trim()}
      data-testid="garena-pool-card"
      data-state={state}
    >
      {linked ? <span className={styles.flag}>Recomendado</span> : null}

      <div className={styles.cardHead}>
        <div>
          <span className={styles.eyebrow}>Capacidad de hoy</span>
          <h2>Likes para cualquier UID</h2>
        </div>
        <GriidBadge tone={boostStateTone(state)}>{boostStateLabel(state)}</GriidBadge>
      </div>

      {relinkCount > 0 ? (
        <div className={styles.relinkTicker} role="status" aria-live="polite">
          <div className={styles.relinkTickerViewport}>
            <div className={styles.relinkTickerTrack}>
              <span className={styles.relinkTickerDot} aria-hidden="true" />
              <span className={styles.relinkTickerText}>
                {relinkCount === 1
                  ? "Una cuenta necesita un token nuevo para seguir enviando"
                  : `${relinkCount} cuentas necesitan un token nuevo para seguir enviando`}
                {relinkSummary ? `: ${relinkSummary}${relinkExtra ? ` +${relinkExtra}` : ""}` : ""}
              </span>
            </div>
          </div>
          <button
            type="button"
            className={styles.relinkTickerAction}
            onClick={() => revincular(relinkAliases[0] ?? "")}
          >
            Revincular
          </button>
        </div>
      ) : null}

      {expiringCount > 0 ? (
        <div className={styles.relinkTicker} role="status" aria-live="polite">
          <div className={styles.relinkTickerViewport}>
            <div className={styles.relinkTickerTrack}>
              <span className={styles.relinkTickerDot} aria-hidden="true" />
              <span className={styles.relinkTickerText}>
                {expiringCount === 1
                  ? "Una cuenta caduca pronto; añade contraseña para que se renueve sola"
                  : `${expiringCount} cuentas caducan pronto; añade contraseña para que se renueven solas`}
                {expiringAliases.length ? `: ${expiringAliases.slice(0, 3).join(" · ")}` : ""}
              </span>
            </div>
          </div>
          <button
            type="button"
            className={styles.relinkTickerAction}
            onClick={() => revincular(expiringAliases[0] ?? "")}
          >
            Añadir contraseña
          </button>
        </div>
      ) : null}

      {!canSend ? (
        <div className={styles.lockNotice} role="status">
          <strong>Vincula una cuenta para activar los envíos</strong>
          <span>
            Sin una cuenta de Garena vinculada no se pueden pedir likes. La
            primera cuenta desbloquea el envío.
          </span>
        </div>
      ) : null}

      <div className={styles.capacityHero}>
        <div className={styles.capacityNumberRow}>
          <span className={styles.capacityNumber}>{formatBoostNumber(availableForTarget)}</span>
          <span className={styles.capacityUnit}>likes por UID</span>
        </div>
        <span className={styles.meter} aria-hidden="true">
          {meter.map((on, index) => (
            <i
              key={index}
              data-on={on ? "true" : undefined}
              data-full={on && index === meter.length - 1 ? "true" : undefined}
            />
          ))}
        </span>
        <p className={styles.capacityCopy}>
          {queued && receipt
            ? `En cola: ${Math.max(0, receipt.order.objetivo - (receipt.status?.entregados ?? 0))} envío(s) pendientes.`
            : linked
              ? `${availableForTarget} de ${poolActive} cuenta(s) del pool pueden enviar a este UID hoy.`
              : poolActive > 0
                ? `Hay ${poolActive} cuenta(s) activas en el pool. Vincula una cuenta en este perfil para poder enviar.`
                : "Vincula una cuenta de Garena para activar la capacidad."}
        </p>
      </div>

      <div className={styles.capacityStats}>
        <div className={styles.capacityStat}>
          <span>Tus cuentas activas</span>
          <strong>{formatBoostNumber(activeAccounts)}</strong>
          <small>{perAccountCap ? `${perAccountCap} like(s) por cuenta` : "sin límite declarado"}</small>
        </div>
        <div className={styles.capacityStat}>
          <span>Cuentas en el pool</span>
          <strong>{formatBoostNumber(poolTotal)}</strong>
          <small>{poolActive} activas hoy</small>
        </div>
        <div className={styles.capacityStat}>
          <span>Capacidad total</span>
          <strong>{formatBoostNumber(totalCapacity)}</strong>
          <small>likes disponibles hoy</small>
        </div>
        <div className={styles.capacityStat}>
          <span>Saldo</span>
          <strong>{formatBoostNumber(balance)} G</strong>
          <small>{cost ? `${formatBoostNumber(cost)} G por pedido` : "sin costo"}</small>
        </div>
      </div>

      {data.accounts.length > 0 ? (
        <div className={styles.accountsRow} aria-label="Cuentas vinculadas">
          {data.accounts.map((account, index) => {
            const needsRelink = account.status !== "activo";
            const retrying = account.state === "stale" || account.state === "quarantine";
            return (
              <article
                key={`${account.alias}:${account.uid}`}
                className={`${styles.accountCard} ${account.alias === eliteAlias ? styles.elite : ""} ${needsRelink ? styles.accountWarn : ""}`.trim()}
              >
                {account.alias === eliteAlias ? <span className={styles.accountFlag}>Principal</span> : null}
                <span className={styles.accountLabel}>{account.alias || `Cuenta ${index + 1}`}</span>
                <strong className={styles.accountUid}>UID {account.uid}</strong>
                <span className={styles.accountMeta}>
                  Nivel {account.nivel ?? "?"} · {account.region || "Región desconocida"}
                </span>
                <span className={styles.accountMeta}>
                  {needsRelink ? "Requiere revincular" : retrying ? "Reintentando" : "Activa"}
                </span>
                {needsRelink ? (
                  <a
                    className={styles.poolRelink}
                    href={SSO_START}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={`Revincular ${account.alias} en Garena`}
                    onClick={(event) => {
                      openSso(event);
                      revincular(account.alias);
                    }}
                  >
                    Revincular
                  </a>
                ) : null}
                <button
                  type="button"
                  className={styles.poolRemove}
                  disabled={busy}
                  onClick={() => void quitar(account.alias)}
                >
                  Quitar
                </button>
              </article>
            );
          })}
        </div>
      ) : null}

      {!linked || showLink || data.accounts.length === 0 ? (
        <div className={styles.linkBlock} ref={linkBlockRef}>
          <div className={styles.warning} role="alert">
            <strong>
              {NATIVE_APP
                ? "Copia el código al terminar."
                : "Si aparece “Abrir Free Fire”, NO lo abras."}
            </strong>
            <span>
              {NATIVE_APP
                ? "Garena se abre en el navegador con el mismo flujo web de producción. Al autorizar, copia el código que aparece en la página y vuelve a GRIID para pegarlo."
                : "Pulsa Cancelar. Si abres la app, Free Fire consume el código y ya no sirve para GRIID. Esta versión usa el callback web, así que no necesitas la ventana de la app."}
            </span>
          </div>
          <ol className={styles.steps}>
            <li>
              Entra a{" "}
              <a href={SSO_START} target="_blank" rel="noopener noreferrer" onClick={openSso}>
                conectar mi cuenta
              </a>{" "}
              e inicia con Garena, Facebook o Google.
            </li>
            {NATIVE_APP ? (
              <li>
                Al terminar, copia el código de la página de Garena y vuelve a
                GRIID. Pégalo en el campo de abajo.
              </li>
            ) : (
              <li>
                Al terminar, Garena intenta abrir Free Fire y la página queda en
                blanco. Copia la dirección completa que empieza por{" "}
                <code>gop100067://auth/?code=...</code>. También aceptamos la URL
                de pagostore si usaste el flujo web.
              </li>
            )}
            <li>
              {NATIVE_APP
                ? "Pega el código, revisa el nombre de la cuenta y pulsa Vincular cuenta."
                : "Vuelve aquí, pégala y pulsa Vincular cuenta."}
            </li>
          </ol>
          {!NATIVE_APP ? (
          <details className={styles.helper}>
            <summary>No puedo copiar la barra de direcciones</summary>
            <p>
              Guarda este texto como marcador. En la pantalla de Garena, antes
              de cancelar, abre el marcador: copia la URL por ti.
            </p>
            <code className={styles.bookmarklet}>{SSO_BOOKMARKLET}</code>
          </details>
          ) : null}
          <p className={styles.hint}>
            También puedes pegar el JSON de Garena o solo el <code>code</code>.
            {NATIVE_APP ? (
              <>
                {" "}Si el navegador no abre la página,{" "}
                <a href={SSO_START} target="_blank" rel="noopener noreferrer" onClick={openSso}>
                  ábrela aquí
                </a>{" "}
                y copia el código.
              </>
            ) : null}
          </p>
          <label className={styles.field}>
            <span>Nombre de la cuenta (opcional)</span>
            <input
              className={`${styles.input} ${styles.boostInput}`}
              autoComplete="off"
              placeholder="Ej. cuenta-1"
              value={alias}
              onChange={(event) =>
                setAlias(event.target.value.replace(/[^A-Za-z0-9_-]/g, "").slice(0, 64))
              }
            />
          </label>
          <label className={styles.field}>
            <span>Enlace, JSON o code de Garena</span>
            <input
              className={`${styles.input} ${styles.boostInput}`}
              autoComplete="off"
              spellCheck={false}
              placeholder="Pega el enlace, el JSON o solo el code"
              value={callback}
              onChange={(event) => {
                setCallback(event.target.value);
                setPendingRedirect("");
              }}
            />
          </label>
          <div className={styles.poolActions}>
            <GriidButton loading={busy} disabled={!callback.trim()} onClick={() => void vincular()}>
              Vincular cuenta
            </GriidButton>
            <GriidButton
              variant="ghost"
              size="sm"
              className={styles.boostGhost}
              disabled={!callback.trim()}
              onClick={() => void copyCode()}
            >
              Copiar código
            </GriidButton>
            {linked ? (
              <GriidButton variant="ghost" size="sm" className={styles.boostGhost} onClick={() => setShowLink(false)}>
                Cancelar
              </GriidButton>
            ) : null}
          </div>
        </div>
      ) : (
        <div className={styles.orderBlock}>
          <label className={styles.field}>
            <span>UID que recibirá los likes</span>
            <input
              className={`${styles.input} ${styles.boostInput}`}
              inputMode="numeric"
              pattern="[0-9]*"
              autoComplete="off"
              placeholder="Escribe cualquier UID de Free Fire"
              value={uid}
              onChange={(event) => setUid(event.target.value.replace(/\D/g, ""))}
            />
          </label>
          <p className={styles.hint}>
            Puedes escribir cualquier UID; no tiene que ser el de tus cuentas.
            Se usarán las cuentas disponibles del pool: hasta{" "}
            <strong>{maxPerTarget}</strong> like(s) por {cost} GRIID.
          </p>
        </div>
      )}

      {linked && !showLink ? (
        <div className={styles.orderFooter}>
          <span className={styles.price}>
            <span className={styles.priceIcon} aria-hidden="true">🪙</span>
            <strong>{formatBoostNumber(cost)}</strong>
            <small>GRIID</small>
          </span>
          {state === "no-credit" ? (
            <Link to="/wallet" className={styles.cta}>
              Recargar GRIID
            </Link>
          ) : (
            <button
              type="button"
              className={styles.cta}
              disabled={!uid.trim() || maxPerTarget < 1 || !canPay || busy || queued}
              onClick={() => void pedir()}
            >
              {state === "sold-out"
                ? "Sin capacidad hoy"
                : queued
                  ? "En cola"
                  : `Pedir ${maxPerTarget} like(s)`}
            </button>
          )}
        </div>
      ) : null}

      {linked && !showLink ? (
        <GriidButton variant="ghost" size="sm" className={styles.boostGhost} onClick={() => setShowLink(true)}>
          Vincular otra cuenta
        </GriidButton>
      ) : null}

      {error ? (
        <p className={styles.error} role="alert">
          {error}
        </p>
      ) : null}

      <div ref={feedbackRef}>
        {sending ? <LikesSendingCard targetUid={sending} /> : null}

        {!sending && receipt ? (
          <LikesReceiptCard
            order={receipt.order}
            status={receipt.status}
            onClose={() => setReceipt(null)}
          />
        ) : null}
      </div>
    </GriidCard>
  );
}

export function BoostPage() {
  const back = useBack("/");
  return (
    <GriidAppShell headerVariant="stack" title="Potenciar cuenta" onBack={back}>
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
            Vincular al menos una cuenta de Garena es obligatorio para activar
            los envíos. Cada cuenta vinculada suma capacidad al pool y puede dar
            un like por perfil al día.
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
