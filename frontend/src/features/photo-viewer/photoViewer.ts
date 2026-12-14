import { postMediaFor, type Post } from "../../lib/api";

export type ViewerPhoto = {
  url: string;
  alt: string;
  width?: number | null;
  height?: number | null;
  blurhash?: string;
};

export function photosForPost(post: Post): ViewerPhoto[] {
  const items = [...(post.media ?? [])]
    .filter((item) => item?.url && item.kind !== "video")
    .sort((a, b) => (a.position ?? 0) - (b.position ?? 0))
    .map((item) => ({
      url: postMediaFor(item.url),
      alt: post.body || "",
      width: item.width,
      height: item.height,
      blurhash: item.blurhash || ""
    }));
  if (items.length) return items;
  const fallback = postMediaFor(post.media_url || post.clip_poster_url);
  return fallback ? [{ url: fallback, alt: post.body || "" }] : [];
}

export function clampPhotoIndex(value: number, count: number): number {
  if (!Number.isFinite(value) || count <= 0) return 0;
  return Math.min(Math.max(Math.trunc(value), 0), count - 1);
}

const compactCount = new Intl.NumberFormat("es", {
  notation: "compact",
  maximumFractionDigits: 1
});

const photoDate = new Intl.DateTimeFormat("es", {
  day: "numeric",
  month: "short",
  year: "numeric"
});

export function formatPhotoCount(value: number): string {
  return compactCount.format(Number.isFinite(value) ? value : 0);
}

export function formatPhotoDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : photoDate.format(date);
}

export function photoVisibility(post: Post): { icon: "public" | "lock"; label: string } {
  return post.visibility === "private"
    ? { icon: "lock", label: "Solo amigos" }
    : { icon: "public", label: "Público" };
}
