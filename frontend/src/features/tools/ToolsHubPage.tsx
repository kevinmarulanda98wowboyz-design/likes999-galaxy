import { Link } from "react-router-dom";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidBadge, GriidCard } from "../../design-system";
import styles from "./Tools.module.css";

const TOOLS = [
  {
    to: "/herramientas/uid",
    icon: "person_search",
    title: "Consultas UID",
    body: "Consulta el perfil público de Free Fire con la fuente configurada en el servidor.",
    tag: "Servidor",
    detail: "6–12 dígitos · LATAM, EE. UU. o SAC"
  },
  {
    to: "/herramientas/nick",
    icon: null,
    title: "Generador de Nick",
    body: "Crea variantes con símbolos, corchetes y espacios invisibles para Free Fire.",
    tag: "Local",
    detail: "No envía tu nick a ningún servicio"
  },
  {
    to: "/herramientas/fps",
    icon: "speed",
    title: "Optimizador de FPS",
    body: "Scripts de 120 Hz, packs de comandos universales y activación de Brevent por ADB.",
    tag: "ADB",
    detail: "Requiere depuración USB y equipo compatible"
  },
  {
    to: "/herramientas/cache",
    icon: "cleaning_services",
    title: "Limpiador de caché",
    body: "Mide el almacenamiento local, borra datos temporales y muestra cómo limpiar el teléfono.",
    tag: "Local",
    detail: "Conserva tu sesión y tus preferencias"
  }
] as const;

export function ToolsHubPage() {
  return (
    <GriidAppShell headerVariant="stack" title="Herramientas">
      <div className={styles.page}>
        <header className={styles.head}>
          <span className={styles.eyebrow}>Utilidades del jugador</span>
          <h1>Herramientas</h1>
          <p>
            Consulta tu UID, genera nicks y aplica ajustes de rendimiento. Lo que
            se ejecuta en el navegador no envía tus datos a terceros.
          </p>
        </header>

        <div className={styles.grid}>
          {TOOLS.map((tool) => (
            <Link key={tool.to} to={tool.to} className={styles.toolCard}>
              <GriidCard className={styles.toolCard}>
                <div className={styles.toolTop}>
                  <div className={styles.toolIdentity}>
                    {tool.icon ? (
                      <span className={styles.toolIcon}>
                        <Icon name={tool.icon} size={24} filled />
                      </span>
                    ) : null}
                    <div className={styles.toolCopy}>
                      <h2>{tool.title}</h2>
                      <p>{tool.body}</p>
                    </div>
                  </div>
                  <Icon name="chevron_right" size={22} />
                </div>
                <div className={styles.toolFooter}>
                  <span>{tool.detail}</span>
                  <GriidBadge tone={tool.tag === "ADB" ? "cyan" : "gold"}>{tool.tag}</GriidBadge>
                </div>
              </GriidCard>
            </Link>
          ))}
        </div>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Cómo leer cada herramienta</h2>
              <p>Sin promesas que el navegador no pueda cumplir.</p>
            </div>
          </div>
          <ul className={styles.list}>
            <li>
              <Icon name="verified" size={16} className={styles.noticeIcon} />
              <span>La consulta UID usa el endpoint real de GRIID. Si la fuente está en modo de ejemplo, la ficha lo indica y no se presenta como dato verificado.</span>
            </li>
            <li>
              <Icon name="lock" size={16} className={styles.noticeIcon} />
              <span>El generador de nicks y el limpiador de caché trabajan en tu dispositivo. No suben el texto ni el contenido de tu almacenamiento.</span>
            </li>
            <li>
              <Icon name="terminal" size={16} className={styles.noticeIcon} />
              <span>Los comandos ADB se copian; no se ejecutan solos. Activar 120 Hz depende de la pantalla y del juego, no de una página web.</span>
            </li>
          </ul>
        </GriidCard>
      </div>
    </GriidAppShell>
  );
}
