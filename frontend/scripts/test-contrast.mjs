import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const css = readFileSync(fileURLToPath(new URL("../src/styles/tokens/tokens.css", import.meta.url)), "utf8");
const root = css.match(/:root\s*\{([\s\S]*?)\n\}/)?.[1] ?? "";
const lightRoot = css.match(/:root\[data-theme="light"\]\s*\{([\s\S]*?)\n\}/)?.[1] ?? "";
function readTokens(block) {
  return Object.fromEntries(
    [...block.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})\b/g)].map((match) => [match[1], match[2]])
  );
}
const themes = [
  ["oscuro", readTokens(root)],
  ["claro", readTokens(lightRoot)]
];

function luminance(hex) {
  const channels = hex.slice(1).match(/.{2}/g).map((value) => parseInt(value, 16) / 255);
  const linear = channels.map((value) => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

function contrast(foreground, background) {
  const [light, dark] = [luminance(foreground), luminance(background)].sort((a, b) => b - a);
  return (light + 0.05) / (dark + 0.05);
}

const pairs = [
  ["griid-on-surface", "griid-surface"],
  ["griid-on-surface", "griid-surface-low"],
  ["griid-on-surface", "griid-surface-container"],
  ["griid-on-surface-variant", "griid-surface"],
  ["griid-on-surface-variant", "griid-surface-container"],
  ["griid-text-muted", "griid-surface"],
  ["griid-text-muted", "griid-surface-low"],
  ["griid-text-muted", "griid-surface-container"],
  ["griid-primary", "griid-surface"],
  ["griid-primary", "griid-surface-container"],
  ["griid-on-primary", "griid-primary"],
  ["griid-on-primary-container", "griid-primary-container"],
  ["griid-on-chat-bubble-out", "griid-chat-bubble-out"],
  ["griid-success", "griid-surface"],
  ["griid-warning", "griid-surface"],
  ["griid-danger", "griid-surface"],
  ["griid-danger", "griid-surface-container"]
];

let failures = 0;
for (const [themeName, tokens] of themes) {
  for (const [foreground, background] of pairs) {
    assert.ok(tokens[foreground], `Falta el token --${foreground} en tema ${themeName}`);
    assert.ok(tokens[background], `Falta el token --${background} en tema ${themeName}`);
    const ratio = contrast(tokens[foreground], tokens[background]);
    const line = `[${themeName}] ${foreground} sobre ${background}: ${ratio.toFixed(2)}:1`;
    if (ratio < 4.5) {
      failures += 1;
      console.error(`FALLA ${line}`);
    } else {
      console.log(`OK    ${line}`);
    }
  }
}

assert.equal(failures, 0, `${failures} par(es) por debajo de 4.5:1`);
console.log(`Contraste verificado en ${pairs.length * themes.length} pares (oscuro y claro).`);
