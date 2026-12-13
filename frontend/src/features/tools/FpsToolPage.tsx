import { useState } from "react";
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
  tone: "gold" | "cyan" | "violet" | "neutral";
  commands: string[];
  note: string;
};

const PACKS: CommandPack[] = [
  {
    id: "refresh",
    title: "Script 120 FPS / 120 Hz",
    subtitle: "Fuerza la tasa de refresco del panel por ADB.",
    badge: "120 Hz",
    tone: "gold",
    commands: [
      "adb shell settings put system peak_refresh_rate 120",
      "adb shell settings put system min_refresh_rate 120",
      "adb shell settings put system user_refresh_rate 120",
      "adb shell dumpsys display | grep -i refresh"
    ],
    note: "No modifica el APK de Free Fire. El juego y la pantalla deben soportar 120 FPS; si el equipo no lo permite, Android ignorará el ajuste."
  },
  {
    id: "universal",
    title: "Pack universal de optimización",
    subtitle: "Ajustes seguros y reversibles para reducir tirones.",
    badge: "Universal",
    tone: "cyan",
    commands: [
      "adb shell settings put global window_animation_scale 0.5",
      "adb shell settings put global transition_animation_scale 0.5",
      "adb shell settings put global animator_duration_scale 0.5",
      "adb shell settings put global app_standby_enabled 0",
      "adb shell settings put global adaptive_battery_management_enabled 0",
      "adb shell settings put global cached_apps_freezer enabled",
      "adb shell cmd package bg-dexopt-job",
      "adb shell am kill-all"
    ],
    note: "Las escalas de animación se pueden devolver a 1.0. No desactives la batería de todo el sistema: este pack solo cambia los ajustes indicados."
  },
  {
    id: "brevent",
    title: "Brevent por ADB",
    subtitle: "Activa Brevent sin root y protege Free Fire del cierre en segundo plano.",
    badge: "Brevent",
    tone: "violet",
    commands: [
      "adb shell pm list packages | grep brevent",
      "adb shell sh /storage/emulated/0/Android/data/me.piebridge.brevent/brevent.sh",
      "adb shell sh /sdcard/Android/data/me.piebridge.brevent/brevent.sh",
      "adb shell dumpsys deviceidle whitelist +me.piebridge.brevent",
      "adb shell dumpsys deviceidle whitelist +com.dts.freefireth"
    ],
    note: "Abre Brevent una vez antes de ejecutar el script. La ruta puede variar según el fabricante; usa la que exista en tu equipo. La activación por ADB se repite tras reiniciar si el sistema la revoca."
  },
  {
    id: "phone",
    title: "Rendimiento del teléfono",
    subtitle: "Limpieza y arranque controlado de Free Fire.",
    badge: "Mantenimiento",
    tone: "neutral",
    commands: [
      "adb shell pm trim-caches 8G",
      "adb shell am force-stop com.dts.freefireth",
      "adb shell monkey -p com.dts.freefireth 1",
      "adb shell dumpsys meminfo com.dts.freefireth | head -40",
      "adb shell settings put global low_power 0"
    ],
    note: "`pm trim-caches` borra caché de aplicaciones, no tus datos. Cierra Free Fire antes de limpiar para evitar corrupción de archivos temporales."
  }
];

const RESTORE = [
  "adb shell settings put global window_animation_scale 1",
  "adb shell settings put global transition_animation_scale 1",
  "adb shell settings put global animator_duration_scale 1",
  "adb shell settings put system peak_refresh_rate 60",
  "adb shell settings put system min_refresh_rate 60"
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

function measureRefresh(): Promise<number> {
  return new Promise((resolve) => {
    let frames = 0;
    const start = performance.now();
    const tick = (now: number) => {
      frames += 1;
      if (now - start >= 1000) {
        resolve(Math.round((frames * 1000) / (now - start)));
        return;
      }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
}

export function FpsToolPage() {
  const toast = useToast();
  const [refresh, setRefresh] = useState<number | null>(null);
  const [measuring, setMeasuring] = useState(false);

  async function measure() {
    setMeasuring(true);
    try {
      const value = await measureRefresh();
      setRefresh(value);
      toast.push(`Refresco estimado del navegador: ${value} Hz.`, "info");
    } finally {
      setMeasuring(false);
    }
  }

  return (
    <GriidAppShell headerVariant="stack" title="Optimizador de FPS">
      <div className={styles.page}>
        <header className={styles.head}>
          <span className={styles.eyebrow}>Herramientas</span>
          <h1>Optimizador de FPS</h1>
          <p>
            Scripts y comandos para ajustar el rendimiento del teléfono. Se copian
            y se ejecutan por ADB; esta página no cambia tu dispositivo sola.
          </p>
        </header>

        <div className={`${styles.notice} ${styles.noticeGold}`.trim()}>
          <Icon name="terminal" size={16} className={styles.noticeIcon} />
          <span>
            Necesitas depuración USB activada y una PC con ADB. Los comandos son
            para Android; el navegador no puede leer ni cambiar la tasa de
            refresco real del juego.
          </span>
        </div>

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
              <h2>Medir refresco del navegador</h2>
              <p>Una estimación local con requestAnimationFrame, no los FPS del juego.</p>
            </div>
            <GriidButton variant="secondary" size="sm" loading={measuring} onClick={() => void measure()}>
              <Icon name="speed" size={15} />
              Medir ahora
            </GriidButton>
          </div>
          <div className={styles.metrics}>
            <div className={styles.metric}>
              <span>Refresco estimado</span>
              <strong>{refresh === null ? "—" : `${refresh} Hz`}</strong>
              <small>Depende del navegador y del ahorro de energía</small>
            </div>
            <div className={styles.metric}>
              <span>Pantalla</span>
              <strong>{typeof window !== "undefined" ? `${window.screen.width}×${window.screen.height}` : "—"}</strong>
              <small>Resolución CSS de la ventana</small>
            </div>
            <div className={styles.metric}>
              <span>Densidad</span>
              <strong>{typeof window !== "undefined" ? `${window.devicePixelRatio.toFixed(2)}x` : "—"}</strong>
              <small>Píxeles físicos por píxel CSS</small>
            </div>
            <div className={styles.metric}>
              <span>Núcleos</span>
              <strong>{typeof navigator !== "undefined" ? String(navigator.hardwareConcurrency || "—") : "—"}</strong>
              <small>Reportado por el navegador</small>
            </div>
          </div>
        </GriidCard>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Volver a los valores normales</h2>
              <p>Guarda este bloque para revertir los cambios.</p>
            </div>
          </div>
          <CodeBlock commands={RESTORE} label="restaurar" />
        </GriidCard>

        <div className={styles.notice}>
          <Icon name="warning" size={16} className={styles.noticeIcon} />
          <span>
            No instales APKs modificadas ni scripts de origen desconocido. GRIID no
            distribuye clientes alterados de Free Fire. Los ajustes de ADB pueden
            variar por fabricante y versión de Android.
          </span>
        </div>
      </div>
    </GriidAppShell>
  );
}
