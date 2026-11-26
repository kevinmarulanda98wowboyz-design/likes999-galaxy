import type { ReactNode } from "react";
import styles from "../../styles/components.module.css";

export type GriidMatchStatus = "programado" | "en-vivo" | "finalizado";

export type GriidMatchCardProps = {
  teamA: string;
  teamB: string;
  scoreA?: number;
  scoreB?: number;
  status?: GriidMatchStatus;
  time?: string;
  mode?: string;
  action?: ReactNode;
  className?: string;
};

const STATUS_LABEL: Record<GriidMatchStatus, string> = {
  programado: "Programado",
  "en-vivo": "En vivo",
  finalizado: "Finalizado"
};

export function GriidMatchCard({
  teamA,
  teamB,
  scoreA,
  scoreB,
  status = "programado",
  time,
  mode = "4v4",
  action,
  className = ""
}: GriidMatchCardProps) {
  const hasScore = scoreA !== undefined || scoreB !== undefined;

  return (
    <article className={`${styles.matchCard} ${className}`.trim()}>
      <div className={styles.matchMeta}>
        <span>{mode} · {STATUS_LABEL[status]}</span>
        {time ? <span>{time}</span> : null}
      </div>
      <div className={styles.matchTeams}>
        <div className={styles.matchTeam}>
          <span className={styles.matchName}>{teamA}</span>
        </div>
        <span className={styles.matchScore} aria-label={hasScore ? `${scoreA ?? 0} a ${scoreB ?? 0}` : "versus"}>
          {hasScore ? `${scoreA ?? 0} - ${scoreB ?? 0}` : "VS"}
        </span>
        <div className={`${styles.matchTeam} ${styles.matchTeamRight}`.trim()}>
          <span className={styles.matchName}>{teamB}</span>
        </div>
      </div>
      {action}
    </article>
  );
}
