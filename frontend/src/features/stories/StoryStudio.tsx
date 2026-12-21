import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type PointerEvent as ReactPointerEvent,
  type ReactNode
} from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useBack } from "../../lib/useBack";
import { Icon } from "../../components/foundation/Icon";
import { StoryCanvas } from "./StoryCanvas";
import { StoryLayerView } from "./StoryLayerView";
import { StoryMusicSheet } from "./StoryMusicSheet";
import { blobToFile, renderStoryImage, renderStoryPoster } from "./storyExport";
import {
  addLocationLayer,
  addStickerLayer,
  addTextLayer,
  addTimeLayer,
  clamp,
  cycleAlign,
  cycleHighlight,
  cycleStyle,
  MAX_LAYERS,
  MAX_TEXT,
  raiseLayer,
  removeLayer,
  setText,
  STICKERS,
  updateLayer,
  type StoryLayer
} from "./storyLayers";
import { audioWindowMs, formatMs, type StoryAudio } from "./storyMusic";
import { clearDraft, clearDrafts, loadLatestDraft, saveDraft } from "./storyDrafts";
import {
  clampStoryMedia,
  DEFAULT_STORY_MEDIA,
  queueProgress,
  type StoryMediaTransform
} from "./storyMath";
import {
  clearDeviceSelection,
  clearItems as clearPickedItems,
  getItems,
  setItems as setPickedItems,
  subscribe,
  type PickedItem
} from "./pickerStore";
import styles from "./StoryStudio.module.css";

type ItemDraft = { layers: StoryLayer[]; audio: StoryAudio | null; media: StoryMediaTransform };
type HistoryEntry = { itemId: string; layers: StoryLayer[] };
type Gesture = {
  id: string;
  mode: "drag" | "pinch";
  startX: number;
  startY: number;
  startLayer: StoryLayer;
  dist: number;
  angle: number;
};
type MediaGesture = {
  mode: "pan" | "pinch";
  startX: number;
  startY: number;
  startMedia: StoryMediaTransform;
  dist: number;
};

const EMPTY_DRAFT: ItemDraft = { layers: [], audio: null, media: DEFAULT_STORY_MEDIA };

/** Fotograma 9:16 del video, recortado como el export (cover). */
async function posterFromVideo(url: string, width = 360, height = 640): Promise<string> {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    video.src = url;
    video.muted = true;
    video.playsInline = true;
    video.preload = "auto";
    const fail = () => resolve("");
    video.onerror = fail;
    video.onloadeddata = () => {
      try {
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const context = canvas.getContext("2d");
        if (!context) return fail();
        const scale = Math.max(width / video.videoWidth, height / video.videoHeight);
        const drawWidth = video.videoWidth * scale;
        const drawHeight = video.videoHeight * scale;
        context.drawImage(video, (width - drawWidth) / 2, (height - drawHeight) / 2, drawWidth, drawHeight);
        resolve(canvas.toDataURL("image/jpeg", 0.82));
      } catch {
        fail();
      }
    };
  });
}

async function dataUrlToFile(value: string, name: string): Promise<File> {
  const response = await fetch(value);
  const blob = await response.blob();
  return new File([blob], name, { type: blob.type || "image/jpeg" });
}

function audioErrorMessage(reason: unknown): string {
  if (reason instanceof DOMException && reason.name === "NotAllowedError") {
    return "El navegador bloqueó el audio. Toca reproducir otra vez.";
  }
  return "No se pudo reproducir la pista. Revisa la conexión.";
}

function BottomSheet({
  title,
  onClose,
  children
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div className={styles.sheetBackdrop} role="presentation" onClick={onClose}>
      <div
        className={styles.sheetCard}
        role="dialog"
        aria-label={title}
        onClick={(event) => event.stopPropagation()}
      >
        <span className={styles.sheetTitle}>{title}</span>
        {children}
      </div>
    </div>
  );
}

