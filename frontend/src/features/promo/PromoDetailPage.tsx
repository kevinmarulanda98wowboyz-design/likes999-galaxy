import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type PromoParticipation } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import {
  budgetBreakdown,
  campaignStatusLabel,
  canJoin,
  formatCredits,
  newIdempotencyKey,
  participationStatusLabel,
  participationTone,
  progressPercent
} from "./promoMath";
import { GriidAppShell } from "../../design-system";
import styles from "./Promo.module.css";

function errorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message;
}

function StatusBadge({ status }: { status: string }) {
  const tone = participationTone(status);
  const cls =
    tone === "ok" ? styles.badgeOk : tone === "warn" ? styles.badgeWarn : tone === "bad" ? styles.badgeBad : "";
  return <span className={`${styles.badge} ${cls}`.trim()}>{participationStatusLabel(status)}</span>;
}

function PromoDetailContent() {
  const params = useParams();
  const id = Number(params.id);
  const { user } = useSession();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const [evidence, setEvidence] = useState("");
  const [evidenceRef, setEvidenceRef] = useState("");

  const detailQuery = useQuery({
    queryKey: ["promo", "detail", id],
    queryFn: () => api.promoCampaign(id),
    enabled: Number.isFinite(id) && id > 0
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["promo"] });
  };

  const join = useMutation({
    mutationFn: () => api.promoJoin(id, newIdempotencyKey("join")),
    onSuccess: () => {
      push("Participación asignada. Completa la actividad y envía la evidencia.", "success");
      refresh();
    },
    onError: (err) => push(errorMessage(err), "error")
  });

  const submit = useMutation({
    mutationFn: (participationId: number) =>
      api.promoSubmit(participationId, {
        evidence_text: evidence,
        evidence_ref: evidenceRef
      }),
    onSuccess: () => {
      push("Evidencia enviada. Queda pendiente de verificación por el creador.", "success");
      setEvidence("");
      setEvidenceRef("");
      refresh();
    },
    onError: (err) => push(errorMessage(err), "error")
  });

  const verify = useMutation({
    mutationFn: (participationId: number) => api.promoVerify(participationId),
    onSuccess: (data) => {
      push(`Verificado: ${formatCredits(data.paid_credits)} créditos pagados al participante.`, "success");
      refresh();
    },
    onError: (err) => push(errorMessage(err), "error")
  });

  const reject = useMutation({
    mutationFn: (participationId: number) => api.promoReject(participationId, "actividad_no_cumplida"),
    onSuccess: () => {
      push("Participación rechazada. No se ha pagado nada.", "info");
      refresh();
    },
    onError: (err) => push(errorMessage(err), "error")
  });

  const pause = useMutation({
    mutationFn: () => api.promoPause(id),
    onSuccess: () => refresh(),
    onError: (err) => push(errorMessage(err), "error")
  });
  const resume = useMutation({
    mutationFn: () => api.promoResume(id),
    onSuccess: () => refresh(),
    onError: (err) => push(errorMessage(err), "error")
  });
  const cancel = useMutation({
    mutationFn: () => api.promoCancel(id),
    onSuccess: () => {
      push("Campaña cancelada. Lo no gastado volvió al saldo del creador.", "success");
      refresh();
    },
    onError: (err) => push(errorMessage(err), "error")
  });

  if (detailQuery.isLoading) {
    return <div className={styles.page}><div className={styles.empty}>Cargando campaña…</div></div>;
  }
  if (detailQuery.isError || !detailQuery.data) {
    return (
      <div className={styles.page}>
        <div className={styles.error}>{errorMessage(detailQuery.error)}</div>
        <Link className={styles.buttonGhost} to="/promociones">Volver a promociones</Link>
      </div>
    );
  }

  const campaign = detailQuery.data;
  const money = budgetBreakdown(campaign);
  const metrics = campaign.metrics;
  const my = campaign.my_participation;
  const joinState = canJoin({
    status: campaign.status,
    is_owner: campaign.is_owner,
    has_participation: Boolean(my)
  });

  return (
    <div className={styles.page}>
      <header className={styles.hero}>
        <span className={styles.eyebrow}>Campaña #{campaign.id}</span>
        <h1>{campaign.title}</h1>
        <p>{campaign.activity_info?.description || "Actividad verificable de GRIID."}</p>
        <div className={styles.balanceRow}>
          <div className={styles.balanceChip}>
            <span>Estado</span>
            <strong>{campaignStatusLabel(campaign.status)}</strong>
          </div>
          <div className={styles.balanceChip}>
            <span>Recompensa</span>
            <strong>{formatCredits(campaign.reward_credits)} créditos</strong>
          </div>
          <div className={styles.balanceChip}>
            <span>Participantes</span>
            <strong>
              {metrics.participants}
              {campaign.max_participants ? ` / ${campaign.max_participants}` : ""}
            </strong>
          </div>
        </div>
      </header>

      <section className={styles.metrics} aria-label="Presupuesto y resultados">
        <div className={styles.metric}>
          <span>Presupuesto</span>
          <strong>{formatCredits(money.budget_credits)}</strong>
        </div>
        <div className={styles.metric}>
          <span>Reservado (escrow)</span>
          <strong>{formatCredits(money.reserved_credits)}</strong>
        </div>
        <div className={styles.metric}>
          <span>Gastado</span>
          <strong>{formatCredits(money.spent_credits)}</strong>
        </div>
        <div className={styles.metric}>
          <span>Devuelto</span>
          <strong>{formatCredits(money.refunded_credits)}</strong>
        </div>
        <div className={styles.metric}>
          <span>Verificadas</span>
          <strong>{metrics.verified}</strong>
        </div>
        <div className={styles.metric}>
          <span>Pagado</span>
          <strong>{formatCredits(metrics.paid_credits)}</strong>
        </div>
      </section>

      <div className={styles.progress} aria-hidden="true">
        <span style={{ width: `${progressPercent(metrics.paid_credits, money.budget_credits)}%` }} />
      </div>

      {campaign.is_owner ? (
        <div className={styles.actions}>
          {campaign.status === "draft" ? (
            <Link className={styles.button} to="/promociones">Publica desde «Mis campañas»</Link>
          ) : null}
          {campaign.status === "active" ? (
            <button className={styles.buttonGhost} type="button" onClick={() => pause.mutate()}>
              Pausar
            </button>
          ) : null}
          {campaign.status === "paused" ? (
            <button className={styles.buttonGhost} type="button" onClick={() => resume.mutate()}>
              Reanudar
            </button>
          ) : null}
          {["draft", "active", "paused"].includes(campaign.status) ? (
            <button className={styles.buttonDanger} type="button" onClick={() => cancel.mutate()}>
              Cancelar y devolver lo no gastado
            </button>
          ) : null}
        </div>
      ) : null}

      {!campaign.is_owner ? (
        <section className={styles.section} aria-label="Mi participación">
          {!user ? (
            <div className={styles.empty}>
              <Link to="/entrar">Inicia sesión</Link> para participar.
            </div>
          ) : my ? (
            <div className={styles.card}>
              <div className={styles.cardHead}>
                <h3>Tu participación</h3>
                <StatusBadge status={my.status} />
              </div>
              {my.status === "assigned" ? (
                <form
                  className={styles.form}
                  onSubmit={(event) => {
                    event.preventDefault();
                    submit.mutate(my.id);
                  }}
                >
                  <div className={styles.field}>
                    <label htmlFor="promo-evidence">Evidencia</label>
                    <textarea
                      id="promo-evidence"
                      value={evidence}
                      minLength={8}
                      maxLength={500}
                      onChange={(event) => setEvidence(event.target.value)}
                      placeholder="Describe lo que hiciste. El creador lo comprobará contra la base de GRIID."
                      required
                    />
                  </div>
                  <div className={styles.field}>
                    <label htmlFor="promo-evidence-ref">Referencia (opcional)</label>
                    <input
                      id="promo-evidence-ref"
                      value={evidenceRef}
                      maxLength={255}
                      onChange={(event) => setEvidenceRef(event.target.value)}
                    />
                  </div>
                  <div className={styles.actions}>
                    <button className={styles.button} type="submit" disabled={submit.isPending}>
                      {submit.isPending ? "Enviando…" : "Enviar evidencia"}
                    </button>
                  </div>
                </form>
              ) : (
                <div className={styles.note}>
                  <span>
                    {my.status === "completed"
                      ? "Tu evidencia está enviada y pendiente de verificación. Todavía no se ha pagado nada."
                      : my.status === "verified"
                        ? `Verificada: se te pagaron ${formatCredits(my.reward_credits)} créditos.`
                        : "Participación rechazada. No se paga ninguna recompensa."}
                  </span>
                </div>
              )}
            </div>
          ) : (
            <div className={styles.card}>
              <p>
                Al participar se te asigna la actividad. La recompensa se paga solo si el
                creador verifica que la acción consta en GRIID.
              </p>
              <div className={styles.actions}>
                <button
                  className={styles.button}
                  type="button"
                  disabled={!joinState.ok || join.isPending}
                  onClick={() => join.mutate()}
                >
                  {join.isPending ? "Asignando…" : "Participar"}
                </button>
                {!joinState.ok ? <small>{joinState.reason}</small> : null}
              </div>
            </div>
          )}
        </section>
      ) : null}

      {campaign.is_owner ? (
        <section className={styles.section} aria-label="Participantes">
          <h3>Participantes</h3>
          {(campaign.participants || []).length === 0 ? (
            <div className={styles.empty}>Aún no hay participaciones.</div>
          ) : (
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Cuenta</th>
                  <th>Estado</th>
                  <th>Evidencia</th>
                  <th>Acciones</th>
                </tr>
              </thead>
              <tbody>
                {(campaign.participants || []).map((row: PromoParticipation) => (
                  <tr key={row.id}>
                    <td>#{row.user_id}</td>
                    <td><StatusBadge status={row.status} /></td>
                    <td className={styles.evidence}>{row.evidence_text || "—"}</td>
                    <td>
                      {row.status === "completed" ? (
                        <div className={styles.actions}>
                          <button
                            className={styles.button}
                            type="button"
                            disabled={verify.isPending}
                            onClick={() => verify.mutate(row.id)}
                          >
                            Verificar
                          </button>
                          <button
                            className={styles.buttonDanger}
                            type="button"
                            disabled={reject.isPending}
                            onClick={() => reject.mutate(row.id)}
                          >
                            Rechazar
                          </button>
                        </div>
                      ) : (
                        <small>{row.decision_reason || "—"}</small>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      ) : null}

      <div className={`${styles.note} ${styles.warning}`}>
        <span>
          <strong>Nada se marca como entregado sin verificación.</strong> Una evidencia enviada
          queda «En verificación»; solo la comprobación real de la actividad paga créditos.
          Los likes de Free Fire siguen desactivados.
        </span>
      </div>

      <Link className={styles.buttonGhost} to="/promociones">Volver a promociones</Link>
    </div>
  );
}

export function PromoDetailPage() {
  return (
    <GriidAppShell active="vip" headerVariant="hub">
      <PromoDetailContent />
    </GriidAppShell>
  );
}
