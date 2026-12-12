import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, type Plan, type ResellerPayload } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import {
  GriidAppShell,
  GriidBadge,
  GriidButton,
  GriidCard,
  GriidSkeleton,
  GriidTabs
} from "../../design-system";
import styles from "./Services.module.css";

type ServicesTab = "vip" | "likes" | "reapi";

const TABS = [
  { id: "vip", label: "VIP" },
  { id: "likes", label: "Likes" },
  { id: "reapi", label: "ReAPI" }
];

function errorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message;
}

function money(value: number): string {
  return new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 }).format(value || 0);
}

const PLAN_ICONS: Record<string, string> = {
  starter: "local_fire_department",
  pro: "shield",
  elite: "military_tech"
};

function PlanCard({
  plan,
  checkoutEnabled,
  paymentMode,
  user,
  busy,
  onChoose
}: {
  plan: Plan;
  checkoutEnabled: boolean;
  paymentMode: string;
  user: boolean;
  busy: string;
  onChoose: (plan: Plan) => void;
}) {
  const unavailable = !checkoutEnabled;
  return (
    <article className={`${styles.vipPlanCard} ${plan.recommended ? styles.vipPlanFeatured : ""}`.trim()}>
      {plan.recommended ? <span className={styles.vipPlanRibbon}>Recomendado</span> : null}
      <div className={styles.vipPlanTop}>
        <span className={styles.vipPlanIcon}>
          <Icon name={PLAN_ICONS[plan.code] || "workspace_premium"} size={24} filled />
        </span>
        <div className={styles.vipPlanCopy}>
          <div className={styles.vipPlanName}>
            <h3>{plan.name}</h3>
            <GriidBadge tone={plan.recommended ? "gold" : "neutral"}>
              {plan.recommended ? "Popular" : plan.code === "elite" ? "VIP" : "Estándar"}
            </GriidBadge>
          </div>
          <p>{plan.tagline}</p>
        </div>
      </div>
      <div className={styles.vipPlanPriceRow}>
        <span>{plan.likes_per_day.toLocaleString("es-CO")} Likes / día</span>
        <strong>${plan.price_usd.toFixed(2)} <small>/ mes</small></strong>
      </div>
      <ul className={styles.vipPlanFeatures}>
        <li><Icon name="favorite" size={16} filled />{money(plan.likes_per_day)} Likes por día</li>
        <li><Icon name="person_search" size={16} />{plan.uid_queries_label} consultas UID / día</li>
        <li><Icon name="history" size={16} />{plan.history}</li>
        <li><Icon name="support_agent" size={16} />{plan.support}</li>
      </ul>
      <GriidButton
        fullWidth
        variant={plan.recommended ? "primary" : "secondary"}
        disabled={unavailable || busy === plan.code}
        loading={busy === plan.code}
        onClick={() => onChoose(plan)}
      >
        {unavailable ? "Pago no disponible" : user ? "Elegir plan" : "Entrar para elegir"}
      </GriidButton>
      {unavailable ? (
        <small className={styles.planNote}>
          {paymentMode === "sandbox"
            ? "PayPal Sandbox configurado, pero la entrega real no está autorizada. No se simula ningún cobro."
            : "El cobro y la entrega real no están habilitados en este entorno. No se simula ningún pago."}
        </small>
      ) : null}
    </article>
  );
}

function VipHero() {
  return (
    <div className={styles.vipHero}>
      <span className={styles.vipEmblem}>
        <Icon name="workspace_premium" size={34} filled />
        <span className={styles.vipEmblemSpark} aria-hidden="true"><Icon name="bolt" size={14} filled /></span>
      </span>
      <h1>Hazte <em>Premium</em> y desbloquea más</h1>
      <p>Acelera tu rango en Free Fire, badges dorados, salas exclusivas y recompensas sin límites.</p>
    </div>
  );
}

