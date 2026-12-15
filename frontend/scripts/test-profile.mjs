import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { HANDLE_PATTERN, handleError, normalizeHandleInput } from "../src/features/profile/handle.ts";

test("el @ acepta punto interno y guion bajo como TikTok", () => {
  assert.equal(normalizeHandleInput("@soykevinff.98_"), "soykevinff.98_");
  assert.equal(normalizeHandleInput("SoyKevin.98_"), "soykevin.98_");
  assert.equal(normalizeHandleInput("@Kevin..98_"), "kevin.98_");
  assert.equal(normalizeHandleInput("kevin."), "kevin.");
  assert.equal(handleError("soykevinff.98_"), null);
  assert.equal(handleError("@soykevinff.98_"), null);
  assert.equal(handleError("kevin_98"), null);
});

test("el @ rechaza formas que rompen la mención", () => {
  assert.match(handleError("ab"), /al menos 3/);
  assert.match(handleError("con-guion"), /letras minúsculas/);
  assert.match(handleError("kevin..ff"), /no puede repetirse/);
  assert.match(handleError(".kevin"), /inicio ni al final/);
  assert.match(handleError("kevin."), /inicio ni al final/);
});

test("el pattern del navegador coincide con la regla del backend", () => {
  const pattern = new RegExp(`^(?:${HANDLE_PATTERN})$`);
  assert.equal(pattern.test("soykevinff.98_"), true);
  assert.equal(pattern.test("kevin_98"), true);
  assert.equal(pattern.test("ab"), false);
  assert.equal(pattern.test("kevin..ff"), false);
  assert.equal(pattern.test("kevin."), false);
  assert.equal(pattern.test(".kevin"), false);
});

test("la biografía del perfil centra cada línea y respeta los saltos", () => {
  const css = readFileSync(new URL("../src/features/profile/ProfilePage.module.css", import.meta.url), "utf8");
  assert.match(css, /\.bio\s*\{[^}]*text-align:\s*center/s);
  assert.match(css, /\.bio\s*\{[^}]*white-space:\s*pre-line/s);
  assert.match(css, /\.bioMuted\s*\{[^}]*text-align:\s*center/s);
  const edit = readFileSync(new URL("../src/features/profile/EditProfilePage.tsx", import.meta.url), "utf8");
  assert.ok(edit.includes('data-testid="handle-input"'));
  assert.ok(edit.includes("soykevinff.98_"));
});
