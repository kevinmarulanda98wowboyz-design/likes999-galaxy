const PREFIX = "griid:e2e:v1:";
const PRIVATE_KEY_PREFIX = "griid.e2e.private";
const DEVICE_KEY_PREFIX = "griid.e2e.device";
const INFO = new TextEncoder().encode("griid-e2e-v1");

export type PublicJwk = JsonWebKey & { kty: "EC"; crv: "P-256"; x: string; y: string };
export type DeviceKey = { device_id: string; public_key: string };
export type Identity = { deviceId: string; privateKey: CryptoKey; publicJwk: PublicJwk };
export type EncryptedMessage = { body: string; body_cipher: string; encrypted: boolean };
type EnvelopeKey = { d: string; iv: string; k: string };
type Envelope = { v: number; spk: PublicJwk; iv: string; ct: string; keys: EnvelopeKey[] };

export function isEncrypted(value?: string | null): boolean {
  return String(value || "").startsWith(PREFIX);
}

export function cryptoAvailable(): boolean {
  return typeof window !== "undefined" && Boolean(window.crypto?.subtle);
}

function randomBytes(size: number): Uint8Array<ArrayBuffer> {
  return window.crypto.getRandomValues(new Uint8Array(new ArrayBuffer(size)));
}

function encode(value: ArrayBuffer | Uint8Array): string {
  const bytes = value instanceof Uint8Array ? value : new Uint8Array(value);
  let text = "";
  for (const byte of bytes) text += String.fromCharCode(byte);
  return window.btoa(text);
}

function decode(value: string): Uint8Array<ArrayBuffer> {
  const raw = window.atob(value);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let index = 0; index < raw.length; index += 1) bytes[index] = raw.charCodeAt(index);
  return bytes;
}

function deviceId(userId: number | null): string {
  const name = `${DEVICE_KEY_PREFIX}.${userId ?? "guest"}`;
  try {
    const saved = window.localStorage.getItem(name);
    if (saved) return saved;
    const created = window.crypto.randomUUID();
    window.localStorage.setItem(name, created);
    return created;
  } catch {
    return window.crypto.randomUUID();
  }
}

function privateKeyName(userId: number | null): string {
  return `${PRIVATE_KEY_PREFIX}.${userId ?? "guest"}`;
}

function publicJwkFromPrivate(jwk: PublicJwk): PublicJwk {
  const { d: _d, key_ops: _ops, ...rest } = jwk as JsonWebKey;
  return { ...rest, ext: true, key_ops: [] } as PublicJwk;
}

function readPrivateJwk(userId: number | null): PublicJwk | null {
  try {
    const raw = window.localStorage.getItem(privateKeyName(userId));
    if (!raw) return null;
    const value = JSON.parse(raw) as PublicJwk;
    return value?.kty === "EC" && value?.crv === "P-256" ? value : null;
  } catch {
    return null;
  }
}

export async function createIdentity(userId: number | null): Promise<Identity | null> {
  if (!cryptoAvailable()) return null;
  const saved = readPrivateJwk(userId);
  if (saved) {
    try {
      const privateKey = await window.crypto.subtle.importKey(
        "jwk",
        saved,
        { name: "ECDH", namedCurve: "P-256" },
        false,
        ["deriveBits"]
      );
      return {
        deviceId: deviceId(userId),
        privateKey,
        publicJwk: publicJwkFromPrivate(saved)
      };
    } catch {
      // Clave local corrupta: se regenera; los mensajes viejos no se podrán abrir.
    }
  }
  const pair = await window.crypto.subtle.generateKey(
    { name: "ECDH", namedCurve: "P-256" },
    true,
    ["deriveBits"]
  );
  const privateJwk = await window.crypto.subtle.exportKey("jwk", pair.privateKey);
  const publicJwk = await window.crypto.subtle.exportKey("jwk", pair.publicKey);
  try {
    window.localStorage.setItem(privateKeyName(userId), JSON.stringify(privateJwk));
  } catch {
    // Sin almacenamiento la identidad vive solo en esta pestaña.
  }
  return {
    deviceId: deviceId(userId),
    privateKey: pair.privateKey,
    publicJwk: publicJwk as PublicJwk
  };
}

