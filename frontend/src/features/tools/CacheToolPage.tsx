import { useCallback, useEffect, useState } from "react";
import { useToast } from "../../lib/toast";
import { Icon } from "../../components/foundation/Icon";
import {
  GriidAppShell,
  GriidButton,
  GriidCard
} from "../../design-system";
import styles from "./Tools.module.css";
import { copyText, formatBytes } from "./utils";

const PRESERVE = new Set([
  "griid.native.cookies",
  "griid.theme",
  "griid.density",
  "griid:device"
]);

type StorageState = {
  usage: number;
  quota: number;
  localBytes: number;
  localKeys: number;
  sessionBytes: number;
  sessionKeys: number;
  cacheNames: string[];
};

function bytesOf(value: string): number {
  return new Blob([value]).size;
}

function readStorageState(): StorageState {
  let localBytes = 0;
  let localKeys = 0;
  let sessionBytes = 0;
  let sessionKeys = 0;
  try {
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const key = window.localStorage.key(index);
      if (!key) continue;
      localKeys += 1;
      localBytes += bytesOf(key) + bytesOf(window.localStorage.getItem(key) || "");
    }
  } catch {
    // Almacenamiento bloqueado: se muestra 0 y la limpieza avisa del error.
  }
  try {
    for (let index = 0; index < window.sessionStorage.length; index += 1) {
      const key = window.sessionStorage.key(index);
      if (!key) continue;
      sessionKeys += 1;
      sessionBytes += bytesOf(key) + bytesOf(window.sessionStorage.getItem(key) || "");
    }
  } catch {
    // Igual que arriba.
  }
  return {
    usage: 0,
    quota: 0,
    localBytes,
    localKeys,
    sessionBytes,
    sessionKeys,
    cacheNames: []
  };
}

