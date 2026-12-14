import type { ReactNode } from "react";
import styles from "./Badge.module.css";

export type BadgeTone = "gold" | "blue" | "green" | "danger" | "neutral" | "violet" | "cyan";

export function Badge({
  children,
  tone = "neutral",
  className = ""
}: {
  children: ReactNode;
  tone?: BadgeTone;
  className?: string;
}) {
  return <span className={`${styles.badge} ${styles[tone]} ${className}`.trim()}>{children}</span>;
}
