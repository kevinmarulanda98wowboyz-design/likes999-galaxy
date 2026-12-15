import { Link } from "react-router-dom";
import { Icon } from "../../components/foundation/Icon";
import { GriidBadge, type GriidBadgeTone } from "../../design-system";
import { relative, type Space } from "../../lib/api";
import styles from "./Spaces.module.css";

export const SPACE_CATEGORIES = [
  { value: "competitivo", label: "Competitivo" },
  { value: "comunidad", label: "Comunidad" },
  { value: "configuraciones", label: "Configuraciones" },
  { value: "esports", label: "Esports" },
  { value: "noticias", label: "Noticias" }
];

export function spacePath(space: Pick<Space, "id" | "kind">): string {
  return `/${space.kind === "clan" ? "clanes" : "grupos"}/${space.id}`;
}

export function spaceInvitePath(space: Pick<Space, "id" | "kind">, inviteCode: string): string {
  return inviteCode ? `${spacePath(space)}?invite=${encodeURIComponent(inviteCode)}` : spacePath(space);
}

export function spaceShareUrl(space: Pick<Space, "id" | "kind">, inviteCode = ""): string {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  const url = new URL(`${base}${spacePath(space)}`, window.location.origin);
  if (inviteCode) url.searchParams.set("invite", inviteCode);
  return url.toString();
}

export function spaceAdminPath(space: Pick<Space, "id" | "kind">): string {
  return `${spacePath(space)}/panel`;
}

export function spaceChatPath(space: Pick<Space, "id" | "kind">): string {
  return `${spacePath(space)}/chat`;
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const field = document.createElement("textarea");
    field.value = text;
    field.setAttribute("readonly", "");
    field.style.position = "fixed";
    field.style.opacity = "0";
    document.body.appendChild(field);
    field.select();
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch {
      copied = false;
    }
    field.remove();
    return copied;
  }
}

export function formatCount(value: number): string {
  return new Intl.NumberFormat("es-CO", { notation: "compact", maximumFractionDigits: 1 }).format(value || 0);
}

export function spaceError(error: unknown, fallback: string): string {
  const message = error instanceof Error ? error.message : "";
  if (message === "HTTP 403") return "Este espacio es privado o necesitas una invitación para verlo.";
  if (message === "HTTP 404") return "Ese grupo o clan ya no existe.";
  if (message === "HTTP 401") return "Entra para ver este espacio.";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  if (/^HTTP \d{3}$/.test(message)) return "El servidor no está disponible en este momento.";
  return message || fallback;
}

export function roleOptions(kind: Space["kind"]): Array<{ value: string; label: string }> {
  return kind === "clan"
    ? [
        { value: "recruit", label: "Recluta" },
        { value: "member", label: "Miembro" },
        { value: "officer", label: "Oficial" }
      ]
    : [
        { value: "member", label: "Miembro" },
        { value: "moderator", label: "Moderador" }
      ];
}

export function defaultRole(kind: Space["kind"]): string {
  return kind === "clan" ? "recruit" : "member";
}

export function roleTone(role: string): GriidBadgeTone {
  if (role === "leader" || role === "owner") return "gold";
  if (role === "officer" || role === "moderator") return "violet";
  if (role === "member") return "cyan";
  return "neutral";
}

export function roleDescription(kind: Space["kind"], role: string): string {
  if (kind === "clan") {
    if (role === "leader") return "Control total del clan, ajustes, roles y solicitudes.";
    if (role === "officer") return "Gestiona solicitudes, miembros y la operación diaria.";
    if (role === "member") return "Participa en el chat, publicaciones y actividades.";
    return "Recluta en periodo de integración; participa en el chat y publicaciones.";
  }
  if (role === "owner") return "Control total del grupo, ajustes, roles y solicitudes.";
  if (role === "moderator") return "Gestiona solicitudes, miembros y la conversación.";
  return "Participa en el chat, publicaciones y actividades del grupo.";
}

