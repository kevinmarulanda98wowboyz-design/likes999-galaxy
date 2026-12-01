import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../../lib/api";
import { useSession } from "../../lib/session";
import { Icon } from "../../components/foundation/Icon";
import { MusicSheet } from "../music/MusicSheet";
import { StoryCanvas } from "./StoryCanvas";
import { StoryOverlayLayer } from "./StoryOverlayLayer";
import { bakeOverlays } from "./storyBake";
import {
  addSticker,
  addText,
  MAX_SIZE,
  MIN_SIZE,
  moveOverlay,
  OVERLAY_COLORS,
  raiseOverlay,
  removeOverlay,
  STICKERS,
  updateOverlay,
  type OverlayColor,
  type OverlayItem
} from "./storyOverlay";
import { canPublishStory, musicTagLabel, queueProgress, type StoryMusicSelection } from "./storyMath";
import { clearDeviceSelection, clearItems, getItems, subscribe } from "./pickerStore";
import styles from "./StoryStudio.module.css";

/** Primer fotograma del video como fondo: se decodifica una vez, en pequeño. */
async function posterFromVideo(url: string): Promise<string> {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    video.src = url;
    video.muted = true;
    video.playsInline = true;
    video.preload = "auto";
    video.onerror = () => resolve("");
    video.onloadeddata = () => {
      try {
        const width = 96;
        const height = Math.max(1, Math.round((video.videoHeight / Math.max(1, video.videoWidth)) * width));
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const context = canvas.getContext("2d");
        if (!context) return resolve("");
        context.drawImage(video, 0, 0, width, height);
        resolve(canvas.toDataURL("image/jpeg", 0.6));
      } catch {
        resolve("");
      }
    };
  });
}

const EFFECTS = [
  { id: "none", label: "Original", filter: "" },
  { id: "warm", label: "Cálido", filter: "saturate(1.15) sepia(0.18)" },
  { id: "cool", label: "Frío", filter: "saturate(1.05) hue-rotate(8deg) brightness(1.04)" },
  { id: "contrast", label: "Contraste", filter: "contrast(1.18) brightness(1.03)" }
] as const;

