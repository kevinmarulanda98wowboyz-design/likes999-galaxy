import { useEffect, useRef, useState } from "react";
import { Icon } from "../../components/foundation/Icon";
import styles from "./MessagesPage.module.css";
import { formatVoiceTime } from "./voice";

const MAX_RECORDING_MS = 5 * 60 * 1000;
const MIN_RECORDING_MS = 700;

const WAVE_BARS = [
  0.32, 0.54, 0.4, 0.72, 0.48, 0.86, 0.58, 0.38, 0.64, 0.9, 0.52, 0.44,
  0.7, 0.36, 0.6, 0.82, 0.5, 0.42, 0.68, 0.56, 0.78, 0.46, 0.34, 0.62
];

function pickAudioMime(): string {
  if (typeof MediaRecorder === "undefined") return "";
  if (typeof MediaRecorder.isTypeSupported !== "function") return "";
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/mp4"
  ];
  return candidates.find((type) => MediaRecorder.isTypeSupported(type)) || "";
}

export function useVoiceRecorder({
  onSend,
  onError
}: {
  onSend: (blob: Blob, durationMs: number) => void | Promise<void>;
  onError: (message: string) => void;
}) {
  const [recording, setRecording] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const startedAtRef = useRef(0);
  const cancelledRef = useRef(false);
  const onSendRef = useRef(onSend);
  const onErrorRef = useRef(onError);

  onSendRef.current = onSend;
  onErrorRef.current = onError;

  const cleanup = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    recorderRef.current = null;
  };

  useEffect(
    () => () => {
      cancelledRef.current = true;
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") {
        recorder.onstop = null;
        recorder.stop();
      }
      cleanup();
    },
    []
  );

  const start = async () => {
    if (recording || uploading) return;
    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      onErrorRef.current("Tu navegador no permite grabar notas de voz.");
      return;
    }

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
      });
    } catch {
      onErrorRef.current("No se pudo acceder al micrófono. Revisa los permisos.");
      return;
    }

    let recorder: MediaRecorder;
    const mimeType = pickAudioMime();
    try {
      recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);
    } catch {
      stream.getTracks().forEach((track) => track.stop());
      onErrorRef.current("No se pudo iniciar la grabación en este navegador.");
      return;
    }

    streamRef.current = stream;
    recorderRef.current = recorder;
    chunksRef.current = [];
    cancelledRef.current = false;
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunksRef.current.push(event.data);
    };
    recorder.onerror = () => {
      cancelledRef.current = true;
      onErrorRef.current("La grabación se interrumpió. Intenta de nuevo.");
    };
    recorder.onstop = () => {
      const cancelled = cancelledRef.current;
      const durationMs = Math.min(
        MAX_RECORDING_MS,
        Math.max(0, performance.now() - startedAtRef.current)
      );
      const chunks = chunksRef.current;
      const type = recorder.mimeType || "audio/webm";
      cleanup();
      setRecording(false);
      setElapsedMs(0);
      if (cancelled) return;
      if (durationMs < MIN_RECORDING_MS || !chunks.length) {
        onErrorRef.current("Graba al menos un segundo para enviar la nota de voz.");
        return;
      }
      const blob = new Blob(chunks, { type });
      setUploading(true);
      void Promise.resolve(onSendRef.current(blob, Math.round(durationMs)))
        .catch(() => undefined)
        .finally(() => setUploading(false));
    };

    startedAtRef.current = performance.now();
    setElapsedMs(0);
    setRecording(true);
    recorder.start();
    timerRef.current = window.setInterval(() => {
      const elapsed = performance.now() - startedAtRef.current;
      setElapsedMs(elapsed);
      if (elapsed >= MAX_RECORDING_MS) {
        const current = recorderRef.current;
        if (current && current.state !== "inactive") current.stop();
      }
    }, 200);
  };

  const send = () => {
    const recorder = recorderRef.current;
    if (!recorder || recorder.state === "inactive") return;
    cancelledRef.current = false;
    recorder.stop();
  };

  const cancel = () => {
    cancelledRef.current = true;
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
      return;
    }
    cleanup();
    setRecording(false);
    setElapsedMs(0);
  };

  return { recording, uploading, elapsedMs, start, send, cancel };
}

export function VoiceNotePlayer({
  url,
  durationMs,
  mine = false
}: {
  url: string;
  durationMs: number;
  mine?: boolean;
}) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [currentMs, setCurrentMs] = useState(0);
  const [loadedMs, setLoadedMs] = useState(durationMs || 0);
  const [failed, setFailed] = useState(false);
  const totalMs = durationMs > 0 ? durationMs : loadedMs;
  const progress = totalMs > 0 ? Math.min(1, currentMs / totalMs) : 0;

  useEffect(() => {
    setCurrentMs(0);
    setPlaying(false);
    setFailed(false);
    setLoadedMs(durationMs || 0);
  }, [url, durationMs]);

  const toggle = async () => {
    const audio = audioRef.current;
    if (!audio || failed) return;
    if (playing) {
      audio.pause();
      return;
    }
    try {
      await audio.play();
    } catch {
      setFailed(true);
      setPlaying(false);
    }
  };

  return (
    <div className={`${styles.voiceNote} ${mine ? styles.voiceNoteMine : ""}`.trim()}>
      <button
        type="button"
        className={styles.voicePlay}
        onClick={() => void toggle()}
        aria-label={playing ? "Pausar nota de voz" : "Reproducir nota de voz"}
        disabled={failed}
      >
        <Icon name={playing ? "pause" : "play_arrow"} size={21} filled />
      </button>
      <div className={styles.voiceBody}>
        <div className={styles.voiceWave} aria-hidden="true">
          {WAVE_BARS.map((height, index) => (
            <span
              key={index}
              className={`${styles.voiceBar} ${
                index / WAVE_BARS.length <= progress ? styles.voiceBarActive : ""
              }`.trim()}
              style={{ height: `${Math.round(height * 100)}%` }}
            />
          ))}
        </div>
        <span className={styles.voiceTime}>
          {failed ? "Audio no disponible" : formatVoiceTime(currentMs > 0 ? currentMs : totalMs)}
        </span>
      </div>
      <audio
        ref={audioRef}
        src={url}
        preload="metadata"
        onLoadedMetadata={() => {
          const audio = audioRef.current;
          if (audio && durationMs <= 0 && Number.isFinite(audio.duration)) {
            setLoadedMs(Math.round(audio.duration * 1000));
          }
        }}
        onTimeUpdate={() => setCurrentMs(Math.round((audioRef.current?.currentTime || 0) * 1000))}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => {
          setPlaying(false);
          setCurrentMs(0);
        }}
        onError={() => {
          setFailed(true);
          setPlaying(false);
        }}
      />
    </div>
  );
}
