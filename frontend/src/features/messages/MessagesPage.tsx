import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  avatarFor,
  relative,
  type ChatImage,
  type ChatMessage,
  type Conversation,
  type MessageReply,
  type Space,
  type SpaceMember,
  type SpaceMessage,
  type Story
} from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { copyText, spaceShareUrl } from "../spaces/spaceShared";
import { playMessageSound } from "../../lib/messageSound";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
import { ProfileTap } from "../../components/social/ProfileTap";
import { StoryRail } from "../../components/social/StoryRail";
import {
  GriidAppShell,
  GriidAvatar,
  GriidBadge,
  GriidBottomSheet,
  GriidButton,
  GriidCard,
  GriidChip,
  GriidSearchBar,
  GriidSkeleton
} from "../../design-system";
import { EmojiPicker } from "./EmojiPicker";
import { insertEmoji } from "./emoji";
import {
  REPLY_SWIPE_THRESHOLD,
  clampSwipeOffset,
  replyAuthor,
  replyPreview
} from "./reply";
import { formatVoiceTime } from "./voice";
import { useVoiceRecorder, VoiceNotePlayer } from "./VoiceNote";
import styles from "./MessagesPage.module.css";

type ConversationFilter = "all" | "unread" | "archived";
type ThreadData = { conversation: Conversation; items: ChatMessage[] };
type SpaceThreadData = { space: Space; items: SpaceMessage[] };

function errorMessage(error: unknown, fallback: string): string {
  const message = error instanceof Error ? error.message : "";
  if (message === "HTTP 404") return "Esa conversación no existe o ya no está disponible.";
  if (message === "HTTP 401") return "Entra para ver tus mensajes.";
  if (message === "HTTP 403") return "No tienes acceso a esta conversación.";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  if (/^HTTP \d{3}$/.test(message)) return "El servidor no está disponible en este momento.";
  return message || fallback;
}

function timeLabel(value?: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" });
}

function dayLabel(value?: string | null): string {
  if (!value) return "Hoy";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Hoy";
  const today = new Date();
  if (date.toDateString() === today.toDateString()) return "Hoy";
  return date.toLocaleDateString("es-CO", { day: "2-digit", month: "short" });
}

function personName(person: { display_name?: string; displayName?: string; id?: number }): string {
  return person.display_name || person.displayName || `Jugador #${person.id ?? "?"}`;
}

function personHandle(person: { handle?: string; squad?: string }): string {
  return person.handle ? `@${person.handle}` : person.squad || "Jugador GRIID";
}

function imageRatio(width?: number, height?: number): number {
  if (!width || !height) return 4 / 5;
  return Math.max(0.62, Math.min(2.2, width / height));
}

function readImageSize(file: File): Promise<{ width: number; height: number }> {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => {
      resolve({ width: image.naturalWidth, height: image.naturalHeight });
      URL.revokeObjectURL(url);
    };
    image.onerror = () => {
      resolve({ width: 0, height: 0 });
      URL.revokeObjectURL(url);
    };
    image.src = url;
  });
}

function ConversationSkeleton() {
  return (
    <div className={styles.skeletonList} aria-busy="true" aria-label="Cargando conversaciones">
      {[0, 1, 2, 3].map((item) => (
        <div className={styles.skeletonRow} key={item}>
          <GriidSkeleton width={44} height={44} circle />
          <span className={styles.skeletonCopy}>
            <GriidSkeleton width="62%" height={12} />
            <GriidSkeleton width="82%" height={10} />
          </span>
        </div>
      ))}
    </div>
  );
}

function ConversationRow({
  conversation,
  active,
  onLongPress
}: {
  conversation: Conversation;
  active: boolean;
  onLongPress: (conversation: Conversation) => void;
}) {
  const last = conversation.last_message;
  const holdTimer = useRef<number | null>(null);
  const startPoint = useRef<{ x: number; y: number } | null>(null);
  const longPressed = useRef(false);

  const cancelHold = () => {
    if (holdTimer.current !== null) {
      window.clearTimeout(holdTimer.current);
      holdTimer.current = null;
    }
    startPoint.current = null;
  };

  useEffect(() => cancelHold, []);

  const beginHold = (event: React.PointerEvent<HTMLAnchorElement>) => {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    cancelHold();
    longPressed.current = false;
    startPoint.current = { x: event.clientX, y: event.clientY };
    holdTimer.current = window.setTimeout(() => {
      longPressed.current = true;
      onLongPress(conversation);
    }, 480);
  };

  const trackHold = (event: React.PointerEvent<HTMLAnchorElement>) => {
    const start = startPoint.current;
    if (!start) return;
    if (Math.abs(event.clientX - start.x) > 10 || Math.abs(event.clientY - start.y) > 10) {
      cancelHold();
    }
  };

  const handleClick = (event: React.MouseEvent<HTMLAnchorElement>) => {
    if (!longPressed.current) return;
    event.preventDefault();
    event.stopPropagation();
    longPressed.current = false;
  };

  const openMenu = (event: React.MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    cancelHold();
    onLongPress(conversation);
  };

  return (
    <Link
      to={`/chat/${conversation.id}`}
      className={`${styles.conversationRow} ${active ? styles.conversationActive : ""}`.trim()}
      aria-current={active ? "page" : undefined}
      aria-haspopup="menu"
      onPointerDown={beginHold}
      onPointerMove={trackHold}
      onPointerUp={cancelHold}
      onPointerLeave={cancelHold}
      onPointerCancel={cancelHold}
      onClick={handleClick}
      onContextMenu={openMenu}
      onKeyDown={(event) => {
        if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
          event.preventDefault();
          onLongPress(conversation);
        }
      }}
    >
      <GriidAvatar src={avatarFor(conversation.other)} alt="" size={44} ring={conversation.unread ? "gold" : "muted"} online={conversation.other.is_online} profileId={conversation.other.id} frame={conversation.other.frame} />
      <span className={styles.conversationCopy}>
        <span className={styles.conversationName}>
          <strong>{personName(conversation.other)}</strong>
          {conversation.other.is_verified ? <Icon name="verified" size={14} filled className={styles.verified} /> : null}
        </span>
        <small className={last ? styles.preview : styles.previewMuted}>
          {last?.image_url
            ? last.body || "Foto"
            : last?.audio_url
              ? "Nota de voz"
              : last?.body || "Sin mensajes todavía"}
        </small>
      </span>
      <span className={styles.conversationMeta}>
        <span className={styles.conversationFlags}>
          {conversation.pinned ? <Icon name="push_pin" size={12} /> : null}
          {conversation.muted ? <Icon name="notifications_off" size={12} /> : null}
        </span>
        {conversation.unread ? <b className={styles.unread}>{conversation.unread > 99 ? "99+" : conversation.unread}</b> : null}
        <small>{relative(conversation.updated_at)}</small>
      </span>
    </Link>
  );
}

type SwipeHandlers = {
  onPointerDown: (event: React.PointerEvent<HTMLDivElement>) => void;
  onPointerMove: (event: React.PointerEvent<HTMLDivElement>) => void;
  onPointerUp: (event: React.PointerEvent<HTMLDivElement>) => void;
  onPointerCancel: (event: React.PointerEvent<HTMLDivElement>) => void;
};

