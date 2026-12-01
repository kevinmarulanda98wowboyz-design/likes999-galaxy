import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "../../components/foundation/Icon";
import { canBrowseFolders, formatDuration, readFolder, videoSeconds } from "./deviceGallery";
import {
  addFiles,
  albums as albumsOf,
  clearItems,
  getItems,
  MAX_STORY_ITEMS,
  removeItem,
  subscribe,
  updateItem
} from "./pickerStore";
import styles from "./StoryPicker.module.css";

export function StoryPicker() {
  const navigate = useNavigate();
  const items = useSyncExternalStore(subscribe, getItems, getItems);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const cameraRef = useRef<HTMLInputElement | null>(null);
  const measured = useRef<Set<string>>(new Set());

  const [multi, setMulti] = useState(true);
  const [albumOpen, setAlbumOpen] = useState(false);
  const [album, setAlbum] = useState("");
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const albumNames = albumsOf();
  const foldersAvailable = useMemo(() => canBrowseFolders(), []);
  const visible = album ? items.filter((item) => item.album === album) : items;

  // La duración del video se mide una vez por archivo, nunca al abrir la galería.
  useEffect(() => {
    for (const item of items) {
      if (item.kind !== "video" || item.seconds !== null || measured.current.has(item.id)) continue;
      measured.current.add(item.id);
      void videoSeconds(item.url).then((seconds) => {
        if (seconds !== null) updateItem(item.id, { seconds });
      });
    }
  }, [items]);

  const receive = useCallback(
    (files: FileList | null, fromAlbum = "") => {
      if (!files || !files.length) return;
      const { added, rejected } = addFiles(Array.from(files), fromAlbum);
      setError("");
      setNotice(
        rejected > 0
          ? `Se añadieron ${added} archivo(s); el límite es ${MAX_STORY_ITEMS}. Se descartaron ${rejected}.`
          : ""
      );
    },
    []
  );

  const browseFolder = async () => {
    setBusy("Leyendo la carpeta del dispositivo…");
    setError("");
    try {
      const entries = await readFolder();
      if (!entries.length) {
        setError("Esa carpeta no tiene fotos ni videos compatibles.");
        return;
      }
      let added = 0;
      let rejected = 0;
      for (const entry of entries) {
        const result = addFiles([entry.file], entry.album);
        added += result.added;
        rejected += result.rejected;
        if (result.rejected) break;
      }
      setNotice(
        rejected > 0
          ? `Se añadieron ${added} archivo(s); el límite es ${MAX_STORY_ITEMS}.`
          : `Se añadieron ${added} archivo(s) de la carpeta.`
      );
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "No se pudo leer la carpeta.";
      // Cancelar el diálogo del sistema no es un error del usuario final.
      setError(/abort|cancel/i.test(message) ? "" : message);
    } finally {
      setBusy("");
    }
  };

  const continueToEditor = (mode: "media" | "text") => {
    navigate(mode === "text" ? "/crear/historia/editar?modo=texto" : "/crear/historia/editar");
  };

  return (
    <div className={styles.page} data-testid="story-picker">
      <input
        ref={inputRef}
        className={styles.hiddenInput}
        type="file"
        accept="image/*,video/*"
        multiple={multi}
        data-testid="story-picker-input"
        onChange={(event) => {
          receive(event.target.files, album);
          event.target.value = "";
        }}
      />
      <input
        ref={cameraRef}
        className={styles.hiddenInput}
        type="file"
        accept="image/*,video/*"
        capture="environment"
        data-testid="story-picker-camera-input"
        onChange={(event) => {
          receive(event.target.files, album || "Cámara");
          event.target.value = "";
        }}
      />

      <header className={styles.head}>
        <button type="button" className={styles.icon} onClick={() => navigate(-1)} aria-label="Cerrar">
          <Icon name="close" size={22} />
        </button>
        <h1>Crear historia</h1>
        <button type="button" className={styles.icon} onClick={() => navigate("/ajustes")} aria-label="Ajustes">
          <Icon name="settings" size={20} />
        </button>
      </header>

      <nav className={styles.modes} aria-label="Tipos de historia">
        <button type="button" className={styles.mode} onClick={() => inputRef.current?.click()}>
          <span className={styles.modeArt}>
            <Icon name="photo_library" size={22} />
          </span>
          Galería
        </button>
        <button type="button" className={styles.mode} onClick={() => cameraRef.current?.click()}>
          <span className={styles.modeArt}>
            <Icon name="photo_camera" size={22} />
          </span>
          Cámara
        </button>
        <button
          type="button"
          className={styles.mode}
          onClick={() => continueToEditor("text")}
          data-testid="story-picker-text-mode"
        >
          <span className={styles.modeArt}>Aa</span>
          Texto
        </button>
      </nav>

      <div className={styles.strip}>
        <div className={styles.albumWrap}>
          <button
            type="button"
            className={styles.albumButton}
            onClick={() => setAlbumOpen((value) => !value)}
            aria-expanded={albumOpen}
            data-testid="story-picker-albums"
          >
            {album || (albumNames.length ? "Todos los álbumes" : "Selección actual")}
            <Icon name="expand_more" size={18} />
          </button>
          {albumOpen ? (
            <div className={styles.albumMenu} role="menu">
              <button
                type="button"
                role="menuitem"
                className={`${styles.albumItem} ${album === "" ? styles.albumItemActive : ""}`.trim()}
                onClick={() => {
                  setAlbum("");
                  setAlbumOpen(false);
                }}
              >
                Todos los álbumes
              </button>
              {albumNames.map((name) => (
                <button
                  key={name}
                  type="button"
                  role="menuitem"
                  className={`${styles.albumItem} ${album === name ? styles.albumItemActive : ""}`.trim()}
                  onClick={() => {
                    setAlbum(name);
                    setAlbumOpen(false);
                  }}
                >
                  {name}
                </button>
              ))}
            </div>
          ) : null}
        </div>
        <button
          type="button"
          className={`${styles.multi} ${multi ? styles.multiOn : ""}`.trim()}
          onClick={() => setMulti((value) => !value)}
          aria-pressed={multi}
          data-testid="story-picker-multi"
        >
          <Icon name={multi ? "done_all" : "filter_none"} size={18} />
          {multi ? "Varios" : "Uno"}
        </button>
      </div>

      {foldersAvailable ? (
        <button type="button" className={styles.folder} onClick={() => void browseFolder()} data-testid="story-picker-folder">
          <Icon name="folder_open" size={18} />
          {busy || "Abrir una carpeta del dispositivo"}
        </button>
      ) : (
        <p className={styles.hint} data-testid="story-picker-platform-note">
          Este navegador no permite leer la galería completa. Elige los archivos con el botón del
          dispositivo y aparecerán aquí, sin copiarse a ningún servidor.
        </p>
      )}

      {items.length === 0 ? (
        <div className={styles.empty} data-testid="story-picker-empty">
          <Icon name="photo_library" size={34} />
          <strong>Todavía no elegiste nada</strong>
          <p>Pulsa “Galería” para escoger fotos o videos del teléfono. Puedes elegir hasta {MAX_STORY_ITEMS}.</p>
        </div>
      ) : (
        <div className={styles.grid} data-testid="story-picker-grid" role="list">
          {visible.map((item, index) => (
            <div key={item.id} className={styles.tile} role="listitem" data-testid={`story-tile-${index}`}>
              {item.kind === "video" ? (
                <video src={item.url} muted playsInline preload="metadata" className={styles.thumb} />
              ) : (
                <img src={item.url} alt="" className={styles.thumb} />
              )}
              <span className={styles.order}>{index + 1}</span>
              <button
                type="button"
                className={styles.remove}
                aria-label={`Quitar ${item.file.name}`}
                onClick={() => removeItem(item.id)}
              >
                <Icon name="close" size={14} />
              </button>
              <span className={styles.badge}>
                {item.kind === "video" ? <Icon name="videocam" size={13} /> : null}
                {item.kind === "video" ? formatDuration(item.seconds) || "Video" : "Foto"}
              </span>
            </div>
          ))}
          <button type="button" className={styles.addTile} onClick={() => inputRef.current?.click()} aria-label="Añadir más">
            <Icon name="add" size={26} />
          </button>
        </div>
      )}

      {notice ? <p className={styles.notice}>{notice}</p> : null}
      {error ? (
        <p className={styles.error} role="alert">
          {error}
        </p>
      ) : null}

      <footer className={styles.footer}>
        <span className={styles.count} data-testid="story-picker-count">
          {items.length} de {MAX_STORY_ITEMS}
        </span>
        {items.length ? (
          <button type="button" className={styles.clear} onClick={() => clearItems()}>
            Limpiar
          </button>
        ) : null}
        <button
          type="button"
          className={styles.continue}
          onClick={() => continueToEditor("media")}
          disabled={items.length === 0}
          data-testid="story-picker-continue"
        >
          Continuar
        </button>
      </footer>
    </div>
  );
}
