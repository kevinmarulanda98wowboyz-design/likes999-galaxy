import { useCallback, useEffect, useRef, useState } from "react";
import { STORY_AUDIO_CLIP_MS, type StoryAudio } from "./storyMusic";

export type StoryMusicState = "unavailable" | "idle" | "playing" | "paused" | "blocked" | "error";

type Options = {
  music: StoryAudio | null | undefined;
  active: boolean;
  storyId?: number;
};

const ERROR_MESSAGE = "El preview de esta pista ya no está disponible.";

/**
 * Un solo elemento de audio por visor. La pista arranca dentro del gesto del
 * usuario (o se intenta al abrir); si Chrome la bloquea se pide un toque, nunca
 * se finge que suena. El fragmento guardado manda sobre el preview completo.
 */
export function useStoryMusic({ music, active, storyId }: Options) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const endRef = useRef(0);
  const mutedRef = useRef(true);
  const activeRef = useRef(active);
  const enabledRef = useRef(true);
  const unlockedRef = useRef(false);
  const disposedRef = useRef(false);

  const [state, setState] = useState<StoryMusicState>("idle");
  const [muted, setMuted] = useState(true);
  const [error, setError] = useState("");

  const url = (music?.previewUrl || "").trim();
  const start = Math.max(0, Number(music?.startMs) || 0) / 1000;
  const end = start + STORY_AUDIO_CLIP_MS / 1000;
  endRef.current = end;
  activeRef.current = active;

  const play = useCallback(async () => {
    const audio = audioRef.current;
    if (!audio || !url) return false;
    audio.muted = mutedRef.current;
    const seekToStart = () => {
      try {
        audio.currentTime = start;
      } catch {
        // Algunos navegadores exigen metadata antes de mover currentTime.
      }
    };
    if (audio.currentTime < start || audio.currentTime >= end) {
      seekToStart();
      if (audio.readyState < 1) audio.addEventListener("loadedmetadata", seekToStart, { once: true });
    }
    try {
      await audio.play();
      if (audio.currentTime < start) seekToStart();
      unlockedRef.current = true;
      setError("");
      setState("playing");
      return true;
    } catch (reason) {
      if (disposedRef.current) return false;
      const name = reason instanceof DOMException ? reason.name : "";
      if (name === "NotAllowedError") {
        setState("blocked");
      } else {
        setState("error");
        setError(ERROR_MESSAGE);
      }
      return false;
    }
  }, [end, start, url]);

  useEffect(() => {
    const audio = new Audio();
    audio.preload = "auto";
    audio.setAttribute("playsinline", "true");
    audio.setAttribute("data-testid", "story-music-audio");
    audio.setAttribute("aria-hidden", "true");
    audio.style.display = "none";
    document.body.appendChild(audio);
    audioRef.current = audio;
    const onPlay = () => {
      if (!disposedRef.current) setState("playing");
    };
    const onPause = () => {
      if (!disposedRef.current) {
        setState((value) => (value === "error" || value === "unavailable" ? value : "paused"));
      }
    };
    const onEnded = () => {
      if (!disposedRef.current) setState("paused");
    };
    const onError = () => {
      if (disposedRef.current) return;
      setState("error");
      setError(ERROR_MESSAGE);
    };
    const onTimeUpdate = () => {
      if (audio.currentTime >= endRef.current) audio.pause();
    };
    audio.addEventListener("play", onPlay);
    audio.addEventListener("pause", onPause);
    audio.addEventListener("ended", onEnded);
    audio.addEventListener("error", onError);
    audio.addEventListener("timeupdate", onTimeUpdate);
    return () => {
      disposedRef.current = true;
      audio.pause();
      audio.removeEventListener("play", onPlay);
      audio.removeEventListener("pause", onPause);
      audio.removeEventListener("ended", onEnded);
      audio.removeEventListener("error", onError);
      audio.removeEventListener("timeupdate", onTimeUpdate);
      audio.removeAttribute("src");
      audio.load();
      audio.remove();
      audioRef.current = null;
    };
  }, []);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    if (!url) {
      setState("unavailable");
      setError("");
      return;
    }
    audio.src = url;
    audio.load();
    audio.muted = mutedRef.current;
    setState("idle");
    setError("");
    try {
      audio.currentTime = start;
    } catch {
      // El navegador permite fijar currentTime antes de metadata; si no, play lo corrige.
    }
    if (activeRef.current && enabledRef.current) void play();
  }, [play, start, storyId, url]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !url) return;
    if (!active) {
      audio.pause();
      return;
    }
    if (enabledRef.current && unlockedRef.current) void play();
  }, [active, play, url]);

  const toggle = useCallback(() => {
    const audio = audioRef.current;
    if (!audio || !url) return;
    if (!audio.paused) {
      enabledRef.current = false;
      audio.pause();
      return;
    }
    enabledRef.current = true;
    void play();
  }, [play, url]);

  const toggleMute = useCallback(() => {
    const audio = audioRef.current;
    const next = !mutedRef.current;
    mutedRef.current = next;
    if (audio) audio.muted = next;
    setMuted(next);
  }, []);

  const unmute = useCallback(() => {
    if (!mutedRef.current) return;
    mutedRef.current = false;
    const audio = audioRef.current;
    if (audio) audio.muted = false;
    setMuted(false);
    if (activeRef.current && enabledRef.current) void play();
  }, [play]);

  return {
    state,
    muted,
    error,
    available: Boolean(url),
    toggle,
    toggleMute,
    unmute
  };
}
