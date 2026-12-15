import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { EMOJI_GROUPS, insertEmoji } from "../src/features/messages/emoji.ts";

test("inserta el emoji en la selección y deja el cursor después", () => {
  assert.deepEqual(insertEmoji("Hola mundo", "🔥", 5, 5), { value: "Hola 🔥mundo", caret: 7 });
  assert.deepEqual(insertEmoji("Hola mundo", "🔥", 0, 4), { value: "🔥 mundo", caret: 2 });
});

test("las categorías tienen id único, etiqueta y emojis", () => {
  const ids = EMOJI_GROUPS.map((group) => group.id);
  assert.equal(new Set(ids).size, ids.length);
  for (const group of EMOJI_GROUPS) {
    assert.ok(group.label.trim());
    assert.ok(group.emojis.length > 0);
    assert.equal(new Set(group.emojis).size, group.emojis.length);
  }
});

test("el composer del chat abre el selector y lo integra con el envío", () => {
  const page = readFileSync(new URL("../src/features/messages/MessagesPage.tsx", import.meta.url), "utf8");
  const picker = readFileSync(new URL("../src/features/messages/EmojiPicker.tsx", import.meta.url), "utf8");
  assert.match(page, /<EmojiPicker/);
  assert.match(page, /insertEmoji/);
  assert.match(page, /aria-label=\{emojiOpen \? "Cerrar emojis" : "Abrir emojis"\}/);
  assert.match(picker, /role="tablist"/);
  assert.match(picker, /role="listbox"/);
});