async function deriveWrappingKey(privateKey: CryptoKey, publicJwk: PublicJwk): Promise<CryptoKey> {
  const publicKey = await window.crypto.subtle.importKey(
    "jwk",
    publicJwk,
    { name: "ECDH", namedCurve: "P-256" },
    false,
    []
  );
  const shared = await window.crypto.subtle.deriveBits(
    { name: "ECDH", public: publicKey },
    privateKey,
    256
  );
  const material = await window.crypto.subtle.importKey("raw", shared, "HKDF", false, ["deriveKey"]);
  return window.crypto.subtle.deriveKey(
    { name: "HKDF", hash: "SHA-256", salt: new Uint8Array(0), info: INFO },
    material,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"]
  );
}

async function messageKey(): Promise<{ key: CryptoKey; raw: Uint8Array<ArrayBuffer> }> {
  const key = await window.crypto.subtle.generateKey(
    { name: "AES-GCM", length: 256 },
    true,
    ["encrypt", "decrypt"]
  );
  const raw = new Uint8Array(await window.crypto.subtle.exportKey("raw", key));
  return { key, raw };
}

function parseDevices(devices: DeviceKey[]): Map<string, PublicJwk> {
  const targets = new Map<string, PublicJwk>();
  for (const item of devices) {
    try {
      targets.set(item.device_id, JSON.parse(item.public_key) as PublicJwk);
    } catch {
      // Una clave corrupta no debe bloquear al resto de dispositivos.
    }
  }
  return targets;
}

export async function encryptEnvelope(
  identity: Identity,
  ownDevices: DeviceKey[],
  recipientDevices: DeviceKey[],
  text: string
): Promise<EncryptedMessage> {
  if (!text) return { body: text, body_cipher: "", encrypted: false };
  if (!recipientDevices.length) return { body: text, body_cipher: "", encrypted: false };
  const targets = parseDevices([...ownDevices, ...recipientDevices]);
  if (!targets.has(identity.deviceId)) {
    targets.set(identity.deviceId, identity.publicJwk);
  }
  const { key, raw } = await messageKey();
  const iv = randomBytes(12);
  const ciphertext = await window.crypto.subtle.encrypt(
    { name: "AES-GCM", iv },
    key,
    new TextEncoder().encode(text)
  );
  const keys: EnvelopeKey[] = [];
  for (const [targetId, publicJwk] of targets) {
    try {
      const wrapping = await deriveWrappingKey(identity.privateKey, publicJwk);
      const wrapIv = randomBytes(12);
      const wrapped = await window.crypto.subtle.encrypt(
        { name: "AES-GCM", iv: wrapIv },
        wrapping,
        raw
      );
      keys.push({ d: targetId, iv: encode(wrapIv), k: encode(wrapped) });
    } catch {
      // Se omite el dispositivo cuya clave no permita derivar la envoltura.
    }
  }
  if (!keys.some((item) => item.d === identity.deviceId)) {
    return { body: text, body_cipher: "", encrypted: false };
  }
  const envelope: Envelope = {
    v: 1,
    spk: identity.publicJwk,
    iv: encode(iv),
    ct: encode(ciphertext),
    keys
  };
  return {
    body: "",
    body_cipher: PREFIX + encode(new TextEncoder().encode(JSON.stringify(envelope))),
    encrypted: true
  };
}

export async function decryptEnvelope(identity: Identity, bodyCipher: string): Promise<string> {
  if (!isEncrypted(bodyCipher)) return bodyCipher;
  try {
    const envelope = JSON.parse(
      new TextDecoder().decode(decode(bodyCipher.slice(PREFIX.length)))
    ) as Envelope;
    const entry = envelope.keys.find((item) => item.d === identity.deviceId);
    if (!entry) return "Mensaje cifrado para otro dispositivo.";
    const wrapping = await deriveWrappingKey(identity.privateKey, envelope.spk);
    const rawKey = await window.crypto.subtle.decrypt(
      { name: "AES-GCM", iv: decode(entry.iv) },
      wrapping,
      decode(entry.k)
    );
    const key = await window.crypto.subtle.importKey(
      "raw",
      rawKey,
      { name: "AES-GCM" },
      false,
      ["decrypt"]
    );
    const plain = await window.crypto.subtle.decrypt(
      { name: "AES-GCM", iv: decode(envelope.iv) },
      key,
      decode(envelope.ct)
    );
    return new TextDecoder().decode(plain);
  } catch {
    return "No se pudo descifrar este mensaje.";
  }
}
