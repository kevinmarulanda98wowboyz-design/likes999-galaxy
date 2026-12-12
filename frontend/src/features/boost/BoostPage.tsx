import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ApiError,
  api,
  BACKEND_ORIGIN,
  NATIVE_APP,
  type BoostResult
} from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import {
  GriidAppShell,
  GriidBadge,
  GriidButton,
  GriidCard,
  GriidSkeleton
} from "../../design-system";
import {
  chargeLabel,
  formatCountdown,
  formatCredits,
  measuredLikes,
  newBoostKey,
  refundAmount,
  resultHeadline,
  statusBadge,
  statusLabel,
  submitBlocked
} from "./boostMath";
import styles from "./Boost.module.css";

const TONE_CLASS: Record<string, string> = {
  ok: styles.toneOk,
  warn: styles.toneWarn,
  bad: styles.toneBad,
  info: styles.toneInfo,
  dim: styles.toneDim
};

function errorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message;
}

function PublicLikeCard() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [params] = useSearchParams();
  const announced = useRef(false);
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["public-like-status"],
    queryFn: api.publicLikeStatus,
    retry: false
  });
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [emailBusy, setEmailBusy] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [formError, setFormError] = useState("");

  const linked = Boolean(data?.vinculado);
  const needsRelink = Boolean(
    data?.relink_requerido || data?.estado === "needs_relink" || data?.estado === "revocado"
  );
  const google = data?.google;
  const googleAvailable = Boolean(google?.authorize_url) && google?.redirigible !== false;
  const mailer = data?.mailer;
  const emailAvailable = mailer?.email_habilitado !== false;

  useEffect(() => {
    if (announced.current || params.get("vinculado") !== "1") return;
    announced.current = true;
    toast.push("Cuenta de likesffx vinculada. Tu cupo ya es tuyo.", "success");
    void queryClient.invalidateQueries({ queryKey: ["public-like-status"] });
  }, [params, queryClient, toast]);

  async function linkToken() {
    const value = token.trim();
    if (!value) {
      setFormError("Pega el refresh_token de tu sesión de likesffx.");
      return;
    }
    setBusy(true);
    setFormError("");
    try {
      await api.publicLikeLinkRefresh(value);
      setToken("");
      setShowForm(false);
      await queryClient.invalidateQueries({ queryKey: ["public-like-status"] });
      toast.push("Cuenta de likesffx vinculada. Tu cupo ya es tuyo.", "success");
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function linkEmail() {
    if (!email.trim() || !password) {
      setFormError("Escribe el correo y la contraseña de tu cuenta de likesffx.");
      return;
    }
    setEmailBusy(true);
    setFormError("");
    try {
      await api.publicLikeLink({ email: email.trim(), password });
      setPassword("");
      setShowForm(false);
      await queryClient.invalidateQueries({ queryKey: ["public-like-status"] });
      toast.push("Cuenta de likesffx vinculada. Tu cupo ya es tuyo.", "success");
    } catch (error) {
      setFormError(errorMessage(error));
    } finally {
      setEmailBusy(false);
    }
  }

  function startGoogle() {
    if (!google?.authorize_url || google.redirigible === false) {
      setFormError("Google no está disponible en este proyecto. Usa el token de sesión.");
      return;
    }
    if (NATIVE_APP) {
      setFormError("En la app usa el token de sesión; Google se abre en la web.");
      return;
    }
    const redirectTo = `${window.location.origin}/v2/vincular/retorno`;
    window.location.assign(
      `${google.authorize_url}&redirect_to=${encodeURIComponent(redirectTo)}`
    );
  }

  return (
    <GriidCard className={styles.card} data-testid="public-like-card">
      <div className={styles.cardHead}>
        <h2>Recibir un like</h2>
        <GriidBadge tone={linked ? "gold" : needsRelink ? "danger" : "neutral"}>
          {linked ? "Cuenta vinculada" : needsRelink ? "Vincular de nuevo" : "Sin vincular"}
        </GriidBadge>
      </div>
      {isLoading ? (
        <GriidSkeleton height={96} />
      ) : isError || !data ? (
        <div>
          <p className={styles.hint}>No se pudo consultar el estado de vinculación.</p>
          <GriidButton variant="secondary" size="sm" onClick={() => void refetch()}>
            Reintentar
          </GriidButton>
        </div>
      ) : (
        <>
          <ol className={styles.steps}>
            <li>
              Entra a{" "}
              <a href="https://likesffx.com/auth" target="_blank" rel="noopener noreferrer">
                likesffx.com/auth
              </a>{" "}
              con tu cuenta de Google.
            </li>
            <li>
              Vuelve aquí y vincula esa sesión con Google o pegando el token.
              Solo guardamos el refresh token cifrado, nunca tu contraseña.
            </li>
            <li>Envía tu like cuando quieras: tu cupo es independiente del de los demás.</li>
          </ol>

          {linked && !showForm ? (
            <div className={styles.cardActions}>
              <a
                className={styles.link}
                href={NATIVE_APP ? `${BACKEND_ORIGIN}/recibir-like` : "/recibir-like"}
              >
                Recibir like ahora
                <Icon name="chevron_right" size={16} />
              </a>
              <GriidButton variant="ghost" size="sm" onClick={() => setShowForm(true)}>
                Cambiar cuenta
              </GriidButton>
            </div>
          ) : (
            <div className={styles.linkForm}>
              {needsRelink ? (
                <p className={styles.error} role="alert">
                  La sesión del proveedor caducó. Vuelve a vincular tu cuenta.
                </p>
              ) : null}

              <section className={styles.providerCard}>
                <h3>1. Google</h3>
                <p className={styles.hint}>
                  Entra con tu cuenta de Google. Si el proyecto de likesffx tiene
                  el OAuth configurado, vuelves aquí con la sesión lista.
                </p>
                <GriidButton
                  onClick={startGoogle}
                  disabled={!googleAvailable}
                  title={
                    google?.redirigible === false
                      ? `Google no disponible (${google.motivo || "sin configurar"})`
                      : undefined
                  }
                >
                  Vincular con Google
                </GriidButton>
                {google?.redirigible === false ? (
                  <p className={styles.hint}>
                    Google no está disponible en el proyecto de likesffx
                    {google.motivo ? ` (${google.motivo})` : ""}. Usa el token o
                    el correo de abajo.
                  </p>
                ) : null}
              </section>

              <section className={styles.providerCard}>
                <h3>2. Pegar token</h3>
                <p className={styles.hint}>
                  Entra a{" "}
                  <a
                    href="https://likesffx.com/auth"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    likesffx.com/auth
                  </a>{" "}
                  con Google. Abre DevTools → Application → Local Storage → la
                  clave <code>sb-…-auth-token</code> y copia el valor completo
                  (o solo su <code>refresh_token</code>).
                </p>
                <label className={styles.field}>
                  <span>Token o sesión de likesffx</span>
                  <input
                    className={styles.input}
                    type="password"
                    autoComplete="off"
                    spellCheck={false}
                    placeholder="refresh_token o JSON de sb-…-auth-token"
                    value={token}
                    onChange={(event) => setToken(event.target.value)}
                  />
                </label>
                <GriidButton
                  variant="secondary"
                  loading={busy}
                  onClick={() => void linkToken()}
                >
                  Vincular token
                </GriidButton>
              </section>

              <details className={styles.providerCard}>
                <summary>
                  <strong>3. Email</strong>{" "}
                  <span className={styles.hint}>solo si te llegó el correo</span>
                </summary>
                <p className={styles.hint}>
                  Si confirmaste el correo de likesffx, usa tu correo y contraseña.
                  Este camino no funciona si el correo de confirmación nunca llegó.
                </p>
                <label className={styles.field}>
                  <span>Correo de likesffx</span>
                  <input
                    className={styles.input}
                    type="email"
                    autoComplete="username"
                    placeholder="tu@correo.com"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                  />
                </label>
                <label className={styles.field}>
                  <span>Contraseña de likesffx</span>
                  <input
                    className={styles.input}
                    type="password"
                    autoComplete="current-password"
                    placeholder="Tu contraseña"
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                  />
                </label>
                <GriidButton
                  variant="secondary"
                  loading={emailBusy}
                  disabled={!emailAvailable}
                  onClick={() => void linkEmail()}
                >
                  Vincular con email
                </GriidButton>
                {mailer?.email_habilitado === false ? (
                  <p className={styles.hint}>
                    El proveedor tiene el email deshabilitado.
                  </p>
                ) : null}
                {mailer?.autoconfirm === false ? (
                  <p className={styles.hint}>
                    El proveedor exige confirmar el correo. Si no te llegó, usa
                    Google o el token.
                  </p>
                ) : null}
                {mailer?.estado === "no_disponible" ? (
                  <p className={styles.hint}>
                    No se pudo consultar el mailer del proveedor.
                  </p>
                ) : null}
              </details>

              {linked ? (
                <GriidButton
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setShowForm(false);
                    setFormError("");
                    setToken("");
                    setPassword("");
                  }}
                >
                  Cancelar
                </GriidButton>
              ) : null}
            </div>
          )}
          {formError ? (
            <p className={styles.error} role="alert">
              {formError}
            </p>
          ) : null}
          {data.fallback_operador ? (
            <p className={styles.hint}>
              Si no vinculas, el envío usa la cuenta operadora y compite por su
              cupo diario.
            </p>
          ) : null}
        </>
      )}
    </GriidCard>
  );
}

