import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, avatarFor, type Story, type StoryHighlight } from "../../lib/api";
import { forgetOpenStory, readOpenStory, rememberOpenStory } from "../../lib/storySession";
import { useSession } from "../../lib/session";
import { Icon } from "../foundation/Icon";
import { VerifiedMark } from "../foundation/VerifiedMark";
import { StoryViewer } from "./StoryViewer";
import { groupStories, type StoryGroup } from "./storyGroups";
import { onlineOnlyPeople } from "./storyOnline";
import styles from "./StoryRail.module.css";

const RINGS = [styles.ringGold, styles.ringViolet, styles.ringCyan] as const;

type OpenGroup = {
  group: StoryGroup;
  initialId: number;
};

export function StoryRail({
  stories,
  onCreate,
  onViewed,
  title = "Historias",
  subtitle,
  action,
  align = "center",
  hideHeading = false,
  actionInline = false,
  seeAll = false,
  online = "none",
  highlights = [],
  highlightOwner = false
}: {
  stories: Story[];
  highlights?: StoryHighlight[];
  highlightOwner?: boolean;
  onCreate?: () => void;
  onViewed?: (story: Story) => void;
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  align?: "center" | "left";
  hideHeading?: boolean;
  actionInline?: boolean;
  seeAll?: boolean;
  online?: "all" | "contacts" | "none";
}) {
  const { user } = useSession();
  const viewerId = user?.id;
  const titleId = useId();
  const [openGroup, setOpenGroup] = useState<OpenGroup | null>(null);
  const [openHighlight, setOpenHighlight] = useState<StoryHighlight | null>(null);
  const groups = groupStories(stories);
  const onlineQuery = useQuery({
    queryKey: ["users", "online", "rail", online],
    queryFn: () => api.onlineUsers(16, online === "contacts" ? "contacts" : "all"),
    enabled: Boolean(viewerId && online !== "none"),
    staleTime: 30_000,
    retry: 1
  });
  const onlineOnly = online === "none"
    ? []
    : onlineOnlyPeople(stories, onlineQuery.data?.items ?? [], viewerId);
  const currentViewer = useRef(viewerId);
  const restoreAttempted = useRef(false);

  useEffect(() => {
    if (currentViewer.current === viewerId) return;
    const previous = currentViewer.current;
    currentViewer.current = viewerId;
    // null -> id es la hidratación inicial de la sesión, no un cambio de cuenta.
    if (previous !== undefined && previous !== null) {
      setOpenGroup(null);
      forgetOpenStory();
    }
  }, [viewerId]);

  useEffect(() => {
    if (restoreAttempted.current || groups.length === 0) return;
    restoreAttempted.current = true;
    const saved = readOpenStory();
    if (!saved) return;
    const group = groups.find((item) => item.author.id === saved.authorId);
    if (!group) {
      forgetOpenStory();
      return;
    }
    const story =
      group.stories.find((item) => item.id === saved.storyId) ??
      group.stories.find((item) => !item.viewed) ??
      group.stories[0];
    if (!story) {
      forgetOpenStory();
      return;
    }
    setOpenGroup({ group, initialId: story.id });
  }, [groups]);

  const open = (group: StoryGroup) => {
    const initial = group.stories.find((story) => !story.viewed) ?? group.stories[0];
    if (!initial) return;
    rememberOpenStory(group.author.id, initial.id);
    setOpenGroup({ group, initialId: initial.id });
  };

  const close = () => {
    forgetOpenStory();
    setOpenGroup(null);
  };

  return (
    <section className={`${styles.wrap} ${align === "left" ? styles.alignLeft : ""}`.trim()} aria-labelledby={titleId} data-testid="story-rail">
      {!hideHeading ? (
        <div className={styles.headingRow}>
          <div className={styles.headingCopy}>
            <h2 id={titleId} className={styles.heading}>{title}</h2>
            {subtitle ? <span className={styles.subheading}>{subtitle}</span> : null}
          </div>
          {seeAll || (action && !actionInline) ? (
            <div className={styles.headingAction}>
              {seeAll ? <Link to="/historias" className={styles.seeAll}>Ver todas <Icon name="arrow_forward" size={13} /></Link> : null}
              {action && !actionInline ? action : null}
            </div>
          ) : null}
        </div>
      ) : null}

      <div className={styles.track} aria-label="Historias, destacadas y personas en línea">
        {onCreate ? (
          <button type="button" className={styles.item} onClick={onCreate} aria-label="Crear una historia">
            <span className={`${styles.ring} ${styles.ringViewed}`.trim()}>
              <span className={styles.imageWrap}>
                <img className={styles.image} src={user ? avatarFor(user) : `${import.meta.env.BASE_URL}assets/stitch/original/44280865f52a7dc955e7.jpg`} alt="" />
              </span>
              <span className={styles.addBadge}>
                <Icon name="add" size={14} />
              </span>
            </span>
            <span className={`${styles.name} ${styles.mutedName}`.trim()}>Tu historia</span>
          </button>
        ) : null}

        {highlights.map((highlight) => {
          const first = highlight.stories[0];
          return (
            <button
              key={`highlight-${highlight.id}`}
              type="button"
              className={styles.item}
              data-testid={`story-highlight-${highlight.id}`}
              onClick={() => setOpenHighlight(highlight)}
              aria-label={`Abrir destacada ${highlight.title}`}
            >
              <span className={`${styles.ring} ${styles.ringGold}`.trim()}>
                <span className={styles.imageWrap}>
                  <img
                    className={styles.image}
                    src={highlight.cover || (first ? avatarFor(first.author) : "")}
                    alt=""
                    loading="lazy"
                  />
                </span>
                {highlight.count > 1 ? (
                  <span className={styles.countBadge} aria-hidden="true">{highlight.count}</span>
                ) : null}
              </span>
              <span className={styles.name}>
                <span className={styles.nameText}>{highlight.title}</span>
              </span>
            </button>
          );
        })}

        {highlightOwner ? (
          <Link to="/historias/archivo" className={styles.item} aria-label="Crear una historia destacada">
            <span className={`${styles.ring} ${styles.ringViewed}`.trim()}>
              <span className={styles.highlightAdd}>
                <Icon name="add" size={22} />
              </span>
            </span>
            <span className={`${styles.name} ${styles.mutedName}`.trim()}>Nueva</span>
          </Link>
        ) : null}

        {groups.map((group, index) => (
          <button
            key={group.key}
            type="button"
            className={styles.item}
            data-testid={`story-group-${group.author.id}`}
            onClick={() => open(group)}
            aria-label={`Abrir ${group.stories.length === 1 ? "la historia" : `las ${group.stories.length} historias`} de ${group.author.display_name}`}
          >
            <span className={`${styles.ring} ${group.viewed ? styles.ringViewed : RINGS[index % RINGS.length]}`.trim()}>
              <span className={styles.imageWrap}>
                <img
                  className={styles.image}
                  src={group.preview || avatarFor(group.author)}
                  alt=""
                />
              </span>
              {group.unviewed > 0 ? (
                <span className={styles.addBadge} aria-hidden="true">
                  <Icon name="local_fire_department" size={12} />
                </span>
              ) : null}
              {group.stories.length > 1 ? (
                <span className={styles.countBadge} aria-hidden="true">{group.stories.length}</span>
              ) : null}
            </span>
            <span className={`${styles.name} ${group.viewed ? styles.mutedName : ""}`.trim()}>
              <span className={styles.nameText}>{group.author.display_name}</span>
              {group.author.is_verified ? <VerifiedMark size={11} /> : null}
            </span>
          </button>
        ))}

        {onlineOnly.map((person) => (
          <Link
            key={`online-${person.id}`}
            to={`/u/${person.id}`}
            className={styles.item}
            data-testid={`story-online-${person.id}`}
            aria-label={`Abrir el perfil de ${person.display_name}, en línea`}
          >
            <span className={`${styles.ring} ${styles.ringOnline}`.trim()}>
              <span className={styles.imageWrap}>
                <img className={styles.image} src={avatarFor(person)} alt="" />
              </span>
              <span className={styles.onlineDot} title="En línea" />
            </span>
            <span className={styles.name}>
              <span className={styles.nameText}>{person.display_name}</span>
              {person.is_verified ? <VerifiedMark size={11} /> : null}
            </span>
          </Link>
        ))}

        {!groups.length && !onlineOnly.length && !highlights.length ? (
          <div className={styles.empty}>
            <span className={styles.emptyStrong}>Comparte una historia</span>
            <span className={styles.emptyText}>Sube tu mejor jugada.</span>
          </div>
        ) : null}

        {actionInline && action ? <div className={styles.trackAction}>{action}</div> : null}
      </div>

      {openGroup ? (
        <StoryViewer
          stories={openGroup.group.stories}
          initialStoryId={openGroup.initialId}
          onClose={close}
          onViewed={onViewed}
          onStoryChange={(story) => rememberOpenStory(openGroup.group.author.id, story.id)}
        />
      ) : null}

      {openHighlight ? (
        <StoryViewer
          stories={openHighlight.stories}
          initialStoryId={openHighlight.stories[0]?.id}
          onClose={() => setOpenHighlight(null)}
        />
      ) : null}
    </section>
  );
}
