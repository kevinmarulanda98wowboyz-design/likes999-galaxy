import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { formatVoiceTime } from "../src/features/messages/voice.ts";

const page = readFileSync(
  new URL("../src/features/messages/MessagesPage.tsx", import.meta.url),
  "utf8"
);
const recorder = readFileSync(
  new URL("../src/features/messages/VoiceNote.tsx", import.meta.url),
  "utf8"
);
const api = readFileSync(new URL("../src/lib/api.ts", import.meta.url), "utf8");
const css = readFileSync(
  new URL("../src/features/messages/MessagesPage.module.css", import.meta.url),
  "utf8"
);

test("la duración de una nota de voz se pinta en minutos y segundos", () => {
  assert.equal(formatVoiceTime(0), "0:00");
  assert.equal(formatVoiceTime(999), "0:01");
  assert.equal(formatVoiceTime(65_000), "1:05");
  assert.equal(formatVoiceTime(-500), "0:00");
});

test("el compositor ofrece micrófono cuando no hay texto y envía al detener", () => {
  assert.match(page, /aria-label="Grabar nota de voz"/);
  assert.match(page, /recorder\.send/);
  assert.match(page, /recorder\.cancel/);
  assert.match(page, /onVoice=\{sendVoice\}/);
  assert.match(recorder, /navigator\.mediaDevices\.getUserMedia/);
  assert.match(recorder, /new MediaRecorder/);
  assert.match(recorder, /audio\/webm/);
});

test("las notas de voz se suben y se envían en ambos chats", () => {
  assert.match(api, /uploadAudio:/);
  assert.match(api, /\/uploads\/audio/);
  assert.match(api, /sendMessage: \(\s*id: number,\s*body: string,\s*audio\?:/);
  assert.match(api, /sendSpaceMessage: \(\s*id: number,\s*body: string,\s*audio\?:/);
  assert.match(page, /api\.uploadAudio\(blob, durationMs\)/);
  assert.match(page, /api\.sendSpaceMessage\(spaceId, "", \{/);
});

test("el hilo pinta un reproductor en lugar de una burbuja vacía", () => {
  assert.match(page, /<VoiceNotePlayer/);
  assert.match(page, /message\.audio_url/);
  assert.match(recorder, /aria-label=\{playing \? "Pausar nota de voz" : "Reproducir nota de voz"\}/);
  assert.match(css, /\.voiceNote\s*\{/);
  assert.match(css, /\.voiceRecording\s*\{/);
});