export function StoryStudio() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user } = useSession();
  const items = useSyncExternalStore(subscribe, getItems, getItems);

  const [activeIndex, setActiveIndex] = useState(0);
  const [drafts, setDrafts] = useState<Record<string, ItemDraft>>({});
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [textOpen, setTextOpen] = useState(false);
  const [textEditId, setTextEditId] = useState<string | null>(null);
  const [textValue, setTextValue] = useState("");
  const [stickerOpen, setStickerOpen] = useState(false);
  const [mediaOpen, setMediaOpen] = useState(false);
  const [locationOpen, setLocationOpen] = useState(false);
  const [locationValue, setLocationValue] = useState("");
  const [musicOpen, setMusicOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [discardOpen, setDiscardOpen] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [publishedCount, setPublishedCount] = useState(0);
  const [error, setError] = useState("");
  const [rights, setRights] = useState(false);
  const [audioPlaying, setAudioPlaying] = useState(false);
  const [musicError, setMusicError] = useState("");
  const [toast, setToast] = useState("");
  const [videoPoster, setVideoPoster] = useState("");
  const [guides, setGuides] = useState({ v: false, h: false });
  const [restoring, setRestoring] = useState(true);
  const [historyTick, setHistoryTick] = useState(0);

  const stageRef = useRef<HTMLDivElement | null>(null);
  const pointersRef = useRef(new Map<number, { x: number; y: number }>());
  const gestureRef = useRef<Gesture | null>(null);
  const mediaGestureRef = useRef<MediaGesture | null>(null);
  const historyRef = useRef<HistoryEntry[]>([]);
  const redoRef = useRef<HistoryEntry[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const toastTimer = useRef<number | undefined>(undefined);
  const draftsRef = useRef(drafts);
  draftsRef.current = drafts;

  const picked = items[activeIndex] ?? null;
  const activeDraft = picked ? drafts[picked.id] ?? EMPTY_DRAFT : EMPTY_DRAFT;
  const layers = activeDraft.layers;
  const audio = activeDraft.audio;
  const media = activeDraft.media;
  const layersRef = useRef(layers);
  layersRef.current = layers;
  const mediaRef = useRef(media);
  mediaRef.current = media;
  const selectedLayer = layers.find((layer) => layer.id === selectedId) ?? null;
  const hasVideo = items.some((item) => item.kind === "video");

  const back = useBack("/crear/historia");
  const notify = useCallback((message: string) => {
    setToast(message);
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(""), 2400);
  }, []);

  const updateDraft = useCallback((itemId: string, patch: Partial<ItemDraft>) => {
    setDrafts((prev) => ({
      ...prev,
      [itemId]: { ...(prev[itemId] ?? EMPTY_DRAFT), ...patch }
    }));
  }, []);

  const commit = useCallback(
    (next: StoryLayer[]) => {
      if (!picked) return;
      historyRef.current = [
        ...historyRef.current.slice(-39),
        { itemId: picked.id, layers: layersRef.current }
      ];
      redoRef.current = [];
      updateDraft(picked.id, { layers: next });
      setHistoryTick((value) => value + 1);
    },
    [picked, updateDraft]
  );

  const applyPatch = useCallback(
    (id: string, patch: Partial<Pick<StoryLayer, "x" | "y" | "scale" | "rotate">>) => {
      if (!picked) return;
      setDrafts((prev) => {
        const draft = prev[picked.id] ?? EMPTY_DRAFT;
        return {
          ...prev,
          [picked.id]: { ...draft, layers: updateLayer(draft.layers, id, patch) }
        };
      });
    },
    [picked]
  );

  const setMedia = useCallback(
    (patch: Partial<StoryMediaTransform>) => {
      if (!picked) return;
      setDrafts((prev) => {
        const draft = prev[picked.id] ?? EMPTY_DRAFT;
        return {
          ...prev,
          [picked.id]: { ...draft, media: clampStoryMedia({ ...draft.media, ...patch }) }
        };
      });
    },
    [picked]
  );

  const undo = useCallback(() => {
    const entry = historyRef.current.pop();
    if (!entry) return;
    const current = draftsRef.current[entry.itemId]?.layers ?? [];
    redoRef.current.push({ itemId: entry.itemId, layers: current });
    updateDraft(entry.itemId, { layers: entry.layers });
    const index = items.findIndex((item) => item.id === entry.itemId);
    if (index >= 0) setActiveIndex(index);
    setSelectedId(null);
    setHistoryTick((value) => value + 1);
  }, [items, updateDraft]);

  const redo = useCallback(() => {
    const entry = redoRef.current.pop();
    if (!entry) return;
    const current = draftsRef.current[entry.itemId]?.layers ?? [];
    historyRef.current.push({ itemId: entry.itemId, layers: current });
    updateDraft(entry.itemId, { layers: entry.layers });
    const index = items.findIndex((item) => item.id === entry.itemId);
    if (index >= 0) setActiveIndex(index);
    setSelectedId(null);
    setHistoryTick((value) => value + 1);
  }, [items, updateDraft]);

  useEffect(() => {
    if (!user) navigate("/entrar?next=/crear/historia", { replace: true });
  }, [navigate, user]);

  useEffect(() => {
    if (items.length) {
      setRestoring(false);
      return;
    }
    let cancelled = false;
    void loadLatestDraft().then((draft) => {
      if (cancelled) return;
      if (draft?.file) {
        const file =
          draft.file instanceof File
            ? draft.file
            : new File([draft.file], draft.fileName, { type: draft.fileType });
        const item: PickedItem = {
          id: draft.id,
          file,
          kind: draft.kind,
          url: URL.createObjectURL(file),
          seconds: null,
          album: draft.album
        };
        setDrafts({
          [draft.id]: {
            layers: draft.layers,
            audio: draft.audio,
            media: clampStoryMedia(draft.media)
          }
        });
        setPickedItems([item]);
        notify("Borrador recuperado");
      }
      setRestoring(false);
    });
    return () => {
      cancelled = true;
    };
  }, [items.length, notify]);

  useEffect(() => {
    if (user && !restoring && items.length === 0) navigate("/crear/historia", { replace: true });
  }, [items.length, navigate, restoring, user]);

  useEffect(() => {
    setDrafts((prev) => {
      let changed = false;
      const next = { ...prev };
      for (const item of items) {
        if (!next[item.id]) {
          next[item.id] = { layers: [], audio: null, media: DEFAULT_STORY_MEDIA };
          changed = true;
        }
      }
      return changed ? next : prev;
    });
    if (activeIndex >= items.length) setActiveIndex(Math.max(0, items.length - 1));
  }, [activeIndex, items]);

  useEffect(() => {
    mediaGestureRef.current = null;
    gestureRef.current = null;
    pointersRef.current.clear();
    setGuides({ v: false, h: false });
  }, [picked?.id]);

  useEffect(() => {
    if (!picked || picked.kind !== "video") {
      setVideoPoster("");
      return;
    }
    let cancelled = false;
    void posterFromVideo(picked.url).then((value) => {
      if (!cancelled) setVideoPoster(value);
    });
    return () => {
      cancelled = true;
    };
  }, [picked]);

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
      window.clearTimeout(toastTimer.current);
    };
  }, []);

  useEffect(() => {
    if (!items.length) return;
    const timer = window.setTimeout(() => {
      for (const item of items) {
        const draft = draftsRef.current[item.id];
        if (!draft) continue;
        void saveDraft({
          id: item.id,
          file: item.file,
          fileName: item.file.name,
          fileType: item.file.type,
          kind: item.kind,
          album: item.album,
          layers: draft.layers,
          audio: draft.audio,
          media: draft.media,
          updatedAt: Date.now()
        });
      }
    }, 800);
    return () => window.clearTimeout(timer);
  }, [drafts, items]);

  useEffect(() => {
    const element = audioRef.current;
    if (!element) return;
    element.pause();
    setAudioPlaying(false);
    setMusicError("");
    if (audio) {
      element.src = audio.previewUrl;
      element.load();
      try {
        element.currentTime = audio.startMs / 1000;
      } catch {
        // El navegador corrige al cargar metadata.
      }
    }
  }, [audio?.previewUrl, audio?.startMs]);

  const selectedText = selectedLayer?.kind === "text" ? selectedLayer : null;

  const openText = () => {
    if (selectedText) {
      setTextEditId(selectedText.id);
      setTextValue(selectedText.text);
    } else {
      setTextEditId(null);
      setTextValue("");
    }
    setTextOpen(true);
  };

  const confirmText = () => {
    const clean = textValue.replace(/\s+/g, " ").trim();
    if (!clean) {
      setTextOpen(false);
      return;
    }
    if (!textEditId && layers.length >= MAX_LAYERS) {
      notify(`Máximo ${MAX_LAYERS} capas por historia.`);
      return;
    }
    const next = textEditId ? setText(layers, textEditId, clean) : addTextLayer(layers, clean);
    commit(next);
    setSelectedId(textEditId ?? next[next.length - 1]?.id ?? null);
    setTextOpen(false);
  };

  const addSticker = (sticker: string) => {
    if (layers.length >= MAX_LAYERS) {
      notify(`Máximo ${MAX_LAYERS} capas por historia.`);
      return;
    }
    const next = addStickerLayer(layers, sticker);
    commit(next);
    setSelectedId(next[next.length - 1]?.id ?? null);
    setStickerOpen(false);
  };

  const addTime = () => {
    if (layers.length >= MAX_LAYERS) {
      notify(`Máximo ${MAX_LAYERS} capas por historia.`);
      return;
    }
    const next = addTimeLayer(layers);
    commit(next);
    setSelectedId(next[next.length - 1]?.id ?? null);
  };

  const confirmLocation = () => {
    if (layers.length >= MAX_LAYERS) {
      notify(`Máximo ${MAX_LAYERS} capas por historia.`);
      return;
    }
    const next = addLocationLayer(layers, locationValue);
    if (next.length === layers.length) return;
    commit(next);
    setSelectedId(next[next.length - 1]?.id ?? null);
    setLocationOpen(false);
    setLocationValue("");
  };

  const deleteSelected = () => {
    if (!selectedId) return;
    commit(removeLayer(layers, selectedId));
    setSelectedId(null);
  };

  const cycleText = (kind: "highlight" | "style" | "align") => {
    if (!selectedText) return;
    const next =
      kind === "highlight"
        ? cycleHighlight(layers, selectedText.id)
        : kind === "style"
          ? cycleStyle(layers, selectedText.id)
          : cycleAlign(layers, selectedText.id);
    commit(next);
  };

  const onLayerDoubleClick = (id: string) => {
    const layer = layersRef.current.find((entry) => entry.id === id);
    if (layer?.kind === "text") commit(cycleHighlight(layersRef.current, id));
  };

  const beginLayerGesture = (event: ReactPointerEvent<HTMLDivElement>, id: string) => {
    event.stopPropagation();
    const stage = stageRef.current;
    if (!stage) return;
    stage.setPointerCapture(event.pointerId);
    pointersRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const gestureId = gestureRef.current?.id ?? id;
    const layer = layersRef.current.find((entry) => entry.id === gestureId);
    if (!layer) return;
    setSelectedId(gestureId);
    if (pointersRef.current.size === 1) {
      historyRef.current = [
        ...historyRef.current.slice(-39),
        { itemId: picked!.id, layers: layersRef.current }
      ];
      redoRef.current = [];
      setHistoryTick((value) => value + 1);
      gestureRef.current = {
        id: gestureId,
        mode: "drag",
        startX: event.clientX,
        startY: event.clientY,
        startLayer: { ...layer },
        dist: 0,
        angle: 0
      };
      return;
    }
    const [a, b] = [...pointersRef.current.values()];
    gestureRef.current = {
      id: gestureId,
      mode: "pinch",
      startX: event.clientX,
      startY: event.clientY,
      startLayer: { ...layer },
      dist: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)),
      angle: Math.atan2(b.y - a.y, b.x - a.x)
    };
  };

  const onStagePointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if ((event.target as Element).closest("[data-story-layer]")) return;
    const stage = stageRef.current;
    if (!stage) return;
    if (gestureRef.current && pointersRef.current.size === 1) {
      stage.setPointerCapture(event.pointerId);
      pointersRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
      const [a, b] = [...pointersRef.current.values()];
      const layer = layersRef.current.find((entry) => entry.id === gestureRef.current!.id);
      if (!layer) return;
      gestureRef.current = {
        ...gestureRef.current,
        mode: "pinch",
        startLayer: { ...layer },
        dist: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)),
        angle: Math.atan2(b.y - a.y, b.x - a.x)
      };
      return;
    }
    if (picked?.kind === "image") {
      stage.setPointerCapture(event.pointerId);
      pointersRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
      setSelectedId(null);
      if (pointersRef.current.size === 1) {
        mediaGestureRef.current = {
          mode: "pan",
          startX: event.clientX,
          startY: event.clientY,
          startMedia: { ...mediaRef.current },
          dist: 0
        };
        return;
      }
      const [a, b] = [...pointersRef.current.values()];
      mediaGestureRef.current = {
        mode: "pinch",
        startX: event.clientX,
        startY: event.clientY,
        startMedia: { ...mediaRef.current },
        dist: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y))
      };
      return;
    }
    setSelectedId(null);
  };

  const onStagePointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!pointersRef.current.has(event.pointerId)) return;
    pointersRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const stage = stageRef.current;
    if (!stage) return;
    const rect = stage.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const mediaGesture = mediaGestureRef.current;
    if (mediaGesture) {
      if (mediaGesture.mode === "pinch" && pointersRef.current.size >= 2) {
        const [a, b] = [...pointersRef.current.values()];
        const dist = Math.max(1, Math.hypot(a.x - b.x, a.y - b.y));
        setMedia({ scale: mediaGesture.startMedia.scale * (dist / mediaGesture.dist) });
        return;
      }
      const dx = (event.clientX - mediaGesture.startX) / rect.width;
      const dy = (event.clientY - mediaGesture.startY) / rect.height;
      setMedia({
        x: mediaGesture.startMedia.x + dx,
        y: mediaGesture.startMedia.y + dy
      });
      return;
    }
    const gesture = gestureRef.current;
    if (!gesture) return;
    if (gesture.mode === "pinch" && pointersRef.current.size >= 2) {
      const [a, b] = [...pointersRef.current.values()];
      const dist = Math.max(1, Math.hypot(a.x - b.x, a.y - b.y));
      const angle = Math.atan2(b.y - a.y, b.x - a.x);
      applyPatch(gesture.id, {
        scale: gesture.startLayer.scale * (dist / gesture.dist),
        rotate: gesture.startLayer.rotate + (angle - gesture.angle)
      });
      return;
    }
    const dx = (event.clientX - gesture.startX) / rect.width;
    const dy = (event.clientY - gesture.startY) / rect.height;
    const nx = clamp(gesture.startLayer.x + dx, -0.2, 1.2);
    const ny = clamp(gesture.startLayer.y + dy, -0.2, 1.2);
    const sx = Math.abs(nx - 0.5) < 0.015 ? 0.5 : nx;
    const sy = Math.abs(ny - 0.5) < 0.015 ? 0.5 : ny;
    setGuides({ v: sx === 0.5, h: sy === 0.5 });
    applyPatch(gesture.id, { x: sx, y: sy });
  };

  const onStagePointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    pointersRef.current.delete(event.pointerId);
    if (mediaGestureRef.current) {
      if (pointersRef.current.size === 0) {
        mediaGestureRef.current = null;
        return;
      }
      if (pointersRef.current.size === 1) {
        const [point] = [...pointersRef.current.values()];
        mediaGestureRef.current = {
          mode: "pan",
          startX: point.x,
          startY: point.y,
          startMedia: { ...mediaRef.current },
          dist: 0
        };
      }
      return;
    }
    if (pointersRef.current.size === 0) {
      gestureRef.current = null;
      setGuides({ v: false, h: false });
      return;
    }
    if (pointersRef.current.size === 1 && gestureRef.current) {
      const [point] = [...pointersRef.current.values()];
      const layer = layersRef.current.find((entry) => entry.id === gestureRef.current!.id);
      if (layer) {
        gestureRef.current = {
          ...gestureRef.current,
          mode: "drag",
          startX: point.x,
          startY: point.y,
          startLayer: { ...layer },
          dist: 0,
          angle: 0
        };
      }
    }
  };

  const toggleMusicPreview = () => {
    const element = audioRef.current;
    if (!audio || !element) {
      setMusicError("Esta pista no trae una previsualización reproducible.");
      return;
    }
    if (!element.paused) {
      element.pause();
      return;
    }
    setMusicError("");
    element.currentTime = audio.startMs / 1000;
    void element.play().catch((reason: unknown) => {
      setAudioPlaying(false);
      setMusicError(audioErrorMessage(reason));
    });
  };

  const publish = useCallback(async () => {
    if (!items.length) return;
    setPublishing(true);
    setError("");
    setPublishedCount(0);
    let done = 0;
    try {
      for (const item of items) {
        const draft = draftsRef.current[item.id] ?? EMPTY_DRAFT;
        if (item.kind === "image" && item.file.size > 8 * 1024 * 1024) {
          throw new Error("La imagen supera 8 MB. Elige una más ligera.");
        }
        let mediaKey = "";
        let posterKey = "";
        let mediaKind: "image" | "video" = "image";
        if (item.kind === "video") {
          const uploaded = await api.uploadStoryMedia(item.file);
          mediaKey = uploaded.media_key;
          mediaKind = "video";
          const poster = await posterFromVideo(item.url);
          if (poster) {
            const posterFile = await dataUrlToFile(poster, `${item.id}-poster.jpg`);
            const uploadedPoster = await api.uploadStoryMedia(posterFile);
            posterKey = uploadedPoster.media_key;
          }
        } else {
          const image = await renderStoryImage(item.url, draft.layers, draft.media);
          const poster = await renderStoryPoster(item.url, draft.layers, draft.media);
          const uploaded = await api.uploadStoryMedia(blobToFile(image, `${item.id}.jpg`));
          const uploadedPoster = await api.uploadStoryMedia(blobToFile(poster, `${item.id}-poster.jpg`));
          mediaKey = uploaded.media_key;
          posterKey = uploadedPoster.media_key;
          mediaKind = "image";
        }
        await api.createStory({
          body: "",
          media_url: mediaKey,
          poster_url: posterKey,
          media_kind: mediaKind,
          layers: draft.layers,
          audio: draft.audio,
          visibility: "public",
          rights_declared: item.kind === "video" ? rights : false
        });
        await clearDraft(item.id);
        done += 1;
        setPublishedCount(done);
      }
      await queryClient.invalidateQueries({ queryKey: ["stories"] });
      await queryClient.invalidateQueries({ queryKey: ["home"] });
      clearPickedItems();
      clearDeviceSelection();
      await clearDrafts();
      notify(items.length > 1 ? `Publicadas ${items.length} historias` : "Historia publicada");
      await new Promise((resolve) => window.setTimeout(resolve, 650));
      navigate("/historias", { replace: true });
    } catch (reason) {
      const detail =
        reason instanceof ApiError
          ? reason.message
          : reason instanceof Error
            ? reason.message
            : "No se pudo publicar la historia.";
      if (done) {
        const remaining = items.slice(done);
        setPickedItems(remaining);
        setActiveIndex(0);
        setPublishedCount(0);
      }
      setError(`${detail} Publicadas ${queueProgress(done, items.length)}.`);
    } finally {
      setPublishing(false);
    }
  }, [items, navigate, notify, queryClient, rights]);

  const discard = async () => {
    await clearDrafts();
    clearPickedItems();
    clearDeviceSelection();
    navigate("/crear/historia", { replace: true });
  };

  const publishable = items.length > 0 && !publishing && (!hasVideo || rights);
  const audioClip = useMemo(() => audioWindowMs(audio), [audio]);

  if (!user) return null;

  return (
    <div className={styles.page} data-testid="story-studio">
      <header className={styles.topBar}>
        <button
          type="button"
          className={styles.iconBtn}
          onClick={back}
          aria-label="Volver a la galería"
        >
          <Icon name="arrow_back" size={22} />
        </button>
        <div className={styles.titleBlock}>
          <span className={styles.eyebrow}>GRIID Stories</span>
          <strong>
            {items.length > 1 ? `Pieza ${activeIndex + 1} de ${items.length}` : "Nueva historia"}
          </strong>
        </div>
        <button
          type="button"
          className={styles.iconBtn}
          onClick={() => setMoreOpen(true)}
          aria-label="Opciones de la historia"
          data-testid="story-more"
        >
          <Icon name="more_horiz" size={22} />
        </button>
      </header>

      <div className={styles.stageShell}>
        <div
          ref={stageRef}
          className={styles.stage}
          data-testid="story-stage"
          data-pinch-zoom
          onPointerDown={onStagePointerDown}
          onPointerMove={onStagePointerMove}
          onPointerUp={onStagePointerUp}
          onPointerCancel={onStagePointerUp}
        >
          {picked ? (
            <StoryCanvas
              kind={picked.kind}
              src={picked.url}
              poster={picked.kind === "video" ? videoPoster : undefined}
              fit={picked.kind === "image" ? "contain" : "cover"}
              media={picked.kind === "image" ? media : undefined}
              overlay={
                <StoryLayerView
                  layers={layers}
                  selectedId={selectedId}
                  interactive
                  onSelect={setSelectedId}
                  onPointerDownLayer={beginLayerGesture}
                  onDoubleClickLayer={onLayerDoubleClick}
                />
              }
            />
          ) : null}
          <div className={styles.guides} aria-hidden="true">
            <i data-v={guides.v} />
            <i data-h={guides.h} />
          </div>
        </div>
      </div>

      <div className={styles.bottomDock}>
        {audio ? (
          <div className={styles.musicBar} data-testid="story-music-bar">
            <button
              type="button"
              className={styles.musicMain}
              onClick={() => setMusicOpen(true)}
              aria-label="Cambiar la música de la historia"
            >
              <span className={styles.artwork}>
                {audio.artwork ? <img src={audio.artwork} alt="" /> : <Icon name="music_note" size={16} />}
              </span>
              <span className={styles.musicCopy}>
                <strong>{audio.title || "Pista sin título"}</strong>
                <small>{audio.artist || "Artista no informado"}</small>
              </span>
              <span className={styles.musicTime}>
                {formatMs(audioClip.start)}–{formatMs(audioClip.end)}
              </span>
            </button>
            <button
              type="button"
              className={styles.musicPlay}
              onClick={toggleMusicPreview}
              aria-label={audioPlaying ? "Pausar la música" : "Escuchar la música"}
              data-testid="story-music-toggle"
            >
              <Icon name={audioPlaying ? "pause" : "play_arrow"} size={22} />
            </button>
            <audio
              ref={audioRef}
              className={styles.hiddenAudio}
              src={audio.previewUrl}
              preload="auto"
              playsInline
              onPlay={() => setAudioPlaying(true)}
              onPause={() => setAudioPlaying(false)}
              onEnded={() => setAudioPlaying(false)}
              onError={() => {
                setAudioPlaying(false);
                setMusicError("No se pudo reproducir el audio de esta pista.");
              }}
              onTimeUpdate={(event) => {
                const element = event.currentTarget;
                if (element.currentTime >= audioClip.end / 1000) {
                  element.currentTime = audioClip.start / 1000;
                }
              }}
            />
          </div>
        ) : null}

        {musicError ? <p className={styles.error} role="alert">{musicError}</p> : null}

        {selectedText ? (
          <div className={styles.inspector} data-testid="story-text-inspector">
            <button type="button" className={styles.inspectorBtn} onClick={() => cycleText("style")} aria-label="Cambiar tipografía">
              <strong>Aa</strong>
            </button>
            <button type="button" className={styles.inspectorBtn} onClick={() => cycleText("align")} aria-label="Cambiar alineación">
              <Icon name="format_align_center" size={18} />
            </button>
            <button type="button" className={styles.inspectorBtn} onClick={() => cycleText("highlight")} aria-label="Cambiar fondo del texto">
              <Icon name="format_color_fill" size={18} />
            </button>
            <button type="button" className={styles.inspectorBtn} onClick={openText} aria-label="Editar texto">
              <Icon name="edit" size={18} />
            </button>
            <button type="button" className={styles.inspectorBtn} onClick={() => commit(raiseLayer(layers, selectedText.id, "front"))} aria-label="Traer al frente">
              <Icon name="flip_to_front" size={18} />
            </button>
            <button type="button" className={`${styles.inspectorBtn} ${styles.inspectorDanger}`} onClick={deleteSelected} aria-label="Eliminar capa">
              <Icon name="delete" size={18} />
            </button>
          </div>
        ) : null}

        {picked?.kind === "video" ? (
          <label className={styles.rightsRow} data-testid="story-rights-declaration">
            <input type="checkbox" checked={rights} onChange={(event) => setRights(event.target.checked)} />
            <span>Declaro que tengo autorización para usar este video y su audio.</span>
          </label>
        ) : null}

        {error ? <p className={styles.error} role="alert">{error}</p> : null}

        <nav className={styles.toolRow} aria-label="Herramientas de la historia">
          <button type="button" className={`${styles.tool} ${audio ? styles.toolActive : ""}`.trim()} onClick={() => setMusicOpen(true)} data-testid="story-tool-music">
            <span className={styles.toolCircle}><Icon name="music_note" size={21} /></span>
            <span className={styles.toolLabel}>Música</span>
          </button>
          <button type="button" className={`${styles.tool} ${selectedText ? styles.toolActive : ""}`.trim()} onClick={openText} data-testid="story-tool-text">
            <span className={styles.toolCircle}><Icon name="text_fields" size={21} /></span>
            <span className={styles.toolLabel}>Texto</span>
          </button>
          <button type="button" className={styles.tool} onClick={() => setStickerOpen(true)} data-testid="story-tool-sticker">
            <span className={styles.toolCircle}><Icon name="sentiment_satisfied" size={21} /></span>
            <span className={styles.toolLabel}>Stickers</span>
          </button>
          {picked?.kind === "image" ? (
            <button type="button" className={styles.tool} onClick={() => setMediaOpen(true)} data-testid="story-tool-media">
              <span className={styles.toolCircle}><Icon name="zoom_in" size={21} /></span>
              <span className={styles.toolLabel}>Ajustar</span>
            </button>
          ) : null}
          <button type="button" className={styles.tool} onClick={addTime} data-testid="story-tool-time">
            <span className={styles.toolCircle}><Icon name="schedule" size={21} /></span>
            <span className={styles.toolLabel}>Hora</span>
          </button>
          <button type="button" className={styles.tool} onClick={() => setLocationOpen(true)} data-testid="story-tool-location">
            <span className={styles.toolCircle}><Icon name="location_on" size={21} /></span>
            <span className={styles.toolLabel}>Lugar</span>
          </button>
          <button type="button" className={styles.tool} onClick={undo} disabled={!historyRef.current.length && historyTick === 0} data-testid="story-undo">
            <span className={styles.toolCircle}><Icon name="undo" size={21} /></span>
            <span className={styles.toolLabel}>Deshacer</span>
          </button>
          <button type="button" className={styles.tool} onClick={redo} disabled={!redoRef.current.length} data-testid="story-redo">
            <span className={styles.toolCircle}><Icon name="redo" size={21} /></span>
            <span className={styles.toolLabel}>Rehacer</span>
          </button>
          {selectedId ? (
            <button type="button" className={styles.tool} onClick={deleteSelected} data-testid="story-delete-layer">
              <span className={styles.toolCircle}><Icon name="delete" size={21} /></span>
              <span className={styles.toolLabel}>Eliminar</span>
            </button>
          ) : null}
        </nav>

        <div className={styles.bottomBar}>
          <span className={styles.counter}>{layers.length}/{MAX_LAYERS} capas</span>
          <button type="button" className={styles.softPill} onClick={() => notify("Tus historias son públicas para la comunidad.")}>
            <Icon name="public" size={17} />
            Público
          </button>
          <button type="button" className={styles.publish} onClick={() => void publish()} disabled={!publishable} data-testid="story-publish">
            {publishing ? (
              <>
                <Icon name="sync" size={20} />
                Publicando {queueProgress(publishedCount + 1, items.length)}…
              </>
            ) : (
              <>
                <Icon name="send" size={20} />
                Compartir
              </>
            )}
          </button>
        </div>
      </div>

      {textOpen ? (
        <BottomSheet title={textEditId ? "Editar texto" : "Añadir texto"} onClose={() => setTextOpen(false)}>
          <textarea
            className={styles.textArea}
            value={textValue}
            maxLength={MAX_TEXT}
            onChange={(event) => setTextValue(event.target.value)}
            placeholder="Escribe algo breve"
            autoFocus
            data-testid="story-text-input"
          />
          <span className={styles.counter}>{textValue.length}/{MAX_TEXT}</span>
          <div className={styles.sheetActions}>
            <button type="button" className={styles.softPill} onClick={() => setTextOpen(false)}>Cancelar</button>
            <button type="button" className={styles.publish} onClick={confirmText}>{textEditId ? "Guardar" : "Añadir"}</button>
          </div>
        </BottomSheet>
      ) : null}

      {stickerOpen ? (
        <BottomSheet title="Stickers" onClose={() => setStickerOpen(false)}>
          {Object.entries(STICKERS).map(([group, list]) => (
            <div key={group} className={styles.stickerGroup}>
              <span className={styles.stickerTitle}>{group}</span>
              <div className={styles.stickerGrid}>
                {list.map((sticker) => (
                  <button key={sticker} type="button" className={styles.stickerButton} onClick={() => addSticker(sticker)}>
                    {sticker}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </BottomSheet>
      ) : null}

      {mediaOpen && picked?.kind === "image" ? (
        <BottomSheet title="Ajustar imagen" onClose={() => setMediaOpen(false)}>
          <p className={styles.sheetNote}>
            Pellizca o arrastra la foto. Si la reduces, los bordes se rellenan con la misma imagen difuminada.
          </p>
          <div className={styles.zoomRow}>
            <Icon name="zoom_out" size={18} />
            <input
              className={styles.zoomRange}
              type="range"
              min={0.5}
              max={3}
              step={0.01}
              value={media.scale}
              onChange={(event) => setMedia({ scale: Number(event.target.value) })}
              aria-label="Zoom de la imagen"
              data-testid="story-media-zoom"
            />
            <Icon name="zoom_in" size={18} />
            <span className={styles.zoomValue}>{Math.round(media.scale * 100)}%</span>
          </div>
          <div className={styles.sheetActions}>
            <button type="button" className={styles.softPill} onClick={() => setMedia(DEFAULT_STORY_MEDIA)}>
              Centrar
            </button>
            <button type="button" className={styles.publish} onClick={() => setMediaOpen(false)}>
              Listo
            </button>
          </div>
        </BottomSheet>
      ) : null}

      {locationOpen ? (
        <BottomSheet title="Ubicación" onClose={() => setLocationOpen(false)}>
          <input
            className={styles.textArea}
            value={locationValue}
            maxLength={80}
            onChange={(event) => setLocationValue(event.target.value)}
            placeholder="Ej. Bermuda, zona sur"
            autoFocus
          />
          <div className={styles.sheetActions}>
            <button type="button" className={styles.softPill} onClick={() => setLocationOpen(false)}>Cancelar</button>
            <button type="button" className={styles.publish} onClick={confirmLocation}>Añadir</button>
          </div>
        </BottomSheet>
      ) : null}

      {moreOpen ? (
        <BottomSheet title="Más opciones" onClose={() => setMoreOpen(false)}>
          {audio ? (
            <button
              type="button"
              className={styles.sheetItem}
              onClick={() => {
                if (picked) updateDraft(picked.id, { audio: null });
                setMoreOpen(false);
                notify("Música quitada");
              }}
            >
              <Icon name="music_off" size={20} /> Quitar música
            </button>
          ) : null}
          <button type="button" className={styles.sheetItem} onClick={() => { setMoreOpen(false); openText(); }}>
            <Icon name="text_fields" size={20} /> {selectedText ? "Editar texto" : "Añadir texto"}
          </button>
          <button type="button" className={styles.sheetItem} onClick={() => { setMoreOpen(false); navigate("/crear/historia"); }}>
            <Icon name="photo_library" size={20} /> Cambiar foto o video
          </button>
          <button type="button" className={styles.sheetItem} onClick={() => { setMoreOpen(false); navigate("/historias/archivo"); }}>
            <Icon name="inventory_2" size={20} /> Archivo y destacadas
          </button>
          <button type="button" className={styles.sheetItem} onClick={() => { setMoreOpen(false); navigate("/historias"); }}>
            <Icon name="close" size={20} /> Cerrar editor
          </button>
          <button type="button" className={`${styles.sheetItem} ${styles.sheetDanger}`} onClick={() => { setMoreOpen(false); setDiscardOpen(true); }}>
            <Icon name="delete" size={20} /> Descartar historia
          </button>
        </BottomSheet>
      ) : null}

      {discardOpen ? (
        <BottomSheet title="¿Descartar el borrador?" onClose={() => setDiscardOpen(false)}>
          <p className={styles.sheetNote}>Se borrarán las capas y la música de esta historia. No se puede deshacer.</p>
          <div className={styles.sheetActions}>
            <button type="button" className={styles.softPill} onClick={() => setDiscardOpen(false)}>Seguir editando</button>
            <button type="button" className={`${styles.publish} ${styles.dangerButton}`} onClick={() => void discard()}>Descartar</button>
          </div>
        </BottomSheet>
      ) : null}

      {musicOpen && picked ? (
        <StoryMusicSheet
          current={audio}
          onClose={() => setMusicOpen(false)}
          onConfirm={(selection) => {
            updateDraft(picked.id, { audio: selection });
            setMusicOpen(false);
          }}
        />
      ) : null}

      {toast ? (
        <div className={styles.toast} role="status" data-testid="story-toast">
          <Icon name="verified" size={18} />
          {toast}
        </div>
      ) : null}
    </div>
  );
}