function useReplySwipe(onReply: () => void) {
  const [offset, setOffset] = useState(0);
  const [swiping, setSwiping] = useState(false);
  const offsetRef = useRef(0);
  const startRef = useRef<{ x: number; y: number; active: boolean; pointerId: number } | null>(null);

  const update = (value: number) => {
    offsetRef.current = value;
    setOffset(value);
  };

  const reset = (event: React.PointerEvent<HTMLDivElement>) => {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    startRef.current = null;
    setSwiping(false);
    update(0);
  };

  const handlers: SwipeHandlers = {
    onPointerDown(event) {
      if (event.pointerType === "mouse" && event.button !== 0) return;
      if ((event.target as HTMLElement).closest("a, button, audio, input, textarea, select")) return;
      startRef.current = {
        x: event.clientX,
        y: event.clientY,
        active: false,
        pointerId: event.pointerId
      };
    },
    onPointerMove(event) {
      const start = startRef.current;
      if (!start || start.pointerId !== event.pointerId) return;
      const dx = event.clientX - start.x;
      const dy = event.clientY - start.y;
      if (!start.active) {
        if (Math.abs(dx) < 8 || Math.abs(dy) > Math.abs(dx)) return;
        if (dx < 0) {
          startRef.current = null;
          return;
        }
        start.active = true;
        setSwiping(true);
        event.currentTarget.setPointerCapture(event.pointerId);
      }
      event.preventDefault();
      update(clampSwipeOffset(dx));
    },
    onPointerUp(event) {
      const start = startRef.current;
      if (!start || start.pointerId !== event.pointerId) return;
      const shouldReply = start.active && offsetRef.current >= REPLY_SWIPE_THRESHOLD;
      reset(event);
      if (shouldReply) {
        onReply();
        navigator.vibrate?.(8);
      }
    },
    onPointerCancel(event) {
      reset(event);
    }
  };

  return { offset, swiping, handlers };
}

function SwipeReply({
  messageId,
  onReply,
  children
}: {
  messageId: number;
  onReply: () => void;
  children: (state: { offset: number; swiping: boolean; handlers: SwipeHandlers }) => React.ReactNode;
}) {
  const swipe = useReplySwipe(onReply);
  return (
    <div className={styles.swipeShell} data-message-id={messageId}>
      <span
        className={styles.swipeReplyIcon}
        style={{ opacity: Math.min(1, swipe.offset / REPLY_SWIPE_THRESHOLD) }}
        aria-hidden="true"
      >
        <Icon name="reply" size={18} />
      </span>
      {children(swipe)}
    </div>
  );
}

function QuotedMessage({
  reply,
  viewerId,
  fallbackAuthor,
  onJump
}: {
  reply: MessageReply;
  viewerId?: number;
  fallbackAuthor: string;
  onJump: (messageId: number) => void;
}) {
  const author = replyAuthor(reply, viewerId, fallbackAuthor);
  return (
    <button
      type="button"
      className={styles.quoted}
      onClick={(event) => {
        event.stopPropagation();
        onJump(reply.id);
      }}
      aria-label={`Ir al mensaje de ${author}`}
    >
      <span className={styles.quotedAuthor}>{author}</span>
      <span className={styles.quotedText}>{replyPreview(reply)}</span>
    </button>
  );
}

function ChatImageCard({
  url,
  width,
  height,
  pending
}: {
  url: string;
  width?: number;
  height?: number;
  pending?: boolean;
}) {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <>
      <button
        type="button"
        className={styles.imageCard}
        style={{ aspectRatio: `${imageRatio(width, height)}` }}
        onClick={(event) => {
          event.stopPropagation();
          setOpen(true);
        }}
        aria-label="Abrir foto del chat"
      >
        <img src={url} alt="Foto del chat" loading="lazy" />
        <span className={styles.imageCardShade} aria-hidden="true" />
        <span className={styles.imageCardHint} aria-hidden="true">
          <Icon name="open_in_full" size={14} /> Ver foto
        </span>
        {pending ? (
          <span className={styles.imageCardPending} aria-hidden="true">
            <Icon name="progress_activity" size={22} />
          </span>
        ) : null}
      </button>
      {open ? createPortal(
        <div
          className={styles.imageViewer}
          role="dialog"
          aria-modal="true"
          aria-label="Foto del chat"
          onClick={() => setOpen(false)}
        >
          <div className={styles.imageViewerTop} onClick={(event) => event.stopPropagation()}>
            <span>Foto</span>
            <span className={styles.imageViewerActions}>
              <a href={url} download className={styles.imageViewerAction} aria-label="Descargar foto">
                <Icon name="download" size={20} />
              </a>
              <button type="button" className={styles.imageViewerAction} onClick={() => setOpen(false)} aria-label="Cerrar foto">
                <Icon name="close" size={21} />
              </button>
            </span>
          </div>
          <img
            className={styles.imageViewerImage}
            src={url}
            alt="Foto del chat"
            onClick={(event) => event.stopPropagation()}
          />
        </div>,
        document.body
      ) : null}
    </>
  );
}

function MessageBubble({
  message,
  peer,
  viewerId,
  onReply,
  onJumpToMessage,
  onRetry
}: {
  message: ChatMessage;
  peer: Conversation["other"];
  viewerId?: number;
  onReply: (message: ChatMessage) => void;
  onJumpToMessage: (messageId: number) => void;
  onRetry: (message: ChatMessage) => void;
}) {
  const mine = message.mine;
  const canReply = !message.pending && !message.failed && message.id > 0;
  const receipt = message.read ? "read" : message.delivered ? "delivered" : "sent";
  const receiptLabel = receipt === "read" ? "Visto" : receipt === "delivered" ? "Entregado" : "Enviado";
  const hasImage = Boolean(message.image_url);
  const imageWithText = hasImage && (Boolean(message.body) || Boolean(message.reply_to));
  return (
    <div className={`${styles.messageRow} ${mine ? styles.messageMine : ""}`.trim()}>
      {!mine ? <GriidAvatar src={avatarFor(peer)} alt="" size={30} ring="muted" online={peer.is_online} profileId={peer.id} /> : null}
      <div className={styles.messageColumn}>
        {!mine ? <span className={styles.sender}><ProfileTap userId={peer.id} label={`Abrir perfil de ${personName(peer)}`}>{personName(peer)}</ProfileTap>{peer.is_verified ? <VerifiedMark size={12} /> : null}</span> : null}
        <SwipeReply messageId={message.id} onReply={() => { if (canReply) onReply(message); }}>
          {({ offset, swiping, handlers }) => (
            <div
              className={`${styles.bubble} ${mine ? styles.bubbleMine : ""} ${hasImage ? (imageWithText ? styles.bubbleImageCaption : styles.bubbleImage) : ""} ${message.failed ? styles.bubbleFailed : ""} ${swiping ? styles.bubbleSwiping : ""}`.trim()}
              style={{ transform: `translateX(${offset}px)` }}
              {...handlers}
            >
              {message.reply_to ? (
                <QuotedMessage
                  reply={message.reply_to}
                  viewerId={viewerId}
                  fallbackAuthor={personName(peer)}
                  onJump={onJumpToMessage}
                />
              ) : null}
              {message.audio_url ? (
                <VoiceNotePlayer
                  url={message.audio_url}
                  durationMs={message.audio_duration_ms || 0}
                  mine={mine}
                />
              ) : null}
              {message.image_url ? (
                <ChatImageCard
                  url={message.image_url}
                  width={message.image_width}
                  height={message.image_height}
                  pending={message.pending}
                />
              ) : null}
              {message.body ? <p>{message.body}</p> : null}
              <span className={styles.bubbleMeta} aria-live="polite">
                {canReply ? (
                  <button
                    type="button"
                    className={styles.replyButton}
                    onClick={() => onReply(message)}
                    aria-label="Responder mensaje"
                    title="Responder"
                  >
                    <Icon name="reply" size={14} />
                  </button>
                ) : null}
                <span className={styles.time}>{timeLabel(message.created_at)}</span>
                {mine && message.pending ? <span className={styles.messageStatus}>Enviando…</span> : null}
                {mine && message.failed ? (
                  <button type="button" className={styles.retry} onClick={() => onRetry(message)}>
                    No enviado · Reintentar
                  </button>
                ) : null}
                {mine && !message.pending && !message.failed ? (
                  <span
                    className={`${styles.readMark} ${
                      receipt === "read"
                        ? styles.readMarkRead
                        : receipt === "delivered"
                          ? styles.readMarkDelivered
                          : styles.readMarkSent
                    }`.trim()}
                    aria-label={receiptLabel}
                  >
                    <Icon name={receipt === "sent" ? "done" : "done_all"} size={15} />
                    <span className={styles.readMarkText}>{receiptLabel}</span>
                  </span>
                ) : null}
              </span>
            </div>
          )}
        </SwipeReply>
      </div>
    </div>
  );
}

