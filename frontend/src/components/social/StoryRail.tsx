import { useEffect, useId, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { avatarFor, type Story } from "../../lib/api";
import { useSession } from "../../lib/session";
import { Icon } from "../foundation/Icon";
import { VerifiedMark } from "../foundation/VerifiedMark";
import { StoryViewer } from "./StoryViewer";
import { groupStories, type StoryGroup } from "./storyGroups";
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
  seeAll = false
}: {
  stories: Story[];
  onCreate?: () => void;
  onViewed?: (story: Story) => void;
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  align?: "center" | "left";
  hideHeading?: boolean;
  actionInline?: boolean;
  seeAll?: boolean;
}) {
  const { user } = useSession();
  const viewerId = user?.id;
  const titleId = useId();
  const [openGroup, setOpenGroup] = useState<OpenGroup | null>(null);
  const groups = groupStories(stories);

  useEffect(() => {
    setOpenGroup(null);
  }, [viewerId]);

  const open = (group: StoryGroup) => {
    const initial = group.stories.find((story) => !story.viewed) ?? group.stories[0];
    if (!initial) return;
    setOpenGroup({ group, initialId: initial.id });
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

      <div className={styles.track} aria-label="Historias activas">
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

        {!groups.length ? (
          <div className={styles.empty}>
            <span className={styles.emptyStrong}>Sé el primero en publicar</span>
            <span className={styles.emptyText}>Comparte una jugada real con la comunidad.</span>
          </div>
        ) : null}

        {actionInline && action ? <div className={styles.trackAction}>{action}</div> : null}
      </div>

      {openGroup ? (
        <StoryViewer
          stories={openGroup.group.stories}
          initialStoryId={openGroup.initialId}
          onClose={() => setOpenGroup(null)}
          onViewed={onViewed}
        />
      ) : null}
    </section>
  );
}
