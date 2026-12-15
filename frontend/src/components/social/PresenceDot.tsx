import styles from "./PresenceDot.module.css";

export function PresenceDot({ online, className = "" }: { online?: boolean; className?: string }) {
  if (!online) return null;
  return (
    <span
      className={`${styles.dot} ${className}`.trim()}
      role="img"
      aria-label="En línea"
      title="En línea"
    />
  );
}