function ResellerSummary({ data }: { data: ResellerPayload }) {
  const license = data.license;
  return (
    <div className={styles.stack}>
      <GriidCard className={styles.summaryCard}>
        <div className={styles.summaryHead}>
          <span className={styles.summaryIcon}><Icon name="vpn_key" size={24} filled /></span>
          <div>
            <span className={styles.eyebrow}>API Reventa</span>
            <h3>{license ? license.client_name : "Sin licencia mayorista"}</h3>
            <p>{license ? `${license.plan_tier} · ${license.status}` : "Solicita la activación desde el panel de ReAPI."}</p>
          </div>
          <GriidBadge tone={license?.status === "active" ? "gold" : "neutral"}>
            {license?.status === "active" ? "Activa" : "Inactiva"}
          </GriidBadge>
        </div>
        <div className={styles.metricGrid}>
          <div><strong>{money(data.stats.daily_limit)}</strong><span>Límite diario</span></div>
          <div><strong>{money(data.stats.quota_reserved_today)}</strong><span>Reservado hoy</span></div>
          <div><strong>{money(data.stats.remaining_today)}</strong><span>Restante hoy</span></div>
          <div><strong>{data.keys.length}</strong><span>Claves</span></div>
          <div><strong>{data.orders.length}</strong><span>Pedidos recientes</span></div>
        </div>
        <div className={styles.actions}>
          <Link to="/api-reventa" className={styles.primaryLink}>
            Abrir panel completo de ReAPI
            <Icon name="arrow_forward" size={16} />
          </Link>
          <Link to="/historial" className={styles.secondaryLink}>Ver historial</Link>
        </div>
      </GriidCard>
      {data.plans.length ? (
        <div className={styles.resellerPlans}>
          {data.plans.map((plan) => (
            <GriidCard key={plan.code} className={styles.resellerPlan}>
              <div className={styles.planHead}>
                <div>
                  <span className={styles.planCode}>{plan.code.toUpperCase()}</span>
                  <h3>{plan.name}</h3>
                  <p>{plan.tagline}</p>
                </div>
                {plan.current ? <GriidBadge tone="gold">Actual</GriidBadge> : null}
              </div>
              <div className={styles.resellerPlanMeta}>
                <strong>${plan.price_usd} USD</strong>
                <span>{money(plan.requests_per_day)} solicitudes / día</span>
              </div>
              <small className={styles.planNote}>{plan.checkout_note}</small>
            </GriidCard>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export function ServicesHubPage({ initialTab = "vip" }: { initialTab?: ServicesTab }) {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const { user } = useSession();
  const { push } = useToast();
  const queryTab = params.get("tab");
  const tab: ServicesTab = queryTab === "likes" || queryTab === "reapi" || queryTab === "vip" ? queryTab : initialTab;
  const [busyPlan, setBusyPlan] = useState("");

  const plansQuery = useQuery({
    queryKey: ["services", "plans"],
    queryFn: () => api.plans(),
    staleTime: 120_000,
    retry: 1
  });
  const resellerQuery = useQuery({
    queryKey: ["services", "reseller"],
    queryFn: () => api.reseller(),
    enabled: Boolean(user) && tab === "reapi",
    staleTime: 30_000,
    retry: 1
  });

  const choosePlan = async (plan: Plan) => {
    if (!user) {
      navigate(`/entrar?next=${encodeURIComponent("/planes/vip")}`);
      return;
    }
    setBusyPlan(plan.code);
    try {
      const data = await api.checkout(plan.code);
      window.location.assign(data.url);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo abrir el cobro.", "error");
    } finally {
      setBusyPlan("");
    }
  };

  const plans = plansQuery.data?.items ?? [];
  const checkoutEnabled = Boolean(plansQuery.data?.checkout_enabled);
  const paymentMode = plansQuery.data?.payment_mode ?? "off";
  const recommended = plans.find((plan) => plan.recommended) ?? plans[0];

  return (
    <GriidAppShell active="vip" headerVariant="hub">
      <div className={styles.page} data-testid="services-page">
        {tab === "vip" ? (
          <div className={styles.vipSubbar}>
            <span>PLANES</span>
            <small>MEMBRESÍAS GRIID</small>
          </div>
        ) : (
          <header className={styles.pageHead}>
            <span className={styles.eyebrow}>Productos GRIID</span>
            <h1>VIP y servicios</h1>
            <p>Membresías, servicios de Likes y API para revendedores, cada uno con su propio contrato.</p>
          </header>
        )}

        {tab === "vip" ? <VipHero /> : null}

        <GriidTabs
          value={tab}
          onChange={(next) => setParams(next === "vip" ? {} : { tab: next })}
          ariaLabel="VIP y servicios"
          items={TABS}
        />

        {tab === "vip" ? (
          <section className={styles.section} aria-label="Planes VIP">
            <div className={styles.sectionHead}>
              <div>
                <span className={styles.eyebrow}>VIP</span>
                <h2>Elige tu nivel</h2>
              </div>
              <GriidBadge tone={checkoutEnabled ? "gold" : "neutral"}>
                {checkoutEnabled ? "Cobro activo" : "Cobro no habilitado"}
              </GriidBadge>
            </div>
            {plansQuery.isLoading ? (
              <div className={styles.vipPlanStack}>{[0, 1, 2].map((item) => <GriidSkeleton key={item} width="100%" height={220} />)}</div>
            ) : plansQuery.isError ? (
              <ErrorState message={errorMessage(plansQuery.error)} onRetry={() => void plansQuery.refetch()} />
            ) : plans.length ? (
              <div className={styles.vipPlanStack}>
                {plans.map((plan) => (
                  <PlanCard
                    key={plan.code}
                    plan={plan}
                    checkoutEnabled={checkoutEnabled}
                    paymentMode={paymentMode}
                    user={Boolean(user)}
                    busy={busyPlan}
                    onChoose={(selected) => void choosePlan(selected)}
                  />
                ))}
              </div>
            ) : (
              <EmptyState icon="workspace_premium" title="Sin planes configurados" body="El backend no devolvió planes comerciales." />
            )}
            {recommended && checkoutEnabled ? (
              <GriidButton
                fullWidth
                size="lg"
                disabled={Boolean(busyPlan)}
                loading={busyPlan === recommended.code}
                onClick={() => void choosePlan(recommended)}
              >
                <Icon name="bolt" size={20} filled />
                {`Suscribirme a ${recommended.name} ($${recommended.price_usd.toFixed(2)})`}
              </GriidButton>
            ) : null}
            <div className={styles.vipBenefits}>
              <div className={styles.vipBenefitsHead}>
                <span><Icon name="verified_user" size={18} filled /> Ventajas GRIID Gamer</span>
                <small>Temporada actual</small>
              </div>
              <div className={styles.vipBenefitGrid}>
                <span><Icon name="favorite" size={16} filled />{recommended ? `${money(recommended.likes_per_day)} Likes / día` : "Likes incluidos"}</span>
                <span><Icon name="person_search" size={16} />{recommended ? `${recommended.uid_queries_label} consultas UID` : "Consultas UID"}</span>
                <span><Icon name="history" size={16} />{recommended?.history || "Historial de actividad"}</span>
                <span><Icon name="support_agent" size={16} />{recommended?.support || "Soporte GRIID"}</span>
              </div>
            </div>
            <div className={styles.note}>
              <Icon name="info" size={18} />
              <span>Los precios, cuotas y beneficios se leen de la configuración del backend. No se modifican desde la interfaz.</span>
            </div>
          </section>
        ) : null}

        {tab === "likes" ? (
          <section className={styles.section} aria-label="Servicios de Likes">
            <GriidCard className={styles.likesCard}>
              <div className={styles.summaryHead}>
                <span className={styles.summaryIcon}><Icon name="favorite" size={24} filled /></span>
                <div>
                  <span className={styles.eyebrow}>Servicios de Likes</span>
                  <h2>Capacidad real por plan</h2>
                  <p>La capacidad diaria de Likes depende de tu plan. También puedes pedir un like público con tu propio captcha; no necesitas una cuenta de likesffx.</p>
                </div>
              </div>
              {plansQuery.isLoading ? (
                <GriidSkeleton width="100%" height={120} />
              ) : plansQuery.isError ? (
                <ErrorState message={errorMessage(plansQuery.error)} onRetry={() => void plansQuery.refetch()} />
              ) : (
                <div className={styles.likesTable}>
                  {plans.map((plan) => (
                    <div key={plan.code} className={styles.likesRow}>
                      <span><strong>{plan.name}</strong><small>${plan.price_usd} USD / mes</small></span>
                      <strong>{money(plan.likes_per_day)}</strong>
                      <small>Likes / día</small>
                    </div>
                  ))}
                </div>
              )}
              <div className={styles.actions}>
                <a className={styles.primaryLink} href="/recibir-like">Recibir un like ahora<Icon name="favorite" size={16} filled /></a>
                <a className={styles.secondaryLink} href="/portal">Portal de solicitudes</a>
                <Link to="/api-reventa" className={styles.secondaryLink}>Gestionar por API ReAPI</Link>
              </div>
              <div className={styles.note}>
                <Icon name="info" size={18} />
                <span>El envío público usa una cuenta operadora del servidor; tú solo resuelves tu captcha. Un UID puede recibir un envío confirmado por ciclo de likesffx (13:00 BRT). No se simulan entregas.</span>
              </div>
            </GriidCard>
          </section>
        ) : null}

        {tab === "reapi" ? (
          <section className={styles.section} aria-label="API Reventa">
            {!user ? (
              <GriidCard className={styles.loginCard}>
                <Icon name="lock" size={28} />
                <h2>Inicia sesión para ver tu licencia</h2>
                <p>La API Reventa usa una licencia y claves propias, separadas de los planes VIP.</p>
                <GriidButton onClick={() => navigate(`/entrar?next=${encodeURIComponent("/servicios?tab=reapi")}`)}>Entrar a GRIID</GriidButton>
              </GriidCard>
            ) : resellerQuery.isLoading ? (
              <GriidSkeleton width="100%" height={260} />
            ) : resellerQuery.isError ? (
              <ErrorState message={errorMessage(resellerQuery.error)} onRetry={() => void resellerQuery.refetch()} />
            ) : resellerQuery.data ? (
              <ResellerSummary data={resellerQuery.data} />
            ) : (
              <EmptyState icon="vpn_key" title="Sin datos de ReAPI" body="El backend no devolvió una licencia para esta cuenta." />
            )}
          </section>
        ) : null}
      </div>
    </GriidAppShell>
  );
}