export function CacheToolPage() {
  const toast = useToast();
  const [state, setState] = useState<StorageState>(() => readStorageState());
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    const next = readStorageState();
    try {
      if (navigator.storage?.estimate) {
        const estimate = await navigator.storage.estimate();
        next.usage = estimate.usage || 0;
        next.quota = estimate.quota || 0;
      }
    } catch {
      // La estimación es opcional; los conteos locales siguen siendo reales.
    }
    try {
      if (typeof caches !== "undefined") next.cacheNames = await caches.keys();
    } catch {
      next.cacheNames = [];
    }
    setState(next);
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function clearTemporary() {
    setBusy(true);
    try {
      const keys: string[] = [];
      for (let index = 0; index < window.localStorage.length; index += 1) {
        const key = window.localStorage.key(index);
        if (key && !PRESERVE.has(key)) keys.push(key);
      }
      keys.forEach((key) => window.localStorage.removeItem(key));
      window.sessionStorage.clear();
      if (typeof caches !== "undefined") {
        const names = await caches.keys();
        await Promise.all(names.map((name) => caches.delete(name)));
      }
      await refresh();
      toast.push("Datos temporales borrados. Tu sesión y preferencias siguen intactas.", "success");
    } catch {
      toast.push("El navegador no permitió borrar todos los datos temporales.", "error");
    } finally {
      setBusy(false);
    }
  }

  async function clearEverything() {
    if (!window.confirm("Esto borra también la sesión, el tema y el identificador del dispositivo. ¿Continuar?")) {
      return;
    }
    setBusy(true);
    try {
      window.localStorage.clear();
      window.sessionStorage.clear();
      if (typeof caches !== "undefined") {
        const names = await caches.keys();
        await Promise.all(names.map((name) => caches.delete(name)));
      }
      toast.push("Todos los datos del sitio fueron borrados. Recargando…", "success");
      window.setTimeout(() => window.location.reload(), 500);
    } catch {
      toast.push("El navegador no permitió borrar todos los datos.", "error");
      setBusy(false);
    }
  }

  const percent = state.quota > 0 ? Math.min(100, Math.round((state.usage / state.quota) * 100)) : 0;

  return (
    <GriidAppShell headerVariant="stack" title="Limpiador de caché">
      <div className={styles.page}>
        <header className={styles.head}>
          <span className={styles.eyebrow}>Herramientas</span>
          <h1>Limpiador de caché</h1>
          <p>
            Revisa cuánto ocupa GRIID en este navegador y borra solo los datos
            temporales. Tu sesión y tus preferencias se conservan.
          </p>
        </header>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Almacenamiento del sitio</h2>
              <p>Datos medidos en este navegador, no en el servidor.</p>
            </div>
            <GriidButton variant="secondary" size="sm" loading={busy} onClick={() => void refresh()}>
              <Icon name="refresh" size={15} />
              Analizar
            </GriidButton>
          </div>

          <div className={styles.storageBar}>
            <span style={{ width: `${percent}%` }} />
          </div>
          <div className={styles.storageLegend}>
            <span><strong>{formatBytes(state.usage)}</strong> usados</span>
            <span>{state.quota ? `${formatBytes(state.quota)} disponibles` : "Cuota no disponible"}</span>
          </div>

          <div className={styles.metrics}>
            <div className={styles.metric}>
              <span>localStorage</span>
              <strong>{formatBytes(state.localBytes)}</strong>
              <small>{state.localKeys} claves</small>
            </div>
            <div className={styles.metric}>
              <span>sessionStorage</span>
              <strong>{formatBytes(state.sessionBytes)}</strong>
              <small>{state.sessionKeys} claves</small>
            </div>
            <div className={styles.metric}>
              <span>Cache Storage</span>
              <strong>{state.cacheNames.length}</strong>
              <small>cachés del navegador</small>
            </div>
            <div className={styles.metric}>
              <span>Cuota</span>
              <strong>{state.quota ? formatBytes(state.quota) : "—"}</strong>
              <small>Estimación del navegador</small>
            </div>
          </div>
        </GriidCard>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Limpieza</h2>
              <p>La opción segura no cierra tu sesión.</p>
            </div>
          </div>
          <div className={styles.actions}>
            <GriidButton loading={busy} onClick={() => void clearTemporary()}>
              <Icon name="cleaning_services" size={16} />
              Borrar datos temporales
            </GriidButton>
            <GriidButton variant="destructive" disabled={busy} onClick={() => void clearEverything()}>
              <Icon name="delete_forever" size={16} />
              Borrar todo y reiniciar
            </GriidButton>
          </div>
          <div className={styles.notice}>
            <Icon name="lock" size={16} className={styles.noticeIcon} />
            <span>
              La limpieza segura conserva la cookie de sesión, el tema, la densidad
              y el identificador del dispositivo. Borra borradores de chat,
              historial de búsqueda, preferencias del feed, scroll guardado y
              Cache Storage.
            </span>
          </div>
        </GriidCard>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Caché del teléfono</h2>
              <p>El navegador no puede limpiar la caché del sistema Android.</p>
            </div>
          </div>
          <ul className={styles.list}>
            <li>
              <Icon name="android" size={16} className={styles.noticeIcon} />
              <span>Ajustes → Almacenamiento → Caché → Aceptar. La ruta cambia según el fabricante.</span>
            </li>
            <li>
              <Icon name="apps" size={16} className={styles.noticeIcon} />
              <span>Para Free Fire: Ajustes → Aplicaciones → Free Fire → Almacenamiento → Borrar caché. No uses «Borrar datos» salvo que quieras cerrar sesión en el juego.</span>
            </li>
            <li>
              <Icon name="restart_alt" size={16} className={styles.noticeIcon} />
              <span>Reinicia el teléfono después de una limpieza grande para liberar memoria y procesos en segundo plano.</span>
            </li>
          </ul>
          <div className={styles.codeBlock}>
            <div className={styles.codeHead}>
              <span>ADB opcional</span>
              <button
                type="button"
                className={styles.copyMini}
                aria-label="Copiar comando de limpieza ADB"
                onClick={() =>
                  void copyText("adb shell pm trim-caches 8G")
                    .then(() => toast.push("Comando copiado.", "success"))
                    .catch(() => toast.push("No se pudo copiar.", "error"))
                }
              >
                <Icon name="content_copy" size={15} />
              </button>
            </div>
            <ul className={styles.codeList}>
              <li className={styles.codeLine}>
                <code>adb shell pm trim-caches 8G</code>
              </li>
            </ul>
          </div>
          <div className={styles.notice}>
            <Icon name="info" size={16} className={styles.noticeIcon} />
            <span>
              `pm trim-caches` pide al sistema recortar cachés de aplicaciones.
              No borra tus fotos, mensajes ni cuentas.
            </span>
          </div>
        </GriidCard>
      </div>
    </GriidAppShell>
  );
}