export function personName(person: { display_name?: string; displayName?: string; id?: number } | null | undefined): string {
  return person?.display_name || person?.displayName || `Jugador #${person?.id ?? "?"}`;
}

export function personHandle(person: { handle?: string; squad?: string } | null | undefined): string {
  return person?.handle ? `@${person.handle}` : person?.squad || "Jugador GRIID";
}

export function SpaceStats({ space }: { space: Space }) {
  return (
    <div className={styles.stats} aria-label="Datos reales del espacio">
      <div className={styles.stat}>
        <strong>{formatCount(space.member_count)}</strong>
        <span>Miembros</span>
      </div>
      <div className={styles.stat}>
        <strong>{formatCount(space.post_count)}</strong>
        <span>Publicaciones</span>
      </div>
      <div className={styles.stat}>
        <strong>{space.min_kd ? space.min_kd.toFixed(1) : "—"}</strong>
        <span>K/D mín.</span>
      </div>
      <div className={styles.stat}>
        <strong>{space.region || "Global"}</strong>
        <span>Región</span>
      </div>
    </div>
  );
}

export function SpaceCard({ space, featured = false }: { space: Space; featured?: boolean }) {
  return (
    <Link className={`${styles.spaceCard} ${featured ? styles.spaceCardFeatured : ""}`.trim()} to={spacePath(space)}>
      <span className={styles.spaceBanner}>
        <img src={space.banner} alt="" loading="lazy" />
        <span className={styles.spaceBannerShade} />
        <GriidBadge tone={space.kind === "clan" ? "gold" : "cyan"}>{space.kind_label}</GriidBadge>
      </span>
      <span className={styles.spaceCardBody}>
        <span className={styles.spaceCardIdentity}>
          <img className={styles.spaceCardEmblem} src={space.emblem} alt="" loading="lazy" />
          <span className={styles.spaceCardCopy}>
            <strong>{space.name}</strong>
            <small>{space.tag ? `[${space.tag}] · ` : ""}{space.member_count} miembros · {space.region || "Global"}</small>
          </span>
          <Icon name="chevron_right" size={18} />
        </span>
        <span className={styles.spaceDescription}>{space.description || "Sin descripción todavía."}</span>
        <span className={styles.spaceMeta}>
          {space.schedule ? <span><Icon name="schedule" size={14} /> {space.schedule}</span> : null}
          {space.min_kd ? <span><Icon name="military_tech" size={14} /> K/D mín. {space.min_kd.toFixed(1)}</span> : null}
          <span><Icon name="forum" size={14} /> {space.post_count} publicaciones</span>
        </span>
        {featured ? (
          <span className={styles.featuredFooter}>
            <span><Icon name="groups" size={15} /> {space.member_limit - space.member_count} cupos disponibles</span>
            <span className={styles.featuredCta}>Ver espacio <Icon name="arrow_forward" size={15} /></span>
          </span>
        ) : null}
      </span>
    </Link>
  );
}

export function SpaceSkeleton() {
  return (
    <div className={styles.skeletonCard} aria-busy="true" aria-label="Cargando espacios">
      <span className={styles.skeletonBanner} />
      <span className={styles.skeletonBody}>
        <span className={styles.skeletonLine} />
        <span className={styles.skeletonLineShort} />
        <span className={styles.skeletonLineTiny} />
      </span>
    </div>
  );
}

export function SpaceNotice({ space }: { space: Space }) {
  if (!space.schedule && !space.rules) return null;
  return (
    <div className={styles.notice}>
      <span className={styles.noticeIcon}><Icon name="campaign" size={18} /></span>
      <span>
        <strong>{space.schedule ? "Próxima actividad" : "Reglas del espacio"}</strong>
        <small>{space.schedule || space.rules.split("\n")[0]}</small>
      </span>
      {space.created_at ? <small className={styles.noticeDate}>{relative(space.created_at)}</small> : null}
    </div>
  );
}