export function StoryStudio() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const queryClient = useQueryClient();
  const { user } = useSession();

  const stored = useSyncExternalStore(subscribe, getItems, getItems);
  const textMode = params.get("modo") === "texto";
  const [activeIndex, setActiveIndex] = useState(0);
  const [publishedCount, setPublishedCount] = useState(0);
  const [poster, setPoster] = useState("");
  const [body, setBody] = useState("");
  const [textOpen, setTextOpen] = useState(false);
  const [draftText, setDraftText] = useState("");
  const [stickerOpen, setStickerOpen] = useState(false);
  const [musicOpen, setMusicOpen] = useState(false);
  const [music, setMusic] = useState<StoryMusicSelection | null>(null);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState("");
  const [rights, setRights] = useState(false);
  const [effect, setEffect] = useState<(typeof EFFECTS)[number]["id"]>("none");
  const [effectsOpen, setEffectsOpen] = useState(false);
  const [overlaysByItem, setOverlaysByItem] = useState<Record<string, OverlayItem[]>>({});
  const [selectedOverlay, setSelectedOverlay] = useState<string | null>(null);
  const textRef = useRef<HTMLInputElement | null>(null);

  const items = textMode ? [] : stored;
  const picked = items[activeIndex] ?? null;
  const overlays = picked ? overlaysByItem[picked.id] ?? [] : [];
  const selected = overlays.find((item) => item.id === selectedOverlay) ?? null;
  const filter = EFFECTS.find((entry) => entry.id === effect)?.filter ?? "";
  const canStyle = !picked || picked.kind === "image";

  const musicStatus = useQuery({
    queryKey: ["music", "status"],
    queryFn: () => api.musicStatus(),
    staleTime: 60_000,
    retry: 1
  });
  const musicConfigured = Boolean(musicStatus.data?.configured);

  useEffect(() => {
    if (!user) navigate("/entrar?next=/crear/historia", { replace: true });
  }, [navigate, user]);

  useEffect(() => {
    if (!textMode && stored.length === 0) navigate("/crear/historia", { replace: true });
  }, [navigate, stored.length, textMode]);

  useEffect(() => {
    if (!picked || picked.kind !== "video") {
      setPoster("");
      return;
    }
    let cancelled = false;
    void posterFromVideo(picked.url).then((value) => {
      if (!cancelled) setPoster(value);
    });
    return () => {
      cancelled = true;
    };
  }, [picked]);

  const setOverlays = useCallback(
    (next: OverlayItem[]) => {
      if (!picked) return;
      setOverlaysByItem((current) => ({ ...current, [picked.id]: next }));
    },
    [picked]
  );

  const publish = useCallback(async () => {
    if (!textMode && !items.length) return;
    setPublishing(true);
    setError("");
    setPublishedCount(0);
    let done = 0;
    try {
      if (textMode) {
        await api.createStory({ body: body.trim(), media_url: "", media_kind: "image", rights_declared: false, music: null });
        navigate("/historias", { replace: true });
        return;
      }
      for (const item of items) {
        const itemOverlays = overlaysByItem[item.id] ?? [];
        const itemFilter = EFFECTS.find((entry) => entry.id === effect)?.filter ?? "";
        let upload: File = item.file;
        if (item.kind === "image" && (itemOverlays.length || itemFilter)) {
          upload = await bakeOverlays({ src: item.url, overlays: itemOverlays, filter: itemFilter });
        }
        const uploaded = await api.uploadStoryMedia(upload);
        await api.createStory({
          body: body.trim(),
          media_url: uploaded.media_key,
          media_kind: item.kind === "video" ? "video" : "image",
          rights_declared: item.kind === "video" ? rights : false,
          music: music
            ? {
                track_id: music.track_id,
                title: music.title,
                artists: music.artists,
                start_seconds: music.start_seconds,
                end_seconds: music.end_seconds
              }
            : null
        });
        done += 1;
        setPublishedCount(done);
      }
      clearItems();
      navigate("/historias", { replace: true });
    } catch (reason) {
      const detail =
        reason instanceof ApiError
          ? reason.message
          : reason instanceof Error
            ? reason.message
            : "No se pudo publicar la historia.";
      setError(textMode ? detail : `${detail} Publicadas ${queueProgress(done, items.length)}.`);
    } finally {
      await queryClient.invalidateQueries({ queryKey: ["stories"] });
      await queryClient.invalidateQueries({ queryKey: ["home"] });
      setPublishing(false);
    }
  }, [body, effect, items, music, navigate, overlaysByItem, queryClient, rights, textMode]);

  const hasVideo = items.some((item) => item.kind === "video");
  const publishable = useMemo(() => {
    if (textMode) return body.trim().length > 0 && !publishing;
    return (
      canPublishStory({
        mediaKey: items.length ? "picked" : "",
        uploading: false,
        publishing,
        musicConfigured,
        music
      }) && (!hasVideo || rights)
    );
  }, [body, hasVideo, items.length, music, musicConfigured, publishing, rights, textMode]);

  if (!user) return null;

  const commitText = () => {
    if (!picked) return;
    setOverlays(addText(overlays, draftText));
    setDraftText("");
    setTextOpen(false);
  };

  return (
    <div className={styles.page} data-testid="story-studio">
      <header className={styles.head}>
        <button
          type="button"
          className={styles.icon}
          onClick={() => navigate("/crear/historia")}
          aria-label="Volver al selector sin perder la selección"
          data-testid="story-back-to-picker"
        >
          <Icon name="chevron_left" size={24} />
        </button>
        <div className={styles.headTitle}>
          <span className={styles.eyebrow}>GRIID · Editor</span>
          <strong>{textMode ? "Historia de texto" : picked?.kind === "video" ? "Tu video" : "Tu foto"}</strong>
        </div>
        <button
          type="button"
          className={styles.icon}
          onClick={() => {
            clearItems();
            clearDeviceSelection();
            navigate("/historias");
          }}
          aria-label="Descartar historia"
        >
          <Icon name="close" size={20} />
        </button>
      </header>

      {!textMode && items.length > 1 ? (
        <div className={styles.strip} role="tablist" aria-label="Piezas de la historia" data-testid="story-queue">
          {items.map((item, index) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={index === activeIndex}
              aria-label={`Pieza ${index + 1} de ${items.length}`}
              className={`${styles.stripItem} ${index === activeIndex ? styles.stripItemActive : ""}`.trim()}
              onClick={() => {
                setActiveIndex(index);
                setSelectedOverlay(null);
              }}
            >
              {item.kind === "video" ? <Icon name="videocam" size={14} /> : <Icon name="photo" size={14} />}
              {index + 1}
            </button>
          ))}
        </div>
      ) : null}

      <div className={styles.stageWrap}>
        <div className={styles.stage} data-testid="story-stage">
          {textMode ? (
            <div className={styles.textStage}>
              <p>{body || "Escribe algo breve para tu historia"}</p>
              {music ? <span className={styles.textStageMusic}>{musicTagLabel(music)}</span> : null}
            </div>
          ) : picked ? (
            <>
              <StoryCanvas
                kind={picked.kind}
                src={picked.url}
                poster={poster}
                body={body}
                musicLabel={music ? musicTagLabel(music) : ""}
                filter={filter}
              />
              {canStyle ? (
                <StoryOverlayLayer
                  items={overlays}
                  selectedId={selectedOverlay}
                  onSelect={setSelectedOverlay}
                  onMove={(id, x, y) => setOverlays(moveOverlay(overlays, id, x, y))}
                />
              ) : null}
            </>
          ) : null}

          <div className={styles.rail} role="toolbar" aria-label="Herramientas de la historia">
            <button
              type="button"
              className={`${styles.railButton} ${textOpen ? styles.railButtonActive : ""}`.trim()}
              onClick={() => {
                setTextOpen((value) => !value);
                setStickerOpen(false);
                setEffectsOpen(false);
                window.setTimeout(() => textRef.current?.focus(), 40);
              }}
              disabled={textMode || !canStyle}
              data-testid="story-tool-text"
            >
              <Icon name="text_fields" size={20} />
              <span>Texto</span>
            </button>
            <button
              type="button"
              className={`${styles.railButton} ${stickerOpen ? styles.railButtonActive : ""}`.trim()}
              onClick={() => {
                setStickerOpen((value) => !value);
                setTextOpen(false);
                setEffectsOpen(false);
              }}
              disabled={textMode || !canStyle}
              data-testid="story-tool-sticker"
            >
              <Icon name="sentiment_satisfied" size={20} />
              <span>Stickers</span>
            </button>
            <button
              type="button"
              className={`${styles.railButton} ${effectsOpen ? styles.railButtonActive : ""}`.trim()}
              onClick={() => {
                setEffectsOpen((value) => !value);
                setTextOpen(false);
                setStickerOpen(false);
              }}
              disabled={textMode || !canStyle}
              data-testid="story-tool-effects"
            >
              <Icon name="auto_awesome" size={20} />
              <span>Efectos</span>
            </button>
            <button
              type="button"
              className={`${styles.railButton} ${music ? styles.railButtonActive : ""}`.trim()}
              onClick={() => setMusicOpen(true)}
              data-testid="story-tool-music"
            >
              <Icon name="music_note" size={20} />
              <span>Música</span>
            </button>
            <button type="button" className={styles.railButton} disabled title="Requiere búsqueda de usuarios en el servidor" data-testid="story-tool-mentions">
              <Icon name="alternate_email" size={20} />
              <span>Menciones</span>
              <span className={styles.soon}>Pronto</span>
            </button>
            <button type="button" className={styles.railButton} disabled title="El backend aún no guarda enlaces en historias" data-testid="story-tool-links">
              <Icon name="link" size={20} />
              <span>Enlace</span>
              <span className={styles.soon}>Pronto</span>
            </button>
            <button type="button" className={styles.railButton} disabled title="La privacidad por historia necesita una columna nueva en el servidor" data-testid="story-tool-privacy">
              <Icon name="lock" size={20} />
              <span>Privacidad</span>
              <span className={styles.soon}>Pronto</span>
            </button>
          </div>
        </div>
      </div>

      {!textMode && picked?.kind === "video" ? (
        <p className={styles.note} data-testid="story-video-note">
          El video se publica con su audio original. Los textos y stickers solo se pueden quemar en fotos,
          porque el servidor no recodifica video.
        </p>
      ) : null}

      {selected ? (
        <div className={styles.inspector} data-testid="story-overlay-inspector">
          <div className={styles.inspectorRow}>
            <label className={styles.sliderLabel}>
              Tamaño
              <input
                type="range"
                min={MIN_SIZE}
                max={MAX_SIZE}
                step={0.005}
                value={selected.size}
                onChange={(event) => setOverlays(updateOverlay(overlays, selected.id, { size: Number(event.target.value) }))}
              />
            </label>
            <div className={styles.swatches}>
              {OVERLAY_COLORS.map((color) => (
                <button
                  key={color}
                  type="button"
                  aria-label={`Color ${color}`}
                  aria-pressed={selected.color === color}
                  className={`${styles.swatch} ${selected.color === color ? styles.swatchActive : ""}`.trim()}
                  style={{ background: color }}
                  onClick={() => setOverlays(updateOverlay(overlays, selected.id, { color: color as OverlayColor }))}
                />
              ))}
            </div>
          </div>
          <div className={styles.inspectorRow}>
            {(["left", "center", "right"] as const).map((align) => (
              <button
                key={align}
                type="button"
                className={`${styles.mini} ${selected.align === align ? styles.miniActive : ""}`.trim()}
                aria-label={`Alinear ${align}`}
                onClick={() => setOverlays(updateOverlay(overlays, selected.id, { align }))}
              >
                {align === "left" ? "Izq" : align === "center" ? "Centro" : "Der"}
              </button>
            ))}
            <button type="button" className={styles.mini} onClick={() => setOverlays(raiseOverlay(overlays, selected.id, "front"))}>
              Al frente
            </button>
            <button type="button" className={styles.mini} onClick={() => setOverlays(raiseOverlay(overlays, selected.id, "back"))}>
              Al fondo
            </button>
            <button
              type="button"
              className={styles.miniDanger}
              onClick={() => {
                setOverlays(removeOverlay(overlays, selected.id));
                setSelectedOverlay(null);
              }}
              data-testid="story-overlay-delete"
            >
              Eliminar
            </button>
          </div>
        </div>
      ) : null}

      {textOpen ? (
        <div className={styles.sheet} role="dialog" aria-label="Añadir texto">
          <input
            ref={textRef}
            value={draftText}
            maxLength={120}
            onChange={(event) => setDraftText(event.target.value)}
            placeholder="Texto sobre la historia"
            data-testid="story-overlay-text"
            onKeyDown={(event) => {
              if (event.key === "Enter") commitText();
            }}
          />
          <button type="button" className={styles.sheetAction} onClick={commitText} disabled={!draftText.trim()}>
            Añadir
          </button>
        </div>
      ) : null}

      {stickerOpen ? (
        <div className={styles.sheet} role="dialog" aria-label="Stickers">
          <div className={styles.stickers}>
            {STICKERS.map((sticker) => (
              <button
                key={sticker}
                type="button"
                aria-label={`Sticker ${sticker}`}
                className={styles.sticker}
                onClick={() => {
                  setOverlays(addSticker(overlays, sticker));
                  setStickerOpen(false);
                }}
              >
                {sticker}
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {textMode ? (
        <label className={styles.textField}>
          <span>Texto de la historia</span>
          <textarea
            value={body}
            maxLength={280}
            rows={3}
            onChange={(event) => setBody(event.target.value)}
            placeholder="Escribe algo breve"
            data-testid="story-text-input"
          />
        </label>
      ) : null}

      {music ? (
        <div className={styles.musicChip}>
          <span className={styles.musicChipText}>
            <Icon name="music_note" size={16} />
            {musicTagLabel(music)}
          </span>
          <button type="button" className={styles.chipAction} onClick={() => setMusicOpen(true)}>
            Cambiar
          </button>
          <button type="button" className={styles.chipAction} onClick={() => setMusic(null)} aria-label="Quitar música">
            Quitar
          </button>
        </div>
      ) : null}

      {!textMode && picked?.kind === "video" ? (
        <label className={styles.rightsRow} data-testid="story-rights-declaration">
          <input type="checkbox" checked={rights} onChange={(event) => setRights(event.target.checked)} />
          <span>
            Declaro que tengo autorización para usar este video y su audio o música. La biblioteca de GRIID es
            opcional y no se sustituye tu audio original.
          </span>
        </label>
      ) : null}

      {error ? (
        <p className={styles.error} role="alert">
          {error}
        </p>
      ) : null}

      {effectsOpen ? (
        <div className={styles.sheet} role="dialog" aria-label="Efectos y filtros" data-testid="story-effects-sheet">
          <span className={styles.sheetTitle}>Efectos y filtros</span>
          <div className={styles.effects} role="group" aria-label="Efectos">
            {EFFECTS.map((entry) => (
              <button
                key={entry.id}
                type="button"
                className={`${styles.effect} ${effect === entry.id ? styles.effectActive : ""}`.trim()}
                aria-pressed={effect === entry.id}
                disabled={!canStyle}
                onClick={() => setEffect(entry.id)}
              >
                {entry.label}
              </button>
            ))}
          </div>
          {!canStyle ? <p className={styles.sheetNote}>Los filtros solo se aplican a fotos.</p> : null}
        </div>
      ) : null}

      <div className={styles.publishBar}>
        <span className={styles.publishHint}>
          {textMode
            ? "Historia de solo texto"
            : items.length > 1
              ? `${items.length} piezas en esta historia`
              : "Se publica en Historias y dura 24 h"}
        </span>
        <button
          type="button"
          className={styles.publish}
          onClick={() => void publish()}
          disabled={!publishable}
          data-testid="story-publish"
        >
          {publishing
            ? `Publicando ${queueProgress(publishedCount + 1, Math.max(1, items.length))}…`
            : textMode
              ? "Compartir historia"
              : items.length > 1
                ? `Compartir ${items.length} historias`
                : "Compartir historia"}
        </button>
      </div>

      {music && !musicConfigured ? (
        <p className={styles.note}>
          La biblioteca musical no está configurada en este despliegue: quita la música para publicar.
        </p>
      ) : null}

      {musicOpen ? (
        <MusicSheet
          current={music}
          maxSeconds={30}
          onClose={() => setMusicOpen(false)}
          onConfirm={(selection) => {
            setMusic(selection);
            setMusicOpen(false);
          }}
        />
      ) : null}
    </div>
  );
}
