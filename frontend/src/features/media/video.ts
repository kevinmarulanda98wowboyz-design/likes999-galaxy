export const MAX_VIDEO_SECONDS = 120;
export const MAX_VIDEO_BYTES = 120 * 1024 * 1024;
export const VIDEO_ACCEPT = "video/mp4,video/webm,video/ogg,video/quicktime";
export const MEDIA_WITH_VIDEO_ACCEPT =
  "image/png,image/jpeg,image/webp,image/gif,video/mp4,video/webm,video/ogg,video/quicktime";

export type VideoCheck =
  | { ok: true; seconds: number | null }
  | { ok: false; message: string };

const VIDEO_NAME = /\.(mp4|m4v|mov|webm|ogv|ogg)$/i;

export function isVideoFile(file: File): boolean {
  return file.type.startsWith("video/") || VIDEO_NAME.test(file.name);
}

export function videoDuration(file: File): Promise<number | null> {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const video = document.createElement("video");
    let settled = false;

    const finish = (value: number | null) => {
      if (settled) return;
      settled = true;
      video.removeAttribute("src");
      video.load();
      URL.revokeObjectURL(url);
      resolve(value);
    };

    video.preload = "metadata";
    video.muted = true;
    video.playsInline = true;
    video.onloadedmetadata = () => {
      finish(Number.isFinite(video.duration) ? Math.round(video.duration) : null);
    };
    video.onerror = () => finish(null);
    window.setTimeout(() => finish(null), 10_000);
    video.src = url;
  });
}

function durationLabel(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export async function checkVideoFile(file: File): Promise<VideoCheck> {
  if (!isVideoFile(file)) {
    return { ok: false, message: "El archivo seleccionado no es un vídeo." };
  }
  if (file.size > MAX_VIDEO_BYTES) {
    return {
      ok: false,
      message: `El vídeo supera los ${Math.round(MAX_VIDEO_BYTES / 1024 / 1024)} MB permitidos.`
    };
  }
  const seconds = await videoDuration(file);
  if (seconds !== null && seconds > MAX_VIDEO_SECONDS) {
    return {
      ok: false,
      message: `El vídeo dura ${durationLabel(seconds)}; el máximo es ${MAX_VIDEO_SECONDS / 60} minutos.`
    };
  }
  return { ok: true, seconds };
}
