import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { api, formatDate } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidBadge, GriidButton, GriidSkeleton, GriidTabs } from "../../design-system";
import {
  FEATURED_ART,
  TournamentStatus,
  capacityPercent,
  modeLabel,
  remainingSlots,
  tournamentError,
  tournamentPath,
  tournamentRegisterPath,
  useTournamentLookup
} from "./tournamentShared";
import styles from "./Tournaments.module.css";

type DetailTab = "info" | "registration" | "participants";

function useCountdown(startsAt?: string | null) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  if (!startsAt) return null;
  const diff = new Date(startsAt).getTime() - now;
  if (Number.isNaN(diff) || diff <= 0) return null;
  return {
    days: Math.floor(diff / 86_400_000),
    hours: Math.floor((diff % 86_400_000) / 3_600_000),
    minutes: Math.floor((diff % 3_600_000) / 60_000),
    seconds: Math.floor((diff % 60_000) / 1000)
  };
}

function Countdown({ startsAt }: { startsAt?: string | null }) {
  const left = useCountdown(startsAt);
  if (!left) return null;
  return (
    <div className={styles.countdown} aria-label="Tiempo restante para el inicio">
      <span><strong>{String(left.days).padStart(2, "0")}</strong><small>Días</small></span>
      <span><strong>{String(left.hours).padStart(2, "0")}</strong><small>Horas</small></span>
      <span><strong>{String(left.minutes).padStart(2, "0")}</strong><small>Min</small></span>
      <span><strong>{String(left.seconds).padStart(2, "0")}</strong><small>Seg</small></span>
    </div>
  );
}

