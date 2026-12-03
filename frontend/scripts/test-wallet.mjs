import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  adRewardAvailable,
  canRedeem,
  filterLedger,
  formatCredits,
  ledgerDirection,
  ledgerLabel,
  missionCanClaim,
  missionResetLabel,
  newIdempotencyKey,
  stockLabel,
  stockState
} from "../src/features/wallet/walletMath.ts";

const row = (id, amount, reason = "ad_reward") => ({
  id,
  amount,
  reason,
  balance_after: 10,
  reference: "",
  created_at: "2026-12-01T00:00:00Z"
});

const reward = (overrides = {}) => ({
  id: 1,
  key: "test",
  name: "Prueba",
  description: "",
  cost_credits: 10,
  kind: "badge",
  payload: "",
  stock: 3,
  active: true,
  ...overrides
});

test("el saldo se formatea sin decimales y sin inventar valores", () => {
  assert.equal(formatCredits(0), "0");
  assert.equal(formatCredits(1234), "1.234");
  assert.equal(formatCredits(Number.NaN), "0");
});

test("los motivos reales del ledger tienen etiqueta legible", () => {
  assert.equal(ledgerLabel("ad_reward"), "Anuncio recompensado");
  assert.equal(ledgerLabel("mission_reward"), "Misión completada");
  assert.equal(ledgerLabel("reward_redemption"), "Canje de recompensa");
  assert.equal(ledgerLabel("free_send"), "Solicitud de likes");
  assert.equal(ledgerLabel("desconocido"), "desconocido");
});

test("los filtros separan ingresos y gastos sin alterar el orden", () => {
  const rows = [row(1, 10), row(2, -50), row(3, 5), row(4, -1)];
  assert.deepEqual(filterLedger(rows, "all").map((entry) => entry.id), [1, 2, 3, 4]);
  assert.deepEqual(filterLedger(rows, "income").map((entry) => entry.id), [1, 3]);
  assert.deepEqual(filterLedger(rows, "expense").map((entry) => entry.id), [2, 4]);
  assert.equal(ledgerDirection(0), "income");
});

test("el stock distingue ilimitado, disponible y agotado", () => {
  assert.equal(stockState(-1), "unlimited");
  assert.equal(stockState(0), "sold_out");
  assert.equal(stockState(2), "available");
  assert.equal(stockLabel(-1), "Disponible");
  assert.equal(stockLabel(0), "Agotado");
});

test("un canje exige saldo, stock y recompensa activa", () => {
  assert.equal(canRedeem(reward(), 10).ok, true);
  assert.equal(canRedeem(reward(), 9).ok, false);
  assert.match(canRedeem(reward(), 9).reason, /faltan 1/i);
  assert.equal(canRedeem(reward({ stock: 0 }), 99).ok, false);
  assert.equal(canRedeem(reward({ active: false }), 99).ok, false);
});

test("una misión solo se cobra si está completa y no cobrada", () => {
  const base = { key: "d", label: "D", detail: "", goal: 1, credits: 5, progress: 1, complete: true, claimed: false, pct: 100 };
  assert.equal(missionCanClaim(base), true);
  assert.equal(missionCanClaim({ ...base, claimed: true }), false);
  assert.equal(missionCanClaim({ ...base, complete: false }), false);
});

test("el reset de misión se expresa en horas y minutos", () => {
  assert.equal(missionResetLabel(3600), "Reinicia en 1h 0m");
  assert.equal(missionResetLabel(900), "Reinicia en 15m");
});

test("cada intento de canje recibe una clave de idempotencia distinta", () => {
  const first = newIdempotencyKey();
  const second = newIdempotencyKey();
  assert.match(first, /^wallet-/);
  assert.notEqual(first, second);
});

