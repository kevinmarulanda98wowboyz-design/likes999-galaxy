import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type PromoActivity, type PromoCampaign } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import {
  campaignStatusLabel,
  formatCredits,
  newIdempotencyKey,
  progressPercent
} from "./promoMath";
import { GriidAppShell } from "../../design-system";
import styles from "./Promo.module.css";

type Tab = "discover" | "mine" | "create";

function errorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message;
}

function CampaignCard({ campaign }: { campaign: PromoCampaign }) {
  const paid = campaign.metrics?.paid_credits || 0;
  const pct = progressPercent(paid, campaign.budget_credits);
  return (
    <article className={styles.card}>
      <div className={styles.cardHead}>
        <h3>{campaign.title}</h3>
        <span className={styles.badge}>{campaignStatusLabel(campaign.status)}</span>
      </div>
      <div className={styles.cardMeta}>
        <span>
          Recompensa <strong>{formatCredits(campaign.reward_credits)}</strong> créditos
        </span>
        <span>
          Participantes <strong>{campaign.metrics?.participants ?? 0}</strong>
          {campaign.max_participants ? ` / ${campaign.max_participants}` : ""}
        </span>
        <span>
          Verificadas <strong>{campaign.metrics?.verified ?? 0}</strong>
        </span>
      </div>
      <div className={styles.progress} aria-hidden="true">
        <span style={{ width: `${pct}%` }} />
      </div>
      <div className={styles.cardMeta}>
        <span>
          Gastado <strong>{formatCredits(campaign.spent_credits)}</strong> de{" "}
          {formatCredits(campaign.budget_credits)}
        </span>
      </div>
      <div className={styles.actions}>
        <Link className={styles.button} to={`/promociones/${campaign.id}`}>
          Ver campaña
        </Link>
      </div>
    </article>
  );
}

function CreateForm({ activities }: { activities: PromoActivity[] }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user } = useSession();
  const [activity, setActivity] = useState(
    activities.find((item) => item.available)?.key || ""
  );
  const [title, setTitle] = useState("");
  const [budget, setBudget] = useState("100");
  const [reward, setReward] = useState("25");
  const [cupo, setCupo] = useState("0");
  const [postId, setPostId] = useState("");
  const [error, setError] = useState("");

  const selected = activities.find((item) => item.key === activity);
  const balance = Number(user?.credits_balance || 0);

  const create = useMutation({
    mutationFn: () =>
      api.promoCreate({
        activity,
        title,
        budget_credits: Number(budget),
        reward_credits: Number(reward),
        max_participants: Number(cupo || 0),
        target_post_id: postId ? Number(postId) : null,
        idempotency_key: newIdempotencyKey("campaign")
      }),
    onSuccess: (data) => {
      void queryClient.invalidateQueries({ queryKey: ["promo"] });
      navigate(`/promociones/${data.id}`);
    },
    onError: (err) => setError(errorMessage(err))
  });

  const available = activities.filter((item) => item.available);
  const blocked = activities.filter((item) => !item.available);

  return (
    <form
      className={styles.form}
      onSubmit={(event) => {
        event.preventDefault();
        setError("");
        create.mutate();
      }}
    >
      <div className={styles.field}>
        <label htmlFor="promo-activity">Actividad a verificar</label>
        <select
          id="promo-activity"
          value={activity}
          onChange={(event) => setActivity(event.target.value)}
        >
          {available.map((item) => (
            <option key={item.key} value={item.key}>
              {item.label}
            </option>
          ))}
        </select>
        {selected ? <small>{selected.description}</small> : null}
      </div>

      <div className={styles.field}>
        <label htmlFor="promo-title">Título de la campaña</label>
        <input
          id="promo-title"
          value={title}
          maxLength={120}
          onChange={(event) => setTitle(event.target.value)}
          placeholder="Ej: Comenta mi publicación y gana créditos"
          required
        />
      </div>

      <div className={styles.row}>
        <div className={styles.field}>
          <label htmlFor="promo-budget">Presupuesto (créditos)</label>
          <input
            id="promo-budget"
            type="number"
            min={1}
            value={budget}
            onChange={(event) => setBudget(event.target.value)}
            required
          />
          <small>Tu saldo actual: {formatCredits(balance)} créditos. Se aparta en escrow al publicar.</small>
        </div>
        <div className={styles.field}>
          <label htmlFor="promo-reward">Recompensa por participante</label>
          <input
            id="promo-reward"
            type="number"
            min={1}
            value={reward}
            onChange={(event) => setReward(event.target.value)}
            required
          />
        </div>
        <div className={styles.field}>
          <label htmlFor="promo-cap">Cupo de participantes (0 = sin cupo)</label>
          <input
            id="promo-cap"
            type="number"
            min={0}
            value={cupo}
            onChange={(event) => setCupo(event.target.value)}
          />
        </div>
      </div>

      {selected?.needs_target_post ? (
        <div className={styles.field}>
          <label htmlFor="promo-post">ID de tu publicación objetivo</label>
          <input
            id="promo-post"
            type="number"
            min={1}
            value={postId}
            onChange={(event) => setPostId(event.target.value)}
            placeholder="Solo publicaciones propias"
            required
          />
        </div>
      ) : null}

      {error ? <div className={styles.error}>{error}</div> : null}

      <div className={styles.actions}>
        <button className={styles.button} type="submit" disabled={create.isPending || !activity}>
          {create.isPending ? "Creando…" : "Crear campaña"}
        </button>
      </div>

      <div className={`${styles.note} ${styles.warning}`}>
        <span>
          <strong>Likes de Free Fire no están disponibles.</strong> No existe una operación
          legítima y verificable, así que no se ofrecen ni se cobran. Estas campañas pagan
          créditos por acciones que GRIID puede comprobar en su propia base de datos.
        </span>
      </div>

      {blocked.length ? (
        <div className={styles.note}>
          <span>
            <strong>{blocked[0].label}.</strong> {blocked[0].blocked_reasons.join(" ")}
          </span>
        </div>
      ) : null}
    </form>
  );
}

