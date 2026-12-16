import type { MessageReply } from "../../lib/api";

export const REPLY_SWIPE_THRESHOLD = 54;
export const REPLY_SWIPE_MAX = 76;

export function clampSwipeOffset(dx: number): number {
  return Math.max(0, Math.min(REPLY_SWIPE_MAX, dx));
}

export function replyPreview(reply: MessageReply): string {
  if (reply.image_url) return reply.body.trim() || "Foto";
  if (reply.audio_url) return "Nota de voz";
  return reply.body.trim() || "Mensaje";
}

export function replyAuthor(
  reply: MessageReply,
  viewerId: number | undefined,
  fallback: string
): string {
  if (viewerId && reply.sender_id === viewerId) return "Tú";
  return reply.sender?.display_name || reply.sender?.displayName || fallback;
}
