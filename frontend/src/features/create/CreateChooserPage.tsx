import { Link, useNavigate } from "react-router-dom";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell } from "../../design-system";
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
  }
] as const;

export function CreateChooserPage() {
  const navigate = useNavigate();

  return (
    <GriidAppShell headerVariant="stack" title="Crear" showBottomNav={false} onBack={() => navigate(-1)}>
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

        <button type="button" className={styles.cancel} onClick={() => navigate(-1)}>
          Cancelar
        </button>
      </div>
    </GriidAppShell>
  );
}
