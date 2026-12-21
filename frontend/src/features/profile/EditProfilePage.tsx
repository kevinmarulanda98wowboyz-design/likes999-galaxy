import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, avatarFor, coverFor, formatDate } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useBack } from "../../lib/useBack";
import { useToast } from "../../lib/toast";
import { ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidAvatar, GriidSkeleton } from "../../design-system";
import { PhotoFramingEditor, type PhotoFramingKind, type PhotoFramingResult } from "./PhotoFramingEditor";
import { HANDLE_PATTERN, handleError, normalizeHandleInput } from "./handle";
import styles from "./ProfilePage.module.css";

type Form = {
  handle: string;
  display_name: string;
  bio: string;
  country: string;
  play_style: string;
  main_mode: string;
  squad: string;
  game_uid: string;
  is_private: boolean;
};

export function EditProfilePage() {
  const { user, refresh } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const back = useBack(user ? `/u/${user.id}` : "/");
  const options = useQuery({
    queryKey: ["account", "options"],
    queryFn: () => api.accountOptions(),
    staleTime: 300_000,
    retry: 1
  });
  const [form, setForm] = useState<Form>({
    handle: "",
    display_name: "",
    bio: "",
    country: "",
    play_style: "",
    main_mode: "",
    squad: "",
    game_uid: "",
    is_private: false
  });
  const [avatar, setAvatar] = useState("");
  const [cover, setCover] = useState("");
  const [frame, setFrame] = useState("");
  const [busy, setBusy] = useState("");
  const [photoError, setPhotoError] = useState("");
  const [editor, setEditor] = useState<{ kind: PhotoFramingKind; file?: File; src: string } | null>(null);

  useEffect(() => {
    if (!user) return;
    setForm({
      handle: user.handle || "",
      display_name: user.display_name || "",
      bio: user.bio || "",
      country: user.country || "",
      play_style: user.play_style || "",
      main_mode: user.main_mode || "",
      squad: user.squad || "",
      game_uid: user.game_uid || "",
      is_private: Boolean(user.is_private)
    });
    setAvatar(user.avatar || "");
    setCover(user.cover || "");
    setFrame(user.frame || "");
  }, [user]);

  if (!user) return null;

  const handleAvailableAt = user.handle_next_change_at ? new Date(user.handle_next_change_at) : null;
  const handleLocked = Boolean(handleAvailableAt && handleAvailableAt.getTime() > Date.now());

  const update = <K extends keyof Form>(key: K, value: Form[K]) => setForm((current) => ({ ...current, [key]: value }));
  const updateHandle = (value: string) => update("handle", normalizeHandleInput(value));
  const handleIssue = handleError(form.handle);

  const currentPhoto = (kind: PhotoFramingKind) => {
    const raw = kind === "avatar" ? avatar : cover;
    return kind === "avatar"
      ? avatarFor({ ...user, avatar: raw || user.avatar })
      : coverFor({ ...user, cover: raw || user.cover });
  };

  const openFraming = (kind: PhotoFramingKind, file?: File) => {
    setPhotoError("");
    setEditor({ kind, file, src: file ? "" : currentPhoto(kind) });
  };

  const chooseFile = (event: React.ChangeEvent<HTMLInputElement>, kind: PhotoFramingKind) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      push("Solo se aceptan imágenes JPG, PNG, GIF o WebP.", "error");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      push("La imagen supera el límite de 5 MB.", "error");
      return;
    }
    openFraming(kind, file);
  };

  const applyFraming = async (result: PhotoFramingResult) => {
    if (!editor) return;
    if (result.unchanged) {
      setEditor(null);
      return;
    }
    if (!result.file) return;
    const kind = editor.kind;
    setBusy(kind);
    try {
      const uploaded = await api.uploadImage(result.file);
      if (kind === "avatar") setAvatar(uploaded.url);
      else setCover(uploaded.url);
      setPhotoError("");
      setEditor(null);
      push(`${kind === "avatar" ? "Avatar" : "Portada"} recortada. Pulsa Guardar para publicarla.`, "success");
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "No se pudo subir la imagen.";
      setPhotoError(message);
      push(message, "error");
    } finally {
      setBusy("");
    }
  };

  const saveFrame = async (key: string) => {
    if (key === frame || busy.startsWith("frame:")) return;
    setBusy(`frame:${key || "default"}`);
    try {
      await api.updateAccount({ frame: key });
      setFrame(key);
      await refresh();
      push(key ? "Marco actualizado." : "Marco predeterminado restaurado.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo cambiar el marco.", "error");
    } finally {
      setBusy("");
    }
  };

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (handleIssue) {
      push(handleIssue, "error");
      return;
    }
    if (photoError) {
      push("No se puede guardar: la imagen no se subió. Elige otra o vuelve a intentarlo.", "error");
      return;
    }
    setBusy("save");
    try {
      const payload: Record<string, unknown> = { ...form };
      if (avatar) {
        const uploaded = /^(\/|https?:|data:)/.test(avatar);
        payload[uploaded ? "avatar_url" : "avatar"] = avatar;
      }
      if (cover) {
        const uploaded = /^(\/|https?:|data:)/.test(cover);
        payload[uploaded ? "cover_url" : "cover"] = cover;
      }
      await api.updateAccount(payload);
      await refresh();
      push("Perfil actualizado.", "success");
      navigate(`/u/${user.id}`);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo guardar el perfil.", "error");
    } finally {
      setBusy("");
    }
  };

  return (
    <GriidAppShell showHeader={false}>
      <div className={`${styles.page} ${styles.editPage}`} data-testid="edit-profile-page">
        <div className={styles.subbar}>
          <button type="button" className={styles.iconButton} onClick={back} aria-label="Volver">
            <Icon name="arrow_back" size={20} />
          </button>
          <div className={styles.subbarTitle}>
            <strong>Editar perfil</strong>
            <span>Identidad gamer y privacidad</span>
          </div>
          <button type="submit" form="edit-profile-form" className={styles.saveTop} disabled={busy === "save"}>
            {busy === "save" ? "Guardando..." : "Guardar"}
          </button>
        </div>

        <div className={styles.editPreview}>
          <div className={styles.coverTools}>
            <span className={styles.coverToolsTitle}>Portada</span>
            <div className={styles.coverActions}>
              <label className={styles.uploadBadge}>
                <Icon name="photo_camera" size={15} />
                Cambiar portada
                <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(event) => chooseFile(event, "cover")} />
              </label>
              <button type="button" className={styles.adjustBadge} onClick={() => openFraming("cover")}>
                <Icon name="crop" size={15} />
                Ajustar
              </button>
            </div>
          </div>
          <div className={styles.editCover}>
            <img src={cover || coverFor(user)} alt="" />
          </div>
          <div className={styles.editAvatar}>
            <GriidAvatar src={avatar ? avatarFor({ ...user, avatar }) : avatarFor(user)} alt="" size={92} ring="plain" className={styles.avatarPhoto} online={user.is_online} frame={frame} />
            <label className={styles.avatarUpload} aria-label="Cambiar avatar">
              <Icon name="photo_camera" size={16} />
              <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(event) => chooseFile(event, "avatar")} />
            </label>
            <button type="button" className={styles.avatarAdjust} onClick={() => openFraming("avatar")} aria-label="Ajustar encuadre del avatar">
              <Icon name="crop" size={15} />
            </button>
          </div>
        </div>

        {options.isLoading ? (
          <div className={styles.editForm}><GriidSkeleton width="100%" height={44} /><GriidSkeleton width="100%" height={100} /></div>
        ) : options.isError || !options.data ? (
          <ErrorState message="No se pudieron cargar las opciones del perfil." onRetry={() => void options.refetch()} />
        ) : (
          <form id="edit-profile-form" className={styles.editForm} onSubmit={save}>
            <section className={styles.editSection}>
              <div className={styles.editSectionHead}>
                <span className={styles.editStep}>01</span>
                <div>
                  <h2>Identidad táctica</h2>
                  <p>Tu nombre público, UID y datos competitivos visibles en la ficha.</p>
                </div>
              </div>
              <label className={styles.field}>
                <span>Usuario (@) <small>{handleLocked ? `Cambio: ${formatDate(user.handle_next_change_at)}` : "Cada 30 días"}</small></span>
                <input
                  value={form.handle}
                  onChange={(event) => updateHandle(event.target.value)}
                  maxLength={24}
                  minLength={3}
                  pattern={HANDLE_PATTERN}
                  placeholder="ej. soykevinff.98_"
                  autoCapitalize="none"
                  autoCorrect="off"
                  spellCheck={false}
                  disabled={handleLocked}
                  aria-invalid={handleIssue ? true : undefined}
                  data-testid="handle-input"
                  required
                />
                <small className={styles.fieldHint}>
                  {handleIssue || "Tu @ es único y no es tu correo. Letras minúsculas, números, guion bajo y punto (como @soykevinff.98_)."}
                </small>
              </label>
              <label className={styles.field}>
                <span>Nombre público <small>{form.display_name.length}/40</small></span>
                <input value={form.display_name} onChange={(event) => update("display_name", event.target.value)} maxLength={40} required />
              </label>
              <div className={styles.editGrid}>
                <label className={styles.field}>
                  <span>País</span>
                  <select value={form.country} onChange={(event) => update("country", event.target.value)}>
                    <option value="">Sin indicar</option>
                    {options.data.countries.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
                  </select>
                </label>
                <label className={styles.field}>
                  <span>UID Free Fire</span>
                  <input value={form.game_uid} onChange={(event) => update("game_uid", event.target.value)} inputMode="numeric" maxLength={20} />
                </label>
              </div>
            </section>

            <section className={styles.editSection}>
              <div className={styles.editSectionHead}>
                <span className={styles.editStep}>02</span>
                <div>
                  <h2>Estilo y escuadra</h2>
                  <p>Así te encuentra la comunidad cuando busca jugadores con tu perfil.</p>
                </div>
              </div>
              <div className={styles.editGrid}>
                <label className={styles.field}>
                  <span>Estilo de juego</span>
                  <select value={form.play_style} onChange={(event) => update("play_style", event.target.value)}>
                    <option value="">Sin indicar</option>
                    {options.data.play_styles.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
                  </select>
                </label>
                <label className={styles.field}>
                  <span>Modo principal</span>
                  <select value={form.main_mode} onChange={(event) => update("main_mode", event.target.value)}>
                    <option value="">Sin indicar</option>
                    {options.data.main_modes.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
                  </select>
                </label>
              </div>
              <label className={styles.field}>
                <span>Escuadra o clan</span>
                <input value={form.squad} onChange={(event) => update("squad", event.target.value)} maxLength={40} placeholder="Nombre de tu escuadra" />
              </label>
            </section>

            <section className={styles.editSection}>
              <div className={styles.editSectionHead}>
                <span className={styles.editStep}>03</span>
                <div>
                  <h2>Biografía y privacidad</h2>
                  <p>Una descripción breve y el control de quién puede ver tu ficha.</p>
                </div>
              </div>
              <label className={styles.field}>
                <span>Biografía <small>{form.bio.length}/300</small></span>
                <textarea value={form.bio} onChange={(event) => update("bio", event.target.value)} maxLength={300} rows={4} placeholder="Cuenta quién eres en Free Fire..." />
              </label>
              <label className={styles.privacyRow}>
                <span>
                  <strong>Perfil privado</strong>
                  <small>Solo tus seguidores y tú podrán ver tus publicaciones y ficha.</small>
                </span>
                <input type="checkbox" checked={form.is_private} onChange={(event) => update("is_private", event.target.checked)} />
              </label>
            </section>

            <section className={styles.editSection} data-testid="frame-selector">
              <div className={styles.editSectionHead}>
                <span className={styles.editStep}>04</span>
                <div>
                  <h2>Marco de perfil</h2>
                  <p>Elige el marco que acompaña a tu avatar en el perfil público. Se guarda al instante.</p>
                </div>
              </div>
              <div className={styles.frameGrid}>
                <button
                  type="button"
                  className={`${styles.frameOption} ${!frame ? styles.frameOptionDefaultActive : ""}`.trim()}
                  onClick={() => void saveFrame("")}
                  disabled={busy.startsWith("frame:")}
                  aria-pressed={!frame}
                  data-testid="frame-option-default"
                >
                  <span className={styles.framePreview}>
                    <GriidAvatar src={avatar ? avatarFor({ ...user, avatar }) : avatarFor(user)} alt="" size={72} ring="plain" online={user.is_online} />
                  </span>
                  <strong>Predeterminado</strong>
                  <small>Tu foto sin marco</small>
                </button>
                {options.data.frames.filter((item) => item.requires_verified).map((item) => {
                  const locked = !user.is_verified;
                  const active = frame === item.key;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      className={`${styles.frameOption} ${active ? styles.frameOptionActive : ""} ${locked ? styles.frameOptionLocked : ""}`.trim()}
                      onClick={() => void saveFrame(item.key)}
                      disabled={locked || busy.startsWith("frame:")}
                      aria-pressed={active}
                      aria-label={locked ? `${item.label}: solo cuentas verificadas` : `Elegir ${item.label}`}
                      data-testid={`frame-option-${item.key}`}
                    >
                      <span className={`${styles.framePreview} ${locked ? styles.framePreviewLocked : ""}`.trim()}>
                        <GriidAvatar src={avatar ? avatarFor({ ...user, avatar }) : avatarFor(user)} alt="" size={72} ring="plain" online={user.is_online} frame={item.key} />
                        {locked ? <span className={styles.frameLock}><Icon name="lock" size={16} /></span> : null}
                      </span>
                      <strong>{item.label}</strong>
                      <small>{locked ? "Solo cuentas verificadas" : active ? "Seleccionado" : "Premium"}</small>
                    </button>
                  );
                })}
              </div>
              {!user.is_verified ? (
                <p className={styles.frameNote}>
                  <Icon name="verified" size={16} />
                  Los marcos premium se activan con la verificación de cuenta.{" "}
                  <Link to="/servicios?tab=vip">Ver verificación</Link>
                </p>
              ) : null}
            </section>

            <section className={styles.editSection}>
              <div className={styles.editSectionHead}>
                <span className={styles.editStep}>05</span>
                <div>
                  <h2>Vista previa pública</h2>
                  <p>Estos datos se publican en tu perfil de GRIID al guardar.</p>
                </div>
              </div>
              <div className={styles.previewPublic}>
                <GriidAvatar src={avatar ? avatarFor({ ...user, avatar }) : avatarFor(user)} alt="" size={72} ring="plain" className={styles.avatarPhoto} online={user.is_online} frame={frame} />
                <span className={styles.previewCopy}>
                  <strong>{form.display_name.trim() || "Tu nombre público"}</strong>
                  <small>@{form.handle || user.handle || user.id}{form.country ? ` · ${options.data.countries.find((item) => item.key === form.country)?.label || form.country}` : ""}</small>
                  <span>{form.bio.trim() || "Tu biografía aparecerá aquí."}</span>
                </span>
              </div>
            </section>

            <button type="submit" className={styles.primaryAction} disabled={busy === "save"}>
              <Icon name="save" size={18} />{busy === "save" ? "Guardando..." : "Guardar cambios"}
            </button>
          </form>
        )}
      </div>
      <PhotoFramingEditor
        open={Boolean(editor)}
        kind={editor?.kind ?? "avatar"}
        file={editor?.file}
        src={editor?.src}
        busy={Boolean(editor && busy === editor.kind)}
        onCancel={() => setEditor(null)}
        onApply={applyFraming}
      />
    </GriidAppShell>
  );
}
