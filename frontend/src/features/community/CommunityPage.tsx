import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, asset, type Space, type SpaceApplication } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { FullBleedBanner } from "../../components/foundation/FullBleedBanner";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidBadge, GriidSkeleton } from "../../design-system";
import { spaceError, spacePath, formatCount } from "../spaces/spaceShared";
import styles from "./CommunityPage.module.css";

function communityError(error: unknown): string {
  return spaceError(error, "No se pudieron cargar tus comunidades.");
}

function SpaceCard({
  space,
  onJoin,
  busy
}: {
  space: Space;
  onJoin?: (space: Space) => void;
  busy?: boolean;
}) {
  const joined = space.is_member || space.membership_status === "active";
  const pending = space.membership_status === "pending";
  const invited = space.membership_status === "invited";
  return (
    <article className={styles.spaceCard}>
      <Link to={spacePath(space)} className={styles.spaceBody}>
        <span className={styles.spaceMedia}>
          {space.banner ? <img src={space.banner} alt="" loading="lazy" /> : null}
          <span className={styles.spaceShade} aria-hidden="true" />
          <GriidBadge tone={space.kind === "clan" ? "gold" : "cyan"}>{space.kind_label || "Espacio"}</GriidBadge>
          <span className={styles.spacePrivacy}>
            <Icon name={space.visibility === "private" ? "lock" : "public"} size={12} />
            {space.visibility === "private" ? "Privado" : "Público"}
          </span>
        </span>
        <span className={styles.spaceCopy}>
          <span className={styles.spaceName}>
            <strong>{space.name}</strong>
            {space.tag ? <small>[{space.tag}]</small> : null}
          </span>
          <span className={styles.spaceDescription}>{space.description || "Comunidad GRIID sin descripción todavía."}</span>
          <span className={styles.spaceMeta}>
            <span><Icon name="groups" size={14} /> {formatCount(space.member_count)} miembros</span>
            <span><Icon name="forum" size={14} /> {formatCount(space.post_count)} publicaciones</span>
            {space.region ? <span><Icon name="my_location" size={14} /> {space.region}</span> : null}
          </span>
        </span>
      </Link>
      <div className={styles.spaceAction}>
        {joined ? (
          <span className={styles.joined}><Icon name="check_circle" size={15} filled /> Ya eres miembro</span>
        ) : pending ? (
          <span className={styles.pending}><Icon name="schedule" size={15} /> Solicitud pendiente</span>
        ) : invited ? (
          <span className={styles.invited}><Icon name="mail" size={15} /> Invitación recibida</span>
        ) : onJoin ? (
          <button type="button" className={styles.joinButton} disabled={busy} onClick={() => onJoin(space)}>
            {space.join_mode === "open" ? "Unirme" : "Solicitar acceso"}
            <Icon name="arrow_forward" size={15} />
          </button>
        ) : null}
      </div>
    </article>
  );
}

function SpaceColumn({
  title,
  icon,
  spaces,
  createTo,
  onJoin,
  busyId
}: {
  title: string;
  icon: string;
  spaces: Space[];
  createTo: string;
  onJoin: (space: Space) => void;
  busyId?: number;
}) {
  return (
    <section className={styles.section} aria-label={title}>
      <div className={styles.sectionHead}>
        <div className={styles.sectionTitle}>
          <Icon name={icon} size={19} filled />
          <h2>{title}</h2>
          <span>{formatCount(spaces.length)}</span>
        </div>
        <Link to={createTo} className={styles.sectionAction}>
          Crear <Icon name="add" size={15} />
        </Link>
      </div>
      {spaces.length ? (
        <div className={styles.spaceGrid}>
          {spaces.slice(0, 6).map((space) => (
            <SpaceCard key={space.id} space={space} onJoin={onJoin} busy={busyId === space.id} />
          ))}
        </div>
      ) : (
        <p className={styles.emptyLine}>Aún no hay {title.toLowerCase()} para mostrar. Puedes crear el primero desde aquí.</p>
      )}
      {spaces.length > 6 ? (
        <Link to={createTo.replace("/crear", "")} className={styles.moreLink}>Ver todos <Icon name="arrow_forward" size={15} /></Link>
      ) : null}
    </section>
  );
}

