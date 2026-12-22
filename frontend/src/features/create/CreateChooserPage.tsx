import { Link } from "react-router-dom";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell } from "../../design-system";
import { useBack } from "../../lib/useBack";
import styles from "./CreateChooserPage.module.css";

const OPTIONS = [
  {
    to: "/crear/publicacion",
    icon: "edit_note",
    eyebrow: "Texto, fotos y contexto",
    title: "Crear publicación",
    body: "Comparte una jugada, una idea, una foto o una convocatoria con tu escuadra.",
    tone: "gold"
  },
  {
    to: "/crear/video",
    icon: "videocam",
    eyebrow: "Clip vertical",
    title: "Crear vídeo",
    body: "Sube un clip de Free Fire, elige su portada y publícalo en Explorar.",
    tone: "cyan"
  },
  {
    to: "/crear/comando",
    icon: "terminal",
    eyebrow: "ADB, Brevent, SetEdit",
    title: "Crear comando",
    body: "Comparte un comando, un ajuste o una sensibilidad con botón para copiar.",
    tone: "violet"
  },
  {
    to: "/crear/historia",
    icon: "auto_stories",
    eyebrow: "24 horas",
    title: "Crear historia",
    body: "Comparte una foto, un texto o un clip que desaparece en 24 horas.",
    tone: "violet"
  }
] as const;

export function CreateChooserPage() {
  const back = useBack("/");

  return (
    <GriidAppShell headerVariant="stack" title="Crear" showBottomNav={false} onBack={back}>
      <div className={styles.page} data-testid="create-chooser">
        <header className={styles.head}>
          <span className={styles.eyebrow}>Centro de creación</span>
          <h1>¿Qué quieres crear?</h1>
          <p>Elige un formato. El contenido se publica con tu cuenta y las reglas de la comunidad.</p>
        </header>

        <div className={styles.options}>
          {OPTIONS.map((option) => (
            <Link key={option.to} to={option.to} className={`${styles.option} ${styles[option.tone]}`.trim()}>
              <span className={styles.icon}>
                <Icon name={option.icon} size={28} filled />
              </span>
              <span className={styles.copy}>
                <span className={styles.optionEyebrow}>{option.eyebrow}</span>
                <strong>{option.title}</strong>
                <span>{option.body}</span>
              </span>
              <Icon name="arrow_forward" size={20} className={styles.arrow} />
            </Link>
          ))}
        </div>

        <button type="button" className={styles.cancel} onClick={back}>
          Cancelar
        </button>
      </div>
    </GriidAppShell>
  );
}