function PromoPageContent() {
  const { user } = useSession();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<Tab>("discover");

  const campaignsQuery = useQuery({
    queryKey: ["promo", "campaigns"],
    queryFn: () => api.promoCampaigns()
  });
  const dashboardQuery = useQuery({
    queryKey: ["promo", "me"],
    queryFn: () => api.promoMe(),
    enabled: Boolean(user)
  });

  const activities = dashboardQuery.data?.activities || [];
  const mine = useMemo(() => dashboardQuery.data?.campaigns || [], [dashboardQuery.data]);

  const publish = useMutation({
    mutationFn: (id: number) => api.promoPublish(id),
    onSuccess: () => {
      push("Campaña publicada. El presupuesto quedó apartado en escrow.", "success");
      void queryClient.invalidateQueries({ queryKey: ["promo"] });
    },
    onError: (err) => push(errorMessage(err), "error")
  });
  const cancel = useMutation({
    mutationFn: (id: number) => api.promoCancel(id),
    onSuccess: () => {
      push("Campaña cancelada. Lo no gastado volvió a tu saldo.", "success");
      void queryClient.invalidateQueries({ queryKey: ["promo"] });
    },
    onError: (err) => push(errorMessage(err), "error")
  });

  return (
    <div className={styles.page}>
      <header className={styles.hero}>
        <span className={styles.eyebrow}>Potenciar cuenta</span>
        <h1>Motor GRIID de Promoción</h1>
        <p>
          Publica campañas con presupuesto real y paga a quienes completen una acción que
          GRIID puede verificar. El dinero sale de tu saldo, se aparta en escrow y solo se
          liquida cuando la actividad consta en la base de datos.
        </p>
        <div className={styles.balanceRow}>
          <div className={styles.balanceChip}>
            <span>Tu saldo</span>
            <strong>{user ? `${formatCredits(user.credits_balance || 0)} créditos` : "Inicia sesión"}</strong>
          </div>
          <div className={styles.balanceChip}>
            <span>Campañas activas</span>
            <strong>{campaignsQuery.data?.items.length ?? 0}</strong>
          </div>
          <div className={styles.balanceChip}>
            <span>Límite diario</span>
            <strong>{dashboardQuery.data ? `${dashboardQuery.data.daily_limit} participaciones` : "—"}</strong>
          </div>
        </div>
      </header>

      <div className={styles.tabs} role="tablist" aria-label="Secciones de promociones">
        {([
          ["discover", "Descubrir"],
          ["mine", "Mis campañas"],
          ["create", "Crear"]
        ] as Array<[Tab, string]>).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={styles.tab}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "discover" ? (
        <section className={styles.section} aria-label="Campañas disponibles">
          {campaignsQuery.isLoading ? (
            <div className={styles.empty}>Cargando campañas…</div>
          ) : campaignsQuery.isError ? (
            <div className={styles.error}>{errorMessage(campaignsQuery.error)}</div>
          ) : campaignsQuery.data?.items.length ? (
            <div className={styles.grid}>
              {campaignsQuery.data.items.map((campaign) => (
                <CampaignCard key={campaign.id} campaign={campaign} />
              ))}
            </div>
          ) : (
            <div className={styles.empty}>
              No hay campañas abiertas ahora mismo. Cuando alguien publique una, aparecerá aquí.
            </div>
          )}
        </section>
      ) : null}

      {tab === "mine" ? (
        <section className={styles.section} aria-label="Mis campañas">
          {!user ? (
            <div className={styles.empty}>
              <Link to="/entrar">Inicia sesión</Link> para gestionar tus campañas.
            </div>
          ) : dashboardQuery.isLoading ? (
            <div className={styles.empty}>Cargando tu panel…</div>
          ) : (
            <>
              <div className={styles.grid}>
                {mine.map((campaign) => (
                  <article key={campaign.id} className={styles.card}>
                    <div className={styles.cardHead}>
                      <h3>{campaign.title}</h3>
                      <span className={styles.badge}>{campaignStatusLabel(campaign.status)}</span>
                    </div>
                    <div className={styles.cardMeta}>
                      <span>
                        Presupuesto <strong>{formatCredits(campaign.budget_credits)}</strong>
                      </span>
                      <span>
                        Reservado <strong>{formatCredits(campaign.reserved_credits)}</strong>
                      </span>
                      <span>
                        Gastado <strong>{formatCredits(campaign.spent_credits)}</strong>
                      </span>
                      <span>
                        Verificadas <strong>{campaign.metrics?.verified ?? 0}</strong>
                      </span>
                    </div>
                    <div className={styles.actions}>
                      <Link className={styles.buttonGhost} to={`/promociones/${campaign.id}`}>
                        Abrir
                      </Link>
                      {campaign.status === "draft" ? (
                        <button
                          className={styles.button}
                          type="button"
                          disabled={publish.isPending}
                          onClick={() => publish.mutate(campaign.id)}
                        >
                          Publicar
                        </button>
                      ) : null}
                      {["draft", "active", "paused"].includes(campaign.status) ? (
                        <button
                          className={styles.buttonDanger}
                          type="button"
                          disabled={cancel.isPending}
                          onClick={() => cancel.mutate(campaign.id)}
                        >
                          Cancelar
                        </button>
                      ) : null}
                    </div>
                  </article>
                ))}
              </div>
              {mine.length === 0 ? (
                <div className={styles.empty}>Todavía no has creado campañas.</div>
              ) : null}

              <h3>Mis participaciones</h3>
              {(dashboardQuery.data?.participations || []).length === 0 ? (
                <div className={styles.empty}>Aún no participas en ninguna campaña.</div>
              ) : (
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>Campaña</th>
                      <th>Estado</th>
                      <th>Recompensa</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {(dashboardQuery.data?.participations || []).map((row) => (
                      <tr key={row.id}>
                        <td>{row.campaign_title || `Campaña #${row.campaign_id}`}</td>
                        <td>{row.status}</td>
                        <td>{formatCredits(row.reward_credits)}</td>
                        <td>
                          <Link className={styles.buttonGhost} to={`/promociones/${row.campaign_id}`}>
                            Ver
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          )}
        </section>
      ) : null}

      {tab === "create" ? (
        <section className={styles.section} aria-label="Crear campaña">
          {!user ? (
            <div className={styles.empty}>
              <Link to="/entrar">Inicia sesión</Link> para crear una campaña.
            </div>
          ) : activities.length === 0 ? (
            <div className={styles.empty}>Cargando actividades disponibles…</div>
          ) : (
            <CreateForm activities={activities} />
          )}
        </section>
      ) : null}
    </div>
  );
}

export function PromoPage() {
  return (
    <GriidAppShell active="vip" headerVariant="hub">
      <PromoPageContent />
    </GriidAppShell>
  );
}
