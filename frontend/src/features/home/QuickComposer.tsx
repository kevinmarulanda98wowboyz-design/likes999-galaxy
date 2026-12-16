import { useRef } from "react";
import { useNavigate } from "react-router-dom";
import { avatarFor } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { useSocial } from "../social/SocialProvider";
import { GriidAvatar } from "../../design-system";
import { Icon } from "../../components/foundation/Icon";
import { checkVideoFile, isVideoFile, MEDIA_WITH_VIDEO_ACCEPT, VIDEO_ACCEPT } from "../media/video";
import styles from "./QuickComposer.module.css";

export function QuickComposer() {
  const { user } = useSession();
  const { push } = useToast();
  const { openComposer } = useSocial();
  const navigate = useNavigate();
  const photoRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLInputElement>(null);

  const choose = async (input: HTMLInputElement | null) => {
    const file = input?.files?.[0] ?? null;
    if (input) input.value = "";
    if (!file) return;
    if (isVideoFile(file)) {
      const check = await checkVideoFile(file);
      if (!check.ok) {
        push(check.message, "error");
        return;
      }
    }
    openComposer({ file });
  };

  return (
    <section className={styles.composer} aria-label="Crear publicación rápida" data-testid="quick-composer">
      <button type="button" className={styles.prompt} onClick={() => openComposer()}>
        <GriidAvatar
          src={user ? avatarFor(user) : undefined}
          alt={user ? `Avatar de ${user.display_name}` : "Avatar de GRIID"}
          size={42}
          ring={user ? "gold" : "muted"}
          online={user?.is_online}
          frame={user?.frame}
        />
        <span className={styles.promptText}>¿Qué estás pensando?</span>
        <span className={styles.promptIcon} aria-hidden="true">
          <Icon name="edit_square" size={20} />
        </span>
      </button>

      <div className={styles.actions} role="group" aria-label="Acciones para publicar">
        <button type="button" className={styles.action} onClick={() => photoRef.current?.click()}>
          <Icon name="photo_library" size={19} />
          Foto o vídeo
        </button>
        <button type="button" className={styles.action} onClick={() => videoRef.current?.click()}>
          <Icon name="videocam" size={19} />
          Vídeo
        </button>
        <button type="button" className={styles.action} onClick={() => navigate("/crear?tab=historia")}>
          <Icon name="auto_stories" size={19} />
          Historia
        </button>
      </div>

      <input
        ref={photoRef}
        className={styles.fileInput}
        type="file"
        accept={MEDIA_WITH_VIDEO_ACCEPT}
        aria-label="Elegir foto o vídeo"
        onChange={(event) => choose(event.currentTarget)}
      />
      <input
        ref={videoRef}
        className={styles.fileInput}
        type="file"
        accept={VIDEO_ACCEPT}
        aria-label="Elegir vídeo"
        onChange={(event) => choose(event.currentTarget)}
      />
    </section>
  );
}
