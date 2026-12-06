import assert from "node:assert/strict";
import test from "node:test";

import {
  chargeLabel,
  formatCountdown,
  measuredLikes,
  newBoostKey,
  refundAmount,
  resultHeadline,
  statusBadge,
  statusLabel,
  submitBlocked,
  uidLooksValid
} from "../src/features/boost/boostMath.ts";

const baseState = {
  balance: 500,
  uid: "123456789",
  region: "BR",
  policy: { cost: 50, likes: 80, cooldown_seconds: 3600, max_per_day: 3, currency: "creditos GRIID" },
  sends_today: 0,
  cooldown_remaining: 0,
  can_send: true,
  reason: "",
  provider: {
    name: "ff-guests",
    dry_run: false,
    real_delivery: true,
    delivery_ready: true,
    delivery_reason: "",
    delivery_note: "",
    note: ""
  },
  history: []
};

const baseResult = {
  accepted: true,
  uid: "123456789",
  region: "BR",
  likes: 80,
  cost: 50,
  credits_balance: 450,
  cooldown_seconds: 3600,
  sends_today: 1,
  max_sends_per_day: 3,
  operation_id: "op-1",
  status: "simulado",
  simulated: true,
  confirmed: false,
  delivered_likes: 0,
  observed_likes: null,
  uncertain: false,
  replayed: false
};

test("countdown formats hours, minutes and seconds", () => {
  assert.equal(formatCountdown(0), "");
  assert.equal(formatCountdown(-5), "");
  assert.equal(formatCountdown(45), "45 s");
  assert.equal(formatCountdown(125), "2 min 05 s");
  assert.equal(formatCountdown(3725), "1 h 02 min");
});

test("uid must be digits", () => {
  assert.equal(uidLooksValid("123456789"), true);
  assert.equal(uidLooksValid(" 123456789 "), true);
  assert.equal(uidLooksValid("abc123"), false);
  assert.equal(uidLooksValid(""), false);
});

test("submit is blocked without a valid uid", () => {
  const blocked = submitBlocked(baseState, "");
  assert.equal(blocked.blocked, true);
  assert.match(blocked.message, /UID/);
});

test("submit is blocked while the cooldown runs and says how long", () => {
  const blocked = submitBlocked(
    { ...baseState, can_send: false, reason: "cooldown_activo", cooldown_remaining: 120 },
    "123456789"
  );
  assert.equal(blocked.blocked, true);
  assert.match(blocked.message, /2 min 00 s/);
});

test("submit is blocked without credits", () => {
  const blocked = submitBlocked(
    { ...baseState, can_send: false, reason: "creditos_insuficientes", balance: 10 },
    "123456789"
  );
  assert.equal(blocked.blocked, true);
  assert.match(blocked.message, /créditos/);
});

test("submit is allowed when the server allows it", () => {
  assert.equal(submitBlocked(baseState, "123456789").blocked, false);
});

test("a simulated send is never reported as sent", () => {
  const headline = resultHeadline(baseResult);
  assert.match(headline.title, /simulada/i);
  assert.match(headline.note, /no se envió nada/i);
  assert.doesNotMatch(headline.title, /^entrega/i);
});

test("only a confirmed result may announce a delivery", () => {
  const headline = resultHeadline({
    ...baseResult,
    simulated: false,
    confirmed: true,
    delivered_likes: 80
  });
  assert.equal(headline.title, "Entrega confirmada");
  assert.match(headline.note, /80/);
});

test("confirmed wins over the simulated flag", () => {
  const headline = resultHeadline({
    ...baseResult,
    simulated: true,
    confirmed: true,
    delivered_likes: 80
  });
  assert.equal(headline.tone, "ok");
});

test("an uncertain result is neither success nor failure", () => {
  const headline = resultHeadline({ ...baseResult, simulated: false, uncertain: true });
  assert.equal(headline.tone, "warn");
  assert.match(headline.note, /No se reembolsa/);
});

test("status labels are Spanish and unknown codes pass through", () => {
  assert.equal(statusLabel("simulado"), "Simulada");
  assert.equal(statusLabel("reembolsado"), "Reembolsada");
  assert.equal(statusLabel("raro"), "raro");
});

test("a replay charges nothing new", () => {
  assert.equal(chargeLabel({ ...baseResult, replayed: true }), "sin cargo nuevo");
  assert.equal(
    chargeLabel({ ...baseResult, replayed: true, status: "reembolsado" }),
    "reembolsado"
  );
  assert.equal(chargeLabel({ ...baseResult, cost: 50 }), "-50");
});

test("a replayed refunded request says it was refunded", () => {
  for (const status of ["reembolsado", "fallido"]) {
    const headline = resultHeadline({ ...baseResult, simulated: false, status });
    assert.equal(headline.tone, "bad");
    assert.match(headline.title, /reembolsada/i);
    assert.match(headline.note, /devolvieron/i);
  }
});

test("a rejected result is bad", () => {
  const headline = resultHeadline({ ...baseResult, simulated: false, accepted: false });
  assert.equal(headline.tone, "bad");
});

test("history marks simulated rows", () => {
  const badge = statusBadge({
    id: 1,
    uid: "*****6789",
    region: "",
    amount: 80,
    likes_added: null,
    status: "no_disponible",
    status_text: "Sin proveedor",
    tone: "dim",
    simulated: true,
    cost: 50,
    created_at: "2026-01-01 10:00"
  });
  assert.equal(badge.label, "Simulada");
});

test("the idempotency key is prefixed", () => {
  assert.match(newBoostKey(), /^boost-/);
});

test("a partial delivery is confirmed but says how many and what came back", () => {
  const headline = resultHeadline({
    ...baseResult,
    simulated: false,
    confirmed: true,
    delivered_likes: 5,
    likes: 8,
    measured_likes: 5,
    refund: { refunded: true, amount: 19, reason: "entrega_parcial" }
  });
  assert.equal(headline.tone, "warn");
  assert.match(headline.title, /parcial/i);
  assert.match(headline.note, /5 de 8/);
  assert.match(headline.note, /19/);
  assert.equal(refundAmount({ ...baseResult, refund: { refunded: true, amount: 19 } }), 19);
});

test("measured likes are only reported when the engine measured them", () => {
  assert.equal(measuredLikes(baseResult), null);
  assert.equal(measuredLikes({ ...baseResult, measured_likes: 5 }), 5);
  assert.equal(measuredLikes({ ...baseResult, observed_likes: 0 }), 0);
});

test("a refunded unconfirmed send never reads as a delivery", () => {
  const headline = resultHeadline({
    ...baseResult,
    simulated: false,
    status: "reembolsado",
    refund: { refunded: true, amount: 50 }
  });
  assert.equal(headline.tone, "bad");
  assert.doesNotMatch(headline.title, /^entrega/i);
});

// T-18: sin entrega no se invita a pagar.
test("T-18: puerta cerrada bloquea el envío con el motivo del servidor", () => {
  const closed = {
    ...baseState,
    provider: {
      ...baseState.provider,
      dry_run: true,
      real_delivery: false,
      delivery_ready: false,
      delivery_reason: "canario_rojo",
      delivery_note: "Entrega no disponible: la prueba de entrega (canario) no está en verde."
    }
  };
  const verdict = submitBlocked(closed, "123456789");
  assert.equal(verdict.blocked, true);
  assert.match(verdict.message, /canario/);
});

test("T-18: con la puerta abierta el botón no se bloquea", () => {
  const verdict = submitBlocked(baseState, "123456789");
  assert.equal(verdict.blocked, false);
});
