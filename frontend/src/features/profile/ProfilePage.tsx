import { useEffect, useRef, useState, type ChangeEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, avatarFor, BACKEND_ORIGIN, coverFor, relative, type CommandCategory, type Post, type Story, type User } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { useBack } from "../../lib/useBack";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { ProfilePostGrid } from "./ProfilePostGrid";
import { CommandCard } from "../commands/CommandCard";
import { FollowButton } from "../../components/social/FollowButton";
import { StoryRail } from "../../components/social/StoryRail";
import {
  GriidAppShell,
  GriidAvatar,
  GriidBottomSheet,
  GriidCard,
  GriidSkeleton,
  GriidTabs
} from "../../design-system";
import styles from "./ProfilePage.module.css";

type ProfileTab = "posts" | "commands" | "ficha" | "connections";
type PhotoKind = "avatar" | "cover";

const COUNTRIES: Record<string, string> = {
  CO: "Colombia",
  VE: "Venezuela",
  PE: "Perú",
  EC: "Ecuador",
  CL: "Chile",
  AR: "Argentina",
  BO: "Bolivia",
  PY: "Paraguay",
  UY: "Uruguay",
  BR: "Brasil",
  MX: "México",
  GT: "Guatemala",
  HN: "Honduras",
  SV: "El Salvador",
  NI: "Nicaragua",
  CR: "Costa Rica",
  PA: "Panamá",
  DO: "República Dominicana",
  CU: "Cuba",
  PR: "Puerto Rico",
  US: "Estados Unidos",
  ES: "España"
};

const STYLES: Record<string, string> = {
  rusher: "Rusher",
  sniper: "Francotirador",
  support: "Soporte",
  strategist: "Estratega",
  tank: "Tanque",
  explorer: "Explorador",
  allround: "Todoterreno"
};

const MODES: Record<string, string> = {
  br: "Battle Royale",
  cs: "Duelo de Escuadras",
  both: "Ambos",
  other: "Otros modos"
};

function errorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (message === "HTTP 404") return "Ese perfil no existe o ya no está disponible.";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  if (/^HTTP \d{3}$/.test(message)) {
    return "El servidor no está disponible en este momento. Vuelve a intentarlo.";
  }
  return message;
}

function compact(value: number | undefined): string {
  return new Intl.NumberFormat("es-CO", { notation: "compact", maximumFractionDigits: 1 }).format(value || 0);
}

