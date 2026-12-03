export type StitchMessageRecord = Record<string, unknown> & { type?: string };

export function isFrameSrcdoc(frame: HTMLIFrameElement | null): boolean {
  try {
    return Boolean(frame?.contentWindow?.location.href.startsWith("about:srcdoc"));
  } catch {
    return false;
  }
}

export function isAllowedFrameEvent(
  event: Pick<MessageEvent, "source" | "origin">,
  frame: HTMLIFrameElement | null,
  pageOrigin = typeof window === "undefined" ? "" : window.location.origin
): boolean {
  if (!frame?.contentWindow || event.source !== frame.contentWindow) return false;
  if (!isFrameSrcdoc(frame)) return false;
  if (!event.origin) return false;
  return event.origin === pageOrigin || event.origin === "null";
}

export function isMessageRecord(value: unknown): value is StitchMessageRecord {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}
