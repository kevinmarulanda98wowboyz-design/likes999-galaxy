import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { api, avatarFor, type Conversation, type Post } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { GriidAvatar } from "../../design-system/components/ui/GriidAvatar";
import { GriidBottomSheet } from "../../design-system/components/ui/GriidBottomSheet";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
import styles from "./PostActionSheets.module.css";

function postUrl(post: Post): string {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  return `${window.location.origin}${base}/p/${post.id}`;
}

async function copyText(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  const copied = document.execCommand("copy");
  area.remove();
  if (!copied) throw new Error("El navegador no permite copiar el enlace.");
}

export function PostShareSheet({
  post,
  open,
  onClose
}: {
  post: Post;
  open: boolean;
  onClose: () => void;
}) {
  const { user } = useSession();
  const { push } = useToast();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sentTo, setSentTo] = useState<number | null>(null);
  const canNativeShare = typeof navigator !== "undefined" && "share" in navigator;
  const url = postUrl(post);

  useEffect(() => {
    if (!open || !user) return;
    setSentTo(null);
    setLoading(true);
    api.conversations()
      .then((data) => setConversations(data.items.slice(0, 12)))
      .catch(() => setConversations([]))
      .finally(() => setLoading(false));
  }, [open, user]);

  const record = async () => {
    if (!user) return;
    await api.sharePost(post.id).catch(() => undefined);
  };

  const copy = async () => {
    setBusy(true);
    try {
      await copyText(url);
      await record();
      push("Enlace copiado.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo copiar el enlace.", "error");
    } finally {
      setBusy(false);
    }
  };

  const nativeShare = async () => {
    if (!canNativeShare) return;
    setBusy(true);
    try {
      await navigator.share({ title: "GRIID", text: post.body || "Publicación GRIID", url });
      await record();
    } catch (reason) {
      if (reason instanceof Error && reason.name === "AbortError") return;
      push(reason instanceof Error ? reason.message : "No se pudo compartir.", "error");
    } finally {
      setBusy(false);
    }
  };

  const sendTo = async (conversation: Conversation) => {
    if (busy) return;
    setBusy(true);
    try {
      await api.sendMessage(conversation.id, `Te comparto una publicación de GRIID: ${url}`);
      await record();
      setSentTo(conversation.id);
      push(`Enviado a ${conversation.other.display_name}.`, "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo enviar por mensaje.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <GriidBottomSheet open={open} onClose={onClose} title="Compartir publicación" description="Elige un destino real para este enlace.">
      <div className={styles.shareGrid}>
        <button type="button" className={styles.shareOption} onClick={() => void copy()} disabled={busy}>
          <span className={styles.shareIcon}><Icon name="link" size={22} /></span>
          <strong>Copiar enlace</strong>
          <small>Para pegar donde quieras</small>
        </button>
        {canNativeShare ? (
          <button type="button" className={styles.shareOption} onClick={() => void nativeShare()} disabled={busy}>
            <span className={styles.shareIcon}><Icon name="share" size={22} /></span>
            <strong>Compartir…</strong>
            <small>Usar apps del dispositivo</small>
          </button>
        ) : null}
      </div>
      {user ? (
        <section className={styles.sharePeople}>
          <div className={styles.sectionHead}>
            <strong>Enviar por mensaje</strong>
            {loading ? <span>Cargando…</span> : null}
          </div>
          {!loading && !conversations.length ? <p className={styles.empty}>Aún no tienes conversaciones abiertas.</p> : null}
          {conversations.map((conversation) => (
            <button type="button" className={styles.person} key={conversation.id} onClick={() => void sendTo(conversation)} disabled={busy}>
              <GriidAvatar src={avatarFor(conversation.other)} alt={`Avatar de ${conversation.other.display_name}`} size={36} />
              <span>
                <strong>{conversation.other.display_name}{conversation.other.is_verified ? <VerifiedMark size={12} /> : null}</strong>
                <small>{conversation.last_message?.body || "Conversación GRIID"}</small>
              </span>
              <Icon name={sentTo === conversation.id ? "check" : "send"} size={18} />
            </button>
          ))}
        </section>
      ) : null}
    </GriidBottomSheet>
  );
}

export function PostMenuSheet({
  post,
  open,
  onClose,
  onPostChange,
  onDeleted,
  onShare
}: {
  post: Post;
  open: boolean;
  onClose: () => void;
  onPostChange?: (patch: Partial<Post>) => void;
  onDeleted?: (id: number) => void;
  onShare: () => void;
}) {
  const { user } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [busy, setBusy] = useState("");
  const [reporting, setReporting] = useState(false);
  const [reason, setReason] = useState("otro");
  const isOwner = Boolean(user && user.id === post.user_id);

  useEffect(() => {
    if (!open) {
      setReporting(false);
      setReason("otro");
    }
  }, [open]);

  const save = async () => {
    if (!user || busy) return;
    setBusy("save");
    try {
      await api.savePost(post.id);
      onPostChange?.({ saved: !post.saved });
      push(post.saved ? "Publicación quitada de guardados." : "Publicación guardada.", "success");
      onClose();
    } catch (reasonValue) {
      push(reasonValue instanceof Error ? reasonValue.message : "No se pudo guardar.", "error");
    } finally {
      setBusy("");
    }
  };

  const copy = async () => {
    try {
      await copyText(postUrl(post));
      push("Enlace copiado.", "success");
      onClose();
    } catch (reasonValue) {
      push(reasonValue instanceof Error ? reasonValue.message : "No se pudo copiar el enlace.", "error");
    }
  };

  const report = async () => {
    if (busy) return;
    setBusy("report");
    try {
      await api.report({ target_type: "post", target_id: post.id, reason });
      push("Reporte enviado a moderación.", "success");
      onClose();
    } catch (reasonValue) {
      push(reasonValue instanceof Error ? reasonValue.message : "No se pudo reportar.", "error");
    } finally {
      setBusy("");
    }
  };

  const remove = async () => {
    if (!window.confirm("¿Eliminar esta publicación? Esta acción no se puede deshacer.")) return;
    setBusy("delete");
    try {
      await api.deletePost(post.id);
      await queryClient.invalidateQueries();
      onDeleted?.(post.id);
      push("Publicación eliminada.", "success");
      onClose();
    } catch (reasonValue) {
      push(reasonValue instanceof Error ? reasonValue.message : "No se pudo eliminar.", "error");
    } finally {
      setBusy("");
    }
  };

  return (
    <GriidBottomSheet open={open} onClose={onClose} title="Opciones de la publicación">
      {reporting ? (
        <div className={styles.report}>
          <p>Cuéntanos qué ocurre. El equipo de moderación revisará el contenido.</p>
          <select value={reason} onChange={(event) => setReason(event.target.value)} aria-label="Motivo del reporte">
            <option value="otro">Otro</option>
            <option value="spam">Spam</option>
            <option value="acoso">Acoso</option>
            <option value="contenido">Contenido inapropiado</option>
            <option value="suplantacion">Suplantación</option>
          </select>
          <div className={styles.reportActions}>
            <button type="button" className={styles.secondary} onClick={() => setReporting(false)}>Volver</button>
            <button type="button" className={styles.danger} onClick={() => void report()} disabled={busy === "report"}>
              Enviar reporte
            </button>
          </div>
        </div>
      ) : (
        <div className={styles.menu}>
          <button type="button" className={styles.menuRow} onClick={() => { onClose(); navigate(`/p/${post.id}`); }}>
            <Icon name="open_in_new" size={20} />
            <span>Abrir publicación</span>
          </button>
          {user ? (
            <button type="button" className={styles.menuRow} onClick={() => void save()} disabled={busy === "save"}>
              <Icon name={post.saved ? "bookmark_remove" : "bookmark"} size={20} />
              <span>{post.saved ? "Quitar de guardados" : "Guardar publicación"}</span>
            </button>
          ) : null}
          <button type="button" className={styles.menuRow} onClick={() => void copy()}>
            <Icon name="link" size={20} />
            <span>Copiar enlace</span>
          </button>
          <button type="button" className={styles.menuRow} onClick={() => { onClose(); onShare(); }}>
            <Icon name="share" size={20} />
            <span>Compartir</span>
          </button>
          {!isOwner ? (
            <button type="button" className={styles.menuRow} onClick={() => setReporting(true)}>
              <Icon name="flag" size={20} />
              <span>Reportar publicación</span>
            </button>
          ) : (
            <button type="button" className={`${styles.menuRow} ${styles.menuDanger}`} onClick={() => void remove()} disabled={busy === "delete"}>
              <Icon name="delete" size={20} />
              <span>Eliminar publicación</span>
            </button>
          )}
        </div>
      )}
    </GriidBottomSheet>
  );
}
