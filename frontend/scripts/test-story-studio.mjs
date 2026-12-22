import test from "node:test";
import assert from "node:assert/strict";

import {
  aspectRatio,
  backdropStyle,
  canPublishStory,
  clampSegment,
  clampStoryMedia,
  DEFAULT_STORY_MEDIA,
  formatSeconds,
  hasPlayableSelection,
  isDefaultStoryMedia,
  musicTagLabel,
  queueProgress,
  slideSegment,
  storyMediaStyle,
  STORY_MAX_FRAGMENT_SECONDS
} from "../src/features/stories/storyMath.ts";
import { groupStories } from "../src/components/social/storyGroups.ts";

test("el fragmento nunca pasa del tope del formato", () => {
  const window = clampSegment(180, 0, 999, STORY_MAX_FRAGMENT_SECONDS);
  assert.equal(window.end - window.start, STORY_MAX_FRAGMENT_SECONDS);
  assert.equal(window.start, 0);
});

test("el fragmento respeta la duracion real de la pista", () => {
  const window = clampSegment(12, 0, 999, 30);
  assert.ok(window.end <= 12);
  assert.ok(window.end > window.start);
});

test("una ventana invertida se corrige, no se publica vacia", () => {
  const window = clampSegment(120, 40, 10, 30);
  assert.ok(window.end > window.start);
  assert.ok(window.end - window.start <= 30);
});

test("mover el fragmento conserva su duracion y no se sale", () => {
  const moved = slideSegment(60, 10, 25, 100);
  assert.equal(moved.end - moved.start, 15);
  assert.ok(moved.end <= 60);
});

test("formatSeconds usa mm:ss y nunca inventa un cero", () => {
  assert.equal(formatSeconds(0), "0:00");
  assert.equal(formatSeconds(65), "1:05");
  assert.equal(formatSeconds(null), "—");
});

test("aspectRatio solo existe con dimensiones reales", () => {
  assert.equal(aspectRatio(1920, 1080), "1920 / 1080");
  assert.equal(aspectRatio(null, 1080), null);
  assert.equal(aspectRatio(0, 0), null);
});

test("el fondo difuminado escapa las comillas de la URL", () => {
  const style = backdropStyle('/static/uploads/a".jpg');
  assert.equal(style.backgroundImage, 'url("/static/uploads/a%22.jpg")');
  assert.equal(backdropStyle(""), undefined);
});

test("el zoom de la imagen se limita y el fondo difuminado sigue visible", () => {
  assert.deepEqual(clampStoryMedia({ scale: 99, x: -9, y: 9 }), { scale: 3, x: -0.75, y: 0.75 });
  assert.deepEqual(clampStoryMedia({ scale: 0.1 }), { scale: 0.5, x: 0, y: 0 });
  assert.deepEqual(clampStoryMedia(null), DEFAULT_STORY_MEDIA);
  assert.equal(isDefaultStoryMedia(DEFAULT_STORY_MEDIA), true);
  assert.equal(isDefaultStoryMedia({ scale: 0.8, x: 0, y: 0 }), false);
  assert.deepEqual(storyMediaStyle(DEFAULT_STORY_MEDIA), {});
  assert.equal(
    storyMediaStyle({ scale: 0.8, x: 0.1, y: -0.05 }).transform,
    "translate(10.00%, -5.00%) scale(0.8000)"
  );
});

test("la etiqueta musical no queda vacia", () => {
  assert.equal(
    musicTagLabel({
      track_id: "1",
      title: "Tema",
      artists: "Artista",
      start_seconds: 0,
      end_seconds: 15,
      duration_seconds: 100,
      preview_url: "",
      preview_available: false
    }),
    "Tema · Artista"
  );
  assert.equal(musicTagLabel(null), "");
});

