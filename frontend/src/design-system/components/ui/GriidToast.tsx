import type { ReactNode } from "react";
import { Icon } from "../../../components/foundation/Icon";
import styles from "../../styles/components.module.css";

export type GriidToastTone = "neutral" | "success" | "error";

export type GriidToastProps = {
  open?: boolean;
  tone?: GriidToastTone;
  title: string;
  message?: string;
  action?: ReactNode;
  onClose?: () => void;
  className?: string;
};

const ICON: Record<GriidToastTone, string> = {
  neutral: "info",
  success: "check_circle",
  error: "error"
};

export function GriidToast({
  open = true,
  tone = "neutral",
  title,
  message,
  action,
  onClose,
  className = ""
}: GriidToastProps) {
  if (!open) return null;

  return (
    <div
      className={`${styles.toast} ${tone === "success" ? styles.toastSuccess : ""} ${tone === "error" ? styles.toastError : ""} ${className}`.trim()}
      role={tone === "error" ? "alert" : "status"}
    >
      <Icon name={ICON[tone]} size={20} />
      <div>
        <p className={styles.toastTitle}>{title}</p>
        {message ? <p className={styles.toastMessage}>{message}</p> : null}
        {action}
      </div>
      {onClose ? (
        <button type="button" className={styles.closeButton} onClick={onClose} aria-label="Cerrar notificación">
          <Icon name="close" size={18} />
        </button>
      ) : null}
    </div>
  );
}
