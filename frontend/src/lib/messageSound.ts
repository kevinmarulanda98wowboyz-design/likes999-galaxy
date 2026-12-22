type MessageSound = "sent" | "failed" | "notification" | "chat";

// Pixabay Content License. "New Notification 040" and "Error 08" by Universfield.
const FILES: Record<MessageSound, string> = {
  sent: `${import.meta.env.BASE_URL}assets/sounds/message-sent.mp3`,
  failed: `${import.meta.env.BASE_URL}assets/sounds/message-failed.mp3`,
  notification: `${import.meta.env.BASE_URL}assets/sounds/message-sent.mp3`,
  chat: `${import.meta.env.BASE_URL}assets/sounds/message-chat.wav`
};

const players = new Map<MessageSound, HTMLAudioElement>();
let lastPlayedAt = 0;

export function primeMessageSound(): void {
  if (typeof window === "undefined") return;
  try {
    const audio = new Audio(FILES.sent);
    audio.volume = 0;
    void audio.play().then(() => {
      audio.pause();
      audio.currentTime = 0;
    }).catch(() => undefined);
  } catch {
    // El navegador puede bloquear audio hasta que haya una interacción previa.
  }
}

export function playMessageSound(kind: MessageSound): void {
  if (typeof window === "undefined") return;
  const now = Date.now();
  if (now - lastPlayedAt < 350) return;
  lastPlayedAt = now;
  try {
    let audio = players.get(kind);
    if (!audio) {
      audio = new Audio(FILES[kind]);
      audio.preload = "auto";
      audio.volume = kind === "notification" ? 0.55 : kind === "chat" ? 0.62 : kind === "sent" ? 0.45 : 0.4;
      players.set(kind, audio);
    }
    audio.currentTime = 0;
    void audio.play().catch(() => undefined);
  } catch {
    // El navegador puede bloquear audio hasta que haya una interacción previa.
  }
}