test("sin proveedor musical no se publica una historia con musica", () => {
  const base = { mediaKey: "k", uploading: false, publishing: false };
  assert.equal(canPublishStory({ ...base, musicConfigured: true, music: null }), true);
  assert.equal(
    canPublishStory({
      ...base,
      musicConfigured: false,
      music: {
        track_id: "1",
        title: "T",
        artists: "A",
        start_seconds: 0,
        end_seconds: 15,
        duration_seconds: 100,
        preview_url: "",
        preview_available: false
      }
    }),
    false
  );
  assert.equal(canPublishStory({ ...base, mediaKey: "", musicConfigured: true, music: null }), false);
});

test("hasPlayableSelection exige pista y ventana", () => {
  assert.equal(hasPlayableSelection(null), false);
  assert.equal(
    hasPlayableSelection({
      track_id: "1",
      title: "T",
      artists: "A",
      start_seconds: 5,
      end_seconds: 5,
      duration_seconds: 30,
      preview_url: "",
      preview_available: false
    }),
    false
  );
});

test("la miniatura del grupo nunca apunta a un video", () => {
  const author = { id: 1, display_name: "A", avatar: "", is_verified: false, followers_count: 0, following_count: 0, likes_received_count: 0 };
  const base = { body: "", created_at: "2026-01-01T00:00:00Z", expires_at: "2026-01-02T00:00:00Z", viewed: false, author };
  const groups = groupStories([
    { ...base, id: 1, media_url: "/api/v2/stories/1/media", media_kind: "video" },
    { ...base, id: 2, media_url: "/api/v2/stories/2/media", media_kind: "image", created_at: "2025-12-31T00:00:00Z" }
  ]);
  assert.equal(groups[0].preview, "/api/v2/stories/2/media");
  assert.equal(groups[0].latest.id, 1);
});

test("sin fotos el grupo cae al avatar, no a una URL de video", () => {
  const author = { id: 2, display_name: "B", avatar: "", is_verified: false, followers_count: 0, following_count: 0, likes_received_count: 0 };
  const groups = groupStories([
    {
      id: 3,
      body: "",
      media_url: "/api/v2/stories/3/media",
      media_kind: "video",
      created_at: "2026-01-01T00:00:00Z",
      expires_at: "2026-01-02T00:00:00Z",
      viewed: false,
      author
    }
  ]);
  assert.equal(groups[0].preview, "");
});

test("queueProgress cuenta sin inventar piezas", () => {
  assert.equal(queueProgress(0, 3), "0 de 3");
  assert.equal(queueProgress(2, 3), "2 de 3");
  assert.equal(queueProgress(9, 3), "3 de 3");
  assert.equal(queueProgress(-1, 3), "0 de 3");
  assert.equal(queueProgress(1, 0), "");
});

import { readFileSync } from "node:fs";

const studioSource = readFileSync(new URL("../src/features/stories/StoryStudio.tsx", import.meta.url), "utf8");
const studioCss = readFileSync(
  new URL("../src/features/stories/StoryStudio.module.css", import.meta.url),
  "utf8"
);

test("el editor usa el lienzo 9:16 con audio real y no datos inventados", () => {
  assert.ok(studioSource.includes('data-testid="story-music-bar"'));
  assert.ok(studioSource.includes('data-testid="story-music-toggle"'));
  assert.ok(studioSource.includes("audio.previewUrl"));
  assert.ok(studioSource.includes("formatMs(audioClip.start)"));
  assert.ok(studioSource.includes("element.play()"));
  assert.ok(studioSource.includes('preload="auto"'));
  assert.ok(studioSource.includes("StoryLayerView"));
  for (const invented of ["BOOYAH ANTHEM", "DJ ALOK", "BERMUDA PEAK", "0:15 / 0:30", "HI-RES AUDIO"]) {
    assert.ok(!studioSource.includes(invented), `${invented} no puede aparecer: no hay fuente`);
  }
});

test("la maqueta del editor respeta movil, safe areas y el lienzo vertical", () => {
  assert.ok(studioCss.includes("100dvh"));
  assert.ok(studioCss.includes("env(safe-area-inset-bottom"));
  assert.ok(studioCss.includes("aspect-ratio: 9 / 16"));
  assert.ok(studioSource.includes("styles.toolRow"));
  assert.ok(studioSource.includes('data-testid="story-stage"'));
});

