import { useToast } from "../../lib/toast";
import { Icon } from "../../components/foundation/Icon";
import {
  GriidAppShell,
  GriidBadge,
  GriidButton,
  GriidCard
} from "../../design-system";
import styles from "./Tools.module.css";
import { copyText } from "./utils";

type CommandPack = {
  id: string;
  title: string;
  subtitle: string;
  badge: string;
  tone: "gold" | "cyan" | "violet" | "neutral" | "danger";
  commands: string[];
  note: string;
};

/**
 * Comandos de shell Android, sin el prefijo ``adb``. Se pegan en la consola de
 * Brevent, Shizuku, LADB, Termux o la consola de la ROM; el prefijo lo pone la
 * herramienta que abre la shell, no el usuario.
 */
const PACKS: CommandPack[] = [
  {
    id: "memoria",
    title: "Memoria y RAM al límite",
    subtitle: "Mata procesos de fondo, libera caché y arranca Free Fire limpio.",
    badge: "RAM",
    tone: "cyan",
    commands: [
      "am force-stop com.dts.freefireth",
      "am kill-all",
      "pm trim-caches 32G",
      "settings put global cached_apps_freezer enabled",
      "settings put global app_standby_enabled 0",
      "settings put global app_auto_restriction_enabled 0",
      "dumpsys meminfo com.dts.freefireth"
    ],
    note: "`am kill-all` no cierra la app en primer plano. `pm trim-caches` borra caché, no tus datos. El `dumpsys` es solo lectura: sirve para comprobar cuánta RAM quedó libre."
  },
  {
    id: "fijo",
    title: "Rendimiento fijo sin caídas",
    subtitle: "Fija el rendimiento, apaga el ahorro de batería y evita que el sistema frene el juego.",
    badge: "FIJO",
    tone: "violet",
    commands: [
      "settings put global low_power 0",
      "settings put global adaptive_battery_management_enabled 0",
      "settings put global app_standby_enabled 0",
      "cmd power set-fixed-performance-mode-enabled true",
      "cmd power set-mode 0",
      "settings put global game_mode 1",
      "settings put global game_auto_temperature_control 0",
      "settings put global sem_enhanced_cpu_responsiveness 1"
    ],
    note: "`cmd power set-fixed-performance-mode-enabled true` es el ajuste más agresivo y el que más calienta. En Samsung, `sem_enhanced_cpu_responsiveness` sube la respuesta del CPU. Si el equipo se calienta demasiado, vuelve al bloque de restauración."
  },
  {
    id: "fps120",
    title: "Intervención 120 FPS / 120 Hz",
    subtitle: "Fuerza el panel a 120 Hz y declara la tasa al compositor de Android.",
    badge: "120 FPS",
    tone: "gold",
    commands: [
      "settings put system peak_refresh_rate 120.0",
      "settings put system min_refresh_rate 120.0",
      "settings put system user_refresh_rate 120",
      "settings put global display_refresh_rate 120",
      "settings put global preferred_refresh_rate 120",
      "settings put global sf.max_frame_buffer 120",
      "settings put system touch_sampling_rate 240",
      "settings put system touch_sample_rate 240",
      "dumpsys display | grep -i refresh",
      "dumpsys SurfaceFlinger --latency"
    ],
    note: "No todos los paneles aceptan 120 Hz ni todas las ROM leen las mismas claves. Las dos últimas líneas solo comprueban lo que el sistema está aplicando; si el panel es de 60 Hz, Android ignorará el cambio."
  },
  {
    id: "cache",
    title: "Caché y basura cero",
    subtitle: "Borra temporales de Free Fire y del sistema sin tocar tus datos de juego.",
    badge: "CACHÉ",
    tone: "cyan",
    commands: [
      "am force-stop com.dts.freefireth",
      "pm trim-caches 64G",
      "cmd package bg-dexopt-job",
      "rm -rf /data/local/tmp/*",
      "rm -rf /sdcard/Android/data/com.dts.freefireth/cache/*",
      "rm -rf /sdcard/Android/data/com.dts.freefireth/files/*.log"
    ],
    note: "Las rutas `cache` y `*.log` son temporales. No borres la carpeta `files` completa: ahí pueden vivir ajustes del juego. Si una ruta no existe, el comando simplemente no hace nada."
  },
  {
    id: "speed",
    title: "Free Fire compilado en modo speed",
    subtitle: "Fuerza la compilación AOT de Free Fire para que arranque y responda más rápido.",
    badge: "SPEED",
    tone: "violet",
    commands: [
      "am force-stop com.dts.freefireth",
      "cmd package compile -m speed -f com.dts.freefireth",
      "cmd package compile -m speed-profile -f com.dts.freefireth",
      "cmd package bg-dexopt-job",
      "cmd package dump com.dts.freefireth | grep -i compiler"
    ],
    note: "La compilación `speed` puede tardar varios minutos y ocupa más almacenamiento. Hazla con el teléfono cargando y sin abrir Free Fire. `speed-profile` es el modo híbrido de Android; si falla, quédate con `speed`."
  },
  {
    id: "touch",
    title: "Cero animaciones y táctil instantáneo",
    subtitle: "Quita animaciones, blur y retardos del sistema para que el toque llegue antes.",
    badge: "0 DELAY",
    tone: "gold",
    commands: [
      "settings put global window_animation_scale 0",
      "settings put global transition_animation_scale 0",
      "settings put global animator_duration_scale 0",
      "settings put global disable_window_blurs 1",
      "settings put secure long_press_timeout 200",
      "settings put secure multi_press_timeout 120",
      "settings put secure tap_duration_threshold 0",
      "settings put global touch_exploration_enabled 0",
      "settings put global block_untrusted_touches 0",
      "settings put system pointer_speed 7"
    ],
    note: "El retardo táctil real lo controla el panel y el juego; estas claves reducen la parte que añade Android. `block_untrusted_touches 0` permite toques con guantes o protectores gruesos, pero también baja una barrera de seguridad de la pantalla."
  },
  {
    id: "props",
    title: "Props ocultas de GPU y compositor",
    subtitle: "Ajustes poco vistos de HWUI, VSync y renderizado para exprimir el compositor.",
    badge: "GPU",
    tone: "danger",
    commands: [
      "setprop debug.hwui.renderer skiagl",
      "setprop debug.hwui.disable_vsync true",
      "setprop debug.hwui.render_dirty_regions false",
      "setprop debug.hwui.disable_scissor_opt true",
      "setprop debug.egl.hw 1",
      "setprop debug.sf.hw 1",
      "setprop debug.performance.tuning 1",
      "setprop video.accelerate.hw 1",
      "setprop debug.egl.profiler 0"
    ],
    note: "Estas props son las más agresivas y las que más varían por fabricante. Algunas necesitan Shizuku, Brevent con permisos elevados o root; si sale `Permission denied`, no insistas. Un reinicio devuelve la mayoría a su valor original."
  },
  {
    id: "brevent",
    title: "Brevent y segundo plano",
    subtitle: "Activa Brevent y protege Free Fire para que el sistema no lo mate.",
    badge: "BREVENT",
    tone: "cyan",
    commands: [
      "sh /storage/emulated/0/Android/data/me.piebridge.brevent/brevent.sh",
      "sh /sdcard/Android/data/me.piebridge.brevent/brevent.sh",
      "cmd deviceidle whitelist +me.piebridge.brevent",
      "cmd deviceidle whitelist +com.dts.freefireth",
      "dumpsys deviceidle whitelist"
    ],
    note: "Abre Brevent una vez antes de ejecutar su script. La ruta cambia entre almacenamiento interno y tarjeta; usa la que exista. La lista blanca de `deviceidle` evita que Doze cierre Free Fire mientras juegas."
  }
];