export function BoostPage() {
  const { refresh } = useSession();
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data, isLoading, isError, error, refetch, dataUpdatedAt } = useQuery({
    queryKey: ["boost"],
    queryFn: api.boostState
  });

  const [uid, setUid] = useState("");
  const [dirty, setDirty] = useState(false);
  const [savingUid, setSavingUid] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");
  const [result, setResult] = useState<BoostResult | null>(null);
  const [tick, setTick] = useState(() => Date.now());
  const keyRef = useRef("");

  useEffect(() => {
    if (data && !dirty) setUid(data.uid);
  }, [data, dirty]);

  useEffect(() => {
    const timer = window.setInterval(() => setTick(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const base = data?.cooldown_remaining ?? 0;
  const elapsed = data ? Math.max(0, Math.floor((tick - dataUpdatedAt) / 1000)) : 0;
  const remaining = Math.max(0, base - elapsed);
  const cooldownOver = base > 0 && remaining === 0;

  useEffect(() => {
    if (cooldownOver) void refetch();
  }, [cooldownOver, refetch]);

  if (isLoading) {
    return (
      <GriidAppShell title="Potenciar cuenta" onBack={undefined}>
        <div className={styles.page} data-testid="boost-page">
          <GriidSkeleton height={120} />
          <GriidSkeleton height={220} />
          <GriidSkeleton height={180} />
        </div>
      </GriidAppShell>
    );
  }

  if (isError || !data) {
    return (
      <GriidAppShell title="Potenciar cuenta">
        <div className={styles.page} data-testid="boost-page">
          <ErrorState message={errorMessage(error)} onRetry={() => void refetch()} />
        </div>
      </GriidAppShell>
    );
  }

  const policy = data.policy;
  const effective = {
    ...data,
    cooldown_remaining: remaining,
    can_send:
      data.can_send ||
      (data.reason === "cooldown_activo" && remaining === 0)
  };
  const blocked = submitBlocked(effective, uid, busy);
  const remainingSends = Math.max(0, policy.max_per_day - data.sends_today);

  async function saveUid() {
    setSavingUid(true);
    try {
      await api.updateAccount({ game_uid: uid.trim() });
      setDirty(false);
      await refresh();
      await refetch();
      toast.push("UID guardada en tu perfil.", "success");
    } catch (err) {
      toast.push(errorMessage(err), "error");
    } finally {
      setSavingUid(false);
    }
  }

  async function submit() {
    if (blocked.blocked) return;
    setBusy(true);
    setFormError("");
    if (!keyRef.current) keyRef.current = newBoostKey();
    try {
      const payload = await api.boostSend({
        uid: uid.trim(),
        idempotency_key: keyRef.current
      });
      keyRef.current = "";
      setResult(payload.result);
      queryClient.setQueryData(["boost"], payload.state);
      setDirty(false);
      await refresh();
      const headline = resultHeadline(payload.result);
      toast.push(headline.title, headline.tone === "ok" ? "success" : "info");
    } catch (err) {
      if (err instanceof ApiError) {
        // A definitive server answer closes the attempt; a network failure
        // keeps the key so the retry replays instead of charging again.
        keyRef.current = "";
        setFormError(err.message);
      } else {
        setFormError(errorMessage(err));
      }
      await refetch();
    } finally {
      setBusy(false);
    }
  }

  const headline = result ? resultHeadline(result) : null;

  return (
    <GriidAppShell title="Potenciar cuenta">
      <div className={styles.page} data-testid="boost-page">
        <header className={styles.head}>
          <span className={styles.eyebrow}>Likes para tu cuenta</span>
          <h1>Potenciar cuenta</h1>
          <p>
            Pide likes para tu UID de Free Fire con tus créditos GRIID. El coste y
            los límites los decide el servidor.
          </p>
        </header>

        <PublicLikeCard />

        {(data.provider.chain ?? []).length > 1 ? (
          <ul className={styles.chainList} data-testid="boost-chain">
            {(data.provider.chain ?? []).map((layer) => (
              <li key={layer.capa}>
                <strong>
                  {layer.capa}. {layer.nombre}
                </strong>
                <span>
                  {layer.estado === "activa"
                    ? typeof layer.cuota?.restante === "number"
                      ? `Activa · ${layer.cuota.restante} restantes hoy`
                      : "Activa"
                    : `Cerrada${layer.motivo ? `: ${layer.motivo}` : ""}`}
                </span>
              </li>
            ))}
          </ul>
        ) : null}

        {data.provider.procedencia_warning ? (
          <div className={styles.notice} data-testid="boost-provenance-warning">
            <Icon name="info" size={18} />
            <div>
              <strong>Endpoints sin verificar</strong>
              <p>{data.provider.procedencia_warning}</p>
            </div>
          </div>
        ) : null}

        {!data.provider.delivery_ready ? (
          <div className={styles.notice} data-testid="boost-provider-notice">
            <Icon name="info" size={18} />
            <div>
              <strong>Entrega no disponible</strong>
              <p>{data.provider.delivery_note || data.provider.note}</p>
            </div>
          </div>
        ) : (
          <div className={styles.noticeOk} data-testid="boost-provider-notice">
            <Icon name="verified" size={18} />
            <div>
              <strong>Proveedor: {data.provider.name}</strong>
              <p>Las entregas se confirman solo con el contador medido.</p>
            </div>
          </div>
        )}

        <div className={styles.balanceRow}>
          <GriidCard className={styles.balanceCard}>
            <span className={styles.label}>Saldo disponible</span>
            <strong className={styles.balance}>{formatCredits(data.balance)}</strong>
            <span className={styles.unit}>créditos GRIID</span>
          </GriidCard>
          <Link className={styles.balanceLink} to="/wallet">
            Ver billetera
            <Icon name="chevron_right" size={16} />
          </Link>
        </div>

        <GriidCard className={styles.card}>
          <div className={styles.cardHead}>
            <h2>Tu cuenta Free Fire</h2>
            <GriidBadge tone={data.region ? "cyan" : "neutral"}>
              {data.region ? `Región ${data.region}` : "Región no disponible"}
            </GriidBadge>
          </div>
          <label className={styles.field}>
            <span>UID</span>
            <input
              className={styles.input}
              inputMode="numeric"
              pattern="[0-9]*"
              autoComplete="off"
              placeholder="Escribe tu UID"
              value={uid}
              onChange={(event) => {
                setUid(event.target.value.replace(/\D/g, ""));
                setDirty(true);
              }}
            />
          </label>
          <p className={styles.hint}>
            {data.uid
              ? "UID guardada en tu perfil."
              : "Todavía no tienes una UID guardada."}
          </p>
          {dirty ? (
            <GriidButton
              variant="secondary"
              size="sm"
              loading={savingUid}
              onClick={() => void saveUid()}
            >
              Guardar UID
            </GriidButton>
          ) : null}
        </GriidCard>

        <GriidCard className={styles.card}>
          <div className={styles.cardHead}>
            <h2>Solicitud</h2>
            <span className={styles.muted}>
              {data.sends_today}/{policy.max_per_day} hoy
            </span>
          </div>
          <dl className={styles.stats}>
            <div>
              <dt>Likes por solicitud</dt>
              <dd>{formatCredits(policy.likes)}</dd>
            </div>
            <div>
              <dt>Coste</dt>
              <dd>{formatCredits(policy.cost)} créditos</dd>
            </div>
            <div>
              <dt>Espera entre solicitudes</dt>
              <dd>
                {remaining > 0
                  ? formatCountdown(remaining)
                  : formatCountdown(policy.cooldown_seconds) || "Sin espera"}
              </dd>
            </div>
            <div>
              <dt>Solicitudes restantes hoy</dt>
              <dd>{remainingSends}</dd>
            </div>
          </dl>

          <GriidButton
            fullWidth
            loading={busy}
            disabled={blocked.blocked}
            onClick={() => void submit()}
          >
            {remaining > 0
              ? `Disponible en ${formatCountdown(remaining)}`
              : `Solicitar ${formatCredits(policy.likes)} likes`}
          </GriidButton>
          {blocked.message ? <p className={styles.hint}>{blocked.message}</p> : null}
          {formError ? (
            <p className={styles.error} role="alert">
              {formError}
            </p>
          ) : null}
        </GriidCard>

        {result && headline ? (
          <GriidCard
            className={`${styles.result} ${TONE_CLASS[headline.tone] || ""}`.trim()}
            data-testid="boost-result"
          >
            <div className={styles.cardHead}>
              <h2>{headline.title}</h2>
              <GriidBadge tone={headline.tone === "ok" ? "gold" : headline.tone === "bad" ? "danger" : "neutral"}>
                {statusLabel(result.status)}
              </GriidBadge>
            </div>
            <p className={styles.hint}>{headline.note}</p>
            <dl className={styles.stats}>
              <div>
                <dt>Likes pedidos</dt>
                <dd>{formatCredits(result.likes)}</dd>
              </div>
              <div>
                <dt>Likes medidos</dt>
                <dd>
                  {result.confirmed
                    ? `+${formatCredits(result.delivered_likes)} de ${formatCredits(result.likes)}`
                    : measuredLikes(result) !== null
                      ? `+${formatCredits(measuredLikes(result))} observados`
                      : "sin medir"}
                </dd>
              </div>
              <div>
                <dt>Créditos</dt>
                <dd>{chargeLabel(result)}</dd>
              </div>
              {refundAmount(result) > 0 ? (
                <div>
                  <dt>Créditos devueltos</dt>
                  <dd>+{formatCredits(refundAmount(result))}</dd>
                </div>
              ) : null}
              <div>
                <dt>Operación</dt>
                <dd className={styles.mono}>{result.operation_id || "—"}</dd>
              </div>
            </dl>
          </GriidCard>
        ) : null}

        <section className={styles.section}>
          <div className={styles.sectionHead}>
            <h2>Últimas solicitudes</h2>
            <Link className={styles.link} to="/historial">
              Ver historial
            </Link>
          </div>
          {data.history.length === 0 ? (
            <EmptyState
              title="Sin solicitudes todavía"
              body="Cuando pidas likes, aquí verás el estado real de cada solicitud."
            />
          ) : (
            <ul className={styles.history}>
              {data.history.slice(0, 5).map((row) => {
                const badge = statusBadge(row);
                return (
                  <li key={row.id} className={styles.historyRow}>
                    <div className={styles.historyMain}>
                      <span className={styles.historyAmount}>
                        {formatCredits(row.amount)} likes
                        {typeof row.likes_added === "number"
                          ? ` · +${formatCredits(row.likes_added)} medidos`
                          : ""}
                      </span>
                      <span className={styles.muted}>
                        {row.created_at} · {row.region ? `${row.region} · ` : ""}{row.uid}
                      </span>
                    </div>
                    <GriidBadge
                      tone={
                        badge.tone === "ok"
                          ? "gold"
                          : badge.tone === "bad"
                            ? "danger"
                            : badge.tone === "info"
                              ? "cyan"
                              : "neutral"
                      }
                    >
                      {badge.label}
                    </GriidBadge>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>
    </GriidAppShell>
  );
}
