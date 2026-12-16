import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  REPLY_SWIPE_THRESHOLD,
  clampSwipeOffset,
  replyAuthor,
  replyPreview
} from "../src/features/messages/reply.ts";

const page = readFileSync(
  new URL("../src/features/messages/MessagesPage.tsx", import.meta.url),
  "utf8"
);
const api = readFileSync(new URL("../src/lib/api.ts", import.meta.url), "utf8");
const css = readFileSync(
  new URL("../src/features/messages/MessagesPage.module.css", import.meta.url),
  "utf8"
);

test("el gesto sólo avanza a la derecha y se limita al ancho de la burbuja", () => {
  assert.equal(clampSwipeOffset(-40), 0);
  assert.equal(clampSwipeOffset(20), 20);
  assert.equal(clampSwipeOffset(500), 76);
  assert.ok(REPLY_SWIPE_THRESHOLD > 0 && REPLY_SWIPE_THRESHOLD <= 76);
});

test("la cita muestra texto o nota de voz y el autor correcto", () => {
  const text = { id: 1, body: "Hola", sender_id: 7 };
  const voice = { id: 2, body: "", audio_url: "/audio.ogg", sender_id: 8 };
  assert.equal(replyPreview(text), "Hola");
  assert.equal(replyPreview(voice), "Nota de voz");
  assert.equal(replyAuthor(text, 7, "Otro"), "Tú");
  assert.equal(replyAuthor({ ...text, sender: { display_name: "Ana" } }, 9, "Otro"), "Ana");
  assert.equal(replyAuthor(text, 9, "Otro"), "Otro");
});

test("los dos chats envían y pintan la cita", () => {
  assert.match(api, /reply_to_id: replyToId \?\? null/);
  assert.match(api, /sendMessage: \(\s*id: number,\s*body: string,\s*audio\?:/);
  assert.match(api, /sendSpaceMessage: \(\s*id: number,\s*body: string,\s*audio\?:/);
  assert.ok((page.match(/<SwipeReply/g) || []).length >= 2);
  assert.match(page, /data-message-id=\{messageId\}/);
  assert.match(page, /onPointerDown\(event\)/);
  assert.match(page, /REPLY_SWIPE_THRESHOLD/);
  assert.match(page, /message\.reply_to/);
  assert.match(page, /const canReply = !message\.pending/);
  assert.match(page, /Respondiendo a \{replyAuthorName\}/);
  assert.match(page, /api\.sendMessage\(conversationId, text, audio, reply\?\.id, image\)/);
  assert.match(page, /api\.sendSpaceMessage\(spaceId, text, undefined, pendingReply\?\.id\)/);
  assert.match(page, /api\.sendSpaceMessage\(spaceId, "", \{[\s\S]*?\}, pendingReply\?\.id\)/);
});

test("la cita tiene estilos propios y no rompe el desplazamiento vertical", () => {
  assert.match(css, /\.swipeShell\s*\{/);
  assert.match(css, /\.swipeReplyIcon\s*\{/);
  assert.match(css, /\.quoted\s*\{/);
  assert.match(css, /\.replyComposer\s*\{/);
  assert.match(css, /\.composerRow\s*\{/);
  assert.match(css, /touch-action: pan-y/);
  assert.match(css, /\.messageFlash\s*\{/);
});
