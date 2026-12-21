import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useNavigate } from "react-router-dom";
import { useBack } from "../../lib/useBack";
import { Icon } from "../../components/foundation/Icon";
import { canBrowseFolders, formatDuration, readFolder, videoSeconds } from "./deviceGallery";
import { currentProvider, mergePages, PAGE_SIZE, selectionOrder, toggleSelection, type Album, type MediaItem, type PermissionState } from "./media";
import {
  addFiles,
  albums as albumsOf,
  clearDeviceSelection,
  clearItems,
  getDeviceSelection,
  getItems,
  setDeviceSelection,
  MAX_STORY_ITEMS,
  removeItem,
  subscribe,
  updateItem
} from "./pickerStore";
import styles from "./StoryPicker.module.css";

export function StoryPicker() {
  const navigate = useNavigate();
  const back = useBack("/crear");
  const selection = useSyncExternalStore(subscribe, getItems, getItems);
  const provider = useMemo(() => currentProvider(), []);
  const caps = useMemo(() => provider.capabilities(), [provider]);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const cameraRef = useRef<HTMLInputElement | null>(null);
  const measured = useRef<Set<string>>(new Set());

  const [multi, setMulti] = useState(true);
  const [albumOpen, setAlbumOpen] = useState(false);
  const [album, setAlbum] = useState("");
  const [albums, setAlbums] = useState<Album[]>([]);
  const [device, setDevice] = useState<MediaItem[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);
  const [permission, setPermission] = useState<PermissionState>("prompt");
  const [picked, setPicked] = useState<string[]>(() => getDeviceSelection());
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setDeviceSelection(picked);
  }, [picked]);

  const usingDevice = caps.browse && device.length > 0;
  const albumNames = usingDevice ? albums.map((entry) => entry.name) : albumsOf();
  const visibleSelection = album && !usingDevice ? selection.filter((item) => item.album === album) : selection;

  const load = useCallback(
    async (reset: boolean, nextAlbum = album) => {
      if (!caps.browse) return;
      setLoading(true);
      setError("");
      try {
        const page = await provider.list({
          albumId: nextAlbum || undefined,
          cursor: reset ? null : cursor,
          limit: PAGE_SIZE
        });
        setDevice((current) => (reset ? page.items : mergePages(current, page.items)));
        setCursor(page.cursor);
        setHasMore(page.hasMore);
        if (reset) {
          setAlbums(await provider.albums());
          setPermission(await provider.permission());
        }
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "No se pudo leer la galería.");
      } finally {
        setLoading(false);
      }
    },
    [album, caps.browse, cursor, provider]
  );

  // Primer acceso: permiso explícito y primera página; nunca se pide solo abrir.
  useEffect(() => {
    if (!caps.browse) {
      setPermission("unsupported");
      return;
    }
    // En web nunca se abre un diálogo al cargar: el usuario decide cuándo.
    if (provider.id !== "native") {
      setPermission(canBrowseFolders() ? "prompt" : "unsupported");
      return;
    }
    let cancelled = false;
    void (async () => {
      const state = await provider.requestPermission();
      if (cancelled) return;
      setPermission(state);
      if (state === "granted" || state === "partial") await load(true, "");
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [caps.browse, provider]);

  // MediaStore avisa por `liveUpdates`: al volver a la app se refresca.
  useEffect(() => {
    if (!caps.liveUpdates) return;
    const onVisible = () => {
      if (document.visibilityState === "visible") void load(true);
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [caps.liveUpdates, load]);

  // Carga explícita en bloques de 20: nunca se piden cientos de miniaturas.
  const loadMore = () => {
    if (loading || !hasMore) return;
    void load(false);
  };

  useEffect(() => {
    for (const item of selection) {
      if (item.kind !== "video" || item.seconds !== null || measured.current.has(item.id)) continue;
      measured.current.add(item.id);
      void videoSeconds(item.url).then((seconds) => {
        if (seconds !== null) updateItem(item.id, { seconds });
      });
    }
  }, [selection]);

  useEffect(() => () => provider.release(), [provider]);

  const receive = useCallback((files: FileList | null, fromAlbum = "") => {
    if (!files || !files.length) return;
    const { added, rejected } = addFiles(Array.from(files), fromAlbum);
    setError("");
    setNotice(rejected > 0 ? `Se añadieron ${added} archivo(s); el límite es ${MAX_STORY_ITEMS}.` : "");
  }, []);

  const toggleDevice = (item: MediaItem) => {
    const next = toggleSelection(picked, item.id, multi ? MAX_STORY_ITEMS : 1);
    setPicked(next);
    if (!multi && next.length) setNotice("Modo una pieza: toca Continuar para editar.");
  };

  const browseFolder = async () => {
    setBusy("Leyendo la carpeta del dispositivo…");
    setError("");
    try {
      const entries = await readFolder();
      if (!entries.length) {
        setError("Esa carpeta no tiene fotos ni videos compatibles.");
        return;
      }
      const { setFolderItems } = await import("./media/webProvider");
      setFolderItems(entries);
      setPicked([]);
      await load(true, album);
      setAlbums(await provider.albums());
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "No se pudo leer la carpeta.";
      setError(/abort|cancel/i.test(message) ? "" : message);
    } finally {
      setBusy("");
    }
  };

  const retryPermission = async () => {
    setLoading(true);
    const state = await provider.requestPermission();
    setPermission(state);
    if (state === "granted" || state === "partial") await load(true, album);
    setLoading(false);
  };

  const continueToEditor = async (mode: "media" | "text") => {
    if (mode === "text") {
      navigate("/crear/historia/editar?modo=texto");
      return;
    }
    if (usingDevice) {
      setBusy("Preparando las piezas elegidas…");
      setError("");
      try {
        const chosen = picked
          .map((id) => device.find((item) => item.id === id))
          .filter((item): item is MediaItem => Boolean(item));
        const files: File[] = [];
        for (const item of chosen) files.push(await provider.toFile(item));
        addFiles(files, album);
        navigate("/crear/historia/editar");
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "No se pudieron preparar las piezas.");
      } finally {
        setBusy("");
      }
      return;
    }
    navigate("/crear/historia/editar");
  };

  const selectionCount = usingDevice ? picked.length : selection.length;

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
        <button type="button" className={styles.icon} onClick={back} aria-label="Cerrar">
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
        <button type="button" className={styles.mode} onClick={() => void continueToEditor("text")} data-testid="story-picker-text-mode">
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
            {album || (albumNames.length ? "Todos los álbumes" : usingDevice ? "Recientes" : "Selección actual")}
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
                  if (caps.browse) void load(true, "");
                }}
              >
                {usingDevice ? "Recientes" : "Todos los álbumes"}
              </button>
              {albums.map((entry) => (
                <button
                  key={entry.id}
                  type="button"
                  role="menuitem"
                  className={`${styles.albumItem} ${album === entry.name ? styles.albumItemActive : ""}`.trim()}
                  onClick={() => {
                    setAlbum(entry.name);
                    setAlbumOpen(false);
                    if (caps.browse) void load(true, entry.name);
                  }}
                  data-testid={`story-album-${entry.name}`}
                >
                  {entry.name}
                  <small> · {entry.count}</small>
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

      {permission === "partial" ? (
        <p className={styles.hint} data-testid="story-permission-partial">
          Acceso parcial: Android solo permite ver las fotos y videos que autorizaste. Puedes ampliar
          el permiso desde los ajustes del teléfono.
        </p>
      ) : null}
      {permission === "denied" ? (
        <div className={styles.empty} data-testid="story-permission-denied">
          <Icon name="photo_library" size={30} />
          <strong>Sin acceso a la galería</strong>
          <p>GRIID necesita permiso de fotos y videos para mostrar tu galería. Puedes elegir archivos sueltos.</p>
          <button type="button" className={styles.clear} onClick={() => void retryPermission()}>
            Volver a pedir permiso
          </button>
        </div>
      ) : null}

      {caps.browse && permission !== "denied" ? (
        <button type="button" className={styles.folder} onClick={() => void browseFolder()} data-testid="story-picker-folder">
          <Icon name="folder_open" size={18} />
          {busy || (provider.id === "native" ? "Actualizar galería" : "Abrir una carpeta del dispositivo")}
        </button>
      ) : null}
      {!caps.browse ? (
        <p className={styles.hint} data-testid="story-picker-platform-note">
          {caps.reason ?? "Este navegador no permite leer la galería completa."} Elige los archivos con el
          botón del dispositivo y aparecerán aquí, sin copiarse a ningún servidor.
        </p>
      ) : null}

      {usingDevice ? (
        <div className={styles.grid} data-testid="story-device-grid" role="list">
          {device.map((item) => {
            const order = selectionOrder(picked, item.id);
            return (
              <button
                key={item.id}
                type="button"
                role="listitem"
                className={`${styles.tile} ${order ? styles.tilePicked : ""}`.trim()}
                aria-pressed={order > 0}
                aria-label={`${item.kind === "video" ? "Video" : "Foto"} ${item.name}`}
                onClick={() => toggleDevice(item)}
                data-testid={`story-device-tile-${item.id}`}
              >
                <img src={item.thumbUri} alt="" className={styles.thumb} loading="lazy" decoding="async" />
                {item.kind === "video" ? (
                  <span className={styles.play} aria-hidden="true">
                    <Icon name="play_arrow" size={16} />
                  </span>
                ) : null}
                {order ? <span className={styles.order}>{order}</span> : null}
                {item.kind === "video" ? (
                  <span className={styles.badge}>
                    <Icon name="videocam" size={12} />
                    {formatDuration(item.seconds) || "Video"}
                  </span>
                ) : null}
              </button>
            );
          })}
        </div>
      ) : null}
      {usingDevice ? (
        <div className={styles.moreWrap}>
          {hasMore ? (
            <button
              type="button"
              className={styles.more}
              onClick={loadMore}
              disabled={loading}
              aria-label="Ver más fotos y videos"
              data-testid="story-device-more"
            >
              <Icon name={loading ? "progress_activity" : "expand_more"} size={18} />
              {loading ? "Cargando más…" : `Ver más (${device.length} de la galería)`}
            </button>
          ) : device.length > 0 ? (
            <p className={styles.end} data-testid="story-device-end">
              No hay más archivos para mostrar.
            </p>
          ) : null}
        </div>
      ) : selection.length === 0 ? (
        <div className={styles.empty} data-testid="story-picker-empty">
          <Icon name="photo_library" size={34} />
          <strong>{caps.browse ? "Galería sin fotos visibles" : "Todavía no elegiste nada"}</strong>
          <p>
            {caps.browse
              ? "No hay fotos ni videos disponibles con el permiso actual. Puedes elegir archivos sueltos."
              : `Pulsa “Galería” para escoger fotos o videos del teléfono. Puedes elegir hasta ${MAX_STORY_ITEMS}.`}
          </p>
        </div>
      ) : (
        <div className={styles.grid} data-testid="story-picker-grid" role="list">
          {visibleSelection.map((item, index) => (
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
              {item.kind === "video" ? (
                <span className={styles.badge}>
                  <Icon name="videocam" size={12} />
                  {formatDuration(item.seconds) || "Video"}
                </span>
              ) : null}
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
          {selectionCount} de {MAX_STORY_ITEMS}
        </span>
        {selectionCount ? (
          <button
            type="button"
            className={styles.clear}
            onClick={() => {
              if (usingDevice) {
                setPicked([]);
                clearDeviceSelection();
              } else clearItems();
            }}
          >
            Limpiar
          </button>
        ) : null}
        <button
          type="button"
          className={styles.continue}
          onClick={() => void continueToEditor("media")}
          disabled={selectionCount === 0}
          data-testid="story-picker-continue"
        >
          {selectionCount > 0 ? `Continuar (${selectionCount})` : "Continuar"}
          <Icon name="arrow_forward" size={18} />
        </button>
      </footer>
    </div>
  );
}
