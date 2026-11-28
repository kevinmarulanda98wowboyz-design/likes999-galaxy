const STORAGE_KEY = "griid:reaction-sound";

export type ReactionSound = "open" | "select" | "remove";

let audioContext: AudioContext | null = null;

export function reactionSoundEnabled(): boolean {
  try {
    // Opt-out is persisted; the browser still only creates audio after a gesture.
    return window.localStorage.getItem(STORAGE_KEY) !== "0";
  } catch {
    return true;
  }
}

export function setReactionSoundEnabled(enabled: boolean): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, enabled ? "1" : "0");
  } catch {
    // Private mode can reject storage; the current session toggle still works.
  }
}

function context(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const AudioContextCtor = window.AudioContext
    ?? (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioContextCtor) return null;
  audioContext ??= new AudioContextCtor();
  return audioContext;
}

const SOUNDS: Record<ReactionSound, { from: number; to: number; duration: number; volume: number }> = {
  open: { from: 520, to: 760, duration: 0.09, volume: 0.025 },
  select: { from: 430, to: 690, duration: 0.08, volume: 0.035 },
  remove: { from: 330, to: 210, duration: 0.1, volume: 0.028 }
};

/** Unlocks audio during pointerdown so a delayed long-press sound is allowed. */
export function primeReactionAudio(): void {
  if (!reactionSoundEnabled()) return;
  const ctx = context();
  if (ctx?.state === "suspended") void ctx.resume().catch(() => {});
}

/** Plays only from a user gesture, and only when the user opted in. */
export function playReactionSound(kind: ReactionSound): void {
  if (!reactionSoundEnabled()) return;
  const ctx = context();
  if (!ctx) return;

  const play = () => {
    const sound = SOUNDS[kind];
    const now = ctx.currentTime;
    const oscillator = ctx.createOscillator();
    const gain = ctx.createGain();
    oscillator.type = "sine";
    oscillator.frequency.setValueAtTime(sound.from, now);
    oscillator.frequency.exponentialRampToValueAtTime(sound.to, now + sound.duration);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(sound.volume, now + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + sound.duration);
    oscillator.connect(gain);
    gain.connect(ctx.destination);
    oscillator.start(now);
    oscillator.stop(now + sound.duration + 0.02);
  };

  if (ctx.state === "suspended") {
    void ctx.resume().then(play).catch(() => {});
  } else {
    play();
  }
}
