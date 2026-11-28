import type { ReactionCount } from "../../lib/api";

export type ReactionView = {
  reaction: string;
  likes: number;
  breakdown: ReactionCount[];
};

export type ServerReactionState = {
  reaction?: string;
  likes?: number;
  breakdown?: ReactionCount[];
};

function safeCount(value: unknown): number {
  const count = Number(value);
  return Number.isFinite(count) ? Math.max(0, Math.trunc(count)) : 0;
}

/**
 * One reaction key can only appear once in the UI. The backend already groups
 * by kind, but this also protects against a stale/duplicated payload or a
 * future serializer regression.
 */
export function normalizeBreakdown(items: ReactionCount[] | undefined): ReactionCount[] {
  const byKey = new Map<string, ReactionCount>();
  for (const item of items ?? []) {
    const key = String(item?.key || "").trim();
    if (!key) continue;
    const count = safeCount(item.count);
    if (!count) continue;
    const previous = byKey.get(key);
    if (!previous || count > previous.count) {
      byKey.set(key, { ...item, key, count });
    }
  }
  return Array.from(byKey.values());
}

export function reactionViewFromPost(post: {
  my_reaction?: string;
  likes?: number;
  reactions?: ReactionCount[];
}): ReactionView {
  return {
    reaction: post.my_reaction || "",
    likes: safeCount(post.likes),
    breakdown: normalizeBreakdown(post.reactions)
  };
}

export function optimisticReaction(
  view: ReactionView,
  target: string,
  meta?: { label?: string; tone?: string }
): ReactionView {
  const likes = Math.max(0, view.likes + (target ? (view.reaction ? 0 : 1) : -1));
  const breakdown = normalizeBreakdown(view.breakdown).map((item) => ({ ...item }));
  if (view.reaction) {
    const current = breakdown.find((item) => item.key === view.reaction);
    if (current) {
      current.count -= 1;
      if (current.count <= 0) {
        const index = breakdown.indexOf(current);
        if (index >= 0) breakdown.splice(index, 1);
      }
    }
  }
  if (target) {
    const next = breakdown.find((item) => item.key === target);
    if (next) {
      next.count += 1;
    } else {
      breakdown.push({
        key: target,
        label: meta?.label ?? target,
        emoji: "",
        tone: meta?.tone ?? "#2D8CFF",
        count: 1
      });
    }
  }
  return { reaction: target, likes, breakdown };
}

export function applyServerReaction(view: ReactionView, server: ServerReactionState): ReactionView {
  const breakdown = normalizeBreakdown(server.breakdown ?? view.breakdown);
  return {
    reaction: server.reaction || "",
    likes: safeCount(server.likes ?? view.likes),
    breakdown
  };
}

/**
 * The action bar owns the selected reaction. The summary only needs the other
 * kinds, otherwise the same emoji/count is painted twice after the first tap.
 */
export function summaryBreakdown(view: ReactionView): ReactionCount[] {
  return view.breakdown.filter((item) => item.key !== view.reaction);
}
