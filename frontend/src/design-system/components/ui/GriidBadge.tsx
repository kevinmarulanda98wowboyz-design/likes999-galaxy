import type { ReactNode } from "react";
import styles from "../../styles/components.module.css";

export type GriidBadgeTone = "neutral" | "gold" | "blue" | "cyan" | "violet" | "danger";

const TONE_CLASS: Record<GriidBadgeTone, string> = {
  neutral: styles.badgeNeutral,
  gold: styles.badgeGold,
  blue: styles.badgeBlue,
  cyan: styles.badgeCyan,
  violet: styles.badgeViolet,
  danger: styles.badgeDanger
};

export function GriidBadge({
  children,
  tone = "neutral",
  className = ""
}: {
  children: ReactNode;
  tone?: GriidBadgeTone;
  className?: string;
}) {
  return <span className={`${styles.badge} ${TONE_CLASS[tone]} ${className}`.trim()}>{children}</span>;
}