test("el anuncio recompensado exige un proveedor configurado", () => {
  const base = {
    claimed_today: 0,
    remaining_today: 10,
    reward_credits: 15,
    max_per_day: 10,
    min_watch_seconds: 5,
    mode: "simulated",
    provider_configured: false,
    provider_flow_ready: false,
    provider_note: "Sin proveedor"
  };
  assert.equal(adRewardAvailable(undefined), false);
  assert.equal(adRewardAvailable(base), false);
  assert.equal(adRewardAvailable({ ...base, provider_configured: true }), false);
  assert.equal(
    adRewardAvailable({ ...base, provider_configured: true, provider_flow_ready: true }),
    true
  );
});

test("la UI bloquea el anuncio simulado y no inicia tokens", () => {
  const page = readFileSync(new URL("../src/features/wallet/WalletPage.tsx", import.meta.url), "utf8");
  assert.match(page, /const adAvailable = adRewardAvailable\(ad\)/);
  assert.match(page, /if \(!adAvailable \|\| !ad/);
  assert.match(page, /disabled=\{!adAvailable \|\| !ad \|\| ad\.remaining_today <= 0\}/);
  assert.match(page, /No se emiten tokens ni se acreditan créditos/);
});

test("la moneda flotante se monta una sola vez y se oculta en superficies inmersivas", () => {
  const app = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
  const coin = readFileSync(new URL("../src/features/wallet/WalletCoin.tsx", import.meta.url), "utf8");
  assert.equal((app.match(/<WalletCoin \/>/g) || []).length, 1);
  assert.match(app, /path="wallet" element=\{<RequireAuth><WalletPage \/><\/RequireAuth>\}/);
  assert.match(app, /path="billetera" element=\{<Navigate to="\/wallet" replace \/>\}/);
  assert.match(app, /path="historial" element=\{<RequireAuth><HistoryPage \/><\/RequireAuth>\}/);
  assert.match(app, /path="recompensas" element=\{<RequireAuth><StitchFrame page="recompensas" \/><\/RequireAuth>\}/);
  assert.match(app, /path="misiones" element=\{<RequireAuth><StitchFrame page="misiones" \/><\/RequireAuth>\}/);
  assert.match(app, /path="wallet\/retiro" element=\{<Navigate to="\/wallet" replace \/>\}/);
  for (const prefix of ["/wallet", "/billetera", "/recompensas", "/misiones", "/historial", "/historias", "/explorar", "/chat"]) {
    assert.ok(coin.includes(`"${prefix}"`), `la moneda debe ocultarse en ${prefix}`);
  }
});

test("la moneda usa área segura y no abre nada automáticamente", () => {
  const css = readFileSync(new URL("../src/features/wallet/WalletCoin.module.css", import.meta.url), "utf8");
  assert.match(css, /safe-area-inset-bottom/);
  assert.match(css, /position:\s*fixed/);
  assert.doesNotMatch(css, /animation:\s*none[^}]*coinWrap/);
});

test("la moneda evita controles interactivos en móvil", () => {
  const coin = readFileSync(new URL("../src/features/wallet/WalletCoin.tsx", import.meta.url), "utf8");
  assert.match(coin, /COIN_POSITIONS/);
  assert.match(coin, /getBoundingClientRect/);
  assert.match(coin, /visibility/);
  assert.match(coin, /scroll/);
});

test("la billetera conecta las APIs reales y no usa un saldo de frontend", () => {
  const page = readFileSync(new URL("../src/features/wallet/WalletPage.tsx", import.meta.url), "utf8");
  for (const call of ["api.wallet", "api.missions", "api.rewards", "api.history", "api.claim(", "api.redeem(", "api.adStart()", "api.adClaim("]) {
    assert.ok(page.includes(call), `falta ${call}`);
  }
  assert.doesNotMatch(page, /USD/);
  assert.doesNotMatch(page, /localStorage/);
  assert.doesNotMatch(page, /row\.reference/);
  assert.match(page, /provider_configured|provider_note/);
});

