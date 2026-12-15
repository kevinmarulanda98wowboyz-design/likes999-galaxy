import type { KeyboardEvent, MouseEvent, ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import styles from "./ProfileTap.module.css";

/**
 * Abre el perfil de una cuenta desde cualquier tarjeta o fila.
 *
 * No renderiza un <a>: se usa dentro de enlaces existentes (chat, publicacion,
 * notificacion) y un ancla anidada seria HTML invalido. Detiene la propagacion
 * para que tocar al autor no dispare la accion de la fila.
 */
export function ProfileTap({
  userId,
  children,
  className = "",
  label
}: {
  userId?: number | null;
  children: ReactNode;
  className?: string;
  label?: string;
}) {
  const navigate = useNavigate();
  if (!userId) return <>{children}</>;

  const go = () => navigate(`/u/${userId}`);
  const onClick = (event: MouseEvent<HTMLSpanElement>) => {
    event.preventDefault();
    event.stopPropagation();
    go();
  };
  const onKeyDown = (event: KeyboardEvent<HTMLSpanElement>) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    event.stopPropagation();
    go();
  };

  return (
    <span
      className={`${styles.tap} ${className}`.trim()}
      role="link"
      tabIndex={0}
      aria-label={label || "Abrir perfil"}
      onClick={onClick}
      onKeyDown={onKeyDown}
    >
      {children}
    </span>
  );
}
