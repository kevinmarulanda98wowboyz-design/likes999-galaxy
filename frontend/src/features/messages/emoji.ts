export type EmojiGroup = {
  id: string;
  label: string;
  emojis: string[];
};

export const EMOJI_GROUPS: EmojiGroup[] = [
  {
    id: "caras",
    label: "Caritas",
    emojis: [
      "😀", "😃", "😄", "😁", "😆", "😅", "😂", "🤣", "😊", "😇",
      "🙂", "😉", "😍", "🥰", "😘", "😋", "😎", "🤩", "🥳", "😏",
      "😒", "😞", "😔", "😟", "😕", "🙁", "😣", "😖", "😫", "😩",
      "🥺", "😢", "😭", "😤", "😠", "😡", "🤬", "🤯", "😳", "🥵",
      "🥶", "😱", "😨", "😰", "😥", "😓", "🤗", "🤔", "🤭", "🤫",
      "😐", "😑", "😶", "😬", "🙄", "😯", "😦", "😧", "😮", "😲",
      "🥱", "😴", "🤤", "😪", "😵", "🤐", "🥴", "🤢", "🤮", "🤧",
      "😷", "🤒", "🤕", "🤑", "🤠", "😈", "👿", "👻", "💀", "🤖"
    ]
  },
  {
    id: "gestos",
    label: "Gestos",
    emojis: [
      "👍", "👎", "👌", "✌️", "🤞", "🤟", "🤘", "🤙", "👈", "👉",
      "👆", "👇", "☝️", "✋", "🤚", "🖐️", "🖖", "👋", "🤝", "🙏",
      "💪", "🫶", "👏", "🙌", "👐", "🤲", "🫡", "🤌", "🫰", "✊",
      "👊", "🤛", "🤜", "🦾", "🖕"
    ]
  },
  {
    id: "amor",
    label: "Amor",
    emojis: [
      "❤️", "🧡", "💛", "💚", "💙", "💜", "🖤", "🤍", "🤎", "💔",
      "❣️", "💕", "💞", "💓", "💗", "💖", "💘", "💝", "💟", "💌",
      "😻", "😽", "💋", "🫂", "👩‍❤️‍👨", "👨‍❤️‍👨", "👩‍❤️‍👩"
    ]
  },
  {
    id: "juego",
    label: "Juego",
    emojis: [
      "🔥", "✨", "⚡", "💥", "🎮", "🕹️", "🏆", "🥇", "🥈", "🥉",
      "🎯", "💯", "✅", "❌", "⚠️", "👑", "💎", "🚀", "🎉", "🎊",
      "🎁", "🎵", "🎶", "📣", "💬", "🫵", "🤝", "🛡️", "⚔️", "🏁"
    ]
  }
];

export function insertEmoji(
  value: string,
  emoji: string,
  selectionStart: number,
  selectionEnd: number
): { value: string; caret: number } {
  const start = Math.max(0, Math.min(selectionStart, value.length));
  const end = Math.max(start, Math.min(selectionEnd, value.length));
  return {
    value: `${value.slice(0, start)}${emoji}${value.slice(end)}`,
    caret: start + emoji.length
  };
}
