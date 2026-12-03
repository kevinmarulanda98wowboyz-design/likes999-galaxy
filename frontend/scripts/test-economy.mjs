import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { adRewardAvailable } from "../src/features/wallet/walletMath.ts";

const api = readFileSync(new URL("../src/lib/api.ts", import.meta.url), "utf8");

test("la API de likes usa rutas explícitas y no manda el dueño en el cuerpo", () => {
  assert.match(api, /\/posts\/\$\{id\}\/likes/);
  assert.match(api, /unlikePost/);
  assert.match(api, /\/me\/likes/);
  assert.doesNotMatch(api, /likePost[\s\S]{0,200}user_id/);
});

test("la API de anuncios recompensados expone sesión, estado e historial", () => {
  assert.match(api, /\/ads\/rewarded\/availability/);
  assert.match(api, /\/ads\/rewarded\/session/);
  assert.match(api, /\/ads\/rewarded\/status/);
  assert.match(api, /\/ads\/rewarded\/history/);
  assert.doesNotMatch(api, /GAM_SSV|ADSTERRA_REWARD_SECRET/);
});

test("sin proveedor y reproductor listos no se habilita el botón de anuncio", () => {
  const base = {
    claimed_today: 0,
    remaining_today: 10,
    reward_credits: 15,
    max_per_day: 10,
    min_watch_seconds: 20,
    mode: "simulated",
    provider_configured: false,
    provider_flow_ready: false,
    provider_note: "sin proveedor",
  };
  assert.equal(adRewardAvailable(base), false);
  assert.equal(adRewardAvailable({ ...base, provider_configured: true }), false);
  assert.equal(
    adRewardAvailable({ ...base, provider_configured: true, provider_flow_ready: true }),
    true
  );
});