test("una sola barra superior: sin actionRow, avatar ni boton de cerrar duplicado", () => {
  assert.ok(!studioSource.includes("styles.actionRow"));
  assert.ok(!studioSource.includes("styles.avatar"));
  assert.ok(!studioSource.includes("BrandMark"));
  assert.equal((studioSource.match(/styles\.topBar/g) || []).length, 1);
  assert.equal((studioSource.match(/aria-label="Volver a la galería"/g) || []).length, 1);
  assert.ok(!studioSource.includes('aria-label="Cerrar editor"'));
  assert.ok(studioSource.includes('data-testid="story-more"'));
});

test("el editor y el visor comparten contain y fondo difuminado", () => {
  const canvasCss = readFileSync(new URL("../src/features/stories/StoryCanvas.module.css", import.meta.url), "utf8");
  const canvasSource = readFileSync(new URL("../src/features/stories/StoryCanvas.tsx", import.meta.url), "utf8");
  const exportSource = readFileSync(new URL("../src/features/stories/storyExport.ts", import.meta.url), "utf8");
  assert.match(canvasCss, /\.media\s*\{[^}]*object-fit:\s*contain/s);
  assert.match(canvasCss, /\.media\s*\{[^}]*max-width:\s*100%/s);
  assert.match(canvasCss, /\.media\s*\{[^}]*max-height:\s*100%/s);
  assert.match(canvasCss, /\.mediaCover\s*\{[^}]*object-fit:\s*cover/s);
  assert.match(canvasCss, /\.mediaTransform\s*\{[^}]*transform-origin:\s*center/s);
  assert.ok(canvasCss.includes("backdrop"));
  assert.ok(canvasSource.includes("storyMediaStyle(media)"));
  assert.ok(studioSource.includes('fit={picked.kind === "image" ? "contain" : "cover"}'));
  assert.ok(studioSource.includes('media={picked.kind === "image" ? media : undefined}'));
  assert.ok(studioSource.includes("story-media-zoom"));
  assert.ok(exportSource.includes("drawBlurredBackdrop"));
  assert.ok(exportSource.includes("drawContained"));
  assert.ok(exportSource.includes("clampStoryMedia(media)"));
});

test("las herramientas nuevas son reales: no quedan marcadores Pronto", () => {
  assert.equal((studioSource.match(/Pronto/g) || []).length, 0);
  assert.ok(studioSource.includes("StoryMusicSheet"));
  assert.ok(studioSource.includes("addStickerLayer"));
  assert.ok(studioSource.includes("addTimeLayer"));
  assert.ok(studioSource.includes("addLocationLayer"));
});

const appSource = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
const pickerSource = readFileSync(new URL("../src/features/stories/StoryPicker.tsx", import.meta.url), "utf8");
const musicCss = readFileSync(new URL("../src/features/music/MusicSheet.module.css", import.meta.url), "utf8");

test("el editor consume la seleccion del selector, no su propio input", () => {
  assert.ok(studioSource.includes("useSyncExternalStore(subscribe, getItems"));
  assert.ok(!studioSource.includes('type="file"'), "el editor no abre un input paralelo");
  assert.ok(studioSource.includes('navigate("/crear/historia")'));
  assert.ok(appSource.includes('path="crear/historia" element={<RequireAuth><StoryPicker /></RequireAuth>}'));
  assert.ok(appSource.includes('path="crear/historia/editar" element={<RequireAuth><StoryStudio /></RequireAuth>}'));
});

test("el selector ofrece continuar fijo y seleccion multiple", () => {
  assert.ok(pickerSource.includes('data-testid="story-picker-continue"'));
  assert.ok(pickerSource.includes("toggleSelection(picked, item.id, multi ? MAX_STORY_ITEMS : 1)"));
  assert.ok(pickerSource.includes("setDeviceSelection(picked)"));
});

test("la lista musical no se desborda sobre el fragmento elegido", () => {
  assert.match(musicCss, /\.results\s*\{[^}]*overflow-y:\s*auto/s);
  assert.match(musicCss, /\.fragment\s*\{[^}]*flex:\s*0 0 auto/s);
});