function Composer({
  value,
  onChange,
  onSubmit,
  onVoice,
  onImage,
  onVoiceError,
  replyTo,
  replyAuthorName,
  onCancelReply,
  busy,
  imageBusy,
  placeholder
}: {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onVoice: (blob: Blob, durationMs: number) => void | Promise<void>;
  onImage: (file: File) => void | Promise<void>;
  onVoiceError: (message: string) => void;
  replyTo: MessageReply | null;
  replyAuthorName: string;
  onCancelReply: () => void;
  busy: boolean;
  imageBusy?: boolean;
  placeholder: string;
}) {
  const formRef = useRef<HTMLFormElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const [emojiOpen, setEmojiOpen] = useState(false);
  const recorder = useVoiceRecorder({ onSend: onVoice, onError: onVoiceError });
  const voiceActive = recorder.recording || recorder.uploading;

  useEffect(() => {
    if (replyTo) inputRef.current?.focus();
  }, [replyTo?.id]);

  useEffect(() => {
    if (!emojiOpen) return;
    const closeOnOutside = (event: PointerEvent) => {
      if (!formRef.current?.contains(event.target as Node)) setEmojiOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setEmojiOpen(false);
    };
    document.addEventListener("pointerdown", closeOnOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [emojiOpen]);

  const addEmoji = (emoji: string) => {
    const input = inputRef.current;
    const next = insertEmoji(value, emoji, input?.selectionStart ?? value.length, input?.selectionEnd ?? value.length);
    onChange(next.value);
    requestAnimationFrame(() => {
      input?.focus();
      input?.setSelectionRange(next.caret, next.caret);
    });
  };

  const submit = () => {
    if (voiceActive) return;
    setEmojiOpen(false);
    onSubmit();
  };

  const startRecording = () => {
    setEmojiOpen(false);
    void recorder.start();
  };

  const pickImage = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!/^image\/(jpeg|png|webp|gif)$/i.test(file.type)) {
      onVoiceError("Usa una imagen JPG, PNG, WebP o GIF.");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      onVoiceError("La imagen supera los 5 MB.");
      return;
    }
    setEmojiOpen(false);
    void onImage(file);
  };

  return (
    <form
      ref={formRef}
      className={styles.composer}
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <input
        ref={imageInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/gif"
        className={styles.imageInput}
        onChange={pickImage}
        tabIndex={-1}
        aria-hidden="true"
      />
      {emojiOpen ? <EmojiPicker onPick={addEmoji} onClose={() => setEmojiOpen(false)} /> : null}
      {replyTo ? (
        <div className={styles.replyComposer} role="status" aria-live="polite">
          <span className={styles.replyComposerIcon} aria-hidden="true"><Icon name="reply" size={17} /></span>
          <span className={styles.replyComposerCopy}>
            <strong>Respondiendo a {replyAuthorName}</strong>
            <small>{replyPreview(replyTo)}</small>
          </span>
          <button
            type="button"
            className={styles.replyComposerClose}
            onClick={onCancelReply}
            aria-label="Cancelar respuesta"
          >
            <Icon name="close" size={18} />
          </button>
        </div>
      ) : null}
      <div className={styles.composerRow}>
        {voiceActive ? (
          <div className={styles.voiceRecording} role="status" aria-live="polite">
            {recorder.uploading ? (
              <>
                <span className={styles.voiceUploading}><Icon name="progress_activity" size={21} /></span>
                <span className={styles.voiceTimer}>Enviando nota de voz…</span>
              </>
            ) : (
              <>
                <button
                  type="button"
                  className={styles.voiceAction}
                  onClick={recorder.cancel}
                  aria-label="Cancelar nota de voz"
                >
                  <Icon name="delete" size={21} />
                </button>
                <span className={styles.voiceDot} aria-hidden="true" />
                <span className={styles.voiceTimer}>{formatVoiceTime(recorder.elapsedMs)}</span>
                <span className={styles.voiceHint}>Grabando…</span>
                <button
                  type="button"
                  className={styles.voiceSend}
                  onClick={recorder.send}
                  aria-label="Enviar nota de voz"
                >
                  <Icon name="send" size={20} />
                </button>
              </>
            )}
          </div>
        ) : (
          <>
            <button
              type="button"
              className={styles.emojiButton}
              aria-label={emojiOpen ? "Cerrar emojis" : "Abrir emojis"}
              aria-expanded={emojiOpen}
              aria-controls={emojiOpen ? "chat-emoji-picker" : undefined}
              onClick={() => setEmojiOpen((open) => !open)}
            >
              <Icon name={emojiOpen ? "close" : "mood"} size={22} />
            </button>
            <textarea
              ref={inputRef}
              className={styles.composerInput}
              value={value}
              onChange={(event) => onChange(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  submit();
                }
              }}
              placeholder={placeholder}
              maxLength={2000}
              rows={1}
              aria-label="Escribir mensaje"
            />
            {value.length >= 1700 ? (
              <span className={styles.composerCounter} role="status" aria-live="polite">
                {value.length}/2000
              </span>
            ) : null}
            <button
              type="button"
              className={styles.imageButton}
              onClick={() => imageInputRef.current?.click()}
              disabled={busy}
              aria-label="Enviar imagen"
              title="Enviar imagen"
              aria-busy={imageBusy || undefined}
            >
              <Icon
                name={imageBusy ? "progress_activity" : "image"}
                size={22}
                className={imageBusy ? styles.imageButtonBusy : ""}
              />
            </button>
            {value.trim() ? (
              <GriidButton
                type="submit"
                size="sm"
                iconOnly
                loading={busy}
                disabled={busy}
                aria-label="Enviar mensaje"
                icon={<Icon name="send" size={19} />}
                className={styles.sendButton}
              />
            ) : (
              <button
                type="button"
                className={styles.sendButton}
                aria-label="Grabar nota de voz"
                onClick={startRecording}
                disabled={busy}
              >
                <Icon name="mic" size={21} />
              </button>
            )}
          </>
        )}
      </div>
    </form>
  );
}

