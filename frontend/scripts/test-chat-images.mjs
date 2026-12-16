import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");

test("el contrato de chat acepta fotos con dimensiones", () => {
  const api = read("../src/lib/api.ts");
  assert.match(api, /export type ChatImage = \{/);
  assert.match(api, /image_url\?: string/);
  assert.match(api, /image_width\?: number/);
  assert.match(api, /image_height\?: number/);
  assert.match(api, /image_url: image\?\.url \|\| ""/);
});

test("el compositor tiene botón de imagen junto al envío", () => {
  const page = read("../src/features/messages/MessagesPage.tsx");
  assert.ok(page.includes('aria-label="Enviar imagen"'));
  assert.ok(page.includes('accept="image/jpeg,image/png,image/webp,image/gif"'));
  assert.ok(page.includes("readImageSize(file)"));
  assert.ok(page.includes("api.uploadImage(file)"));
  assert.ok(page.indexOf('className={styles.imageButton}') < page.indexOf('className={styles.sendButton}'));
});

test("las fotos se renderizan como tarjeta y se abren en visor", () => {
  const page = read("../src/features/messages/MessagesPage.tsx");
  assert.ok(page.includes("function ChatImageCard"));
  assert.ok(page.includes("styles.bubbleImage"));
  assert.ok(page.includes("styles.imageViewer"));
  assert.ok(page.includes("createPortal"));
  assert.ok(page.includes("aria-label=\"Abrir foto del chat\""));
  assert.ok(page.includes("aria-label=\"Descargar foto\""));
});

test("la bandeja y las citas resumen una foto", () => {
  const page = read("../src/features/messages/MessagesPage.tsx");
  const reply = read("../src/features/messages/reply.ts");
  assert.ok(page.includes("last?.image_url"));
  assert.ok(reply.includes('return reply.body.trim() || "Foto"'));
});

test("los estilos de foto usan el sistema visual GRIID", () => {
  const css = read("../src/features/messages/MessagesPage.module.css");
  assert.match(css, /\.imageCard\s*\{/);
  assert.match(css, /\.imageViewer\s*\{/);
  assert.match(css, /\.imageButton\s*\{/);
  assert.ok(css.includes(".bubbleImage"));
});
