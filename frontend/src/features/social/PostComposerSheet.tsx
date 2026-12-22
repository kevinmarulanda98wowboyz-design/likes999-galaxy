import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { GriidBottomSheet } from "../../design-system/components/ui/GriidBottomSheet";
import { Icon } from "../../components/foundation/Icon";
import { checkVideoFile, isVideoFile, MAX_VIDEO_BYTES, MAX_VIDEO_SECONDS, MEDIA_WITH_VIDEO_ACCEPT } from "../media/video";
import styles from "./PostComposerSheet.module.css";

const MAX_IMAGE = 8 * 1024 * 1024;

export function PostComposerSheet({
  open,
  onClose,
  initialFile = null
}: {
  open: boolean;
  onClose: () => void;
  initialFile?: File | null;
}) {
  const { user } = useSession();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const [body, setBody] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [clipSeconds, setClipSeconds] = useState<number | null>(null);
  const [poster, setPoster] = useState<File | null>(null);
  const [rights, setRights] = useState(false);
  const [preview, setPreview] = useState("");
  const [posterPreview, setPosterPreview] = useState("");
  const [stage, setStage] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const posterRef = useRef<HTMLInputElement>(null);
  const submittingRef = useRef(false);

  const isVideo = Boolean(file && isVideoFile(file));

  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  useEffect(() => {
    if (!poster) {
      setPosterPreview("");
      return;
    }
    const url = URL.createObjectURL(poster);
    setPosterPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [poster]);

  useEffect(() => {
    if (!open) return;
    setBody("");
    setFile(initialFile);
    setClipSeconds(null);
    setPoster(null);
    setRights(false);
    setStage("");
    setBusy(false);
  }, [open, initialFile]);

  const reset = () => {
    setBody("");
    setFile(null);
    setClipSeconds(null);
    setPoster(null);
    setRights(false);
    setStage("");
  };

  const chooseFile = async (next: File | null) => {
    if (!next) {
      setFile(null);
      setClipSeconds(null);
      setPoster(null);
      setRights(false);
      return;
    }
    if (isVideoFile(next)) {
      const check = await checkVideoFile(next);
      if (!check.ok) {
        push(check.message, "error");
        if (fileRef.current) fileRef.current.value = "";
        return;
      }
      setClipSeconds(check.seconds);
      setRights(false);
    } else if (next.size > MAX_IMAGE) {
      push(`El archivo supera el límite de ${Math.round(MAX_IMAGE / 1024 / 1024)} MB.`, "error");
      if (fileRef.current) fileRef.current.value = "";
      return;
    }
    setFile(next);
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!user || submittingRef.current) return;
    if (!body.trim() && !file) {
      push("Escribe algo o adjunta una foto o un vídeo.", "info");
      return;
    }
    let seconds = clipSeconds ?? 0;
    if (file && isVideo) {
      const check = await checkVideoFile(file);
      if (!check.ok) {
        push(check.message, "error");
        return;
      }
      if (!rights) {
        push("Declara que tienes autorización para usar el vídeo y su audio.", "error");
        return;
      }
      seconds = check.seconds ?? 0;
      setClipSeconds(seconds);
    }
    submittingRef.current = true;
    setBusy(true);
    try {
      let media_url = "";
      let clip_url = "";
      let clip_poster_url = "";
      if (file) {
        setStage(isVideo ? "Subiendo vídeo…" : "Subiendo imagen…");
        const uploaded = isVideo ? await api.uploadVideo(file) : await api.uploadImage(file);
        if (isVideo) {
          clip_url = uploaded.url;
          if (poster) {
            setStage("Subiendo miniatura…");
            clip_poster_url = (await api.uploadImage(poster)).url;
          }
        } else {
          media_url = uploaded.url;
        }
      }
      setStage("Publicando…");
      await api.post({
        body: body.trim(),
        media_url,
        clip_url,
        clip_poster_url,
        clip_seconds: isVideo ? seconds : 0,
        rights_declared: isVideo ? true : undefined,
        allow_feed_publish: true
      });
      await queryClient.invalidateQueries();
      push("Publicación creada.", "success");
      reset();
      onClose();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo publicar.", "error");
    } finally {
      submittingRef.current = false;
      setBusy(false);
      setStage("");
    }
  };

  const requestClose = () => {
    if (busy) return false;
    if (!body.trim() && !file) return true;
    return window.confirm("Tienes contenido sin publicar. ¿Descartarlo?");
  };

  return (
    <GriidBottomSheet
      open={open}
      onClose={onClose}
      onBeforeClose={requestClose}
      title="Crear publicación"
      description="Comparte una jugada, una idea o un clip con la comunidad."
      footer={
        user ? (
          <div className={styles.footer}>
            <button type="button" className={styles.cancel} onClick={() => { if (requestClose()) onClose(); }} disabled={busy}>
              Cancelar
            </button>
            <button type="submit" form="post-composer" className={styles.publish} disabled={busy || (!body.trim() && !file) || (isVideo && !rights)}>
              <Icon name={busy ? "progress_activity" : "send"} size={18} className={busy ? styles.spin : ""} />
              {busy ? "Publicando…" : "Publicar"}
            </button>
          </div>
        ) : (
          <div className={styles.login}>
            <Icon name="lock" size={18} />
            <span>Inicia sesión para publicar.</span>
            <a href={`${import.meta.env.BASE_URL}entrar?next=%2Fcrear`}>Entrar</a>
          </div>
        )
      }
    >
      {user ? (
        <form id="post-composer" className={styles.form} onSubmit={submit}>
          <textarea
            className={styles.textarea}
            value={body}
            onChange={(event) => setBody(event.target.value.slice(0, 1000))}
            placeholder="¿Qué estás pensando?"
            rows={4}
            maxLength={1000}
            autoFocus
            aria-label="Texto de la publicación"
          />
          <div className={styles.counter}>{body.length}/1000</div>
          <input
            ref={fileRef}
            className={styles.fileInput}
            type="file"
            accept={MEDIA_WITH_VIDEO_ACCEPT}
            onChange={(event) => void chooseFile(event.target.files?.[0] || null)}
          />
          {file ? (
            <div className={styles.preview}>
              {isVideo ? (
                <video src={preview} controls playsInline preload="metadata" />
              ) : (
                <img src={preview} alt="Vista previa del archivo" />
              )}
              <div className={styles.previewMeta}>
                <span>{file.name}</span>
                <span>{(file.size / 1024 / 1024).toFixed(1)} MB</span>
                <button type="button" onClick={() => { setFile(null); if (fileRef.current) fileRef.current.value = ""; }} aria-label="Quitar archivo">
                  <Icon name="delete" size={18} />
                </button>
              </div>
            </div>
          ) : (
            <button type="button" className={styles.attach} onClick={() => fileRef.current?.click()}>
              <Icon name="photo_library" size={20} />
              Añadir foto o vídeo
            </button>
          )}
          {isVideo ? (
            <>
              <input
                ref={posterRef}
                className={styles.fileInput}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(event) => setPoster(event.target.files?.[0] || null)}
              />
              <div className={styles.posterRow}>
                {posterPreview ? <img className={styles.posterThumb} src={posterPreview} alt="Miniatura del vídeo" /> : null}
                <button type="button" className={styles.posterButton} onClick={() => posterRef.current?.click()}>
                  <Icon name="image" size={17} />
                  {poster ? "Cambiar miniatura" : "Miniatura personalizada"}
                </button>
                {poster ? (
                  <button type="button" className={styles.posterRemove} onClick={() => setPoster(null)} aria-label="Quitar miniatura">
                    <Icon name="close" size={16} />
                  </button>
                ) : null}
              </div>
            </>
          ) : null}
          {isVideo ? (
            <label className={styles.rights}>
              <input type="checkbox" checked={rights} onChange={(event) => setRights(event.target.checked)} />
              <span>Declaro que tengo autorización para usar este vídeo y su audio o música.</span>
            </label>
          ) : null}
          {stage ? (
            <div className={styles.progress} role="status">
              <span className={styles.progressBar} />
              <span>{stage}</span>
            </div>
          ) : null}
          <p className={styles.hint}>{`Imágenes hasta 8 MB; vídeos hasta ${MAX_VIDEO_SECONDS / 60} min y ${MAX_VIDEO_BYTES / 1024 / 1024} MB. El servidor valida el contenido real.`}</p>
        </form>
      ) : null}
    </GriidBottomSheet>
  );
}