export function MessagesPage() {
  const { user } = useSession();
  const { id } = useParams();
  const navigate = useNavigate();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const conversationId = Number(id) || 0;
  const [query, setQuery] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [filter, setFilter] = useState<ConversationFilter>("all");
  const [body, setBody] = useState("");
  const [replyTo, setReplyTo] = useState<MessageReply | null>(null);
  const [sending, setSending] = useState(false);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [starting, setStarting] = useState(0);
  const [actionConversation, setActionConversation] = useState<Conversation | null>(null);
  const [prefBusy, setPrefBusy] = useState(false);
  const [storyOverrides, setStoryOverrides] = useState<Record<number, Story>>({});
  const [showScrollDown, setShowScrollDown] = useState(false);
  const [visible, setVisible] = useState(() => document.visibilityState !== "hidden");
  const threadBodyRef = useRef<HTMLDivElement>(null);
  const nearBottom = useRef(true);
  const draftReady = useRef(false);

  useEffect(() => {
    const timer = window.setTimeout(() => setSearchTerm(query.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    const onVisibility = () => setVisible(document.visibilityState !== "hidden");
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  useEffect(() => {
    let draft = "";
    if (conversationId) {
      try {
        draft = window.localStorage.getItem(`griid:chat:draft:${conversationId}`) || "";
      } catch {
        draft = "";
      }
    }
    draftReady.current = false;
    setBody(draft);
    setReplyTo(null);
  }, [conversationId]);

  useEffect(() => {
    if (!conversationId) return;
    if (!draftReady.current) {
      draftReady.current = true;
      return;
    }
    try {
      if (body) window.localStorage.setItem(`griid:chat:draft:${conversationId}`, body);
      else window.localStorage.removeItem(`griid:chat:draft:${conversationId}`);
    } catch {
      // Sin almacenamiento el chat sigue funcionando; solo no conserva borradores.
    }
  }, [body, conversationId]);

  const conversationsQuery = useQuery({
    queryKey: ["conversations", searchTerm],
    queryFn: () => api.conversations(searchTerm.length >= 2 ? searchTerm : ""),
    enabled: Boolean(user),
    staleTime: 5_000,
    refetchInterval: 15_000,
    retry: 1
  });

  const storiesQuery = useQuery({
    queryKey: ["stories", "chat", user?.id ?? "guest"],
    queryFn: () => api.stories(),
    enabled: Boolean(user),
    staleTime: 30_000,
    retry: 1
  });

  const playersQuery = useQuery({
    queryKey: ["user-search", searchTerm],
    queryFn: () => api.userSearch(searchTerm),
    enabled: Boolean(user) && !conversationId && searchTerm.length >= 2,
    staleTime: 30_000,
    retry: 1
  });

  const threadQuery = useQuery({
    queryKey: ["conversation", conversationId],
    queryFn: () => api.messages(conversationId),
    enabled: Boolean(user) && conversationId > 0,
    staleTime: 0,
    refetchInterval: conversationId > 0 && !sending ? 8_000 : false,
    retry: 1
  });

  const conversation = threadQuery.data?.conversation
    ?? conversationsQuery.data?.items.find((item) => item.id === conversationId)
    ?? null;

  const conversations = useMemo(() => {
    const items = conversationsQuery.data?.items ?? [];
    const scoped = filter === "archived"
      ? items.filter((item) => item.archived)
      : items.filter((item) => !item.archived);
    const filtered = filter === "unread" ? scoped.filter((item) => item.unread > 0) : scoped;
    return [...filtered].sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)));
  }, [conversationsQuery.data?.items, filter]);

  const playerResults = useMemo(
    () => (playersQuery.data?.items ?? []).filter((player) => player.id !== user?.id),
    [playersQuery.data?.items, user?.id]
  );

  const chatStories = useMemo(
    () => (storiesQuery.data?.items ?? []).map((story) => storyOverrides[story.id] ?? story),
    [storiesQuery.data?.items, storyOverrides]
  );

  useEffect(() => {
    if (!threadQuery.data) return;
    if ((threadQuery.data.conversation.unread ?? 0) <= 0) return;
    if (!visible) return;
    let active = true;
    api.readConversation(conversationId)
      .then(() => {
        if (!active) return;
        queryClient.setQueryData<ThreadData>(["conversation", conversationId], (current) =>
          current
            ? { ...current, conversation: { ...current.conversation, unread: 0 } }
            : current
        );
        void queryClient.invalidateQueries({ queryKey: ["conversations"] });
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [conversationId, queryClient, threadQuery.data?.conversation.unread, visible]);

  useEffect(() => {
    nearBottom.current = true;
    setShowScrollDown(false);
  }, [conversationId]);

  useEffect(() => {
    const element = threadBodyRef.current;
    if (!element) return;
    const onScroll = () => {
      const distance = element.scrollHeight - element.scrollTop - element.clientHeight;
      nearBottom.current = distance < 96;
      setShowScrollDown(distance > 220);
    };
    element.addEventListener("scroll", onScroll, { passive: true });
    return () => element.removeEventListener("scroll", onScroll);
  }, [conversationId, threadQuery.data?.items.length]);

  useEffect(() => {
    const element = threadBodyRef.current;
    if (!element || !nearBottom.current) return;
    element.scrollTo({ top: element.scrollHeight, behavior: "smooth" });
    setShowScrollDown(false);
  }, [threadQuery.data?.items.length]);

  const scrollToBottom = () => {
    const element = threadBodyRef.current;
    if (!element) return;
    element.scrollTo({ top: element.scrollHeight, behavior: "smooth" });
    setShowScrollDown(false);
  };

  useEffect(() => {
    const viewport = window.visualViewport;
    if (!viewport) return;
    const sync = () => {
      const keyboard = Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop);
      document.documentElement.style.setProperty("--griid-kb", `${Math.round(keyboard)}px`);
    };
    viewport.addEventListener("resize", sync);
    viewport.addEventListener("scroll", sync);
    sync();
    return () => {
      viewport.removeEventListener("resize", sync);
      viewport.removeEventListener("scroll", sync);
      document.documentElement.style.removeProperty("--griid-kb");
    };
  }, []);

  if (!user) return null;

  const startConversation = async (playerId: number) => {
    setStarting(playerId);
    try {
      const result = await api.startConversation(playerId);
      setQuery("");
      setSearchTerm("");
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
      navigate(`/chat/${result.conversation.id}`);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo abrir el chat.", "error");
    } finally {
      setStarting(0);
    }
  };

  const applyChatPreference = async (
    patch: { pinned?: boolean; archived?: boolean; muted?: boolean; deleted?: boolean },
    message: string
  ) => {
    const target = actionConversation;
    if (!target || prefBusy) return;
    setPrefBusy(true);
    try {
      await api.updateConversationPreferences(target.id, patch);
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
      if (patch.deleted && target.id === conversationId) navigate("/chat");
      push(message, "success");
      setActionConversation(null);
    } catch (reason) {
      push(errorMessage(reason, "No se pudo actualizar el chat."), "error");
    } finally {
      setPrefBusy(false);
    }
  };

  const markChatRead = async () => {
    const target = actionConversation;
    if (!target || prefBusy) return;
    setPrefBusy(true);
    try {
      await api.readConversation(target.id);
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
      await queryClient.invalidateQueries({ queryKey: ["conversation", target.id] });
      push("Chat marcado como leído", "success");
      setActionConversation(null);
    } catch (reason) {
      push(errorMessage(reason, "No se pudo marcar el chat como leído."), "error");
    } finally {
      setPrefBusy(false);
    }
  };

  const deleteChat = async () => {
    const target = actionConversation;
    if (!target) return;
    if (!window.confirm("¿Eliminar este chat? Desaparecerá de tu bandeja hasta que llegue un mensaje nuevo.")) return;
    await applyChatPreference({ deleted: true }, "Chat eliminado");
  };

  const jumpToMessage = (messageId: number) => {
    const element = document.querySelector<HTMLElement>(`[data-message-id="${messageId}"]`);
    if (!element) return;
    element.scrollIntoView({ behavior: "smooth", block: "center" });
    element.classList.add(styles.messageFlash);
    window.setTimeout(() => element.classList.remove(styles.messageFlash), 1200);
  };

  const deliver = async (
    text: string,
    tempId = -Date.now(),
    audio?: { url: string; durationMs: number },
    reply?: MessageReply | null,
    image?: ChatImage
  ) => {
    if (!conversationId || sending) return;
    await queryClient.cancelQueries({ queryKey: ["conversation", conversationId] });
    setSending(true);
    const optimistic: ChatMessage = {
      id: tempId,
      body: text,
      audio_url: audio?.url,
      audio_duration_ms: audio?.durationMs,
      image_url: image?.url,
      image_width: image?.width,
      image_height: image?.height,
      sender_id: user?.id ?? 0,
      mine: true,
      pending: true,
      created_at: new Date().toISOString(),
      reply_to: reply || null
    };
    queryClient.setQueryData<ThreadData>(["conversation", conversationId], (current) => {
      if (!current) return current;
      const existing = current.items.some((item) => item.id === tempId);
      return {
        ...current,
        items: existing
          ? current.items.map((item) => item.id === tempId ? optimistic : item)
          : [...current.items, optimistic]
      };
    });
    try {
      const result = await api.sendMessage(conversationId, text, audio, reply?.id, image, threadQuery.data?.conversation.other.id);
      queryClient.setQueryData<ThreadData>(["conversation", conversationId], (current) => {
        if (!current) return current;
        return {
          ...current,
          conversation: {
            ...current.conversation,
            last_message: {
              id: result.message.id,
              body: result.message.body,
              audio_url: result.message.audio_url,
              audio_duration_ms: result.message.audio_duration_ms,
              image_url: result.message.image_url,
              image_width: result.message.image_width,
              image_height: result.message.image_height,
              sender_id: result.message.sender_id,
              created_at: result.message.created_at
            },
            updated_at: result.message.created_at
          },
          items: [
            ...current.items.filter((item) => item.id !== tempId),
            { ...result.message, mine: true }
          ]
        };
      });
      void queryClient.invalidateQueries({ queryKey: ["conversation", conversationId] });
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
      playMessageSound("sent");
    } catch (reason) {
      queryClient.setQueryData<ThreadData>(["conversation", conversationId], (current) => {
        if (!current) return current;
        return {
          ...current,
          items: current.items.map((item) => item.id === tempId ? { ...item, pending: false, failed: true } : item)
        };
      });
      playMessageSound("failed");
      push(errorMessage(reason, "No se pudo enviar el mensaje."), "error");
    } finally {
      setSending(false);
    }
  };

  const submit = () => {
    const text = body.trim();
    if (!conversationId || !text || sending) return;
    const pendingReply = replyTo;
    setBody("");
    setReplyTo(null);
    void deliver(text, -Date.now(), undefined, pendingReply);
  };

  const sendVoice = async (blob: Blob, durationMs: number) => {
    if (!conversationId || sending || uploadingImage) return;
    try {
      const uploaded = await api.uploadAudio(blob, durationMs);
      const pendingReply = replyTo;
      setReplyTo(null);
      await deliver("", -Date.now(), {
        url: uploaded.url,
        durationMs: uploaded.duration_ms || durationMs
      }, pendingReply);
    } catch (reason) {
      push(errorMessage(reason, "No se pudo enviar la nota de voz."), "error");
    }
  };

  const sendImage = async (file: File) => {
    if (!conversationId || sending || uploadingImage) return;
    setUploadingImage(true);
    const pendingReply = replyTo;
    try {
      const size = await readImageSize(file);
      const uploaded = await api.uploadImage(file);
      setReplyTo(null);
      await deliver("", -Date.now(), undefined, pendingReply, {
        url: uploaded.url,
        ...size
      });
    } catch (reason) {
      push(errorMessage(reason, "No se pudo enviar la imagen."), "error");
    } finally {
      setUploadingImage(false);
    }
  };

  const threadError = threadQuery.error ? errorMessage(threadQuery.error, "No se pudo abrir la conversación.") : "";
  const listError = conversationsQuery.error ? errorMessage(conversationsQuery.error, "No se pudieron cargar tus mensajes.") : "";

  return (
    <GriidAppShell
      active={undefined}
      headerVariant="hub"
      showHeader={!conversationId}
      showBottomNav={!conversationId}
      bare={Boolean(conversationId)}
      contentClassName={conversationId ? styles.chatMain : styles.wideMain}
    >
      <div className={`${styles.page} ${conversationId ? styles.pageChat : ""}`.trim()} data-testid="messages-page">
        <div className={styles.pageIntro}>
          <h1>Tus chats privados</h1>
          <p>Habla en privado con otros jugadores. Todo se actualiza al instante.</p>
        </div>

        <div className={`${styles.layout} ${conversationId ? "" : styles.layoutSolo}`.trim()}>
          <aside className={styles.inbox} data-thread={conversationId ? "true" : "false"}>
            <div className={styles.inboxHead}>
              <div>
                <span className={styles.eyebrow}>Mensajes</span>
                <strong>{conversations.length ? `${conversations.length} ${conversations.length === 1 ? "conversación" : "conversaciones"}` : "Mensajes"}</strong>
              </div>
              <div className={styles.inboxActions}>
                <button
                  type="button"
                  className={`${styles.smallIcon} ${styles.searchToggle}`.trim()}
                  onClick={() => {
                    if (searchOpen) {
                      setSearchOpen(false);
                      setQuery("");
                      setSearchTerm("");
                    } else {
                      setSearchOpen(true);
                    }
                  }}
                  aria-label={searchOpen ? "Cerrar búsqueda" : "Buscar conversación o jugador"}
                  aria-expanded={searchOpen}
                >
                  <Icon name={searchOpen ? "close" : "search"} size={18} />
                </button>
                <Link to="/comunidad" className={styles.smallIcon} aria-label="Ir a comunidad">
                  <Icon name="group" size={18} />
                </Link>
              </div>
            </div>

            {searchOpen ? (
              <GriidSearchBar
                value={query}
                onChange={setQuery}
                placeholder="Buscar conversación o jugador"
                label="Buscar conversación o jugador"
                className={styles.search}
                autoFocus
              />
            ) : null}

            <div className={styles.chatStories}>
              <StoryRail
                stories={chatStories}
                onCreate={() => navigate("/crear/historia")}
                onViewed={(story) => setStoryOverrides((current) => ({ ...current, [story.id]: story }))}
                hideHeading
                actionInline
                online="contacts"
                action={
                  <Link to="/historias" className={styles.storiesAll}>
                    Ver todas <Icon name="arrow_forward" size={13} />
                  </Link>
                }
              />
            </div>

            <div className={styles.filters} role="group" aria-label="Filtrar conversaciones">
              <GriidChip className={styles.filterChip} selected={filter === "all"} onClick={() => setFilter("all")}>Todos</GriidChip>
              <GriidChip className={styles.filterChip} selected={filter === "unread"} onClick={() => setFilter("unread")}>No leídos</GriidChip>
              <GriidChip className={styles.filterChip} selected={filter === "archived"} onClick={() => setFilter("archived")}>Archivados</GriidChip>
            </div>

            {!conversationId && searchTerm.length >= 2 ? (
              <div className={styles.people}>
                <span className={styles.peopleTitle}>Jugadores</span>
                {playersQuery.isLoading ? <GriidSkeleton width="100%" height={44} /> : null}
                {playerResults.slice(0, 5).map((player) => (
                  <button
                    type="button"
                    className={styles.personRow}
                    key={player.id}
                    onClick={() => void startConversation(player.id)}
                    disabled={starting === player.id}
                  >
                    <GriidAvatar src={avatarFor(player)} alt="" size={34} ring="muted" online={player.is_online} />
                    <span><strong>{personName(player)}</strong><small>{personHandle(player)}</small></span>
                    <Icon name={starting === player.id ? "progress_activity" : "add"} size={17} />
                  </button>
                ))}
                {!playersQuery.isLoading && !playerResults.length ? (
                  <span className={styles.peopleEmpty}>Sin jugadores públicos con ese nombre.</span>
                ) : null}
              </div>
            ) : null}

            <div className={styles.conversationList} aria-live="polite">
              {conversationsQuery.isLoading ? <ConversationSkeleton /> : null}
              {listError ? <ErrorState message={listError} onRetry={() => void conversationsQuery.refetch()} /> : null}
              {!conversationsQuery.isLoading && !listError && conversations.map((item) => (
                <ConversationRow
                  key={item.id}
                  conversation={item}
                  active={item.id === conversationId}
                  onLongPress={setActionConversation}
                />
              ))}
              {!conversationsQuery.isLoading && !listError && !conversations.length ? (
                <EmptyState
                  icon={filter === "archived" ? "archive" : "forum"}
                  title={
                    filter === "unread"
                      ? "Sin mensajes pendientes"
                      : filter === "archived"
                        ? "Sin chats archivados"
                        : "Sin conversaciones"
                  }
                  body={
                    filter === "archived"
                      ? "Los chats que archives aparecerán aquí."
                      : "Busca a un jugador para abrir el primer mensaje."
                  }
                />
              ) : null}
            </div>
          </aside>

          <section className={styles.thread} data-thread={conversationId ? "true" : "false"} aria-live="polite">
            {!conversationId ? (
              <div className={styles.threadEmpty}>
                <span className={styles.threadEmptyIcon}><Icon name="forum" size={30} /></span>
                <h2>Elige una conversación</h2>
                <p>Selecciona un chat de la bandeja o busca a un jugador para empezar.</p>
              </div>
            ) : threadQuery.isLoading ? (
              <div className={styles.threadLoading}>
                <GriidSkeleton width="58%" height={16} />
                <GriidSkeleton width="76%" height={54} />
                <GriidSkeleton width="62%" height={54} />
              </div>
            ) : threadError || !conversation ? (
              <div className={styles.threadError}>
                <ErrorState message={threadError || "No se pudo abrir la conversación."} onRetry={() => void threadQuery.refetch()} />
                <Link to="/chat" className={styles.backLink}><Icon name="arrow_back" size={17} /> Volver a mensajes</Link>
              </div>
            ) : (
              <>
                <header className={styles.threadHead}>
                  <Link to="/chat" className={styles.threadBack} aria-label="Volver a mensajes">
                    <Icon name="arrow_back" size={20} />
                  </Link>
                  <Link to={`/u/${conversation.other.id}`} className={styles.peer}>
                    <GriidAvatar src={avatarFor(conversation.other)} alt="" size={42} ring={conversation.other.is_verified ? "gold" : "muted"} online={conversation.other.is_online} frame={conversation.other.frame} />
                    <span>
                      <strong>{personName(conversation.other)}{conversation.other.is_verified ? <VerifiedMark size={13} /> : null}</strong>
                      <small>{personHandle(conversation.other)}</small>
                    </span>
                  </Link>
                  <Link to={`/u/${conversation.other.id}`} className={styles.smallIcon} aria-label="Abrir perfil">
                    <Icon name="person" size={19} />
                  </Link>
                </header>

                <div className={styles.threadBody} ref={threadBodyRef}>
                  <div className={styles.dayRule}><span>{dayLabel(threadQuery.data?.items[0]?.created_at)}</span></div>
                  {threadQuery.data?.items.length ? threadQuery.data.items.map((message) => (
                    <MessageBubble
                      key={message.id}
                      message={message}
                      peer={conversation.other}
                      viewerId={user?.id}
                      onReply={(selected) => setReplyTo(selected)}
                      onJumpToMessage={jumpToMessage}
                      onRetry={(failed) =>
                        void deliver(
                          failed.body,
                          failed.id,
                          failed.audio_url
                            ? { url: failed.audio_url, durationMs: failed.audio_duration_ms || 0 }
                            : undefined,
                          failed.reply_to,
                          failed.image_url
                            ? { url: failed.image_url, width: failed.image_width || 0, height: failed.image_height || 0 }
                            : undefined
                        )
                      }
                    />
                  )) : (
                    <EmptyState icon="waving_hand" title="Rompe el hielo" body="Todavía no hay mensajes en esta conversación." />
                  )}
                  <div />
                </div>

                {showScrollDown ? (
                  <button
                    type="button"
                    className={styles.scrollDown}
                    onClick={scrollToBottom}
                    aria-label="Ir al final del chat"
                    title="Ir al final del chat"
                  >
                    <Icon name="arrow_downward" size={18} />
                  </button>
                ) : null}

                <Composer
                  value={body}
                  onChange={setBody}
                  onSubmit={submit}
                  onVoice={sendVoice}
                  onImage={sendImage}
                  onVoiceError={(message) => push(message, "error")}
                  replyTo={replyTo}
                  replyAuthorName={replyTo ? replyAuthor(replyTo, user?.id, personName(conversation.other)) : ""}
                  onCancelReply={() => setReplyTo(null)}
                  busy={sending || uploadingImage}
                  imageBusy={uploadingImage}
                  placeholder={`Escribe a ${personName(conversation.other)}...`}
                />
              </>
            )}
          </section>
        </div>

        <p className={styles.limitNote}>
          <Icon name="lock" size={15} /> El texto de los mensajes directos se cifra en tu dispositivo cuando ambos tienen una clave E2E registrada. Si la otra persona usa una versión anterior, el mensaje viaja sin cifrar para no bloquear el chat. Las fotos y notas de voz todavía viajan sin ese cifrado.
        </p>
      </div>

      <GriidBottomSheet
        open={Boolean(actionConversation)}
        onClose={() => setActionConversation(null)}
        title={actionConversation ? personName(actionConversation.other) : "Chat"}
        description="Gestiona este chat sin salir de tu bandeja."
        compact
      >
        {actionConversation ? (
          <div className={styles.sheetActions} role="menu" aria-label="Opciones del chat">
            <button
              type="button"
              role="menuitem"
              className={styles.sheetAction}
              disabled={prefBusy}
              onClick={() => void applyChatPreference(
                { pinned: !actionConversation.pinned },
                actionConversation.pinned ? "Chat desfijado" : "Chat fijado"
              )}
            >
              <span className={styles.sheetActionIcon}><Icon name="push_pin" size={19} /></span>
              <span><strong>{actionConversation.pinned ? "Desfijar chat" : "Fijar chat"}</strong><small>Mantenerlo arriba en tu bandeja</small></span>
            </button>
            <button
              type="button"
              role="menuitem"
              className={styles.sheetAction}
              disabled={prefBusy}
              onClick={() => void applyChatPreference(
                { archived: !actionConversation.archived },
                actionConversation.archived ? "Chat desarchivado" : "Chat archivado"
              )}
            >
              <span className={styles.sheetActionIcon}><Icon name="archive" size={19} /></span>
              <span><strong>{actionConversation.archived ? "Desarchivar chat" : "Archivar chat"}</strong><small>Guardarlo sin borrar los mensajes</small></span>
            </button>
            <button
              type="button"
              role="menuitem"
              className={styles.sheetAction}
              disabled={prefBusy}
              onClick={() => void applyChatPreference(
                { muted: !actionConversation.muted },
                actionConversation.muted ? "Notificaciones activadas" : "Chat silenciado"
              )}
            >
              <span className={styles.sheetActionIcon}><Icon name={actionConversation.muted ? "notifications_off" : "notifications"} size={19} /></span>
              <span><strong>{actionConversation.muted ? "Activar notificaciones" : "Silenciar chat"}</strong><small>{actionConversation.muted ? "Volver a recibir avisos" : "No recibir avisos de este chat"}</small></span>
            </button>
            {actionConversation.unread ? (
              <button type="button" role="menuitem" className={styles.sheetAction} disabled={prefBusy} onClick={() => void markChatRead()}>
                <span className={styles.sheetActionIcon}><Icon name="check" size={19} /></span>
                <span><strong>Marcar como leído</strong><small>Quitar el contador de pendientes</small></span>
              </button>
            ) : null}
            <button
              type="button"
              role="menuitem"
              className={`${styles.sheetAction} ${styles.sheetDanger}`}
              disabled={prefBusy}
              onClick={() => void deleteChat()}
            >
              <span className={styles.sheetActionIcon}><Icon name="delete" size={19} /></span>
              <span><strong>Eliminar chat</strong><small>Ocultarlo hasta que llegue un mensaje nuevo</small></span>
            </button>
          </div>
        ) : null}
      </GriidBottomSheet>
    </GriidAppShell>
  );
}

export function SpaceChatPage() {
  const { user } = useSession();
  const { id } = useParams();
  const navigate = useNavigate();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const spaceId = Number(id) || 0;
  const [body, setBody] = useState("");
  const [replyTo, setReplyTo] = useState<MessageReply | null>(null);
  const [sending, setSending] = useState(false);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [infoOpen, setInfoOpen] = useState(false);
  const [inviteBusy, setInviteBusy] = useState(false);
  const [showScrollDown, setShowScrollDown] = useState(false);
  const groupBodyRef = useRef<HTMLDivElement>(null);
  const groupNearBottom = useRef(true);
  const infoSwipe = useRef<{ x: number; y: number } | null>(null);
  const chatSwipe = useRef<{ x: number; y: number } | null>(null);

  const spaceQuery = useQuery({
    queryKey: ["space", spaceId],
    queryFn: () => api.space(spaceId),
    enabled: Boolean(user) && spaceId > 0,
    staleTime: 30_000,
    retry: 1
  });

  const membersQuery = useQuery({
    queryKey: ["space", spaceId, "members"],
    queryFn: () => api.spaceMembers(spaceId),
    enabled: Boolean(user) && spaceId > 0,
    staleTime: 30_000,
    retry: 1
  });

  const threadQuery = useQuery({
    queryKey: ["space", spaceId, "messages"],
    queryFn: () => api.spaceMessages(spaceId),
    enabled: Boolean(user) && spaceId > 0,
    staleTime: 0,
    refetchInterval: spaceId > 0 ? 8_000 : false,
    retry: 1
  });

  const space = threadQuery.data?.space ?? spaceQuery.data?.space ?? null;
  const members: SpaceMember[] = membersQuery.data?.items ?? [];
  const backTo = space?.kind === "clan" ? `/clanes/${spaceId}` : `/grupos/${spaceId}`;
  const memberLabel = space ? `${space.member_count} ${space.member_count === 1 ? "miembro" : "miembros"}` : "Cargando grupo...";

  useEffect(() => {
    setReplyTo(null);
    groupNearBottom.current = true;
    setShowScrollDown(false);
  }, [spaceId]);

  useEffect(() => {
    const element = groupBodyRef.current;
    if (!element) return;
    const onScroll = () => {
      const distance = element.scrollHeight - element.scrollTop - element.clientHeight;
      groupNearBottom.current = distance < 96;
      setShowScrollDown(distance > 220);
    };
    element.addEventListener("scroll", onScroll, { passive: true });
    return () => element.removeEventListener("scroll", onScroll);
  }, [spaceId, threadQuery.data?.items.length]);

  useEffect(() => {
    const element = groupBodyRef.current;
    if (!element || !groupNearBottom.current) return;
    element.scrollTo({ top: element.scrollHeight, behavior: "smooth" });
    setShowScrollDown(false);
  }, [threadQuery.data?.items.length]);

  const scrollToBottom = () => {
    const element = groupBodyRef.current;
    if (!element) return;
    element.scrollTo({ top: element.scrollHeight, behavior: "smooth" });
    setShowScrollDown(false);
  };

  useEffect(() => {
    if (!infoOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setInfoOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [infoOpen]);

  if (!user) return null;

  const startChatSwipe = (event: React.TouchEvent<HTMLDivElement>) => {
    if (infoOpen || event.touches.length !== 1) return;
    if ((event.target as HTMLElement).closest("[data-message-id]")) return;
    const touch = event.touches[0];
    if (touch.clientX <= 28) chatSwipe.current = { x: touch.clientX, y: touch.clientY };
  };

  const endChatSwipe = (event: React.TouchEvent<HTMLDivElement>) => {
    const start = chatSwipe.current;
    chatSwipe.current = null;
    if (!start) return;
    const touch = event.changedTouches[0];
    if (touch.clientX - start.x > 90 && Math.abs(touch.clientY - start.y) < 70) navigate(backTo);
  };

  const startInfoSwipe = (event: React.TouchEvent<HTMLDivElement>) => {
    if (event.touches.length !== 1) return;
    const touch = event.touches[0];
    infoSwipe.current = { x: touch.clientX, y: touch.clientY };
  };

  const endInfoSwipe = (event: React.TouchEvent<HTMLDivElement>) => {
    const start = infoSwipe.current;
    infoSwipe.current = null;
    if (!start) return;
    const touch = event.changedTouches[0];
    if (touch.clientX - start.x > 90 && Math.abs(touch.clientY - start.y) < 70) setInfoOpen(false);
  };

  const jumpToMessage = (messageId: number) => {
    const element = document.querySelector<HTMLElement>(`[data-message-id="${messageId}"]`);
    if (!element) return;
    element.scrollIntoView({ behavior: "smooth", block: "center" });
    element.classList.add(styles.messageFlash);
    window.setTimeout(() => element.classList.remove(styles.messageFlash), 1200);
  };

  const submit = async () => {
    const text = body.trim();
    if (!spaceId || !text || sending) return;
    const pendingReply = replyTo;
    setSending(true);
    try {
      const result = await api.sendSpaceMessage(spaceId, text, undefined, pendingReply?.id);
      queryClient.setQueryData<SpaceThreadData>(["space", spaceId, "messages"], (current) => {
        if (!current) return current;
        return { ...current, items: [...current.items, result.message] };
      });
      setBody("");
      setReplyTo(null);
      playMessageSound("sent");
    } catch (reason) {
      playMessageSound("failed");
      push(errorMessage(reason, "No se pudo enviar el mensaje."), "error");
    } finally {
      setSending(false);
    }
  };

  const sendVoice = async (blob: Blob, durationMs: number) => {
    if (!spaceId || sending || uploadingImage) return;
    const pendingReply = replyTo;
    setSending(true);
    try {
      const uploaded = await api.uploadAudio(blob, durationMs);
      const result = await api.sendSpaceMessage(spaceId, "", {
        url: uploaded.url,
        durationMs: uploaded.duration_ms || durationMs
      }, pendingReply?.id);
      queryClient.setQueryData<SpaceThreadData>(["space", spaceId, "messages"], (current) => {
        if (!current) return current;
        return { ...current, items: [...current.items, result.message] };
      });
      setReplyTo(null);
      playMessageSound("sent");
    } catch (reason) {
      playMessageSound("failed");
      push(errorMessage(reason, "No se pudo enviar la nota de voz."), "error");
    } finally {
      setSending(false);
    }
  };

  const sendImage = async (file: File) => {
    if (!spaceId || sending || uploadingImage) return;
    setUploadingImage(true);
    const pendingReply = replyTo;
    try {
      const size = await readImageSize(file);
      const uploaded = await api.uploadImage(file);
      const result = await api.sendSpaceMessage(spaceId, "", undefined, pendingReply?.id, {
        url: uploaded.url,
        ...size
      });
      queryClient.setQueryData<SpaceThreadData>(["space", spaceId, "messages"], (current) => {
        if (!current) return current;
        return { ...current, items: [...current.items, result.message] };
      });
      setReplyTo(null);
      playMessageSound("sent");
    } catch (reason) {
      playMessageSound("failed");
      push(errorMessage(reason, "No se pudo enviar la imagen."), "error");
    } finally {
      setUploadingImage(false);
    }
  };

  const shareInvite = async () => {
    if (!space || inviteBusy) return;
    setInviteBusy(true);
    try {
      const result = await api.spaceInviteLink(space.id);
      const url = spaceShareUrl(space, result.invite_code);
      if (navigator.share) {
        try {
          await navigator.share({
            title: `Únete a ${space.name}`,
            text: "Entra al grupo y al chat con este enlace.",
            url
          });
          return;
        } catch {
          // Compartir cancelado o sin permiso: se ofrece copiar el enlace.
        }
      }
      if (await copyText(url)) {
        push("Enlace de invitación copiado.", "success");
      } else {
        window.prompt("Copia el enlace de invitación:", url);
      }
    } catch (reason) {
      push(errorMessage(reason, "No se pudo crear el enlace de invitación."), "error");
    } finally {
      setInviteBusy(false);
    }
  };

  const error = threadQuery.error ? errorMessage(threadQuery.error, "No se pudo abrir el chat del grupo.") : "";

  return (
    <GriidAppShell
      active="comunidad"
      showHeader={false}
      showBottomNav={false}
      bare
      contentClassName={styles.chatMain}
    >
      <div
        className={`${styles.page} ${styles.pageChat}`.trim()}
        data-testid="space-chat-page"
        onTouchStart={startChatSwipe}
        onTouchEnd={endChatSwipe}
      >
        <header className={styles.groupTopbar}>
          <button type="button" className={styles.smallIcon} onClick={() => navigate(backTo)} aria-label="Volver al grupo">
            <Icon name="arrow_back" size={20} />
          </button>
          <button type="button" className={styles.groupIdentity} onClick={() => setInfoOpen(true)} aria-label="Abrir información del grupo">
            {space?.emblem ? <GriidAvatar src={space.emblem} alt="" size={42} ring="gold" /> : <span className={styles.groupIcon}><Icon name="groups" size={22} /></span>}
            <span>
              <strong>{space?.name || "Chat del grupo"}</strong>
              <small>{memberLabel}{space?.online_count ? ` · ${space.online_count} en línea` : ""}</small>
            </span>
          </button>
          {space?.can_manage ? (
            <button
              type="button"
              className={styles.smallIcon}
              onClick={() => void shareInvite()}
              disabled={inviteBusy}
              aria-label="Compartir enlace de invitación al grupo"
              title="Compartir enlace de invitación"
            >
              <Icon name={inviteBusy ? "hourglass_top" : "link"} size={20} />
            </button>
          ) : null}
          <button type="button" className={styles.smallIcon} onClick={() => setInfoOpen(true)} aria-label="Info del grupo">
            <Icon name="info" size={20} />
          </button>
        </header>

        <GriidCard className={styles.groupThread}>
          {threadQuery.isLoading ? (
            <div className={styles.threadLoading}>
              <GriidSkeleton width="58%" height={16} />
              <GriidSkeleton width="76%" height={54} />
              <GriidSkeleton width="62%" height={54} />
            </div>
          ) : error ? (
            <div className={styles.threadError}>
              <ErrorState message={error} onRetry={() => void threadQuery.refetch()} />
              <Link to={backTo} className={styles.backLink}><Icon name="arrow_back" size={17} /> Volver al grupo</Link>
            </div>
          ) : (
            <>
              <div className={styles.groupMessages} ref={groupBodyRef}>
                <div className={styles.dayRule}><span>{dayLabel(threadQuery.data?.items[0]?.created_at)}</span></div>
                {threadQuery.data?.items.length ? threadQuery.data.items.map((message) => (
                  <div className={`${styles.groupMessage} ${message.mine ? styles.groupMessageMine : ""}`.trim()} key={message.id}>
                    {!message.mine ? <GriidAvatar src={avatarFor(message.sender)} alt="" size={28} ring="muted" online={message.sender.is_online} profileId={message.sender.id} /> : null}
                    <div className={styles.messageColumn}>
                      {!message.mine ? <span className={styles.sender}><ProfileTap userId={message.sender.id} label={`Abrir perfil de ${personName(message.sender)}`}>{personName(message.sender)}</ProfileTap>{message.sender.is_verified ? <VerifiedMark size={12} /> : null}</span> : null}
                      <SwipeReply messageId={message.id} onReply={() => setReplyTo(message)}>
                        {({ offset, swiping, handlers }) => (
                          <div
                            className={`${styles.bubble} ${message.mine ? styles.bubbleMine : ""} ${message.image_url ? (message.body || message.reply_to ? styles.bubbleImageCaption : styles.bubbleImage) : ""} ${swiping ? styles.bubbleSwiping : ""}`.trim()}
                            style={{ transform: `translateX(${offset}px)` }}
                            {...handlers}
                          >
                            {message.reply_to ? (
                              <QuotedMessage
                                reply={message.reply_to}
                                viewerId={user?.id}
                                fallbackAuthor="Jugador"
                                onJump={jumpToMessage}
                              />
                            ) : null}
                            {message.audio_url ? (
                              <VoiceNotePlayer
                                url={message.audio_url}
                                durationMs={message.audio_duration_ms || 0}
                                mine={message.mine}
                              />
                            ) : null}
                            {message.image_url ? (
                              <ChatImageCard
                                url={message.image_url}
                                width={message.image_width}
                                height={message.image_height}
                              />
                            ) : null}
                            {message.body ? <p>{message.body}</p> : null}
                            <span className={styles.bubbleMeta}>
                              <button
                                type="button"
                                className={styles.replyButton}
                                onClick={() => setReplyTo(message)}
                                aria-label="Responder mensaje"
                                title="Responder"
                              >
                                <Icon name="reply" size={14} />
                              </button>
                              {timeLabel(message.created_at)}
                            </span>
                          </div>
                        )}
                      </SwipeReply>
                    </div>
                  </div>
                )) : (
                  <EmptyState icon="forum" title="Sala vacía" body="Sé la primera persona en escribir en este grupo." />
                )}
              </div>
              {showScrollDown ? (
                <button
                  type="button"
                  className={styles.scrollDown}
                  onClick={scrollToBottom}
                  aria-label="Ir al final del chat"
                  title="Ir al final del chat"
                >
                  <Icon name="arrow_downward" size={18} />
                </button>
              ) : null}
              <Composer
                value={body}
                onChange={setBody}
                onSubmit={() => void submit()}
                onVoice={sendVoice}
                onImage={sendImage}
                onVoiceError={(message) => push(message, "error")}
                replyTo={replyTo}
                replyAuthorName={replyTo ? replyAuthor(replyTo, user?.id, "Jugador") : ""}
                onCancelReply={() => setReplyTo(null)}
                busy={sending || uploadingImage}
                imageBusy={uploadingImage}
                placeholder={`Escribe en ${space?.name || "el grupo"}...`}
              />
            </>
          )}
        </GriidCard>

        <div
          className={`${styles.groupInfo} ${infoOpen ? styles.groupInfoOpen : ""}`.trim()}
          role="dialog"
          aria-modal="true"
          aria-label={`Información de ${space?.name || "el grupo"}`}
          aria-hidden={!infoOpen}
          data-testid="group-info"
          onTouchStart={startInfoSwipe}
          onTouchEnd={endInfoSwipe}
        >
          <header className={styles.infoTopbar}>
            <button type="button" className={styles.smallIcon} onClick={() => setInfoOpen(false)} aria-label="Cerrar información del grupo">
              <Icon name="arrow_back" size={20} />
            </button>
            <strong>Info del grupo</strong>
            <Link to={backTo} className={styles.smallIcon} aria-label="Abrir página del grupo">
              <Icon name="open_in_new" size={19} />
            </Link>
          </header>

          <div className={styles.infoScroll}>
            <div className={styles.infoHero}>
              {space?.emblem ? <GriidAvatar src={space.emblem} alt="" size={96} ring="gold" /> : <span className={styles.infoGroupIcon}><Icon name="groups" size={44} /></span>}
              <h2>{space?.name || "Chat del grupo"}</h2>
              <p>{memberLabel}{space?.tag ? ` · TAG ${space.tag}` : ""}</p>
              {space ? <GriidBadge tone="gold">{space.my_role_label || "Miembro"}</GriidBadge> : null}
            </div>

            {space?.description ? (
              <section className={styles.infoSection}>
                <h3>Descripción</h3>
                <p>{space.description}</p>
              </section>
            ) : null}

            {space?.can_manage ? (
              <section className={styles.infoSection}>
                <h3>Invitar al grupo</h3>
                <p>Comparte un enlace para que entren al grupo, acepten y pasen directo al chat.</p>
                <GriidButton
                  size="sm"
                  variant="outline"
                  loading={inviteBusy}
                  onClick={() => void shareInvite()}
                  icon={<Icon name="link" size={16} />}
                >
                  Compartir enlace
                </GriidButton>
              </section>
            ) : null}

            <section className={styles.infoSection}>
              <h3>Detalles</h3>
              <dl className={styles.infoFacts}>
                <div><dt>Miembros</dt><dd>{space?.member_count ?? "—"}{space?.member_limit ? ` / ${space.member_limit}` : ""}</dd></div>
                <div><dt>En línea</dt><dd>{space?.online_count ?? 0}</dd></div>
                <div><dt>Privacidad</dt><dd>{space?.visibility === "private" ? "Privado" : "Público"}</dd></div>
                <div><dt>Ingreso</dt><dd>{space?.join_mode === "open" ? "Abierto" : space?.join_mode === "request" ? "Con solicitud" : "Por invitación"}</dd></div>
                {space?.region ? <div><dt>Región</dt><dd>{space.region}</dd></div> : null}
                {space?.created_at ? <div><dt>Creado</dt><dd>{relative(space.created_at)}</dd></div> : null}
              </dl>
            </section>

            <section className={styles.infoSection}>
              <h3>Miembros <span>{members.length}</span></h3>
              <div className={styles.infoMembers}>
                {membersQuery.isLoading ? <GriidSkeleton width="100%" height={48} /> : null}
                {members.map((member) => (
                  <Link key={member.user.id} to={`/u/${member.user.id}`} className={styles.infoMember}>
                    <GriidAvatar src={avatarFor(member.user)} alt="" size={44} ring={member.role === "owner" ? "gold" : "muted"} online={member.user.is_online} frame={member.user.frame} />
                    <span className={styles.infoMemberCopy}>
                      <strong>{personName(member.user)}{member.user.id === user.id ? " (Tú)" : ""}</strong>
                      <small>{personHandle(member.user)} · {member.role_label}</small>
                    </span>
                    {member.role === "owner" ? <GriidBadge tone="gold">Creador</GriidBadge> : member.role === "admin" ? <GriidBadge tone="neutral">Admin</GriidBadge> : null}
                  </Link>
                ))}
              </div>
            </section>

            {space?.rules ? (
              <section className={styles.infoSection}>
                <h3>Reglas</h3>
                <p className={styles.infoRules}>{space.rules}</p>
              </section>
            ) : null}

            <Link to={backTo} className={styles.infoGroupLink}>Abrir grupo</Link>
          </div>
        </div>
      </div>
    </GriidAppShell>
  );
}
