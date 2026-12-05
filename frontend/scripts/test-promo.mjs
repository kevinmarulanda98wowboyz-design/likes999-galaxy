import test from "node:test";
import assert from "node:assert/strict";

import {
  budgetBreakdown,
  campaignStatusLabel,
  canJoin,
  formatCredits,
  newIdempotencyKey,
  participationStatusLabel,
  participationTone,
  progressPercent
} from "../src/features/promo/promoMath.ts";

test("las etiquetas de estado son honestas y no inventan entregas", () => {
  assert.equal(campaignStatusLabel("active"), "Activa");
  assert.equal(participationStatusLabel("completed"), "En verificación");
  assert.equal(participationStatusLabel("verified"), "Verificada");
  // Un estado desconocido no se disfraza de verificado.
  assert.equal(participationStatusLabel("raro"), "Desconocido");
  assert.equal(participationTone("raro"), "muted");
  assert.equal(participationTone("completed"), "warn");
  assert.equal(participationTone("verified"), "ok");
  assert.equal(participationTone("rejected"), "bad");
});

test("el desglose del presupuesto cuadra con el escrow", () => {
  const money = budgetBreakdown({
    budget_credits: 100,
    reserved_credits: 75,
    spent_credits: 25,
    refunded_credits: 0
  });
  assert.equal(money.budget_credits, 100);
  assert.equal(money.reserved_credits, 75);
  assert.equal(money.spent_credits, 25);
  // Todo el presupuesto esta apartado: no queda saldo "libre" que prometer.
  assert.equal(money.available_credits, 0);
});

test("un presupuesto con reembolso parcial no se vuelve negativo", () => {
  const money = budgetBreakdown({
    budget_credits: 100,
    reserved_credits: 0,
    spent_credits: 60,
    refunded_credits: 40
  });
  assert.equal(money.available_credits, 0);
});

test("canJoin explica por que no se puede participar", () => {
  assert.deepEqual(canJoin({ status: "active", is_owner: false, has_participation: false }), {
    ok: true,
    reason: ""
  });
  assert.equal(canJoin({ status: "active", is_owner: true, has_participation: false }).ok, false);
  assert.equal(canJoin({ status: "paused", is_owner: false, has_participation: false }).ok, false);
  assert.equal(canJoin({ status: "active", is_owner: false, has_participation: true }).ok, false);
});

test("las claves de idempotencia no se repiten", () => {
  const first = newIdempotencyKey("join");
  const second = newIdempotencyKey("join");
  assert.notEqual(first, second);
  assert.match(first, /^join-/);
});

test("el progreso se acota a 0..100", () => {
  assert.equal(progressPercent(0, 0), 0);
  assert.equal(progressPercent(50, 100), 50);
  assert.equal(progressPercent(150, 100), 100);
  assert.equal(progressPercent(-10, 100), 0);
});

test("los creditos se formatean sin decimales", () => {
  assert.equal(formatCredits(1234), new Intl.NumberFormat("es-CO").format(1234));
  assert.equal(formatCredits(Number.NaN), "0");
});