test("la billetera Stitch está montada con datos reales y sin valores de ejemplo", () => {
  const app = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
  const frame = readFileSync(new URL("../src/components/StitchFrame.tsx", import.meta.url), "utf8");
  const bridge = readFileSync(new URL("../public/assets/stitch/bridge.js", import.meta.url), "utf8");
  const rewards = readFileSync(new URL("../src/stitch/recompensas.html", import.meta.url), "utf8");
  for (const route of ["misiones", "recompensas"]) {
    assert.match(app, new RegExp(`path="${route}" element=\\{<RequireAuth><StitchFrame page="${route}" \\/>\\</RequireAuth>\\}`));
  }
  assert.match(app, /path="wallet" element=\{<RequireAuth><WalletPage \/><\/RequireAuth>\}/);
  assert.match(app, /path="historial" element=\{<RequireAuth><HistoryPage \/><\/RequireAuth>\}/);
  assert.match(frame, /stitch:reward-redeem/);
  assert.match(frame, /api\.rewards\(\)/);
  assert.match(frame, /stitch:rewards/);
  assert.match(bridge, /function applyRewards/);
  assert.match(bridge, /data-reward-redeem/);
  assert.match(rewards, /id="rewards-list"/);
  assert.doesNotMatch(rewards, /14,850|12345678|bonus de primera recarga/i);
  assert.doesNotMatch(bridge, /USD|\$0\.00/);
});

test("el puente Stitch usa un canal privado y no un destino comodín", () => {
  const frame = readFileSync(new URL("../src/components/StitchFrame.tsx", import.meta.url), "utf8");
  const bridge = readFileSync(new URL("../public/assets/stitch/bridge.js", import.meta.url), "utf8");
  assert.match(frame, /isAllowedFrameEvent/);
  assert.match(frame, /stitch:channel/);
  assert.match(frame, /framePortRef/);
  assert.match(bridge, /new MessageChannel\(\)/);
  assert.match(bridge, /setupParentPort\(\)/);
  assert.doesNotMatch(frame, /postMessage\([\s\S]{0,200}?,\s*"\*"\s*\)/);
  assert.doesNotMatch(bridge, /postMessage\([\s\S]{0,200}?,\s*"\*"\s*\)/);
});

test("las fuentes Stitch resuelven desde la hoja realmente servida", () => {
  const source = readFileSync(new URL("../src/styles/stitch.css", import.meta.url), "utf8");
  const built = readFileSync(new URL("../public/assets/stitch/stitch.css", import.meta.url), "utf8");
  assert.doesNotMatch(source, /url\(\.\/stitch\/fonts\//);
  assert.match(source, /url\(\.\/fonts\/f64886609a22\.woff2\)/);
  assert.match(built, /url\(fonts\/f64886609a22\.woff2\)/);
});

test("la superficie Stitch ocupa el viewport y no deja bandas fijas", () => {
  const css = readFileSync(new URL("../src/styles/app.css", import.meta.url), "utf8");
  assert.match(css, /\.stitch-shell\s*\{[^}]*height:\s*calc\(100dvh - var\(--griid-header-height\)[^}]*\}/s);
  assert.match(css, /\.stitch-frame\s*\{[^}]*width:\s*100%;[^}]*height:\s*100%;[^}]*\}/s);
  assert.doesNotMatch(css, /\.stitch-frame\s*\{[^}]*height:\s*auto/s);
});

test("el historial muestra todos los movimientos con paginación y filtros reales", () => {
  const page = readFileSync(new URL("../src/features/wallet/HistoryPage.tsx", import.meta.url), "utf8");
  const wallet = readFileSync(new URL("../src/features/wallet/WalletPage.tsx", import.meta.url), "utf8");
  assert.match(page, /api\.historyPage\(PAGE_SIZE, nextOffset\)/);
  assert.match(page, /api\s*\n?\s*\.walletLedger\(row\.id\)/);
  assert.match(page, /label: "Ganados"/);
  assert.match(page, /label: "Gastados"/);
  assert.match(page, /Cargar más movimientos/);
  assert.match(page, /<ErrorState/);
  assert.match(page, /<EmptyState/);
  assert.match(page, /<Skeleton/);
  assert.match(page, /<GriidModal/);
  assert.match(wallet, /ledger\.slice\(0, 5\)/);
  assert.match(wallet, /to="\/historial">Ver todo el historial<\/Link>/);
});
