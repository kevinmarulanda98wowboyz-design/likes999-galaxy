import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "../../../components/foundation/Icon";
import styles from "./CreateMenu.module.css";

/** Menú del botón central: tres formatos, una sola puerta de creación. */
const OPTIONS = [
  { to: "/crear/publicacion", icon: "photo_library", title: "Publicación", body: "Texto y hasta 10 fotos" },
  { to: "/crear/video", icon: "videocam", title: "Video", body: "Clip vertical para Explorar" },
  { to: "/crear/comando", icon: "terminal", title: "Comando", body: "ADB, Brevent, SetEdit o sensibilidad" },
  { to: "/crear/historia", icon: "auto_stories", title: "Historia", body: "Imagen que dura 24 horas" }
] as const;

export function CreateMenu({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const dialogRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    dialogRef.current?.querySelector<HTMLButtonElement>("button")?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className={styles.backdrop} role="presentation" onClick={onClose}>
      <div
        ref={dialogRef}
        className={styles.panel}
        role="dialog"
        aria-modal="true"
        aria-label="Crear contenido"
        onClick={(event) => event.stopPropagation()}
        data-testid="create-menu"
      >
        <header className={styles.head}>
          <div>
            <span className={styles.eyebrow}>Centro de creación</span>
            <h2>¿Qué quieres crear?</h2>
          </div>
          <button type="button" className={styles.close} onClick={onClose} aria-label="Cerrar menú de creación">
            <Icon name="close" size={18} />
          </button>
        </header>
        <div className={styles.options}>
          {OPTIONS.map((option) => (
            <button
              key={option.to}
              type="button"
              className={styles.option}
              onClick={() => {
                onClose();
                navigate(option.to);
              }}
            >
              <span className={styles.icon}><Icon name={option.icon} size={22} filled /></span>
              <span className={styles.copy}>
                <strong>{option.title}</strong>
                <small>{option.body}</small>
              </span>
              <Icon name="chevron_right" size={18} />
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