test("la musica arranca en el gesto del usuario y reporta errores reales", () => {
  const musicSource = readFileSync(new URL("../src/features/music/MusicSheet.tsx", import.meta.url), "utf8");
  assert.ok(musicSource.includes("const togglePreview = () =>"));
  assert.ok(musicSource.includes("audio.play()"));
  assert.ok(musicSource.includes('preload="auto"'));
  assert.ok(musicSource.includes("onError"));
  assert.ok(musicSource.includes("music-playback-error"));
  assert.ok(musicSource.includes("audioErrorMessage"));
  assert.ok(!musicSource.includes("if (!audio || !playing) return;"), "no debe arrancar en un efecto");
});

const viewerSource = readFileSync(
  new URL("../src/components/social/StoryViewer.tsx", import.meta.url),
  "utf8"
);
const musicHookSource = readFileSync(
  new URL("../src/features/stories/useStoryMusic.ts", import.meta.url),
  "utf8"
);
const railSource = readFileSync(
  new URL("../src/components/social/StoryRail.tsx", import.meta.url),
  "utf8"
);

test("el visor reproduce el preview publicado y respeta el fragmento", () => {
  assert.ok(viewerSource.includes("useStoryMusic({ music, active: !paused && !hidden, storyId: current?.id })"));
  assert.ok(viewerSource.includes('document.visibilityState === "hidden"'));
  assert.ok(viewerSource.includes("if (!current || paused || hidden || reduceMotion"));
  assert.ok(viewerSource.includes("onStoryChange"));
  assert.ok(railSource.includes("readOpenStory()"));
  assert.ok(railSource.includes("rememberOpenStory"));
  assert.ok(railSource.includes("forgetOpenStory"));
  assert.ok(viewerSource.includes('data-testid="story-music-dock"'));
  assert.ok(viewerSource.includes('data-testid="story-music-toggle"'));
  assert.ok(viewerSource.includes('data-testid="story-music-mute"'));
  assert.ok(viewerSource.includes("music.artist"));
  assert.ok(viewerSource.includes("StoryLayerView"));
  assert.ok(viewerSource.includes("normalizeLayers(current?.layers)"));
  assert.ok(!viewerSource.includes("musicLabel={"), "la etiqueta del lienzo no debe duplicar el dock");
  assert.ok(musicHookSource.includes("music?.previewUrl"));
  assert.ok(musicHookSource.includes("STORY_AUDIO_CLIP_MS"));
  assert.ok(musicHookSource.includes("audio.currentTime < start || audio.currentTime >= end"));
  assert.ok(musicHookSource.includes("audio.currentTime = start"));
  assert.ok(musicHookSource.includes("audio.currentTime >= endRef.current"));
  assert.ok(musicHookSource.includes("audio.pause()"));
});

test("el visor pide un toque si Android bloquea el autoplay y reporta errores", () => {
  assert.ok(musicHookSource.includes('new Audio()'));
  assert.equal((musicHookSource.match(/new Audio\(\)/g) || []).length, 1, "una sola pista por visor");
  assert.ok(musicHookSource.includes('"NotAllowedError"'));
  assert.ok(viewerSource.includes("Toca play para escuchar"));
  assert.ok(musicHookSource.includes("El preview de esta pista ya no está disponible."));
  assert.ok(musicHookSource.includes('audio.addEventListener("timeupdate"'));
  assert.ok(musicHookSource.includes('audio.remove()'));
  assert.ok(musicHookSource.includes("storyId"));
});

test("con musica, el video no reproduce una segunda pista", () => {
  const canvasSource = readFileSync(
    new URL("../src/features/stories/StoryCanvas.tsx", import.meta.url),
    "utf8"
  );
  assert.ok(canvasSource.includes("muted?: boolean"));
  assert.ok(canvasSource.includes("muted={muted}"));
  assert.ok(viewerSource.includes("muted={Boolean(music)}"));
});