const RESTORE = [
  "settings put global window_animation_scale 1",
  "settings put global transition_animation_scale 1",
  "settings put global animator_duration_scale 1",
  "settings put global disable_window_blurs 0",
  "settings put system peak_refresh_rate 60.0",
  "settings put system min_refresh_rate 60.0",
  "settings put system user_refresh_rate 60",
  "cmd power set-fixed-performance-mode-enabled false",
  "cmd power set-mode 1",
  "settings put global game_auto_temperature_control 1",
  "cmd package compile --reset com.dts.freefireth",
  "setprop debug.hwui.renderer opengl",
  "setprop debug.hwui.disable_vsync false",
  "setprop debug.hwui.render_dirty_regions true",
  "setprop debug.hwui.disable_scissor_opt false",
  "setprop debug.performance.tuning 0",
  "setprop video.accelerate.hw 0"
];

function CodeBlock({ commands, label }: { commands: string[]; label: string }) {
  const toast = useToast();
  return (
    <div className={styles.codeBlock}>
      <div className={styles.codeHead}>
        <span>{label}</span>
        <button
          type="button"
          className={styles.copyMini}
          aria-label={`Copiar ${label}`}
          onClick={() =>
            void copyText(commands.join("\n"))
              .then(() => toast.push("Comandos copiados.", "success"))
              .catch(() => toast.push("No se pudo copiar.", "error"))
          }
        >
          <Icon name="content_copy" size={15} />
        </button>
      </div>
      <ul className={styles.codeList}>
        {commands.map((command) => (
          <li className={styles.codeLine} key={command}>
            <code>{command}</code>
            <button
              type="button"
              className={styles.copyMini}
              aria-label={`Copiar comando: ${command}`}
              onClick={() =>
                void copyText(command)
                  .then(() => toast.push("Comando copiado.", "success"))
                  .catch(() => toast.push("No se pudo copiar.", "error"))
              }
            >
              <Icon name="content_copy" size={13} />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function FpsToolPage() {
  const toast = useToast();
  const allCommands = PACKS.flatMap((pack) => pack.commands).join("\n");

  return (
    <GriidAppShell headerVariant="stack" title="Optimizador de FPS">
      <div className={styles.page}>
        <header className={styles.head}>
          <span className={styles.eyebrow}>Herramientas · Android</span>
          <h1>Optimizador de FPS</h1>
          <p>
            Comandos de shell para Android, pensados para Brevent, Shizuku, LADB,
            Termux o la consola de tu ROM. Se copian tal cual: no llevan prefijo
            <code> adb </code> porque la consola ya abre la shell del teléfono.
          </p>
        </header>

        <div className={`${styles.notice} ${styles.noticeGold}`.trim()}>
          <Icon name="terminal" size={16} className={styles.noticeIcon} />
          <span>
            Solo Android. No hay versión para iOS ni para emuladores. Si usas
            Brevent o Shizuku, pega el comando sin <code>adb shell</code>. Las
            claves marcadas como agresivas pueden variar por fabricante y algunas
            necesitan permisos elevados.
          </span>
        </div>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Orden recomendado</h2>
              <p>Primero limpia, luego compila y al final fija rendimiento y FPS.</p>
            </div>
            <GriidButton
              variant="secondary"
              size="sm"
              onClick={() =>
                void copyText(allCommands)
                  .then(() => toast.push("Todos los comandos copiados.", "success"))
                  .catch(() => toast.push("No se pudo copiar.", "error"))
              }
            >
              <Icon name="content_copy" size={15} />
              Copiar todo
            </GriidButton>
          </div>
          <ol className={styles.steps}>
            <li>Caché y basura cero.</li>
            <li>Free Fire compilado en modo speed.</li>
            <li>Memoria y RAM al límite.</li>
            <li>Rendimiento fijo sin caídas.</li>
            <li>Intervención 120 FPS / 120 Hz.</li>
            <li>Cero animaciones y táctil instantáneo.</li>
            <li>Props ocultas de GPU y compositor.</li>
            <li>Brevent y segundo plano.</li>
          </ol>
        </GriidCard>

        <div className={styles.cardGrid}>
          {PACKS.map((pack) => (
            <GriidCard key={pack.id} className={styles.panel}>
              <div className={styles.panelHead}>
                <div>
                  <h2>{pack.title}</h2>
                  <p>{pack.subtitle}</p>
                </div>
                <GriidBadge tone={pack.tone}>{pack.badge}</GriidBadge>
              </div>
              <CodeBlock commands={pack.commands} label={pack.id} />
              <div className={styles.notice}>
                <Icon name="info" size={16} className={styles.noticeIcon} />
                <span>{pack.note}</span>
              </div>
            </GriidCard>
          ))}
        </div>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Volver a los valores normales</h2>
              <p>Guarda este bloque antes de probar. Un reinicio también revierte las props.</p>
            </div>
          </div>
          <CodeBlock commands={RESTORE} label="restaurar" />
        </GriidCard>

        <div className={styles.notice}>
          <Icon name="warning" size={16} className={styles.noticeIcon} />
          <span>
            No instales APKs modificadas ni scripts de origen desconocido. GRIID no
            distribuye clientes alterados de Free Fire. Si un comando devuelve
            `Permission denied`, sáltalo: no fuerces root ni desactives la
            verificación del sistema.
          </span>
        </div>
      </div>
    </GriidAppShell>
  );
}
