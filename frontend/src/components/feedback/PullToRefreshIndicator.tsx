import styles from "./PullToRefreshIndicator.module.css";

export function PullToRefreshIndicator({
  pull,
  refreshing
}: {
  pull: number;
  refreshing: boolean;
}) {
  const visible = refreshing || pull > 0;
  return (
    <div
      className={styles.indicator}
      style={{
        opacity: visible ? 1 : 0,
        transform: `translateY(${refreshing ? 0 : Math.min(8, pull / 8)}px) scale(${
          refreshing ? 1 : 0.78 + Math.min(0.22, pull / 160)
        })`
      }}
      role="status"
      aria-live="polite"
      aria-label={refreshing ? "Actualizando" : undefined}
      aria-hidden={visible ? undefined : true}
    >
      <span
        className={`${styles.spinner} ${refreshing ? styles.spinning : ""}`.trim()}
        style={refreshing ? undefined : { transform: `rotate(${Math.min(300, pull * 5)}deg)` }}
      />
    </div>
  );
}
