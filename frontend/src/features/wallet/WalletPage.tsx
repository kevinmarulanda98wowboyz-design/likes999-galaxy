import { useCallback, useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  api,
  type HistoryPayload,
  type Mission,
  type MissionCategory,
  type Reward,
  type WalletPayload
} from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { nativeRewardedAdsAvailable, showNativeRewardedAd } from "../../lib/nativeRewardedAds";
import { EmptyState, ErrorState, Skeleton } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import {
  GriidAppShell,
  GriidBadge,
  GriidButton,
  GriidModal,
  GriidTabs
} from "../../design-system";
import {
  adRewardAvailable,
  canRedeem,
  filterLedger,
  formatCredits,
  formatDateTime,
  ledgerDirection,
  ledgerLabel,
  missionCanClaim,
  missionResetLabel,
  newIdempotencyKey,
  stockLabel,
  stockState,
  type LedgerFilter,
  type LedgerRow
} from "./walletMath";
import styles from "./Wallet.module.css";

type WalletTab = "overview" | "earn" | "rewards" | "history" | "info";
type AdStage = "idle" | "starting" | "claiming" | "done" | "error";

const TABS: Array<{ id: WalletTab; label: string }> = [
  { id: "overview", label: "Resumen" },
  { id: "earn", label: "Ganar" },
  { id: "rewards", label: "Recompensas" },
  { id: "history", label: "Historial" },
  { id: "info", label: "Información" }
];

const REWARD_KIND: Record<string, string> = {
  frame: "Marco de perfil",
  badge: "Insignia",
  theme: "Tema",
  perk: "Beneficio"
};

function parseTab(value: string | null): WalletTab {
  return TABS.some((tab) => tab.id === value) ? (value as WalletTab) : "overview";
}

function errorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  if (/^HTTP \d{3}$/.test(message)) return "El servidor no está disponible en este momento.";
  return message;
}

function missionIcon(name: string): string {
  return ({
    home: "flag",
    heart: "favorite",
    play: "sports_esports",
    copy: "share",
    help: "help",
    star: "military_tech",
    crown: "workspace_premium",
    users: "groups"
  } as Record<string, string>)[name] || "flag";
}

