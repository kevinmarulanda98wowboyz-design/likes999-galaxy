export type GriidReaction = {
  key: string;
  label: string;
  tone: string;
  ink?: string;
  legacy?: boolean;
};

// Catalogo visible de GRIID, inspirado en la gramatica de reacciones sociales
// pero con ilustraciones propias en ReactionIcon. El backend conserva fire/clap
// para no romper filas historicas; se muestran si ya existen, no en el picker.
export const FACEBOOK_REACTIONS: GriidReaction[] = [
  { key: "like", label: "Me gusta", tone: "#2D8CFF", ink: "#FFFFFF" },
  { key: "love", label: "Me encanta", tone: "#F2536D", ink: "#FFFFFF" },
  { key: "care", label: "Me importa", tone: "#F7B267", ink: "#3A2500" },
  { key: "haha", label: "Me divierte", tone: "#F6C445", ink: "#3A2A00" },
  { key: "wow", label: "Me asombra", tone: "#F6C445", ink: "#3A2A00" },
  { key: "sad", label: "Me entristece", tone: "#5B9BD5", ink: "#FFFFFF" },
  { key: "angry", label: "Me enfada", tone: "#E4572E", ink: "#FFFFFF" }
];

export const LEGACY_REACTIONS: GriidReaction[] = [
  { key: "fire", label: "Increíble", tone: "#FF9A3D", legacy: true },
  { key: "clap", label: "Bravo", tone: "#8FD0FF", legacy: true }
];

export const GRIID_REACTIONS: GriidReaction[] = [...FACEBOOK_REACTIONS, ...LEGACY_REACTIONS];

export function reactionFor(key?: string): GriidReaction | undefined {
  return GRIID_REACTIONS.find((item) => item.key === key);
}
