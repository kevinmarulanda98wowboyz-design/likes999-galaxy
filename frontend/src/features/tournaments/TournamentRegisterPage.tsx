import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { useToast } from "../../lib/toast";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidBadge, GriidButton, GriidInput, GriidSkeleton } from "../../design-system";
import {
  TournamentStatus,
  modeLabel,
  remainingSlots,
  startsAtLabel,
  tournamentError,
  tournamentPath,
  useTournamentLookup
} from "./tournamentShared";
import styles from "./Tournaments.module.css";

export function TournamentRegisterPage() {
  const { slug } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { push } = useToast();
  const { query, tournament } = useTournamentLookup(slug);
  const [teamName, setTeamName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState("");

  const error = query.error ? tournamentError(query.error, "No se pudo cargar el torneo.") : "";
  const full = Boolean(tournament && tournament.participants >= tournament.max_participants);
  const closed = Boolean(tournament && tournament.status !== "open");

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!tournament || submitting) return;
    const name = teamName.trim();
    if (name.length < 2) {
      setFormError("Escribe el nombre de tu escuadra (mínimo 2 caracteres).");
      return;
    }
    setFormError("");
    setSubmitting(true);
    try {
      await api.registerTournament(tournament.id, name);
      await queryClient.invalidateQueries({ queryKey: ["tournaments"] });
      push("Inscripción confirmada.", "success");
      navigate(tournamentPath(tournament));
    } catch (reason) {
      setFormError(tournamentError(reason, "No se pudo completar la inscripción."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <GriidAppShell active="explorar" headerVariant="hub">
      <div className={styles.page} data-testid="tournament-register-page">
        <div className={styles.topbar}>
          <Link to={tournament ? tournamentPath(tournament) : "/torneos"} className={styles.back} aria-label="Volver al torneo">
            <Icon name="arrow_back" size={20} />
          </Link>
          <div className={styles.topbarTitle}>
            <strong>Inscripción</strong>
            <small>{tournament?.name || "Torneo GRIID"}</small>
          </div>
          <GriidBadge tone="gold">Paso único</GriidBadge>
        </div>

        {query.isLoading ? (
          <div className={styles.loading} aria-busy="true">
            <GriidSkeleton width="100%" height={160} />
            <GriidSkeleton width="100%" height={110} />
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void query.refetch()} />
        ) : !tournament ? (
          <EmptyState icon="search_off" title="Torneo no encontrado" body="No está publicado o el enlace ya no es válido." />
        ) : tournament.registered ? (
          <EmptyState
            icon="check_circle"
            title="Ya estás inscrito"
            body="Tu cuenta ya tiene una inscripción activa en este torneo."
            action={<Link to={tournamentPath(tournament)} className={styles.inlineLink}>Volver al torneo</Link>}
          />
        ) : closed || full ? (
          <EmptyState
            icon="lock"
            title={full ? "Cupos completos" : "Inscripciones cerradas"}
            body={full ? "El torneo alcanzó su capacidad máxima." : "Este torneo ya no acepta nuevas inscripciones."}
            action={<Link to={tournamentPath(tournament)} className={styles.inlineLink}>Volver al torneo</Link>}
          />
        ) : (
          <>
            <section className={styles.registerSummary}>
              <span className={styles.registerIcon}><Icon name="emoji_events" size={28} filled /></span>
              <div className={styles.registerCopy}>
                <span className={styles.registerKicker}>Registro de escuadra</span>
                <h1>{tournament.name}</h1>
                <p>{modeLabel(tournament.mode)} · {startsAtLabel(tournament)}</p>
              </div>
              <TournamentStatus tournament={tournament} />
            </section>

            <div className={styles.capacity}>
              <div className={styles.capacityHead}>
                <span><Icon name="groups" size={17} /> Cupos disponibles</span>
                <strong>{remainingSlots(tournament)} libres</strong>
              </div>
              <span className={styles.progressTrack}><span className={styles.progressFill} style={{ width: `${Math.min(100, Math.round((tournament.participants / Math.max(1, tournament.max_participants)) * 100))}%` }} /></span>
            </div>

            <form className={styles.form} onSubmit={(event) => void submit(event)}>
              <div className={styles.formSection}>
                <h2>Datos de inscripción</h2>
                <GriidInput
                  label="Nombre de tu escuadra"
                  value={teamName}
                  onChange={(event) => { setTeamName(event.target.value); if (formError) setFormError(""); }}
                  placeholder="Ej. Los Reyes de Pochinok"
                  maxLength={60}
                  autoFocus
                  hint="Se guarda junto a tu cuenta. El backend permite una inscripción por cuenta."
                  error={formError}
                />
              </div>
              <div className={styles.blockedNote}>
                <Icon name="info" size={18} />
                <span>El backend actual no expone roster 4v4, UIDs, salas ni credenciales. Esta pantalla solo registra tu cuenta y el nombre de escuadra.</span>
              </div>
              <div className={styles.formActions}>
                <GriidButton type="submit" loading={submitting} disabled={teamName.trim().length < 2} icon={<Icon name="sports_esports" size={18} />}>Confirmar inscripción</GriidButton>
                <Link to={tournamentPath(tournament)} className={styles.inlineLink}>Cancelar</Link>
              </div>
            </form>
          </>
        )}
      </div>
    </GriidAppShell>
  );
}
