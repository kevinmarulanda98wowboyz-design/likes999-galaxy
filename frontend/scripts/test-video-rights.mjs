import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, existsSync } from "node:fs";
import { join } from "node:path";

const dist = new URL("../dist/assets/", import.meta.url).pathname;

function bundleText() {
  if (!existsSync(dist)) return "";
  return readdirSync(dist)
    .filter((name) => name.endsWith(".js"))
    .map((name) => readFileSync(join(dist, name), "utf8"))
    .join("\n");
}

test("el compositor declara derechos antes de publicar video", () => {
  const text = bundleText();
  if (!text) return;
  assert.match(text, /Declaro que tengo autorizaci[oó]n para usar este video/i);
});

test("la pagina de derechos explica que la biblioteca es opcional", () => {
  const text = bundleText();
  if (!text) return;
  assert.match(text, /biblioteca musical de\s*GRIID es opcional/i);
  assert.match(text, /no se sustituye ni se elimina tu pista original/i);
});

test("la politica no promete bloqueo automatico", () => {
  const text = bundleText();
  if (!text) return;
  assert.match(text, /No bloqueamos un video autom[aá]ticamente/i);
  assert.match(text, /reclamaci[oó]n no retira el contenido por s[ií] sola/i);
});

test("la pagina de derechos muestra el tope de video", () => {
  const text = bundleText();
  if (!text) return;
  assert.match(text, /Video propio de hasta/);
  assert.match(text, /minutos/);
});
