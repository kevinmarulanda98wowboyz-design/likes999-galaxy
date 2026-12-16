import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, avatarFor, relative, type Space, type SpacePost } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
import {
  checkVideoFile,
  isVideoFile,
  MAX_VIDEO_SECONDS,
  MEDIA_WITH_VIDEO_ACCEPT
} from "../media/video";
import {
  GriidAppShell,
  GriidAvatar,
  GriidBadge,
  GriidButton,
  GriidSkeleton,
  GriidTabs
} from "../../design-system";
import {
  SpaceNotice,
  SpaceStats,
  copyText,
  personHandle,
  personName,
  roleTone,
  spaceAdminPath,
  spaceChatPath,
  spaceError,
  spaceInvitePath,
  spacePath,
  spaceShareUrl
} from "./spaceShared";
import styles from "./Spaces.module.css";

type DetailTab = "posts" | "members" | "rules";

function PostCard({ post }: { post: SpacePost }) {
  return (
    <article className={styles.post}>
      <div className={styles.postHead}>
        <GriidAvatar src={avatarFor(post.author as never)} alt="" size={34} ring="muted" online={post.author.is_online} profileId={post.author.id} />
        <span className={styles.postHeadCopy}>
          <strong>{personName(post.author)}{post.author.is_verified ? <VerifiedMark size={12} /> : null}</strong>
          <small>{relative(post.created_at)}</small>
        </span>
      </div>
      {post.media_url ? (
        /\.(mp4|webm|ogg)(\?|$)/i.test(post.media_url)
          ? <video className={styles.postMedia} src={post.media_url} controls playsInline preload="metadata" />
          : <img className={styles.postMedia} src={post.media_url} alt="" loading="lazy" />
      ) : null}
      <p className={styles.postBody}>{post.body}</p>
    </article>
  );
}

function JoinAction({ space, joining, onJoin }: { space: Space; joining: boolean; onJoin: () => void }) {
  if (space.is_member) {
    return null;
  }
  if (space.membership_status === "pending") {
    if (space.invite_valid) {
      return <GriidButton loading={joining} onClick={onJoin} icon={<Icon name="link" size={18} />}>Aceptar y entrar</GriidButton>;
    }
    return <GriidButton variant="secondary" disabled icon={<Icon name="hourglass_top" size={18} />}>Solicitud pendiente</GriidButton>;
  }
  if (space.membership_status === "invited") {
    return <GriidButton loading={joining} onClick={onJoin} icon={<Icon name="mark_email_read" size={18} />}>Aceptar y entrar</GriidButton>;
  }
  if (space.join_mode === "invite") {
    if (space.invite_valid) {
      return <GriidButton loading={joining} onClick={onJoin} icon={<Icon name="link" size={18} />}>Aceptar y entrar</GriidButton>;
    }
    return <GriidButton variant="secondary" disabled icon={<Icon name="lock" size={18} />}>Solo por invitación</GriidButton>;
  }
  return (
    <GriidButton loading={joining} onClick={onJoin} icon={<Icon name="person_add" size={18} />}>
      {space.join_mode === "request" ? "Solicitar ingreso" : "Unirse y entrar"}
    </GriidButton>
  );
}

