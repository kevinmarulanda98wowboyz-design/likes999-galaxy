import { useId } from "react";
import styles from "../../styles/components.module.css";

export type GriidToggleProps = {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  description?: string;
  disabled?: boolean;
  className?: string;
};

export function GriidToggle({
  checked,
  onChange,
  label,
  description,
  disabled = false,
  className = ""
}: GriidToggleProps) {
  const labelId = useId();
  const descriptionId = description ? `${labelId}-description` : undefined;

  return (
    <div className={`${styles.toggleRow} ${className}`.trim()}>
      <span className={styles.toggleCopy}>
        <span className={styles.toggleLabel} id={labelId}>{label}</span>
        {description ? <span className={styles.toggleDescription} id={descriptionId}>{description}</span> : null}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-labelledby={labelId}
        aria-describedby={descriptionId}
        disabled={disabled}
        className={`${styles.toggle} ${checked ? styles.toggleOn : ""}`.trim()}
        onClick={() => onChange(!checked)}
      >
        <span className={styles.toggleKnob} aria-hidden="true" />
      </button>
    </div>
  );
}
