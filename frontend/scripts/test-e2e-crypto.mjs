import test from "node:test";
import assert from "node:assert/strict";

const store = new Map();
globalThis.window = {
  crypto: globalThis.crypto,
  btoa: globalThis.btoa,
  atob: globalThis.atob,
  localStorage: {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key)
  }
};

const { createIdentity, decryptEnvelope, encryptEnvelope, isEncrypted } = await import(
  "../src/lib/e2eCrypto.ts"
);

async function identity(deviceId) {
  const pair = await window.crypto.subtle.generateKey(
    { name: "ECDH", namedCurve: "P-256" },
    true,
    ["deriveBits"]
  );
  const publicJwk = await window.crypto.subtle.exportKey("jwk", pair.publicKey);
  return { deviceId, privateKey: pair.privateKey, publicJwk };
}

const key = (identity) => ({ device_id: identity.deviceId, public_key: JSON.stringify(identity.publicJwk) });

test("each account keeps its private key and publishes only the public half", async () => {
  const first = await createIdentity(101);
  const second = await createIdentity(102);
  assert.ok(first && second);
  assert.equal("d" in first.publicJwk, false);
  assert.equal("d" in second.publicJwk, false);
  assert.notEqual(first.deviceId, second.deviceId);
  assert.ok(store.get("griid.e2e.private.101")?.includes('"d"'));
  assert.ok(store.get("griid.e2e.private.102")?.includes('"d"'));
});

test("a direct message is readable only by the target and sender devices", async () => {
  const sender = await identity("sender-device");
  const recipient = await identity("recipient-device");
  const other = await identity("other-device");
  const encrypted = await encryptEnvelope(
    sender,
    [key(sender)],
    [key(recipient)],
    "Hola, esto es privado."
  );
  assert.equal(encrypted.encrypted, true);
  assert.equal(encrypted.body, "");
  assert.equal(isEncrypted(encrypted.body_cipher), true);
  assert.equal(await decryptEnvelope(recipient, encrypted.body_cipher), "Hola, esto es privado.");
  assert.equal(await decryptEnvelope(sender, encrypted.body_cipher), "Hola, esto es privado.");
  assert.equal(await decryptEnvelope(other, encrypted.body_cipher), "Mensaje cifrado para otro dispositivo.");
});

test("a sender with several devices wraps the key for every device", async () => {
  const phone = await identity("phone");
  const tablet = await identity("tablet");
  const recipient = await identity("recipient");
  const encrypted = await encryptEnvelope(
    phone,
    [key(phone), key(tablet)],
    [key(recipient)],
    "Multi dispositivo"
  );
  assert.equal(await decryptEnvelope(phone, encrypted.body_cipher), "Multi dispositivo");
  assert.equal(await decryptEnvelope(tablet, encrypted.body_cipher), "Multi dispositivo");
  assert.equal(await decryptEnvelope(recipient, encrypted.body_cipher), "Multi dispositivo");
});

test("a corrupted envelope never leaks plaintext", async () => {
  const sender = await identity("sender");
  const recipient = await identity("recipient");
  const encrypted = await encryptEnvelope(sender, [key(sender)], [key(recipient)], "secreto");
  const tampered = encrypted.body_cipher.slice(0, -8) + "AAAAAAAA";
  assert.equal(await decryptEnvelope(recipient, tampered), "No se pudo descifrar este mensaje.");
});

test("without a recipient key the message stays in plaintext fallback", async () => {
  const sender = await identity("sender");
  const encrypted = await encryptEnvelope(sender, [key(sender)], [], "sin clave");
  assert.equal(encrypted.encrypted, false);
  assert.equal(encrypted.body, "sin clave");
  assert.equal(encrypted.body_cipher, "");
});