export function SpaceDetailPage({ kind }: { kind: Space["kind"] }) {
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  const spaceId = Number(id) || 0;
  const inviteCode = (searchParams.get("invite") || "").trim();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user } = useSession();
  const { push } = useToast();
  const [tab, setTab] = useState<DetailTab>("posts");
  const [joining, setJoining] = useState(false);
  const [inviteBusy, setInviteBusy] = useState(false);
  const [postBody, setPostBody] = useState("");
  const [posting, setPosting] = useState(false);
  const [mediaFile, setMediaFile] = useState<File | null>(null);
  const [mediaPreview, setMediaPreview] = useState("");

  useEffect(() => {
    if (!mediaFile) {
      setMediaPreview("");
      return;
    }
    const url = URL.createObjectURL(mediaFile);
    setMediaPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [mediaFile]);

  const spaceQuery = useQuery({
    queryKey: ["space", spaceId, inviteCode],
    queryFn: () => api.space(spaceId, inviteCode),
    enabled: spaceId > 0,
    staleTime: 20_000,
    retry: 1
  });

  const space = spaceQuery.data?.space ?? null;
  const routeKind = space?.kind ?? kind;
  const backPath = routeKind === "clan" ? "/clanes" : "/grupos";
  const members = space?.members ?? [];
  const posts = useMemo(() => space?.posts ?? [], [space?.posts]);
  const canChat = Boolean(space?.is_member);
  const canManage = Boolean(space?.can_manage);

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["space", spaceId] });
    await queryClient.invalidateQueries({ queryKey: ["spaces", "directory"] });
  };

  const join = async () => {
    if (!space || joining) return;
    if (!user) {
      navigate(`/entrar?next=${encodeURIComponent(spaceInvitePath(space, inviteCode))}`);
      return;
    }
    setJoining(true);
    try {
      const result = await api.joinSpace(space.id, inviteCode);
      await refresh();
      if (result.status === "pending") {
        push("Solicitud enviada. La administración la revisará.", "success");
        return;
      }
      push("Ya eres parte del espacio. Entrando al chat.", "success");
      navigate(spaceChatPath(space));
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo completar la unión.", "error");
    } finally {
      setJoining(false);
    }
  };

  const chooseMedia = async (next: File | null) => {
    if (!next) {
      setMediaFile(null);
      return;
    }
    if (isVideoFile(next)) {
      const check = await checkVideoFile(next);
      if (!check.ok) {
        push(check.message, "error");
        return;
      }
    }
    setMediaFile(next);
  };

  const publish = async () => {
    if (!space || posting || (!postBody.trim() && !mediaFile)) return;
    setPosting(true);
    try {
      let mediaUrl = "";
      if (mediaFile) {
        if (isVideoFile(mediaFile)) {
          const check = await checkVideoFile(mediaFile);
          if (!check.ok) throw new Error(check.message);
          mediaUrl = (await api.uploadVideo(mediaFile)).url;
        } else {
          mediaUrl = (await api.uploadImage(mediaFile)).url;
        }
      }
      await api.createSpacePost(space.id, postBody.trim(), mediaUrl);
      setPostBody("");
      setMediaFile(null);
      await refresh();
      push("Publicación creada.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo publicar.", "error");
    } finally {
      setPosting(false);
    }
  };

  const share = async () => {
    if (!space) return;
    const url = spaceShareUrl(space);
    if (navigator.share) {
      try {
        await navigator.share({ title: space.name, text: space.description || "Espacio de GRIID", url });
        return;
      } catch {
        // Compartir cancelado o sin permiso: se ofrece copiar el enlace.
      }
    }
    if (await copyText(url)) {
      push("Enlace copiado.", "success");
    } else {
      window.prompt("Copia el enlace del espacio:", url);
    }
  };

  const copyInvite = async () => {
    if (!space || inviteBusy) return;
    setInviteBusy(true);
    try {
      const result = await api.spaceInviteLink(space.id);
      const url = spaceShareUrl(space, result.invite_code);
      if (navigator.share) {
        try {
          await navigator.share({ title: `Únete a ${space.name}`, text: "Entra con este enlace de invitación.", url });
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
      push(reason instanceof Error ? reason.message : "No se pudo generar el enlace de invitación.", "error");
    } finally {
      setInviteBusy(false);
    }
  };

  const error = spaceQuery.error ? spaceError(spaceQuery.error, "No se pudo cargar el espacio.") : "";

  return (
    <GriidAppShell active="comunidad" showHeader={false}>
      <div className={`${styles.page} ${styles.spaceDetailPage}`} data-testid="space-detail-page">
        <div className={styles.topbar}>
          <Link to={backPath} className={styles.back} aria-label="Volver al directorio">
            <Icon name="arrow_back" size={20} />
          </Link>
          <div className={styles.topbarTitle}>
            <strong>{space?.name || "Grupo o clan"}</strong>
            <small>{space ? `${space.kind_label} · ${space.visibility === "private" ? "Privado" : "Público"}` : "Cargando espacio..."}</small>
          </div>
          <div className={styles.topbarActions}>
            <button type="button" className={styles.iconButton} onClick={() => void share()} aria-label="Compartir espacio">
              <Icon name="share" size={19} />
            </button>
            {canManage ? (
              <Link to={spaceAdminPath(space!)} className={styles.iconButton} aria-label="Gestionar espacio">
                <Icon name="settings" size={19} />
              </Link>
            ) : null}
          </div>
        </div>

        {spaceQuery.isLoading ? (
          <div className={styles.loading} aria-busy="true">
            <GriidSkeleton width="100%" height={196} />
            <GriidSkeleton width="62%" height={24} />
            <GriidSkeleton width="92%" height={12} />
            <GriidSkeleton width="78%" height={12} />
          </div>
        ) : error || !space ? (
          <ErrorState message={error || "No se pudo cargar el espacio."} onRetry={() => void spaceQuery.refetch()} />
        ) : (
          <>
            <section className={styles.banner}>
              <img src={space.banner} alt="" loading="lazy" />
              <span className={styles.bannerShade} />
              <span className={styles.bannerBadge}><GriidBadge tone={space.kind === "clan" ? "gold" : "cyan"}>{space.kind_label}</GriidBadge></span>
              <div className={styles.bannerContent}>
                <img className={styles.bannerEmblem} src={space.emblem} alt={`Emblema de ${space.name}`} loading="lazy" />
                <span className={styles.bannerCopy}>
                  <strong>{space.name}</strong>
                  <small>{space.tag ? `[${space.tag}] · ` : ""}{space.region || "Global"} · {space.member_count}/{space.member_limit} miembros</small>
                </span>
              </div>
            </section>

            <section className={styles.identityBlock}>
              <div className={styles.identityCopy}>
                <div className={styles.identityTitle}>
                  <h1>{space.name}</h1>
                  {space.tag ? <span className={styles.tag}>[{space.tag}]</span> : null}
                  <GriidBadge tone={space.visibility === "private" ? "violet" : "neutral"}>{space.visibility === "private" ? "Privado" : "Público"}</GriidBadge>
                </div>
                <p className={styles.lead}>{space.description || "Este espacio todavía no tiene descripción."}</p>
                <span className={styles.panelHint}>Creado por {personName(space.owner)}{space.owner?.is_verified ? <VerifiedMark size={12} /> : null} · {relative(space.created_at)}</span>
              </div>
            </section>

            <SpaceStats space={space} />
            <SpaceNotice space={space} />
            {space.invite_valid && !space.is_member ? (
              <span className={styles.panelHint}>Enlace de invitación válido. Únete para entrar al espacio.</span>
            ) : null}

            <div className={styles.actionRow}>
              <JoinAction space={space} joining={joining} onJoin={() => void join()} />
              {canChat ? (
                <GriidButton onClick={() => navigate(spaceChatPath(space))} icon={<Icon name="forum" size={18} />}>Entrar al chat</GriidButton>
              ) : null}
              {canManage ? (
                <GriidButton variant="outline" loading={inviteBusy} onClick={() => void copyInvite()} icon={<Icon name="link" size={18} />}>Copiar invitación</GriidButton>
              ) : null}
              {canManage ? (
                <GriidButton variant="outline" onClick={() => navigate(spaceAdminPath(space))} icon={<Icon name="settings" size={18} />}>Gestionar</GriidButton>
              ) : null}
              {space.is_member && !canManage ? <GriidBadge tone={roleTone(space.my_role)}>{space.my_role_label || "Miembro"}</GriidBadge> : null}
            </div>

            {space.is_member ? (
              <div className={styles.composer}>
                <textarea
                  value={postBody}
                  onChange={(event) => setPostBody(event.target.value)}
                  placeholder={`Publica algo en ${space.name}...`}
                  maxLength={2000}
                  aria-label="Escribir publicación"
                />
                {mediaPreview ? (
                  <div className={styles.composerMedia}>
                    {mediaFile && isVideoFile(mediaFile)
                      ? <video src={mediaPreview} controls playsInline />
                      : <img src={mediaPreview} alt="Vista previa del archivo" />}
                    <button type="button" onClick={() => setMediaFile(null)} aria-label="Quitar archivo">Quitar</button>
                  </div>
                ) : null}
                <div className={styles.formActions}>
                  <label className={styles.composerAttach}>
                    <Icon name="attach_file" size={17} />
                    {`Foto o vídeo (${MAX_VIDEO_SECONDS / 60} min)`}
                    <input
                      type="file"
                      accept={MEDIA_WITH_VIDEO_ACCEPT}
                      onChange={(event) => void chooseMedia(event.target.files?.[0] ?? null)}
                    />
                  </label>
                  <GriidButton size="sm" loading={posting} disabled={!postBody.trim() && !mediaFile} onClick={() => void publish()} icon={<Icon name="send" size={17} />}>Publicar</GriidButton>
                </div>
              </div>
            ) : null}

            <GriidTabs
              ariaLabel="Secciones del espacio"
              value={tab}
              onChange={(value) => setTab(value as DetailTab)}
              items={[
                { id: "posts", label: "Publicaciones", badge: space.post_count },
                { id: "members", label: "Miembros", badge: space.member_count },
                { id: "rules", label: "Reglas" }
              ]}
              className={styles.tabs}
            />

            {tab === "posts" ? (
              <div className={styles.panel}>
                <div className={styles.panelHead}>
                  <h2 className={styles.panelTitle}>Publicaciones</h2>
                  <span className={styles.panelHint}>{posts.length} recientes</span>
                </div>
                {posts.length ? (
                  <div className={styles.postList}>
                    {posts.map((post) => <PostCard post={post} key={post.id} />)}
                  </div>
                ) : (
                  <EmptyState icon="dynamic_feed" title="Sin publicaciones" body={space.is_member ? "Sé la primera persona en publicar en este espacio." : "Este espacio todavía no tiene actividad pública."} />
                )}
              </div>
            ) : null}

            {tab === "members" ? (
              <div className={styles.panel}>
                <div className={styles.panelHead}>
                  <h2 className={styles.panelTitle}>Miembros</h2>
                  <span className={styles.panelHint}>{space.member_count} en total</span>
                </div>
                {members.length ? (
                  <div className={styles.memberList}>
                    {members.map((member) => (
                      <Link to={`/u/${member.user.id}`} className={styles.memberRow} key={member.user.id}>
                        <GriidAvatar src={avatarFor(member.user)} alt="" size={38} ring={member.role === "leader" || member.role === "owner" ? "gold" : "muted"} online={member.user.is_online} />
                        <span className={styles.memberCopy}>
                          <strong>{personName(member.user)}{member.user.is_verified ? <VerifiedMark size={12} /> : null}</strong>
                          <small>{personHandle(member.user)} · desde {relative(member.joined_at)}</small>
                        </span>
                        <GriidBadge tone={roleTone(member.role)}>{member.role_label}</GriidBadge>
                      </Link>
                    ))}
                  </div>
                ) : (
                  <EmptyState icon="group" title="Sin miembros visibles" body="La lista aparecerá cuando el espacio tenga integrantes." />
                )}
                {canManage ? <Link to={spaceAdminPath(space)} className={styles.panelHint}>Gestionar miembros y roles →</Link> : null}
              </div>
            ) : null}

            {tab === "rules" ? (
              <div className={styles.panel}>
                <div className={styles.panelHead}>
                  <h2 className={styles.panelTitle}>Reglas del espacio</h2>
                  <span className={styles.panelHint}>Normas publicadas por la administración</span>
                </div>
                <div className={styles.rules}>
                  <p>{space.rules || "La administración todavía no publicó reglas para este espacio."}</p>
                </div>
              </div>
            ) : null}
          </>
        )}
      </div>
    </GriidAppShell>
  );
}
