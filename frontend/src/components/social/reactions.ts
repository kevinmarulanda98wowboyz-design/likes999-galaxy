export type GriidReaction = {
  key: string;
  label: string;
  emoji: string;
};

// Coincide con el catálogo real de social_graph.REACTIONS del backend.
export const GRIID_REACTIONS: GriidReaction[] = [
  { key: "like", label: "Me gusta", emoji: "👍" },
  { key: "love", label: "Me encanta", emoji: "❤️" },
  { key: "fire", label: "Increíble", emoji: "🔥" },
  { key: "wow", label: "Me asombra", emoji: "😮" },
  { key: "haha", label: "Me divierte", emoji: "😂" },
  { key: "clap", label: "Bravo", emoji: "👏" }
];

export function reactionFor(key?: string): GriidReaction | undefined {
  return GRIID_REACTIONS.find((item) => item.key === key);
}
