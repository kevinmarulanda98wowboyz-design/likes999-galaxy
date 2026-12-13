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

function GarenaPoolCard() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["garena-pool-status"],
    queryFn: api.garenaPoolStatus,
    retry: false
  });
  const [callback, setCallback] = useState("");
  const [alias, setAlias] = useState("");
  const [guestUid, setGuestUid] = useState("");
  const [guestPassword, setGuestPassword] = useState("");
  const [uid, setUid] = useState("");
  const [want, setWant] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showLink, setShowLink] = useState(false);

  const linked = Boolean(data?.vinculado);
  const maxPerTarget = Math.max(0, data?.capacidad_objetivo ?? 0);

  async function vincular() {
    const value = callback.trim();
    if (!value) {
      setError("Pega el callback completo de Garena.");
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

  async function vincularGuest() {
    if (!guestUid.trim() || !guestPassword) {
      setError("Escribe UID y contraseña del invitado.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await api.garenaPoolGuest({
        uid: guestUid.trim(),
        password: guestPassword,
        alias: alias.trim() || undefined
      });
      setGuestUid("");
      setGuestPassword("");
      setAlias("");
      setShowLink(false);
      await queryClient.invalidateQueries({ queryKey: ["garena-pool-status"] });
      toast.push(
        `Invitado ${result.alias} (UID ${result.uid}, nivel ${result.nivel ?? "?"}) vinculado.`,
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
      const result = await api.garenaPoolOrder({
        uid: target,
        objetivo: Math.max(1, Math.min(want, maxPerTarget))
      });
      setUid("");
      await queryClient.invalidateQueries({ queryKey: ["garena-pool-status"] });
      toast.push(
        `Pedido #${result.order_id} en cola. Capacidad del objetivo: ${result.capacidad_objetivo}.`,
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
        <h2>Likes por pool</h2>
        <GriidBadge tone={linked ? "gold" : "neutral"}>
          {linked ? `${data.cuentas_usuario} cuenta(s)` : "Sin vincular"}
        </GriidBadge>
      </div>
      <p className={styles.hint}>
        Un like por cuenta y perfil, por día. Tu cuenta no puede recibir sus
        propios likes.
      </p>

      <div className={styles.poolGrid}>
        <div className={styles.poolStat}>
          <span>Cuentas activas</span>
          <strong>{data.cuentas}</strong>
        </div>
        <div className={styles.poolStat}>
          <span>Capacidad hoy</span>
          <strong>{data.capacidad}</strong>
        </div>
      </div>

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
              e inicia con Facebook o Google.
            </li>
            <li>
              Cuando llegues a la página final de Garena, copia la barra de
              direcciones completa (contiene <code>eat=...</code>) y vuelve aquí.
            </li>
            <li>Listo: tu cuenta queda conectada. Ya puedes pedir likes a otros UID.</li>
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
            <span>Callback de Garena</span>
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
              Vincular por SSO
            </GriidButton>
            {linked ? (
              <GriidButton variant="ghost" size="sm" onClick={() => setShowLink(false)}>
                Cancelar
              </GriidButton>
            ) : null}
          </div>

          <details className={styles.providerCard}>
            <summary>
              <strong>Vincular cuenta de invitado</strong>
            </summary>
            <p className={styles.hint}>
              Usa el UID y la contraseña del invitado. No se guarda la
              contraseña; solo la sesión cifrada.
            </p>
            <label className={styles.field}>
              <span>UID del invitado</span>
              <input
                className={styles.input}
                inputMode="numeric"
                pattern="[0-9]*"
                autoComplete="off"
                value={guestUid}
                onChange={(event) => setGuestUid(event.target.value.replace(/\D/g, ""))}
              />
            </label>
            <label className={styles.field}>
              <span>Contraseña del invitado</span>
              <input
                className={styles.input}
                type="password"
                autoComplete="current-password"
                value={guestPassword}
                onChange={(event) => setGuestPassword(event.target.value)}
              />
            </label>
            <GriidButton
              variant="secondary"
              loading={busy}
              disabled={!guestUid.trim() || !guestPassword}
              onClick={() => void vincularGuest()}
            >
              Vincular invitado
            </GriidButton>
          </details>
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
          <label className={styles.field}>
            <span>Cantidad (máx. {maxPerTarget})</span>
            <input
              className={styles.input}
              type="number"
              min={1}
              max={Math.max(1, maxPerTarget)}
              value={want}
              onChange={(event) => setWant(Math.max(1, Number(event.target.value) || 1))}
            />
          </label>
          <GriidButton
            loading={busy}
            disabled={!uid.trim() || maxPerTarget < 1}
            onClick={() => void pedir()}
          >
            Pedir likes
          </GriidButton>
          <p className={styles.hint}>
            Se entregan hasta {Math.min(want, maxPerTarget)} en esta pasada.
            Capacidad por objetivo: {maxPerTarget} cuenta(s).
          </p>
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
    </GriidCard>
  );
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

        <GarenaPoolCard />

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
          <p className={styles.hint}>
            Con tus créditos puedes hacer hasta {policy.max_per_day} envíos hoy.
            Cada envío debe ir a un UID distinto; el mismo UID espera 24 horas.
          </p>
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