function useProfileAvatarSize(): number {
  const [size, setSize] = useState(() =>
    typeof window !== "undefined" && window.matchMedia("(max-width: 640px)").matches ? 112 : 128
  );

  useEffect(() => {
    const media = window.matchMedia("(max-width: 640px)");
    const update = () => setSize(media.matches ? 112 : 128);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  return size;
}

function countryLabel(value?: string): string {
  return value ? COUNTRIES[value] || value : "";
}

function ProfileSkeleton() {
  return (
    <div className={styles.skeleton} aria-busy="true" aria-label="Cargando perfil">
      <GriidSkeleton width="100%" height={132} />
      <div className={styles.skeletonIdentity}>
        <GriidSkeleton width={112} height={112} circle />
        <div className={styles.skeletonCopy}>
          <GriidSkeleton width="46%" height={18} />
          <GriidSkeleton width="30%" height={11} />
          <GriidSkeleton width="72%" height={11} />
        </div>
      </div>
      <GriidSkeleton width="100%" height={52} />
      <GriidSkeleton width="100%" height={44} />
    </div>
  );
}

function Stat({ value, label, accent = false, to }: { value: string; label: string; accent?: boolean; to?: string }) {
  const body = (
    <>
      <strong className={accent ? styles.statAccent : undefined}>{value}</strong>
      <span>{label}</span>
    </>
  );
  return to ? <Link to={to} className={styles.stat}>{body}</Link> : <div className={styles.stat}>{body}</div>;
}

function ProfileContextBar({
  title,
  subtitle,
  verified = false,
  onBack,
  children
}: {
  title: string;
  subtitle: string;
  verified?: boolean;
  onBack: () => void;
  children?: ReactNode;
}) {
  return (
    <div className={styles.subbar}>
      <button type="button" className={styles.iconButton} onClick={onBack} aria-label="Volver">
        <Icon name="arrow_back" size={20} />
      </button>
      <div className={styles.subbarTitle}>
        <strong>
          {title}
          {verified ? <Icon name="verified" size={15} filled className={styles.verified} /> : null}
        </strong>
        <span>{subtitle}</span>
      </div>
      <div className={styles.subbarActions}>{children}</div>
    </div>
  );
}

export function ProfilePage() {
  const { id } = useParams();
  const userId = Number(id);
  const [profileParams] = useSearchParams();
  const navigate = useNavigate();
  const back = useBack("/");
  const queryClient = useQueryClient();
  const { user, refresh } = useSession();
  const viewerId = user?.id ?? "guest";
  const { push } = useToast();
  const [tab, setTab] = useState<ProfileTab>(() => profileParams.get("tab") === "commands" ? "commands" : "posts");
  const [commandFilter, setCommandFilter] = useState<"all" | CommandCategory>("all");
  const [busy, setBusy] = useState("");
  const [followingOverride, setFollowingOverride] = useState<boolean | null>(null);
  const [followersDelta, setFollowersDelta] = useState(0);
  const [storyOverrides, setStoryOverrides] = useState<Record<number, Story>>({});
  const [menuOpen, setMenuOpen] = useState(false);
  const [photoSheet, setPhotoSheet] = useState<PhotoKind | null>(null);
  const [photoViewer, setPhotoViewer] = useState<{ kind: PhotoKind; src: string } | null>(null);
  const [uploadState, setUploadState] = useState<{ kind: PhotoKind; status: "uploading" | "done" } | null>(null);
  const photoInputRef = useRef<HTMLInputElement>(null);
  const pendingPhotoKind = useRef<PhotoKind>("avatar");
  const avatarSize = useProfileAvatarSize();

  useEffect(() => {
    if (profileParams.get("tab") === "commands") setTab("commands");
  }, [profileParams]);

  const query = useQuery({
    queryKey: ["profile", viewerId, userId],
    queryFn: () => api.profile(userId),
    enabled: Number.isFinite(userId),
    staleTime: 20_000,
    retry: 1
  });
  const accountOptions = useQuery({
    queryKey: ["account", "options"],
    queryFn: () => api.accountOptions(),
    enabled: Boolean(query.data?.is_owner),
    staleTime: 300_000,
    retry: 1
  });

  if (!Number.isFinite(userId)) {
    return (
      <GriidAppShell showHeader={false} bare>
        <div className={styles.page}>
          <ProfileContextBar title="Perfil" subtitle="GRIID" onBack={back} />
          <div className={styles.profileState}>
            <ErrorState message="El identificador del perfil no es válido." />
          </div>
        </div>
      </GriidAppShell>
    );
  }

  if (query.isLoading) {
    return (
      <GriidAppShell showHeader={false} bare>
        <div className={styles.page}>
          <ProfileContextBar title="Perfil" subtitle="Cargando..." onBack={back} />
          <div className={styles.profileState}><ProfileSkeleton /></div>
        </div>
      </GriidAppShell>
    );
  }

  if (query.isError || !query.data) {
    return (
      <GriidAppShell showHeader={false} bare>
        <div className={styles.page}>
          <ProfileContextBar title="Perfil" subtitle="GRIID" onBack={back} />
          <div className={styles.profileState}>
            <ErrorState message={errorMessage(query.error)} onRetry={() => void query.refetch()} />
          </div>
        </div>
      </GriidAppShell>
    );
  }

  const data = query.data;
  const person = data.profile;
  const isOwner = data.is_owner;
  const frameChoices = (accountOptions.data?.frames ?? []).filter((item) => item.requires_verified);
  const isFollowing = followingOverride ?? data.is_following;
  const stats = data.stats || {};
  const followers = Math.max(0, (stats.followers ?? person.followers_count ?? 0) + followersDelta);
  const posts = data.posts;
  const commands = data.commands ?? [];
  const visibleCommands = commandFilter === "all" ? commands : commands.filter((post) => post.command?.category === commandFilter);
  const stories = (data.stories ?? []).map((story) => storyOverrides[story.id] ?? story);
  const place = countryLabel(person.country);
  const style = person.play_style ? STYLES[person.play_style] || person.play_style : "";
  const mode = person.main_mode ? MODES[person.main_mode] || person.main_mode : "";
  const profileUrl = `${BACKEND_ORIGIN}/v2/u/${userId}`;

  const share = async () => {
    try {
      if (navigator.share) await navigator.share({ title: person.display_name, url: profileUrl });
      else if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(profileUrl);
        push("Enlace del perfil copiado.", "success");
      } else {
        push("No se pudo compartir en este navegador.", "info");
      }
    } catch (reason) {
      if (reason instanceof DOMException && reason.name === "AbortError") return;
      push("No se pudo compartir el perfil.", "error");
    }
  };

  const toggleFollow = async () => {
    if (!user) {
      navigate(`/entrar?next=${encodeURIComponent(`/u/${userId}`)}`);
      return;
    }
    setBusy("follow");
    try {
      if (isFollowing) {
        await api.unfollow(userId);
        setFollowingOverride(false);
        setFollowersDelta((current) => current - 1);
        push("Dejaste de seguir este perfil.", "success");
      } else {
        await api.follow(userId);
        setFollowingOverride(true);
        setFollowersDelta((current) => current + 1);
        push("Ahora sigues este perfil.", "success");
      }
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo actualizar el seguimiento.", "error");
    } finally {
      setBusy("");
    }
  };

  const message = async () => {
    if (!user) {
      navigate(`/entrar?next=${encodeURIComponent(`/u/${userId}`)}`);
      return;
    }
    setBusy("message");
    try {
      const result = await api.startConversation(userId);
      navigate(`/chat/${result.conversation.id}`);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo abrir el chat.", "error");
    } finally {
      setBusy("");
    }
  };

  const openPhoto = (kind: PhotoKind) => {
    if (!isOwner) {
      setPhotoViewer({ kind, src: kind === "avatar" ? avatarFor(person) : coverFor(person) });
      return;
    }
    setPhotoSheet(kind);
  };

  const choosePhoto = () => {
    if (!photoSheet) return;
    pendingPhotoKind.current = photoSheet;
    photoInputRef.current?.click();
    setPhotoSheet(null);
  };

  const viewPhoto = (kind: PhotoKind) => {
    setPhotoSheet(null);
    setPhotoViewer({ kind, src: kind === "avatar" ? avatarFor(person) : coverFor(person) });
  };

  const uploadPhoto = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      push("Elige una imagen en formato JPG, PNG o WebP.", "error");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      push("La imagen supera el límite de 5 MB.", "error");
      return;
    }
    const kind = pendingPhotoKind.current;
    setUploadState({ kind, status: "uploading" });
    try {
      const minimumVisible = new Promise((resolve) => window.setTimeout(resolve, 700));
      const uploaded = await api.uploadImage(file);
      await minimumVisible;
      await api.updateAccount(kind === "avatar" ? { avatar_url: uploaded.url } : { cover_url: uploaded.url });
      await refresh();
      await queryClient.invalidateQueries({ queryKey: ["profile", viewerId, userId] });
      setUploadState({ kind, status: "done" });
      window.setTimeout(() => setUploadState(null), 1800);
    } catch (reason) {
      setUploadState(null);
      push(reason instanceof Error ? reason.message : "No se pudo subir la foto.", "error");
    }
  };

  const saveFrame = async (key: string) => {
    if (person.frame === key || busy.startsWith("frame:")) return;
    setBusy(`frame:${key || "default"}`);
    try {
      await api.updateAccount({ frame: key });
      await refresh();
      await queryClient.invalidateQueries({ queryKey: ["profile", viewerId, userId] });
      push(key ? "Marco actualizado." : "Marco predeterminado restaurado.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo cambiar el marco.", "error");
    } finally {
      setBusy("");
    }
  };

  const report = async () => {
    if (!user) {
      navigate(`/entrar?next=${encodeURIComponent(`/u/${userId}`)}`);
      return;
    }
    setBusy("report");
    try {
      await api.report({ target_type: "user", target_id: userId, reason: "perfil" });
      push("Reporte enviado al equipo de GRIID.", "success");
      setMenuOpen(false);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo enviar el reporte.", "error");
    } finally {
      setBusy("");
    }
  };

  const profileActions = (
    <>
      <button type="button" className={styles.iconButton} onClick={() => void share()} aria-label="Compartir perfil">
        <Icon name="share" size={19} />
      </button>
      <div className={styles.menuWrap}>
        <button
          type="button"
          className={styles.iconButton}
          aria-label="Más opciones del perfil"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen((current) => !current)}
        >
          <Icon name="more_vert" size={20} />
        </button>
        {menuOpen ? (
          <div className={styles.menu} role="menu">
            <button type="button" role="menuitem" onClick={() => { setMenuOpen(false); void share(); }}>
              <Icon name="content_copy" size={17} />Copiar enlace
            </button>
            {isOwner ? (
              <Link role="menuitem" to="/cuenta/editar" onClick={() => setMenuOpen(false)}>
                <Icon name="edit" size={17} />Editar perfil
              </Link>
            ) : (
              <button type="button" role="menuitem" onClick={() => void report()} disabled={busy === "report"}>
                <Icon name="flag" size={17} />Reportar perfil
              </button>
            )}
          </div>
        ) : null}
      </div>
    </>
  );

  return (
    <GriidAppShell showHeader={false} bare themeColor={isOwner ? "#0b0c0e" : "transparent"}>
      <div className={`${styles.page} ${isOwner ? "" : styles.profileOther}`.trim()} data-testid="profile-page">
        <div className={styles.cover} data-testid="profile-cover">
          <img src={coverFor(person)} alt="" className={styles.coverImage} />
          <div className={styles.profileScrim} aria-hidden="true" />
          <button
            type="button"
            className={styles.coverTap}
            onClick={() => openPhoto("cover")}
            aria-label={isOwner ? "Cambiar foto de portada" : "Ver foto de portada"}
            data-testid="profile-cover-tap"
          />
          <div className={styles.overlayTop}>
            <button type="button" className={styles.profileBack} onClick={back} aria-label="Volver">
              <Icon name="arrow_back" size={24} />
            </button>
            <div className={styles.overlayRight}>{profileActions}</div>
          </div>
          {person.squad ? (
            <span className={styles.clanPill}>
              <span className={styles.liveDot} />
              {person.squad}
            </span>
          ) : null}
        </div>

        <section className={styles.profilePanel} aria-label="Información del perfil">
          <div className={`${styles.identity} ${person.frame ? styles.identityFramed : ""}`.trim()}>
            <div className={styles.avatarWrap} data-testid="profile-avatar">
              <button
                type="button"
                className={`${styles.avatarButton} ${person.frame ? styles.avatarButtonFramed : ""}`.trim()}
                onClick={() => openPhoto("avatar")}
                aria-label={isOwner ? "Cambiar foto del perfil" : "Ver foto del perfil"}
                data-testid="profile-avatar-tap"
              >
                <GriidAvatar src={avatarFor(person)} alt={`Avatar de ${person.display_name}`} size={avatarSize} ring="plain" online={!isOwner && person.is_online} frame={person.frame} />
              </button>
              {isOwner ? (
                <Link
                  to="/crear/historia"
                  className={styles.storyAdd}
                  aria-label="Añadir historia"
                  data-testid="profile-add-story"
                >
                  <Icon name="add" size={18} />
                </Link>
              ) : null}
            </div>
            <h1 className={styles.name}>
              {person.display_name}
              {person.is_verified ? <Icon name="verified" size={20} filled className={styles.verified} /> : null}
            </h1>
            <span className={styles.handle}>{person.handle ? `@${person.handle}` : `Jugador #${person.id}`}</span>
            {person.bio ? <p className={styles.bio}>{person.bio}</p> : <p className={styles.bioMuted}>Este jugador todavía no escribió una biografía.</p>}
            <div className={styles.pills}>
              {place ? <span className={styles.pill}><Icon name="public" size={14} />{place}</span> : null}
              {style ? <span className={styles.pill}><Icon name="swords" size={14} />{style}</span> : null}
              {mode ? <span className={styles.pill}><Icon name="sports_esports" size={14} />{mode}</span> : null}
              {person.is_private ? <span className={styles.pill}><Icon name="lock" size={14} />Privado</span> : null}
            </div>
          </div>

          <div className={styles.stats}>
            <Stat value={compact(stats.posts ?? posts.length)} label="Publicaciones" to={undefined} />
            <span className={styles.divider} />
            <Stat value={compact(followers)} label="Seguidores" accent to={`/u/${userId}/conexiones?tab=followers`} />
            <span className={styles.divider} />
            <Stat value={compact(stats.following ?? person.following_count)} label="Siguiendo" to={`/u/${userId}/conexiones?tab=following`} />
          </div>

          <div className={styles.actions}>
            {isOwner ? (
              <>
                <Link to="/cuenta/editar" className={styles.primaryAction}>
                  <Icon name="edit" size={19} />Editar perfil
                </Link>
                <Link to="/ajustes" className={styles.secondaryAction} aria-label="Ajustes de cuenta">
                  <Icon name="settings" size={19} />
                </Link>
              </>
            ) : (
              <>
                <button
                  type="button"
                  className={`${styles.primaryAction} ${isFollowing ? styles.followingAction : ""}`.trim()}
                  onClick={() => void toggleFollow()}
                  disabled={busy === "follow"}
                  aria-pressed={isFollowing}
                  data-testid="profile-follow"
                >
                  <Icon name={isFollowing ? "person_remove" : "person_add"} size={19} />
                  {busy === "follow" ? "Guardando..." : isFollowing ? "Dejar de seguir" : "Seguir"}
                </button>
                <button
                  type="button"
                  className={styles.secondaryAction}
                  onClick={() => void message()}
                  disabled={busy === "message"}
                  aria-label="Enviar mensaje"
                  data-testid="profile-message"
                >
                  <Icon name="chat" size={19} />
                </button>
              </>
            )}
          </div>

          {isOwner ? (
            <div className={styles.connectionLinks}>
              <Link to="/perfil/potenciador" className={styles.connectionLink}>
                <GriidCard className={styles.connectionCard}>
                  <span className={styles.connectionIcon}><Icon name="rocket_launch" size={22} /></span>
                  <span><strong>Potenciar cuenta</strong><small>Acelerador de rango y sincronización competitiva</small></span>
                  <Icon name="chevron_right" size={18} />
                </GriidCard>
              </Link>
            </div>
          ) : null}

          {!data.restricted && (stories.length > 0 || data.highlights.length > 0 || isOwner) ? (
            <div className={styles.profileStories} data-testid="profile-stories">
              <StoryRail
                title="Historias"
                stories={stories}
                highlights={data.highlights}
                highlightOwner={isOwner}
                onCreate={isOwner ? () => navigate("/crear/historia") : undefined}
                onViewed={(story) => setStoryOverrides((current) => ({ ...current, [story.id]: story }))}
                align="left"
              />
            </div>
          ) : null}

          <div className={styles.profileTabsWrap}>
            <GriidTabs
              value={tab}
              onChange={(value) => setTab(value as ProfileTab)}
              ariaLabel="Contenido del perfil"
              className={styles.profileTabs}
              items={[
                { id: "posts", label: "Publicaciones" },
                { id: "commands", label: "Comandos" },
                { id: "ficha", label: "Ficha" },
                { id: "connections", label: "Conexiones" }
              ]}
            />
          </div>
        </section>

        <div className={styles.profileBody}>

        {data.restricted ? (
          <EmptyState
            icon="lock"
            title="Perfil privado"
            body="Esta cuenta decide quién puede ver sus publicaciones y su ficha. Puedes seguirla para recibir su contenido cuando lo autorice."
          />
        ) : tab === "posts" ? (
          posts.length ? (
            <div className={styles.postGridWrap}>
              <ProfilePostGrid posts={posts} />
            </div>
          ) : (
            <EmptyState icon="dynamic_feed" title="Sin publicaciones" body="Esta cuenta todavía no ha publicado contenido." />
          )
        ) : tab === "commands" ? (
          <>
            <div className={styles.commandFilters} aria-label="Filtrar comandos">
              {([
                ["all", "Todos"],
                ["adb", "ADB"],
                ["brevent", "Brevent"],
                ["setedit", "SetEdit"],
                ["sensitivity", "Sensibilidad"],
                ["other", "Otros"]
              ] as const).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className={`${styles.filterChip} ${commandFilter === value ? styles.filterChipOn : ""}`.trim()}
                  onClick={() => setCommandFilter(value)}
                  aria-pressed={commandFilter === value}
                >
                  {label}
                </button>
              ))}
            </div>
            {visibleCommands.length ? (
              <div className={styles.commandList}>
                {visibleCommands.map((post) => <CommandCard key={post.id} post={post} variant="profile" />)}
              </div>
            ) : (
              <EmptyState
                icon="terminal"
                title={commands.length ? "Sin comandos en este filtro" : "Sin comandos"}
                body={commands.length ? "Prueba con otra categoría." : "Esta cuenta todavía no ha publicado comandos."}
              />
            )}
          </>
        ) : tab === "ficha" ? (
          <GriidCard className={styles.infoCard}>
            <div className={styles.infoRow}><span>País</span><strong>{place || "No indicado"}</strong></div>
            <div className={styles.infoRow}><span>Estilo de juego</span><strong>{style || "No indicado"}</strong></div>
            <div className={styles.infoRow}><span>Modo principal</span><strong>{mode || "No indicado"}</strong></div>
            <div className={styles.infoRow}><span>Escuadra</span><strong>{person.squad || "Sin escuadra"}</strong></div>
            <div className={styles.infoRow}><span>UID Free Fire</span><strong>{person.game_uid || "No vinculado"}</strong></div>
            <div className={styles.infoRow}><span>Me gusta recibidos</span><strong>{compact(stats.likes)}</strong></div>
            <div className={styles.infoRow}><span>Miembro desde</span><strong>{person.created_at ? relative(person.created_at) : "—"}</strong></div>
          </GriidCard>
        ) : (
          <div className={styles.connectionLinks}>
            <Link to={`/u/${userId}/conexiones?tab=followers`} className={styles.connectionLink}>
              <GriidCard className={styles.connectionCard}>
                <span className={styles.connectionIcon}><Icon name="group" size={22} /></span>
                <span><strong>{compact(followers)} seguidores</strong><small>Cuentas que siguen a {person.display_name}</small></span>
                <Icon name="chevron_right" size={18} />
              </GriidCard>
            </Link>
            <Link to={`/u/${userId}/conexiones?tab=following`} className={styles.connectionLink}>
              <GriidCard className={styles.connectionCard}>
                <span className={styles.connectionIcon}><Icon name="person_add" size={22} /></span>
                <span><strong>{compact(stats.following ?? person.following_count)} siguiendo</strong><small>Cuentas que sigue {person.display_name}</small></span>
                <Icon name="chevron_right" size={18} />
              </GriidCard>
            </Link>
          </div>
        )}
        </div>

        <input
          ref={photoInputRef}
          className={styles.hiddenFile}
          type="file"
          accept="image/png,image/jpeg,image/webp"
          onChange={(event) => void uploadPhoto(event)}
        />

        <GriidBottomSheet
          open={photoSheet !== null}
          onClose={() => setPhotoSheet(null)}
          title={photoSheet === "avatar" ? "Foto del perfil" : "Foto de portada"}
          compact
        >
          <div className={styles.photoSheetActions}>
            <button type="button" className={styles.photoSheetAction} onClick={choosePhoto}>
              <span className={styles.photoSheetIcon}><Icon name="photo_library" size={22} /></span>
              <span className={styles.photoSheetCopy}><strong>Elegir foto</strong></span>
              <Icon name="chevron_right" size={20} />
            </button>
            <button type="button" className={styles.photoSheetAction} onClick={choosePhoto}>
              <span className={styles.photoSheetIcon}><Icon name="upload" size={22} /></span>
              <span className={styles.photoSheetCopy}><strong>Subir foto</strong></span>
              <Icon name="chevron_right" size={20} />
            </button>
            <button type="button" className={styles.photoSheetAction} onClick={() => photoSheet && viewPhoto(photoSheet)}>
              <span className={styles.photoSheetIcon}><Icon name="visibility" size={22} /></span>
              <span className={styles.photoSheetCopy}><strong>Ver foto</strong></span>
              <Icon name="chevron_right" size={20} />
            </button>
            {photoSheet === "avatar" ? (
              <div className={styles.photoFrameSection} data-testid="profile-photo-frames">
                <div className={styles.photoFrameHead}>
                  <strong>Elegir marco</strong>
                  <small>{user?.is_verified ? "Se guarda al instante" : "Solo cuentas verificadas"}</small>
                </div>
                <div className={styles.photoFrameGrid}>
                  <button
                    type="button"
                    className={`${styles.photoFrameOption} ${!person.frame ? styles.photoFrameOptionDefaultActive : ""}`.trim()}
                    onClick={() => void saveFrame("")}
                    disabled={busy.startsWith("frame:")}
                    aria-pressed={!person.frame}
                    data-testid="profile-frame-default"
                  >
                    <span className={styles.photoFramePreview}>
                      <GriidAvatar src={avatarFor(person)} alt="" size={40} ring="plain" online={false} />
                    </span>
                    <strong>Predeterminado</strong>
                  </button>
                  {frameChoices.map((item) => {
                    const locked = !user?.is_verified;
                    const active = person.frame === item.key;
                    return (
                      <button
                        key={item.key}
                        type="button"
                        className={`${styles.photoFrameOption} ${active ? styles.photoFrameOptionActive : ""} ${locked ? styles.photoFrameOptionLocked : ""}`.trim()}
                        onClick={() => void saveFrame(item.key)}
                        disabled={locked || busy.startsWith("frame:")}
                        aria-pressed={active}
                        aria-label={locked ? `${item.label}: solo cuentas verificadas` : `Elegir ${item.label}`}
                        data-testid={`profile-frame-${item.key}`}
                      >
                        <span className={styles.photoFramePreview}>
                          <GriidAvatar src={avatarFor(person)} alt="" size={40} ring="plain" online={false} frame={item.key} />
                          {locked ? <span className={styles.photoFrameLock}><Icon name="lock" size={12} /></span> : null}
                        </span>
                        <strong>{item.label}</strong>
                      </button>
                    );
                  })}
                </div>
                {!user?.is_verified ? (
                  <p className={styles.frameNote}>
                    <Icon name="verified" size={16} />
                    Los marcos premium se activan con la verificación.{" "}
                    <Link to="/servicios?tab=vip">Ver verificación</Link>
                  </p>
                ) : null}
              </div>
            ) : null}
            <button type="button" className={styles.photoSheetCancel} onClick={() => setPhotoSheet(null)}>Cancelar</button>
          </div>
        </GriidBottomSheet>

        {photoViewer ? (
          <div
            className={styles.photoViewer}
            role="dialog"
            aria-modal="true"
            aria-label={photoViewer.kind === "avatar" ? "Foto del perfil" : "Foto de portada"}
            onClick={() => setPhotoViewer(null)}
          >
            <button
              type="button"
              className={styles.photoViewerClose}
              onClick={(event) => { event.stopPropagation(); setPhotoViewer(null); }}
              aria-label="Cerrar foto"
            >
              <Icon name="close" size={28} />
            </button>
            <img src={photoViewer.src} alt="" onClick={(event) => event.stopPropagation()} />
          </div>
        ) : null}

        {uploadState ? (
          <div className={styles.uploadCard} role="status" aria-live="polite">
            {uploadState.status === "uploading"
              ? <span className={styles.uploadSpinner} aria-hidden="true" />
              : <span className={styles.uploadDone}><Icon name="check_circle" size={22} /></span>}
            <span className={styles.uploadCopy}>
              <strong>{uploadState.status === "uploading" ? "La foto se está subiendo…" : "Foto actualizada"}</strong>
              <small>{uploadState.kind === "avatar" ? "Foto del perfil" : "Foto de portada"}</small>
            </span>
          </div>
        ) : null}

      </div>
    </GriidAppShell>
  );
}

