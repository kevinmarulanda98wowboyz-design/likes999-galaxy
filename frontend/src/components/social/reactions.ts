export type GriidReaction = {
  key: string;
  label: string;
  tone: string;
  legacy?: boolean;
};

// Catalogo visible de GRIID, inspirado en la gramatica de reacciones sociales
// pero con ilustraciones propias en ReactionIcon. El backend conserva fire/clap
// para no romper filas historicas; se muestran si ya existen, no en el picker.
export const FACEBOOK_REACTIONS: GriidReaction[] = [
  { key: "like", label: "Me gusta", tone: "#2D8CFF" },
  { key: "love", label: "Me encanta", tone: "#F2536D" },
  { key: "care", label: "Me importa", tone: "#F7B267" },
  { key: "haha", label: "Me divierte", tone: "#F6C445" },
  { key: "wow", label: "Me asombra", tone: "#F6C445" },
  { key: "sad", label: "Me entristece", tone: "#5B9BD5" },
  { key: "angry", label: "Me enoja", tone: "#E4572E" }
];

export const LEGACY_REACTIONS: GriidReaction[] = [
  { key: "fire", label: "Increíble", tone: "#FF9A3D", legacy: true },
  { key: "clap", label: "Bravo", tone: "#8FD0FF", legacy: true }
];

export const GRIID_REACTIONS: GriidReaction[] = [...FACEBOOK_REACTIONS, ...LEGACY_REACTIONS];

export function reactionFor(key?: string): GriidReaction | undefined {
  return GRIID_REACTIONS.find((item) => item.key === key);
}