function Metric({ label, value, tone = "" }: { label: string; value: string; tone?: string }) {
  return (
    <div className={`${styles.metric} ${tone}`.trim()}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function MissionRow({
  mission,
  busy,
  onClaim
}: {
  mission: Mission;
  busy: boolean;
  onClaim: (mission: Mission) => void;
}) {
  const claimable = missionCanClaim(mission);
  return (
    <article className={`${styles.missionRow} ${mission.claimed ? styles.missionClaimed : ""}`.trim()}>
      <span className={styles.missionIcon} aria-hidden="true">
        <Icon name={missionIcon(mission.icon || "")} size={20} />
      </span>
      <div className={styles.missionCopy}>
        <div className={styles.missionTitle}>
          <strong>{mission.label}</strong>
          <span className={styles.missionReward}>+{formatCredits(mission.credits)} G</span>
        </div>
        <small>{mission.detail}</small>
        <div className={styles.progressLine}>
          <div className={styles.progressTrack} aria-hidden="true">
            <span style={{ width: `${Math.min(100, Math.max(0, mission.pct))}%` }} />
          </div>
          <span>{mission.progress}/{mission.goal}</span>
        </div>
      </div>
      <div className={styles.missionAction}>
        {mission.claimed ? (
          <GriidBadge tone="neutral">Cobrado</GriidBadge>
        ) : claimable ? (
          <GriidButton
            size="sm"
            loading={busy}
            onClick={() => onClaim(mission)}
            disabled={busy}
            icon={<Icon name="monetization_on" size={16} />}
          >
            Cobrar
          </GriidButton>
        ) : (
          <span className={styles.pendingLabel}>En curso</span>
        )}
      </div>
    </article>
  );
}

function MissionCategoryCard({
  category,
  claimBusy,
  onClaim
}: {
  category: MissionCategory;
  claimBusy: string;
  onClaim: (mission: Mission) => void;
}) {
  return (
    <section className={styles.missionGroup} aria-labelledby={`mission-${category.key}`}>
      <div className={styles.sectionHead}>
        <div>
          <span className={styles.eyebrow}>Misiones</span>
          <h3 id={`mission-${category.key}`}>{category.label}</h3>
        </div>
        <span className={styles.reset}>{missionResetLabel(category.reset_seconds)}</span>
      </div>
      <div className={styles.missionList}>
        {category.items.map((mission) => (
          <MissionRow
            key={mission.key}
            mission={mission}
            busy={claimBusy === mission.key}
            onClaim={onClaim}
          />
        ))}
      </div>
    </section>
  );
}

function RewardCard({ item, balance, onRedeem }: { item: Reward; balance: number; onRedeem: (item: Reward) => void }) {
  const gate = canRedeem(item, balance);
  const stock = stockState(item.stock);
  return (
    <article className={`${styles.rewardCard} ${stock === "sold_out" ? styles.rewardSoldOut : ""}`.trim()}>
      <div className={styles.rewardTop}>
        <span className={styles.rewardIcon} aria-hidden="true">
          <Icon name={item.kind === "frame" ? "crop_square" : item.kind === "theme" ? "palette" : "workspace_premium"} size={22} />
        </span>
        <div>
          <span className={styles.rewardKind}>{REWARD_KIND[item.kind] || "Recompensa"}</span>
          <h3>{item.name}</h3>
        </div>
      </div>
      <p>{item.description || "Sin descripción adicional."}</p>
      <div className={styles.rewardMeta}>
        <span className={styles.rewardCost}>
          <Icon name="monetization_on" size={17} />
          {formatCredits(item.cost_credits)} G
        </span>
        <span className={stock === "sold_out" ? styles.stockOut : styles.stock}>{stockLabel(item.stock)}</span>
      </div>
      <GriidButton
        fullWidth
        variant={gate.ok ? "primary" : "secondary"}
        disabled={!gate.ok}
        onClick={() => onRedeem(item)}
      >
        {stock === "sold_out" ? "Agotado" : gate.ok ? "Canjear" : "Saldo insuficiente"}
      </GriidButton>
    </article>
  );
}

function LedgerList({ rows }: { rows: LedgerRow[] }) {
  if (!rows.length) {
    return (
      <EmptyState
        icon="receipt_long"
        title="Sin movimientos todavía"
        body="Cuando ganes o gastes GRIID, el movimiento real aparecerá aquí."
      />
    );
  }
  return (
    <div className={styles.ledgerList}>
      {rows.map((row) => {
        const direction = ledgerDirection(row.amount);
        const income = direction === "income";
        const neutral = direction === "neutral";
        return (
          <article className={styles.ledgerRow} key={row.id}>
            <span
              className={`${styles.ledgerIcon} ${income ? styles.income : neutral ? "" : styles.expense}`.trim()}
              aria-hidden="true"
            >
              <Icon name={income ? "add" : neutral ? "trending_flat" : "remove"} size={18} />
            </span>
            <div className={styles.ledgerCopy}>
              <strong>{ledgerLabel(row.reason)}</strong>
              <small>{formatDateTime(row.created_at)} · Saldo después: {formatCredits(row.balance_after)} G</small>
            </div>
            <strong className={income ? styles.amountIn : neutral ? "" : styles.amountOut}>
              {income ? "+" : ""}{formatCredits(row.amount)} G
            </strong>
          </article>
        );
      })}
    </div>
  );
}

function RequestList({ history }: { history: HistoryPayload | undefined }) {
  const requests = history?.requests || [];
  if (!requests.length) {
    return <p className={styles.emptyInline}>No hay solicitudes de likes registradas en esta cuenta.</p>;
  }
  return (
    <div className={styles.requestList}>
      {requests.map((request) => (
        <article className={styles.requestRow} key={request.id}>
          <div>
            <strong>Solicitud de likes</strong>
            <small>{request.uid || "UID no disponible"} · {request.amount} likes · {formatDateTime(request.created_at)}</small>
          </div>
          <div className={styles.requestRight}>
            <span className={`${styles.status} ${styles[`status_${request.tone}`] || ""}`.trim()}>
              {request.status_text}
            </span>
            {request.cost != null ? <small>{formatCredits(request.cost)} G</small> : <small>Costo no disponible</small>}
          </div>
        </article>
      ))}
    </div>
  );
}

export function WalletPage() {
  const { user, refresh } = useSession();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const tab = parseTab(params.get("tab"));
  const [updatedAt, setUpdatedAt] = useState<string>("");
  const [claimBusy, setClaimBusy] = useState("");
  const [historyFilter, setHistoryFilter] = useState<LedgerFilter>("all");
  const [redeemTarget, setRedeemTarget] = useState<Reward | null>(null);
  const [redeemKey, setRedeemKey] = useState("");
  const [redeemBusy, setRedeemBusy] = useState(false);
  const [redeemError, setRedeemError] = useState("");
  const [redeemDone, setRedeemDone] = useState("");
  const [adOpen, setAdOpen] = useState(false);
  const [adStage, setAdStage] = useState<AdStage>("idle");
  const [adMessage, setAdMessage] = useState("");
  const [nativeAds] = useState(() => nativeRewardedAdsAvailable());

  const walletQuery = useQuery({ queryKey: ["wallet"], queryFn: api.wallet, enabled: Boolean(user) });
  const missionsQuery = useQuery({ queryKey: ["wallet-missions"], queryFn: api.missions, enabled: Boolean(user) });
  const rewardsQuery = useQuery({ queryKey: ["wallet-rewards"], queryFn: api.rewards, enabled: Boolean(user) });
  const historyQuery = useQuery({ queryKey: ["wallet-history"], queryFn: api.history, enabled: Boolean(user) });

  const wallet = walletQuery.data;
  const balance = wallet?.balance ?? 0;
  const ad = wallet?.ads;
  const adAvailable = adRewardAvailable(ad) && nativeAds;
  const policy = wallet?.policy;
  const snapshot = missionsQuery.data?.snapshot;
  const rewards = rewardsQuery.data;
  const history = historyQuery.data;
  const ledger = history?.ledger || wallet?.ledger || [];

  const setTab = (next: string) => {
    const value = parseTab(next);
    const query = new URLSearchParams(params);
    query.set("tab", value);
    setParams(query, { replace: true });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const refreshAll = useCallback(async () => {
    await Promise.all([
      queryClient.refetchQueries({ queryKey: ["wallet"] }),
      queryClient.refetchQueries({ queryKey: ["wallet-missions"] }),
      queryClient.refetchQueries({ queryKey: ["wallet-rewards"] }),
      queryClient.refetchQueries({ queryKey: ["wallet-history"] })
    ]);
    await refresh();
    setUpdatedAt(new Date().toISOString());
  }, [queryClient, refresh]);

  useEffect(() => {
    if (walletQuery.dataUpdatedAt) setUpdatedAt(new Date(walletQuery.dataUpdatedAt).toISOString());
  }, [walletQuery.dataUpdatedAt]);

  const claimMission = async (mission: Mission) => {
    if (claimBusy || !missionCanClaim(mission)) return;
    setClaimBusy(mission.key);
    try {
      const result = await api.claim(mission.key);
      push(`Misión cobrada: +${result.credits} GRIID.`, "success");
      await refreshAll();
    } catch (error) {
      push(errorMessage(error), "error");
    } finally {
      setClaimBusy("");
    }
  };

  const openRedeem = (item: Reward) => {
    const gate = canRedeem(item, balance);
    if (!gate.ok) {
      push(gate.reason, "error");
      return;
    }
    setRedeemTarget(item);
    setRedeemKey(newIdempotencyKey());
    setRedeemError("");
    setRedeemDone("");
  };

  const closeRedeem = () => {
    if (redeemBusy) return;
    setRedeemTarget(null);
    setRedeemError("");
    setRedeemDone("");
  };

  const confirmRedeem = async () => {
    if (!redeemTarget || redeemBusy) return;
    setRedeemBusy(true);
    setRedeemError("");
    try {
      const result = await api.redeem(redeemTarget.id, redeemKey);
      if (result.item) setRedeemTarget(result.item);
      setRedeemDone(
        result.already_processed
          ? "Ese canje ya había sido procesado. No se cobró dos veces."
          : `Canje confirmado. Saldo actual: ${formatCredits(result.balance)} GRIID.`
      );
      await refreshAll();
      push(result.already_processed ? "Canje ya procesado." : "Recompensa canjeada.", "success");
    } catch (error) {
      setRedeemError(errorMessage(error));
    } finally {
      setRedeemBusy(false);
    }
  };

  const startAd = async () => {
    if (!adAvailable || !ad || !user || ad.remaining_today <= 0 || adStage === "starting" || adStage === "claiming") return;
    const startBalance = balance;
    setAdStage("starting");
    setAdMessage("Cargando anuncio...");
    try {
      const session = await api.rewardedAdSession();
      const result = await showNativeRewardedAd({
        customData: session.token,
        userId: String(user.id)
      });
      if (!result.rewarded) {
        setAdStage("error");
        setAdMessage(result.message);
        return;
      }
      setAdStage("claiming");
      setAdMessage("Anuncio completado. Verificando la recompensa con Google...");
      let creditedBalance = 0;
      for (let attempt = 0; attempt < 20; attempt += 1) {
        if (attempt > 0) await new Promise((resolve) => window.setTimeout(resolve, 1500));
        const next = await api.wallet();
        if (next.balance > startBalance) {
          creditedBalance = next.balance;
          break;
        }
      }
      if (!creditedBalance) {
        setAdStage("error");
        setAdMessage("El anuncio se completó, pero la recompensa aún no aparece. Espera unos segundos y actualiza la billetera.");
        return;
      }
      setAdStage("done");
      setAdMessage(`Recompensa acreditada. Saldo: ${formatCredits(creditedBalance)} GRIID.`);
      await refreshAll();
    } catch (error) {
      setAdStage("error");
      setAdMessage(errorMessage(error));
    }
  };

  const closeAd = () => {
    if (adStage === "starting" || adStage === "claiming") return;
    setAdOpen(false);
    setAdStage("idle");
    setAdMessage("");
  };

  const filteredLedger = useMemo(() => filterLedger(ledger, historyFilter), [ledger, historyFilter]);
  const missionCategories = useMemo(() => {
    if (!snapshot) return [];
    return snapshot.order
      .map((key) => snapshot.categories[key])
      .filter((category): category is MissionCategory => Boolean(category));
  }, [snapshot]);

  if (!user) return null;

  return (
    <GriidAppShell headerVariant="stack" title="GRIID Wallet">
      <div className={styles.page} data-testid="griid-wallet-page">
        <section className={styles.hero} aria-labelledby="wallet-balance-title">
          <div className={styles.heroGlow} aria-hidden="true" />
          <div className={styles.heroTop}>
            <span className={styles.eyebrow}>GRIID WALLET 2.0</span>
            <GriidButton
              size="sm"
              variant="ghost"
              loading={walletQuery.isFetching}
              onClick={() => void refreshAll()}
              icon={<Icon name="refresh" size={17} />}
            >
              Actualizar
            </GriidButton>
          </div>
          <p id="wallet-balance-title" className={styles.balanceLabel}>Saldo disponible</p>
          <div className={styles.balance}>
            {walletQuery.isLoading ? <Skeleton width={170} height={54} /> : <strong>{formatCredits(balance)}</strong>}
            <span>GRIID</span>
          </div>
          <p className={styles.updated}>
            {walletQuery.isFetching ? "Actualizando saldo…" : updatedAt ? `Última actualización: ${formatDateTime(updatedAt)}` : "Saldo pendiente de actualizar"}
          </p>
          <div className={styles.metrics}>
            <Metric label="Ganado" value={`${formatCredits(wallet?.earned_total ?? 0)} G`} />
            <Metric label="Gastado" value={`${formatCredits(wallet?.spent_total ?? 0)} G`} />
            <Metric label="Movimientos" value={formatCredits(wallet?.ledger_count ?? 0)} />
          </div>
          <div className={styles.heroActions}>
            <GriidButton onClick={() => setTab("earn")} icon={<Icon name="add" size={18} />}>Ganar GRIID</GriidButton>
            <GriidButton variant="outline" onClick={() => setTab("rewards")} icon={<Icon name="redeem" size={18} />}>Ver recompensas</GriidButton>
          </div>
          <p className={styles.heroNote}>
            GRIID es una moneda de plataforma. No es dinero real, no se retira y no se convierte en efectivo.
          </p>
        </section>

        <GriidTabs items={TABS} value={tab} onChange={setTab} ariaLabel="Secciones de GRIID Wallet" className={styles.tabs} />

        {walletQuery.isError ? (
          <ErrorState message={errorMessage(walletQuery.error)} onRetry={() => void refreshAll()} />
        ) : null}

        {tab === "overview" ? (
          <section className={styles.section} aria-labelledby="wallet-overview-title">
            <div className={styles.sectionHead}>
              <div>
                <span className={styles.eyebrow}>Tu cuenta</span>
                <h2 id="wallet-overview-title">Resumen</h2>
              </div>
            </div>
            <div className={styles.quickGrid}>
              <button type="button" className={styles.quickCard} onClick={() => setTab("earn")}>
                <span className={styles.quickIcon}><Icon name="play_circle" size={22} /></span>
                <span><strong>Anuncio recompensado</strong><small>{ad ? (adAvailable ? `${formatCredits(ad.reward_credits)} G · ${ad.remaining_today} restantes hoy` : !nativeAds ? "Solo disponible en la app Android" : "No disponible: falta proveedor autorizado") : "Consultando disponibilidad…"}</small></span>
                <Icon name="chevron_right" size={18} />
              </button>
              <button type="button" className={styles.quickCard} onClick={() => setTab("earn")}>
                <span className={styles.quickIcon}><Icon name="flag" size={22} /></span>
                <span><strong>Misiones</strong><small>Diarias, semanales y mensuales</small></span>
                <Icon name="chevron_right" size={18} />
              </button>
              <button type="button" className={styles.quickCard} onClick={() => setTab("rewards")}>
                <span className={styles.quickIcon}><Icon name="redeem" size={22} /></span>
                <span><strong>Catálogo de recompensas</strong><small>{rewards ? `${rewards.items.length} disponibles` : "Consultando catálogo…"}</small></span>
                <Icon name="chevron_right" size={18} />
              </button>
              <button type="button" className={styles.quickCard} onClick={() => setTab("history")}>
                <span className={styles.quickIcon}><Icon name="receipt_long" size={22} /></span>
                <span><strong>Historial real</strong><small>Ingresos, gastos y solicitudes</small></span>
                <Icon name="chevron_right" size={18} />
              </button>
            </div>
            <div className={styles.sectionHead}>
              <div>
                <span className={styles.eyebrow}>Actividad</span>
                <h3>Últimos movimientos</h3>
              </div>
              <button type="button" className={styles.linkButton} onClick={() => setTab("history")}>Ver todo</button>
            </div>
            <LedgerList rows={ledger.slice(0, 6)} />
          </section>
        ) : null}

        {tab === "earn" ? (
          <section className={styles.section} aria-labelledby="wallet-earn-title">
            <div className={styles.sectionHead}>
              <div>
                <span className={styles.eyebrow}>Gana monedas</span>
                <h2 id="wallet-earn-title">Formas reales de ganar GRIID</h2>
              </div>
            </div>

            <article className={styles.adCard}>
              <div className={styles.adCardTop}>
                <span className={styles.adIcon}><Icon name="play_circle" size={24} /></span>
                <div>
                  <span className={styles.eyebrow}>Anuncio recompensado</span>
                  <h3>{ad && adAvailable ? `+${formatCredits(ad.reward_credits)} GRIID` : "No disponible"}</h3>
                </div>
                <GriidBadge tone={adAvailable ? "gold" : "neutral"}>
                  {adAvailable ? "Disponible" : "No disponible"}
                </GriidBadge>
              </div>
              <p>
                {ad?.provider_note || "La recompensa la emite el backend de GRIID. No hay un proveedor externo conectado."}
              </p>
              {ad && !adAvailable ? (
                <p className={styles.warning} role="status">
                  {!nativeAds
                    ? "El anuncio recompensado solo está disponible dentro de la app Android."
                    : "La publicidad recompensada todavía no está disponible. No se emiten tokens ni se acreditan créditos hasta que exista un proveedor real autorizado."}
                </p>
              ) : null}
              <div className={styles.adMeta}>
                <span><Icon name="timer" size={16} /> {ad ? `${ad.min_watch_seconds}s mínimos` : "—"}</span>
                <span><Icon name="today" size={16} /> {ad ? `${ad.remaining_today}/${ad.max_per_day} hoy` : "—"}</span>
              </div>
              <GriidButton
                fullWidth
                onClick={() => { setAdOpen(true); void startAd(); }}
                disabled={!adAvailable || !ad || ad.remaining_today <= 0}
                icon={<Icon name="play_arrow" size={18} />}
              >
                {!ad ? "Cargando anuncio" : !nativeAds ? "Solo en la app Android" : !adAvailable ? "Publicidad no disponible" : ad.remaining_today <= 0 ? "Tope diario alcanzado" : "Ver anuncio"}
              </GriidButton>
            </article>

            {missionsQuery.isLoading ? (
              <div className={styles.loadingStack}><Skeleton height={120} /><Skeleton height={120} /></div>
            ) : missionsQuery.isError ? (
              <ErrorState message={errorMessage(missionsQuery.error)} onRetry={() => void refreshAll()} />
            ) : missionCategories.length ? (
              missionCategories.map((category) => (
                <MissionCategoryCard
                  key={category.key}
                  category={category}
                  claimBusy={claimBusy}
                  onClaim={(mission) => void claimMission(mission)}
                />
              ))
            ) : (
              <EmptyState icon="flag" title="Sin misiones disponibles" body="El backend no devolvió misiones para esta cuenta." />
            )}
          </section>
        ) : null}

        {tab === "rewards" ? (
          <section className={styles.section} aria-labelledby="wallet-rewards-title">
            <div className={styles.sectionHead}>
              <div>
                <span className={styles.eyebrow}>Catálogo real</span>
                <h2 id="wallet-rewards-title">Recompensas</h2>
              </div>
              <span className={styles.balancePill}>{formatCredits(balance)} G disponibles</span>
            </div>
            {rewardsQuery.isLoading ? (
              <div className={styles.rewardGrid}><Skeleton height={260} /><Skeleton height={260} /></div>
            ) : rewardsQuery.isError ? (
              <ErrorState message={errorMessage(rewardsQuery.error)} onRetry={() => void refreshAll()} />
            ) : rewards?.items.length ? (
              <div className={styles.rewardGrid}>
                {rewards.items.map((item) => (
                  <RewardCard key={item.id} item={item} balance={balance} onRedeem={openRedeem} />
                ))}
              </div>
            ) : (
              <EmptyState icon="redeem" title="Catálogo vacío" body="El backend no tiene recompensas activas en este momento." />
            )}

            <div className={styles.sectionHead}>
              <div>
                <span className={styles.eyebrow}>Historial de canjes</span>
                <h3>Canjes recientes</h3>
              </div>
            </div>
            {rewards?.redemptions.length ? (
              <div className={styles.redemptionList}>
                {rewards.redemptions.map((redemption) => {
                  const item = rewards.items.find((entry) => entry.id === redemption.item_id);
                  return (
                    <article className={styles.redemptionRow} key={redemption.id}>
                      <span><Icon name="redeem" size={18} /></span>
                      <div><strong>{item?.name || "Recompensa"}</strong><small>{formatDateTime(redemption.created_at)} · {redemption.status}</small></div>
                      <strong>-{formatCredits(redemption.cost_credits)} G</strong>
                    </article>
                  );
                })}
              </div>
            ) : (
              <p className={styles.emptyInline}>Todavía no has canjeado ninguna recompensa.</p>
            )}
          </section>
        ) : null}

        {tab === "history" ? (
          <section className={styles.section} aria-labelledby="wallet-history-title">
            <div className={styles.sectionHead}>
              <div>
                <span className={styles.eyebrow}>Datos del backend</span>
                <h2 id="wallet-history-title">Historial</h2>
              </div>
              <span className={styles.balancePill}>{formatCredits(balance)} G</span>
            </div>
            <div className={styles.filterBar} role="group" aria-label="Filtrar movimientos">
              {(["all", "income", "expense"] as LedgerFilter[]).map((filter) => (
                <button
                  key={filter}
                  type="button"
                  className={`${styles.filter} ${historyFilter === filter ? styles.filterActive : ""}`.trim()}
                  onClick={() => setHistoryFilter(filter)}
                  aria-pressed={historyFilter === filter}
                >
                  {filter === "all" ? "Todos" : filter === "income" ? "Ingresos" : "Gastos"}
                </button>
              ))}
            </div>
            {historyQuery.isError ? (
              <p className={styles.warning}>No se pudieron cargar las solicitudes; los movimientos del monedero siguen abajo.</p>
            ) : null}
            <LedgerList rows={filteredLedger} />
            <div className={styles.sectionHead}>
              <div>
                <span className={styles.eyebrow}>Solicitudes de likes</span>
                <h3>Actividad de la cuenta</h3>
              </div>
            </div>
            <RequestList history={history} />
          </section>
        ) : null}

        {tab === "info" ? (
          <section className={styles.section} aria-labelledby="wallet-info-title">
            <div className={styles.sectionHead}>
              <div>
                <span className={styles.eyebrow}>Cómo funciona</span>
                <h2 id="wallet-info-title">Sobre GRIID</h2>
              </div>
            </div>
            <div className={styles.infoGrid}>
              <article>
                <h3>Qué es</h3>
                <p>GRIID es la moneda de la plataforma. Sirve para usar servicios y desbloquear recompensas dentro de GRIID. No es dinero real, no se puede retirar y no se convierte en efectivo.</p>
              </article>
              <article>
                <h3>Cómo ganarla</h3>
                <p>Anuncios recompensados, misiones diarias, semanales y mensuales, y las recompensas que el backend tenga activas. Las cifras de esta pantalla salen de la API.</p>
              </article>
              <article>
                <h3>En qué se gasta</h3>
                <p>En el catálogo de recompensas y en las solicitudes de likes, cuyo precio y límites fija el servidor. El saldo nunca se envía desde el cliente.</p>
              </article>
              <article>
                <h3>Límites</h3>
                <p>Los anuncios tienen tope diario y el envío de likes tiene coste, cooldown y tope. La economía se valida en el backend con idempotencia y transacciones.</p>
              </article>
            </div>
            {policy ? (
              <div className={styles.policyBox}>
                <Metric label="Coste de solicitud" value={`${formatCredits(policy.send_cost_credits)} G`} />
                <Metric label="Likes por solicitud" value={formatCredits(policy.send_likes)} />
                <Metric label="Tope de anuncios/día" value={formatCredits(policy.ad_max_per_day)} />
                <Metric label="Bono de bienvenida" value={`${formatCredits(policy.welcome_bonus_credits)} G`} />
              </div>
            ) : null}
          </section>
        ) : null}

        <GriidModal
          open={Boolean(redeemTarget)}
          onClose={closeRedeem}
          title={redeemTarget ? `Canjear ${redeemTarget.name}` : "Canjear recompensa"}
          footer={
            <>
              <GriidButton variant="secondary" onClick={closeRedeem} disabled={redeemBusy}>Cerrar</GriidButton>
              {redeemTarget && !redeemDone ? (
                <GriidButton loading={redeemBusy} onClick={() => void confirmRedeem()} disabled={redeemBusy}>
                  Confirmar canje
                </GriidButton>
              ) : null}
            </>
          }
        >
          {redeemTarget ? (
            <div className={styles.modalCopy}>
              <p>{redeemTarget.description || "Recompensa del catálogo GRIID."}</p>
              <div className={styles.confirmLine}><span>Coste</span><strong>{formatCredits(redeemTarget.cost_credits)} GRIID</strong></div>
              <div className={styles.confirmLine}><span>Saldo actual</span><strong>{formatCredits(balance)} GRIID</strong></div>
              <div className={styles.confirmLine}><span>Disponibilidad</span><strong>{stockLabel(redeemTarget.stock)}</strong></div>
              {redeemError ? <p className={styles.modalError} role="alert">{redeemError}</p> : null}
              {redeemDone ? <p className={styles.modalSuccess} role="status">{redeemDone}</p> : null}
              <p className={styles.modalNote}>El servidor comprueba saldo, stock e idempotencia. No se cobra dos veces si reintentas.</p>
            </div>
          ) : null}
        </GriidModal>

        <GriidModal
          open={adOpen}
          onClose={closeAd}
          title="Anuncio recompensado"
          footer={
            <>
              <GriidButton variant="secondary" onClick={closeAd} disabled={adStage === "starting" || adStage === "claiming"}>Cerrar</GriidButton>
              {adStage === "idle" || adStage === "error" ? (
                <GriidButton onClick={() => void startAd()} disabled={!adAvailable || !ad || ad.remaining_today <= 0}>Reintentar</GriidButton>
              ) : null}
            </>
          }
        >
          <div className={styles.adModal}>
            <div className={styles.adPlayer} aria-live="polite">
              <Icon name="play_circle" size={34} />
              <span>{adStage === "starting" ? "Cargando…" : adStage === "claiming" ? "Verificando…" : adStage === "done" ? "Listo" : adStage === "error" ? "No completado" : "Anuncio recompensado"}</span>
            </div>
            <p>{ad?.provider_note || "La recompensa la emite el backend de GRIID; no hay un proveedor externo conectado."}</p>
            {adMessage ? <p className={adStage === "error" ? styles.modalError : styles.modalSuccess} role="status">{adMessage}</p> : null}
            {adStage === "starting" ? <p className={styles.modalNote}>Se abrirá el anuncio de AdMob. No cierres la app.</p> : null}
            {adStage === "claiming" ? <p className={styles.modalNote}>Google debe confirmar el anuncio mediante el callback firmado. Esto puede tardar unos segundos.</p> : null}
            {adStage === "done" ? <p className={styles.modalNote}>Saldo actualizado desde el backend.</p> : null}
          </div>
        </GriidModal>
      </div>
    </GriidAppShell>
  );
}
