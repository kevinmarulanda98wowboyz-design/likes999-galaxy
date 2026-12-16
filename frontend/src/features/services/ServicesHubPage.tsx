import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, asset, type Plan, type ResellerPayload } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { useBack } from "../../lib/useBack";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { FullBleedBanner } from "../../components/foundation/FullBleedBanner";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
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

function PlanCard({ plan }: { plan: Plan }) {
  const likes = plan.published_likes ?? plan.likes_per_day;
  return (
    <article
      className={`${styles.vipPlanCard} ${styles.vipPlanDisabled}${plan.recommended ? ` ${styles.vipPlanRecommended}` : ""}`.trim()}
      data-plan={plan.code}
    >
      <div className={styles.vipPlanTop}>
        <span className={styles.vipPlanIcon}>
          <Icon name={PLAN_ICONS[plan.code] || "workspace_premium"} size={24} filled />
        </span>
        <div className={styles.vipPlanCopy}>
          <div className={styles.vipPlanName}>
            <h3>{plan.name}</h3>
            <GriidBadge tone="neutral">Próximamente</GriidBadge>
          </div>
          <p>{plan.tagline}</p>
        </div>
      </div>
      <div className={styles.vipPlanPriceRow}>
        <span>{likes ? `${money(likes)} Likes / día` : "Capacidad en calibración"}</span>
        <strong>${plan.price_usd.toFixed(2)} <small>/ mes</small></strong>
      </div>
      <ul className={styles.vipPlanFeatures}>
        <li><VerifiedMark size={16} />Insignia verificada incluida</li>
        <li><Icon name="favorite" size={16} filled />{likes ? `${money(likes)} Likes por día` : "Likes según capacidad real"}</li>
        <li><Icon name="person_search" size={16} />{plan.uid_queries_label} consultas UID / día</li>
        <li><Icon name="history" size={16} />{plan.history}</li>
        <li><Icon name="support_agent" size={16} />{plan.support}</li>
      </ul>
      <GriidButton fullWidth variant="secondary" disabled>
        <Icon name="schedule" size={18} />
        No disponible aún
      </GriidButton>
      <small className={styles.planNote}>
        Se habilitará cuando crezca el pool de cuentas Garena. La insignia verificada ya está incluida en todos los planes.
      </small>
    </article>
  );
}