function ConnectionRow({ person }: { person: Partial<User> }) {
  return (
    <GriidCard className={styles.connectionRow}>
      <div className={styles.connectionUser}>
        <Link to={`/u/${person.id}`} className={styles.connectionIdentity}>
          <GriidAvatar src={avatarFor(person)} alt="" size={44} ring="plain" className={styles.avatarPhoto} online={person.is_online} frame={person.frame} />
          <span className={styles.connectionCopy}>
            <strong>{person.display_name}{person.is_verified ? <Icon name="verified" size={14} filled className={styles.verified} /> : null}</strong>
            <small>{person.handle ? `@${person.handle}` : `Jugador #${person.id}`} · {compact(person.followers_count)} seguidores</small>
          </span>
        </Link>
        {person.id ? <FollowButton userId={person.id} displayName={person.display_name} size="sm" /> : null}
      </div>
    </GriidCard>
  );
}

export function ProfileConnectionsPage() {
  const { id } = useParams();
  const userId = Number(id);
  const { user } = useSession();
  const viewerId = user?.id ?? "guest";
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "following" ? "following" : "followers";
  const query = useQuery({
    queryKey: ["profile", viewerId, userId, "connections", tab],
    queryFn: () => tab === "followers" ? api.followers(userId) : api.following(userId),
    enabled: Number.isFinite(userId),
    staleTime: 20_000,
    retry: 1
  });
  const owner = useQuery({
    queryKey: ["profile", viewerId, userId],
    queryFn: () => api.profile(userId),
    enabled: Number.isFinite(userId),
    staleTime: 60_000,
    retry: 0
  });

  return (
    <GriidAppShell showHeader={false}>
      <div className={styles.page} data-testid="profile-connections-page">
        <div className={styles.subbar}>
          <Link to={`/u/${userId}`} className={styles.iconButton} aria-label="Volver al perfil">
            <Icon name="arrow_back" size={20} />
          </Link>
          <div className={styles.subbarTitle}>
            <strong>{tab === "followers" ? "Seguidores" : "Siguiendo"}</strong>
            <span>{owner.data?.profile.display_name ?? `Perfil #${userId}`}</span>
          </div>
          <span className={styles.subbarSpacer} />
        </div>
        <GriidTabs
          value={tab}
          onChange={(value) => setParams({ tab: value })}
          ariaLabel="Conexiones del perfil"
          items={[{ id: "followers", label: "Seguidores" }, { id: "following", label: "Siguiendo" }]}
        />
        {query.isLoading ? (
          <div className={styles.connectionList}>
            {[0, 1, 2].map((item) => <GriidSkeleton key={item} width="100%" height={70} />)}
          </div>
        ) : query.isError ? (
          <ErrorState message={errorMessage(query.error)} onRetry={() => void query.refetch()} />
        ) : query.data?.items.length ? (
          <div className={styles.connectionList}>
            {query.data.items.map((person) => <ConnectionRow key={person.id} person={person} />)}
          </div>
        ) : (
          <EmptyState
            icon="group"
            title={tab === "followers" ? "Sin seguidores" : "Sin cuentas seguidas"}
            body="Las relaciones aparecerán cuando existan en la base real."
          />
        )}
      </div>
    </GriidAppShell>
  );
}
