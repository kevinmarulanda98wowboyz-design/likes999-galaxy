import type { CSSProperties, ReactNode } from "react";
import { Icon } from "../foundation/Icon";
import styles from "./Feedback.module.css";

export function Skeleton({
  width = "100%",
  height = 16,
  circle = false,
  className = "",
  style
}: {
  width?: number | string;
  height?: number | string;
  circle?: boolean;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <span
      className={`${styles.skeleton} ${circle ? styles.skeletonCircle : ""} ${className}`.trim()}
      style={{ width, height, ...style }}
      aria-hidden="true"
    />
  );
}

export function EmptyState({
  icon = "inbox",
  title,
  body,
  action
}: {
  icon?: string;
  title: string;
  body?: string;
  action?: ReactNode;
}) {
  return (
    <div className={`${styles.card} ${styles.empty}`.trim()} role="status">
      <span className={styles.emptyIcon}>
        <Icon name={icon} size={22} />
      </span>
      <p className={styles.emptyTitle}>{title}</p>
      {body ? <p className={styles.emptyBody}>{body}</p> : null}
      {action}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className={styles.error} role="alert">
      <Icon name="error" size={18} className={styles.errorIcon} />
      <span>{message}</span>
      {onRetry ? (
        <button type="button" className={styles.retry} onClick={onRetry}>
          Reintentar
        </button>
      ) : null}
    </div>
  );
}
