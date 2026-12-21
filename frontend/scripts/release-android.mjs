#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const bump = process.argv.includes("--bump");
const local = process.argv.includes("--local");
const versionFile = join(root, "version.properties");

function readVersion() {
  const values = Object.fromEntries(
    readFileSync(versionFile, "utf8")
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line && !line.startsWith("#"))
      .map((line) => line.split("=", 2))
  );
  return {
    versionCode: Number(values.versionCode || 1),
    versionName: String(values.versionName || "1.0.0")
  };
}

function bumpVersion(version) {
  const parts = version.versionName.split(".").map(Number);
  parts[2] = (Number.isFinite(parts[2]) ? parts[2] : 0) + 1;
  return {
    versionCode: version.versionCode + 1,
    versionName: parts.map((part) => (Number.isFinite(part) ? part : 0)).join(".")
  };
}

function run(command, args, env, cwd = root) {
  console.log(`\n$ ${command} ${args.join(" ")}`);
  execFileSync(command, args, { cwd, env, stdio: "inherit" });
}

let version = readVersion();
if (bump) {
  version = bumpVersion(version);
  writeFileSync(versionFile, `versionCode=${version.versionCode}\nversionName=${version.versionName}\n`);
  console.log(`Versión incrementada a ${version.versionName} (${version.versionCode})`);
}

const remote = local ? "" : (process.env.LIKES999_CAP_SERVER || "https://griid.online/v2");
const env = {
  ...process.env,
  JAVA_HOME: process.env.JAVA_HOME || "/opt/jdk17",
  ANDROID_HOME: process.env.ANDROID_HOME || "/opt/android-sdk",
  ANDROID_SDK_ROOT: process.env.ANDROID_SDK_ROOT || process.env.ANDROID_HOME || "/opt/android-sdk",
  LIKES999_APP_VERSION_CODE: String(version.versionCode),
  LIKES999_APP_VERSION_NAME: version.versionName,
  VITE_APP_VERSION_CODE: String(version.versionCode),
  VITE_APP_VERSION_NAME: version.versionName,
  LIKES999_BASE: remote ? "/v2/" : "/",
  LIKES999_ROUTER_BASE: remote ? "/v2" : "",
  LIKES999_CAP_SERVER: remote,
  LIKES999_LEGACY: remote ? "" : "1"
};

run("npx", ["vite", "build"], env);
run("npx", ["cap", "sync", "android"], env);

const signed = existsSync(join(root, "android", "keystore.properties"));
const variant = signed ? "release" : "debug";
run("./gradlew", [`assemble${signed ? "Release" : "Debug"}`, "--console=plain"], env, join(root, "android"));

const apk = join(
  root,
  "android",
  "app",
  "build",
  "outputs",
  "apk",
  variant,
  signed ? "app-release.apk" : "app-debug.apk"
);
if (!existsSync(apk)) throw new Error(`No se generó el APK: ${apk}`);
const releases = join(root, "releases");
const apkName = "griid-galaxy.apk";
mkdirSync(releases, { recursive: true });
const named = join(releases, `griid-${version.versionName}.apk`);
copyFileSync(apk, join(releases, "griid.apk"));
copyFileSync(apk, join(releases, apkName));
copyFileSync(apk, named);
writeFileSync(
  join(releases, "app-update.json"),
  `${JSON.stringify({
    versionCode: version.versionCode,
    versionName: version.versionName,
    url: `https://griid.online/v2/downloads/${apkName}?v=${version.versionName}`,
    notes: remote
      ? "Incluye las últimas mejoras de GRIID. La web se actualiza al abrir la app."
      : "Incluye las últimas mejoras de GRIID.",
    mandatory: false
  }, null, 2)}\n`
);
console.log(`\nAPK listo: ${named}`);
console.log(`Manifiesto: ${join(releases, "app-update.json")}`);
console.log(remote ? `Modo remoto: ${remote}` : "Modo local: assets dentro del APK");
console.log(signed ? "Firmado con el keystore de release." : "Firmado con la clave de depuración.");