export function TournamentDetailPage() {
  const { slug } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user } = useSession();
  const { push } = useToast();
  const { query, tournament } = useTournamentLookup(slug);
  const [tab, setTab] = useState<DetailTab>("info");
  const [cancelling, setCancelling] = useState(false);

  const percent = useMemo(() => (tournament ? capacityPercent(tournament) : 0), [tournament]);
  const error = query.error ? tournamentError(query.error, "No se pudo cargar el torneo.") : "";
  const full = Boolean(tournament && tournament.participants >= tournament.max_participants);
  const canRegister = Boolean(tournament && tournament.status === "open" && !full && !tournament.registered);
  const next = encodeURIComponent(tournamentPath(tournament ?? { id: 0, slug: slug ?? "" }));

  const share = async () => {
    if (!tournament) return;
    const url = `${window.location.origin}${tournamentPath(tournament)}`;
    try {
      if (navigator.share) await navigator.share({ title: tournament.name, text: tournament.description || "Torneo de GRIID", url });
      else {
        await navigator.clipboard.writeText(url);
        push("Enlace copiado.", "success");
      }
    } catch {
      push("No se pudo compartir el enlace.", "error");
    }
  };

  const cancelRegistration = async () => {
    if (!tournament || cancelling) return;
    if (!window.confirm("¿Cancelar tu inscripción a este torneo?")) return;
    setCancelling(true);
    try {
      await api.unregisterTournament(tournament.id);
      await queryClient.invalidateQueries({ queryKey: ["tournaments"] });
      push("Inscripción cancelada.", "success");
    } catch (reason) {
      push(tournamentError(reason, "No se pudo cancelar la inscripción."), "error");
    } finally {
      setCancelling(false);
    }
  };

  const registrationAction = () => {
    if (!tournament) return null;
    if (tournament.registered) {
      return <GriidButton variant="destructive" loading={cancelling} onClick={() => void cancelRegistration()} icon={<Icon name="event_busy" size={18} />}>Cancelar inscripción</GriidButton>;
    }
    if (!user) {
      return <GriidButton onClick={() => navigate(`/entrar?next=${next}`)} icon={<Icon name="login" size={18} />}>Entrar para inscribirme</GriidButton>;
    }
    if (canRegister) {
      return <GriidButton onClick={() => navigate(tournamentRegisterPath(tournament))} icon={<Icon name="sports_esports" size={18} />}>Inscribirme</GriidButton>;
    }
    return <GriidButton variant="secondary" disabled icon={<Icon name="lock" size={18} />}>{full ? "Cupos completos" : "Inscripción cerrada"}</GriidButton>;
  };

  return (
    <GriidAppShell active="explorar" headerVariant="hub">
      <div className={styles.page} data-testid="tournament-detail-page">
        <div className={styles.topbar}>
          <Link to="/torneos" className={styles.back} aria-label="Volver a torneos">
            <Icon name="arrow_back" size={20} />
          </Link>
          <div className={styles.topbarTitle}>
            <strong>{tournament?.name || "Torneo"}</strong>
            <small>Circuito competitivo · Torneo oficial</small>
          </div>
          <div className={styles.topbarActions}>
            <button type="button" className={styles.iconButton} onClick={() => void share()} aria-label="Compartir torneo">
              <Icon name="share" size={19} />
            </button>
          </div>
        </div>

        {query.isLoading ? (
          <div className={styles.loading} aria-busy="true">
            <GriidSkeleton width="100%" height={240} />
            <GriidSkeleton width="62%" height={26} />
            <GriidSkeleton width="92%" height={12} />
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void query.refetch()} />
        ) : !tournament ? (
          <EmptyState
            icon="search_off"
            title="Torneo no encontrado"
            body="No está publicado o el enlace ya no es válido."
            action={<Link to="/torneos" className={styles.inlineLink}>Volver al directorio</Link>}
          />
        ) : (
          <>
            <section className={styles.hero}>
              <img className={styles.heroImage} src={FEATURED_ART} alt="" />
              <span className={styles.heroShade} />
              <span className={styles.heroTop}>
                <TournamentStatus tournament={tournament} />
                <span className={styles.heroMode}><Icon name="sports_esports" size={15} /> {modeLabel(tournament.mode)}</span>
              </span>
              <div className={styles.heroContent}>
                <span className={styles.heroKicker}>Torneo GRIID</span>
                <h1>{tournament.name}</h1>
                <p>{tournament.description || "Sin descripción publicada."}</p>
              </div>
            </section>

            <Countdown startsAt={tournament.starts_at} />

            <div className={styles.actionRow}>
              {registrationAction()}
              {tournament.registered ? <GriidBadge tone="gold"><Icon name="check_circle" size={14} /> Inscripción activa</GriidBadge> : null}
            </div>

            <div className={styles.capacity}>
              <div className={styles.capacityHead}>
                <span><Icon name="groups" size={17} /> Capacidad de equipos</span>
                <strong>{tournament.participants} / {tournament.max_participants}</strong>
              </div>
              <span className={styles.progressTrack}><span className={styles.progressFill} style={{ width: `${percent}%` }} /></span>
              <div className={styles.capacityFoot}>
                <span>{remainingSlots(tournament)} cupos restantes</span>
                <span>{percent}% ocupado</span>
              </div>
            </div>

            <GriidTabs
              ariaLabel="Secciones del torneo"
              value={tab}
              onChange={(value) => setTab(value as DetailTab)}
              items={[
                { id: "info", label: "Información" },
                { id: "registration", label: "Inscripción" },
                { id: "participants", label: "Participantes", badge: tournament.participants }
              ]}
              className={styles.tabs}
            />

            {tab === "info" ? (
              <div className={styles.panel}>
                <div className={styles.panelHead}>
                  <h2>Ficha oficial</h2>
                  <span>Datos publicados por GRIID</span>
                </div>
                <div className={styles.infoGrid}>
                  <div className={styles.infoItem}><Icon name="sports_esports" size={20} /><span><small>Modalidad</small><strong>{modeLabel(tournament.mode)}</strong></span></div>
                  <div className={styles.infoItem}><Icon name="calendar_month" size={20} /><span><small>Inicio</small><strong>{tournament.starts_at ? formatDate(tournament.starts_at) : "Por confirmar"}</strong></span></div>
                  <div className={styles.infoItem}><Icon name="groups" size={20} /><span><small>Cupos</small><strong>{tournament.participants}/{tournament.max_participants}</strong></span></div>
                  <div className={styles.infoItem}><Icon name="flag" size={20} /><span><small>Estado</small><strong>{tournament.status === "open" ? "Inscripciones abiertas" : tournament.status === "live" ? "En vivo" : tournament.status === "finished" ? "Finalizado" : "Cerrado"}</strong></span></div>
                </div>
                <div className={styles.description}>
                  <h3>Descripción</h3>
                  <p>{tournament.description || "Sin descripción publicada."}</p>
                </div>
                <div className={styles.blockedNote}>
                  <Icon name="info" size={18} />
                  <span>Premios, reglas, brackets, resultados y salas no están expuestos por el backend actual; no se muestran datos simulados.</span>
                </div>
              </div>
            ) : null}

            {tab === "registration" ? (
              <div className={styles.panel}>
                <div className={styles.panelHead}><h2>Mi inscripción</h2><span>Una inscripción por cuenta</span></div>
                {tournament.registered ? (
                  <div className={styles.registrationState}>
                    <span className={styles.registrationIcon}><Icon name="check_circle" size={26} /></span>
                    <span><strong>Estás inscrito</strong><small>El backend guarda tu nombre de escuadra y tu cuenta. No expone un roster 4v4.</small></span>
                  </div>
                ) : (
                  <div className={styles.registrationState}>
                    <span className={styles.registrationIcon}><Icon name="assignment_ind" size={26} /></span>
                    <span><strong>{canRegister ? "Inscripciones abiertas" : "Inscripción no disponible"}</strong><small>{full ? "El torneo alcanzó su capacidad." : "El torneo no está abierto para nuevas inscripciones."}</small></span>
                  </div>
                )}
                <div className={styles.formActions}>{registrationAction()}</div>
              </div>
            ) : null}

            {tab === "participants" ? (
              <div className={styles.panel}>
                <div className={styles.panelHead}><h2>Participantes</h2><span>{tournament.participants} inscritos</span></div>
                <div className={styles.participantCount}><strong>{tournament.participants}</strong><span>de {tournament.max_participants} cupos</span></div>
                <div className={styles.blockedNote}>
                  <Icon name="info" size={18} />
                  <span>El backend expone el conteo de inscritos, pero no un listado público de equipos o jugadores. No se inventan participantes.</span>
                </div>
              </div>
            ) : null}
          </>
        )}
      </div>
    </GriidAppShell>
  );
}