function VerifiedPlanCard({
  user,
  busy,
  onRequest
}: {
  user: boolean;
  busy: boolean;
  onRequest: () => void;
}) {
  return (
    <article id="plan-verificado" className={styles.verifiedPlanCard}>
      <span className={styles.verifiedRibbon}>Súper oferta</span>
      <div className={styles.verifiedHead}>
        <span className={styles.verifiedIcon}><Icon name="verified" size={30} filled /></span>
        <div className={styles.verifiedCopy}>
          <span className={styles.verifiedEyebrow}>Insignia + marcos</span>
          <h3>Verificado</h3>
          <p>Tu perfil con la insignia azul y 3 marcos premium.</p>
        </div>
        <GriidBadge tone="blue">Nuevo</GriidBadge>
      </div>
      <div className={styles.verifiedPrice}>
        <strong>$3</strong>
        <span>USD / mes</span>
        <small>Precio de lanzamiento</small>
      </div>
      <ul className={styles.verifiedFeatures}>
        <li><VerifiedMark size={17} /><span>Insignia verificada en perfil, publicaciones y comentarios.</span></li>
        <li><Icon name="filter_frames" size={17} filled /><span>3 marcos premium exclusivos para tu avatar.</span></li>
        <li><Icon name="rocket_launch" size={17} filled /><span>Perfil destacado y mayor visibilidad en el feed.</span></li>
        <li><Icon name="support_agent" size={17} filled /><span>Soporte prioritario y revisión en 24-48 h.</span></li>
      </ul>
      <div className={styles.frameRow} aria-label="Marcos premium incluidos">
        {[0, 1, 2].map((item) => (
          <span key={item} className={styles.frameChip}>
            <Icon name="crop_square" size={18} />
            <small>Marco {item + 1}</small>
          </span>
        ))}
      </div>
      <GriidButton fullWidth size="lg" onClick={onRequest} loading={busy}>
        <Icon name="verified" size={19} filled />
        {user ? "Solicitar verificación" : "Entrar para solicitar"}
      </GriidButton>
      <small className={styles.verifiedNote}>
        Cobro automático en habilitación. Tu solicitud se registra como ticket para revisión manual.
      </small>
    </article>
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
  const back = useBack("/servicios");
  const isSubTab = tab !== "vip";
  const [requesting, setRequesting] = useState(false);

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

  const requestVerification = async () => {
    if (!user) {
      navigate(`/entrar?next=${encodeURIComponent("/planes/vip")}`);
      return;
    }
    setRequesting(true);
    try {
      const account = user.handle ? `@${user.handle}` : user.display_name;
      await api.createTicket({
        subject: "Solicitud plan Verificado ($3/mes)",
        category: "pagos",
        priority: "high",
        body: `Hola, quiero activar el plan Verificado de $3/mes (insignia verificada + 3 marcos premium) para mi cuenta ${account}.`
      });
      push("Solicitud enviada. El equipo revisará tu cuenta.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo enviar la solicitud.", "error");
    } finally {
      setRequesting(false);
    }
  };

  const plans = plansQuery.data?.items ?? [];
  const likesPlans = [...plans].sort((left, right) => right.price_usd - left.price_usd);

  return (
    <GriidAppShell
      active="vip"
      headerVariant={isSubTab ? "stack" : "hub"}
      title={isSubTab ? "Servicios" : undefined}
      onBack={isSubTab ? back : undefined}
    >
      <div className={styles.page} data-testid="services-page">
        {tab !== "vip" ? (
          <header className={styles.pageHead}>
            <span className={styles.eyebrow}>Productos GRIID</span>
            <h1>VIP y servicios</h1>
            <p>Membresías, servicios de Likes y API para revendedores, cada uno con su propio contrato.</p>
          </header>
        ) : (
          <a href="#plan-verificado" className={styles.bannerLink} aria-label="Ir al plan Verificado">
            <FullBleedBanner
              src={asset("premium/griid-premium-banner.webp")}
              alt="GRIID Premium: insignia verificada, likes premium, mayor visibilidad y perfil destacado."
              width={1672}
              height={941}
              bleed
              priority
            />
          </a>
        )}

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
                <span className={styles.eyebrow}>GRIID Premium</span>
                <h2>Elige tu plan</h2>
              </div>
            </div>

            <VerifiedPlanCard
              user={Boolean(user)}
              busy={requesting}
              onRequest={() => void requestVerification()}
            />

            <div className={styles.planGroupHead}>
              <div>
                <h3>Planes de Likes</h3>
                <small>Se habilitan cuando el pool de cuentas Garena crezca.</small>
              </div>
              <GriidBadge tone="neutral">Próximamente</GriidBadge>
            </div>

            {plansQuery.isLoading ? (
              <div className={styles.vipPlanStack}>
                {[0, 1, 2].map((item) => <GriidSkeleton key={item} width="100%" height={220} />)}
              </div>
            ) : plansQuery.isError ? (
              <ErrorState message={errorMessage(plansQuery.error)} onRetry={() => void plansQuery.refetch()} />
            ) : likesPlans.length ? (
              <div className={styles.vipPlanStack}>
                {likesPlans.map((plan) => <PlanCard key={plan.code} plan={plan} />)}
              </div>
            ) : (
              <EmptyState icon="workspace_premium" title="Sin planes de Likes" body="El backend no devolvió planes comerciales." />
            )}

            <div className={styles.premiumBenefits}>
              <div className={styles.premiumBenefit}>
                <span><Icon name="verified" size={20} filled /></span>
                <strong>Insignia verificada</strong>
                <small>En perfil, publicaciones y comentarios.</small>
              </div>
              <div className={styles.premiumBenefit}>
                <span><Icon name="filter_frames" size={20} filled /></span>
                <strong>3 marcos premium</strong>
                <small>Exclusivos del plan Verificado.</small>
              </div>
              <div className={styles.premiumBenefit}>
                <span><Icon name="rocket_launch" size={20} filled /></span>
                <strong>Más visibilidad</strong>
                <small>Tu perfil destaca en el feed.</small>
              </div>
              <div className={styles.premiumBenefit}>
                <span><Icon name="support_agent" size={20} filled /></span>
                <strong>Soporte prioritario</strong>
                <small>Revisión y respuesta preferente.</small>
              </div>
            </div>

            <div className={styles.note}>
              <Icon name="info" size={18} />
              <span>El plan Verificado se activa por solicitud mientras habilitamos el cobro automático. Los planes de Likes se abrirán cuando haya más capacidad real.</span>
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
                  <p>La capacidad diaria de Likes depende de las cuentas Garena vinculadas al pool. Todo se gestiona desde Potenciar cuenta.</p>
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
                      <strong>{money(plan.published_likes ?? plan.likes_per_day)}</strong>
                      <small>Likes / día</small>
                    </div>
                  ))}
                </div>
              )}
              <div className={styles.actions}>
                <Link to="/perfil/potenciador" className={styles.primaryLink}>Potenciar mi cuenta<Icon name="favorite" size={16} filled /></Link>
              </div>
              <div className={styles.note}>
                <Icon name="info" size={18} />
                <span>El pool usa cuentas de Garena vinculadas. Cada cuenta suma capacidad y da un like por perfil al día. No se simulan entregas.</span>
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
