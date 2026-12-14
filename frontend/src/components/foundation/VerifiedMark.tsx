import { Icon } from "./Icon";
import styles from "./VerifiedMark.module.css";

export function VerifiedMark({ size = 14, className = "" }: { size?: number; className?: string }) {
  return (
    <Icon
      name="verified"
      size={size}
      filled
      label="Cuenta verificada"
      className={`${styles.mark} ${className}`.trim()}
      style={{
        color: "var(--griid-verified)",
        fontFamily: "'Material Symbols Outlined'",
        fontFeatureSettings: '"liga"',
        fontStyle: "normal",
        fontWeight: 400,
        lineHeight: 1
      }}
    />
  );
}