export function CommunityPage() {
  const { user } = useSession();
  const navigate = useNavigate();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const spacesQuery = useQuery({
    queryKey: ["community", "spaces"],
    queryFn: () => api.spaces(),
    staleTime: 20_000,
    retry: 1
  });
  const invitationsQuery = useQuery({
    queryKey: ["community", "invitations"],
    queryFn: () => api.spaceInvitations(),
    enabled: Boolean(user),
    staleTime: 20_000,
    retry: 1
  });

  const items = spacesQuery.data?.items ?? [];
  const mySpaces = useMemo(() => items.filter((space) => space.is_member || space.membership_status === "active"), [items]);
  const pending = useMemo(() => items.filter((space) => space.membership_status === "pending"), [items]);
  const invited = useMemo(() => items.filter((space) => space.membership_status === "invited"), [items]);
  const groups = useMemo(() => items.filter((space) => space.kind === "group" && !space.is_member), [items]);
  const clans = useMemo(() => items.filter((space) => space.kind === "clan" && !space.is_member), [items]);
  const invitations = invitationsQuery.data?.items ?? [];

  const joinMutation = useMutation({
    mutationFn: async (space: Space) => {
      if (space.join_mode === "open") return api.joinSpace(space.id);
      const result = await api.requestSpaceAccess(space.id);
      return { status: result.application.status || "pending", space };
    },
    onSuccess: (result, space) => {
      push(result.status === "pending" ? "Solicitud enviada. El clan o grupo la revisará." : `Te uniste a ${space.name}.`, "success");
      void queryClient.invalidateQueries({ queryKey: ["community", "spaces"] });
    },
    onError: (error) => push(error instanceof Error ? error.message : "No se pudo unir al espacio.", "error")
  });

  const resolveInvite = useMutation({
    mutationFn: ({ space, application, status }: { space: Space; application: SpaceApplication; status: "accepted" | "rejected" }) =>
      api.resolveSpaceApplication(space.id, application.id, status),
    onSuccess: (_, input) => {
      push(input.status === "accepted" ? "Invitación aceptada." : "Invitación rechazada.", "success");
      void queryClient.invalidateQueries({ queryKey: ["community", "spaces"] });
      void queryClient.invalidateQueries({ queryKey: ["community", "invitations"] });
    },
    onError: (error) => push(error instanceof Error ? error.message : "No se pudo responder a la invitación.", "error")
  });

  const join = (space: Space) => {
    if (!user) {
      navigate(`/entrar?next=${encodeURIComponent(spacePath(space))}`);
      return;
    }
    joinMutation.mutate(space);
  };

  const loading = spacesQuery.isLoading || (Boolean(user) && invitationsQuery.isLoading);
  const error = spacesQuery.error || (Boolean(user) ? invitationsQuery.error : null);

  return (
    <GriidAppShell active="comunidad" headerVariant="hub">
      <div className={styles.page} data-testid="community-page">
        <FullBleedBanner
          src={asset("community/griid-comunidad-banner.webp")}
          alt="Comunidad GRIID: grupos y clanes, herramientas y APKs, packs, comunidades y recursos exclusivos."
          width={1672}
          height={464}
          priority
        />

        <Link to="/comunidad/herramientas" className={styles.toolsSpotlight}>
          <span className={styles.toolsSpotlightIcon}><Icon name="build" size={25} /></span>
          <span className={styles.toolsSpotlightCopy}>
            <span>Nuevo espacio de la comunidad</span>
            <strong>Herramientas de la comunidad</strong>
            <small>Aplicaciones, packs de comandos, sensibilidad y archivos revisados para compartir con otros jugadores.</small>
          </span>
          <Icon name="arrow_forward" size={20} className={styles.toolsSpotlightArrow} />
        </Link>

        <header className={styles.head}>
          <span className={styles.eyebrow}>GRIID · Comunidad</span>
          <h1>Tus grupos y clanes</h1>
          <p>Descubre escuadras, administra tus espacios y participa en sus muros internos.</p>
        </header>

        <section className={styles.actions} aria-label="Accesos de comunidad">
          <Link to="/grupos" className={styles.actionCard}><Icon name="groups" size={20} filled /><span><strong>Grupos</strong><small>Descubrir</small></span></Link>
          <Link to="/clanes" className={styles.actionCard}><Icon name="shield" size={20} filled /><span><strong>Clanes</strong><small>Descubrir</small></span></Link>
          <Link to="/grupos/crear" className={styles.actionCard}><Icon name="add_circle" size={20} filled /><span><strong>Crear grupo</strong><small>Nuevo espacio</small></span></Link>
          <Link to="/clanes/crear" className={styles.actionCard}><Icon name="add_circle" size={20} filled /><span><strong>Crear clan</strong><small>Nueva escuadra</small></span></Link>
          <Link to="/comunidad/herramientas" className={styles.actionCard}><Icon name="build" size={20} filled /><span><strong>Herramientas</strong><small>Apps y packs</small></span></Link>
          <Link to="/directorio" className={styles.actionCard}><Icon name="person_search" size={20} filled /><span><strong>Usuarios GRIID</strong><small>Perfiles públicos</small></span></Link>
        </section>

        {loading ? (
          <div className={styles.skeletonGrid} aria-busy="true">
            {[0, 1, 2, 3].map((item) => <GriidSkeleton key={item} width="100%" height={138} />)}
          </div>
        ) : error ? (
          <ErrorState message={communityError(error)} onRetry={() => void spacesQuery.refetch()} />
        ) : (
          <>
            {(mySpaces.length || pending.length || invited.length) ? (
              <section className={styles.section} aria-label="Mis comunidades">
                <div className={styles.sectionHead}>
                  <div className={styles.sectionTitle}>
                    <Icon name="bookmarks" size={19} filled />
                    <h2>Mis comunidades</h2>
                    <span>{formatCount(mySpaces.length)}</span>
                  </div>
                </div>
                <div className={styles.spaceGrid}>
                  {[...mySpaces, ...pending, ...invited].slice(0, 8).map((space) => (
                    <SpaceCard key={space.id} space={space} onJoin={join} busy={joinMutation.isPending && joinMutation.variables?.id === space.id} />
                  ))}
                </div>
              </section>
            ) : null}

            {invitations.length ? (
              <section className={styles.section} aria-label="Invitaciones">
                <div className={styles.sectionHead}>
                  <div className={styles.sectionTitle}>
                    <Icon name="mail" size={19} filled />
                    <h2>Invitaciones</h2>
                    <span>{invitations.length}</span>
                  </div>
                </div>
                <div className={styles.inviteList}>
                  {invitations.map(({ application, space }) => (
                    <article key={application.id} className={styles.inviteRow}>
                      <img src={space.emblem} alt="" className={styles.inviteEmblem} />
                      <span className={styles.inviteCopy}>
                        <strong>{space.name}</strong>
                        <small>{space.kind_label || "Espacio"} · {space.member_count} miembros</small>
                        {application.message ? <span>{application.message}</span> : null}
                      </span>
                      <div className={styles.inviteActions}>
                        <button type="button" className={styles.accept} disabled={resolveInvite.isPending} onClick={() => resolveInvite.mutate({ space, application, status: "accepted" })}>Aceptar</button>
                        <button type="button" className={styles.reject} disabled={resolveInvite.isPending} onClick={() => resolveInvite.mutate({ space, application, status: "rejected" })}>Rechazar</button>
                      </div>
                    </article>
                  ))}
                </div>
              </section>
            ) : null}

            <SpaceColumn title="Descubrir grupos" icon="groups" spaces={groups} createTo="/grupos/crear" onJoin={join} busyId={joinMutation.isPending ? joinMutation.variables?.id : undefined} />
            <SpaceColumn title="Descubrir clanes" icon="shield" spaces={clans} createTo="/clanes/crear" onJoin={join} busyId={joinMutation.isPending ? joinMutation.variables?.id : undefined} />

            {!items.length ? (
              <EmptyState
                icon="groups"
                title="Todavía no hay comunidades"
                body="Crea el primer grupo o clan de GRIID y abre su muro interno."
                action={<Link to="/crear/espacio" className={styles.emptyAction}>Crear comunidad</Link>}
              />
            ) : null}
          </>
        )}
      </div>
    </GriidAppShell>
  );
}
