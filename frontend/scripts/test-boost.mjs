import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { boostLinkNotice } from "../src/features/boost/boostLink.ts";
import {
  boostOrderState,
  boostStateLabel,
  boostStateTone,
  capacityMeter,
  formatBoostNumber
} from "../src/features/boost/boostMath.ts";

test("el medidor refleja la capacidad real sin inventar segmentos", () => {
  assert.deepEqual(capacityMeter(4, 4), [true, true, true, true, true]);
  assert.deepEqual(capacityMeter(2, 4), [true, true, true, false, false]);
  assert.deepEqual(capacityMeter(1, 4), [true, false, false, false, false]);
  assert.deepEqual(capacityMeter(0, 4), [false, false, false, false, false]);
  assert.deepEqual(capacityMeter(0, 0), [false, false, false, false, false]);
});

test("los estados de la tarjeta siguen el orden real del pedido", () => {
  assert.equal(boostOrderState({ linked: false, available: 0, cost: 10, balance: 0 }), "no-account");
  assert.equal(boostOrderState({ linked: true, available: 0, cost: 10, balance: 0 }), "sold-out");
  assert.equal(boostOrderState({ linked: true, available: 2, cost: 10, balance: 0 }), "no-credit");
  assert.equal(boostOrderState({ linked: true, available: 2, cost: 10, balance: 10 }), "ready");
  assert.equal(boostOrderState({ linked: true, available: 2, cost: 10, balance: 10, queued: true }), "queued");
  assert.equal(boostStateLabel("queued"), "En cola");
  assert.equal(boostStateLabel("no-credit"), "Sin saldo");
  assert.equal(boostStateTone("ready"), "gold");
  assert.equal(boostStateTone("queued"), "cyan");
});

test("las cifras se formatean para lectura humana", () => {
  assert.equal(formatBoostNumber(1234), "1.234");
  assert.equal(formatBoostNumber(Number.NaN), "0");
});

test("la página muestra primero el envío y luego la tarjeta final", () => {
  const page = readFileSync(new URL("../src/features/boost/BoostPage.tsx", import.meta.url), "utf8");
  assert.ok(page.includes("setSending(target)"));
  assert.ok(page.includes("setReceipt(null)"));
  assert.ok(page.includes("<LikesSendingCard"));
  assert.ok(page.includes("data-state={state}"));
  assert.ok(page.includes("styles.boostCard"));
  assert.ok(page.includes("styles.featured"));
  assert.ok(page.includes("styles.flag"));
});

test("vincular una cuenta ya vinculada avisa en vez de decir que se vinculó", () => {
  assert.deepEqual(boostLinkNotice({ alias: "kevin-ff", uid: "123", nivel: 42, already: true }), {
    message: "La cuenta kevin-ff ya está vinculada.",
    tone: "info"
  });
  assert.deepEqual(boostLinkNotice({ alias: "kevin-ff", uid: "123", nivel: 42, replay: true }), {
    message: "La cuenta kevin-ff ya está vinculada.",
    tone: "info"
  });
  assert.deepEqual(boostLinkNotice({ alias: "kevin-ff", uid: "123", nivel: 42 }), {
    message: "Cuenta kevin-ff (UID 123, nivel 42) vinculada.",
    tone: "success"
  });
});

test("potenciar solo ofrece la vinculación SSO y el pool propio", () => {
  const page = readFileSync(new URL("../src/features/boost/BoostPage.tsx", import.meta.url), "utf8");
  const api = readFileSync(new URL("../src/lib/api.ts", import.meta.url), "utf8");
  assert.ok(!page.includes("LimiteLike"));
  assert.ok(!page.includes("providerCode"));
  assert.ok(!page.includes("providerReady"));
  assert.ok(!page.includes("Vincular invitado"));
  assert.ok(!page.includes("Importar JWT"));
  assert.ok(!api.includes("garenaPoolProviderCode"));
  assert.ok(!api.includes("garenaPoolGuest"));
  assert.ok(!api.includes("garenaPoolJwt"));
});

test("la tarjeta muestra el tamaño del pool aunque el usuario no tenga cuentas", () => {
  const page = readFileSync(new URL("../src/features/boost/BoostPage.tsx", import.meta.url), "utf8");
  const css = readFileSync(new URL("../src/features/boost/Boost.module.css", import.meta.url), "utf8");
  assert.ok(page.includes("Cuentas en el pool"));
  assert.ok(page.includes("data?.cuentas_totales"));
  assert.ok(page.includes("data?.cuentas_activas"));
  assert.ok(page.includes("scrollToLinkSection"));
  assert.ok(page.includes("ref={linkBlockRef}"));
  assert.ok(page.includes("Math.min(maxPerTarget, poolActive)"));
  assert.ok(page.includes("Vincula una cuenta en este perfil para poder enviar"));
  assert.ok(page.includes("Likes para cualquier UID"));
  assert.ok(page.includes("no tiene que ser el de tus cuentas"));
  assert.ok(!page.includes("activeAccounts < 3"));
  assert.match(css, /\.capacityStats\s*\{[^}]*repeat\(4,/s);
});

test("la tarjeta final usa solo datos que entrega la API", () => {
  const receipt = readFileSync(new URL("../src/features/boost/LikesReceiptCard.tsx", import.meta.url), "utf8");
  assert.ok(receipt.includes('data-testid="likes-sending"'));
  assert.ok(receipt.includes("likes_before"));
  assert.ok(receipt.includes("likes_after"));
  assert.ok(receipt.includes("target_uid"));
  assert.ok(receipt.includes("entregados"));
  assert.ok(receipt.includes("onClose"));
  assert.ok(receipt.includes('aria-label="Cerrar comprobante"'));
  assert.ok(!receipt.includes("PLANO"));
  assert.ok(!receipt.includes("NICK"));
  assert.ok(!receipt.includes("userName"));
});

test("el estilo de potenciar usa ónix, guilloché y un solo foil", () => {
  const css = readFileSync(new URL("../src/features/boost/Boost.module.css", import.meta.url), "utf8");
  assert.match(css, /\.boostCard\s*\{[^}]*linear-gradient\(160deg/s);
  assert.match(css, /\.boostCard::before\s*\{[^}]*repeating-linear-gradient/s);
  assert.match(css, /\.featured\s*\{[^}]*padding-box/s);
  assert.match(css, /conic-gradient\(from 210deg/s);
  assert.match(css, /mask-image:\s*radial-gradient/s);
  assert.match(css, /prefers-reduced-motion/s);
  assert.match(css, /--bst-danger:\s*#ffb4ab/s);
  assert.match(css, /\.boostCard \.warning strong\s*\{[^}]*var\(--bst-danger\)/s);
});
