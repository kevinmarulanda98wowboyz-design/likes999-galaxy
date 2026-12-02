import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, existsSync } from "node:fs";
import { join } from "node:path";

import { creditText, licenseBadge, playbackHint, providerLabel } from "../src/features/music/musicPolicy.ts";

const cc0 = {
  id: "1",
  title: "T",
  artists: ["A"],
  genres: [],
  moods: [],
  bpm: null,
  duration_seconds: 100,
  image_url: "",
  preview_url: "https://cdn/preview.mp3",
  preview_available: true,
  original_url: "https://cdn/original.mp3",
  original_available: true,
  is_preview_only: false,
  source: "uncommon_ear",
  allowed: true,
  credit_required: false,
  license: { id: "cc0", name: "CC0 1.0", url: "u", status: "verified" },
  credit_line: ""
};

test("una licencia comercial sin credito se etiqueta como tal", () => {
  assert.deepEqual(licenseBadge(cc0), { label: "CC0 1.0 · uso comercial", tone: "ok" });
});

test("CC BY exige credito y se muestra", () => {
  const ccBy = {
    ...cc0,
    credit_required: true,
    license: { id: "cc-by-4.0", name: "CC BY 4.0", url: "u", status: "verified" },
    credit_line: '"T" by A, CC BY 4.0'
  };
  assert.equal(licenseBadge(ccBy).tone, "credit");
  assert.equal(creditText(ccBy), '"T" by A, CC BY 4.0');
});

test("una pista sin licencia no se presenta como usable", () => {
  assert.equal(licenseBadge({ ...cc0, license: undefined }).tone, "muted");
  assert.equal(licenseBadge({ ...cc0, allowed: false }).tone, "muted");
});

test("sin credito obligatorio no se pinta linea de credito", () => {
  assert.equal(creditText(cc0), "");
  assert.equal(creditText(null), "");
});

test("el reproductor dice si es preview o el original", () => {
  assert.match(playbackHint(cc0), /previsualización/i);
  assert.match(playbackHint({ ...cc0, preview_available: false }), /no ofrece reproducción/i);
  assert.match(playbackHint({ ...cc0, original_available: false }), /Solo hay previsualización/i);
});

test("la etiqueta del proveedor no inventa una integracion", () => {
  assert.equal(providerLabel("uncommon_ear"), "Uncommon Ear");
  assert.equal(providerLabel("epidemic_sound"), "Epidemic Sound");
  assert.equal(providerLabel(""), "Biblioteca no configurada");
});

test("el bundle servido no contiene la clave del proveedor", () => {
  const dist = new URL("../dist/assets/", import.meta.url).pathname;
  if (!existsSync(dist)) return;
  const suspicious = /ue_[A-Za-z0-9]{16,}|UNCOMMON_EAR_API_KEY/;
  for (const name of readdirSync(dist)) {
    if (!name.endsWith(".js")) continue;
    const text = readFileSync(join(dist, name), "utf8");
    assert.equal(suspicious.test(text), false, `clave filtrada en ${name}`);
  }
});
