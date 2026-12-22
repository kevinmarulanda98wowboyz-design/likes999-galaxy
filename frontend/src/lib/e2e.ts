import { apiRequest } from "./api.ts";
import {
  createIdentity,
  cryptoAvailable,
  decryptEnvelope,
  encryptEnvelope,
  isEncrypted,
  type DeviceKey,
  type EncryptedMessage,
  type Identity
} from "./e2eCrypto.ts";

export type { EncryptedMessage } from "./e2eCrypto.ts";

let activeUser: number | null = null;
let identityCache: Identity | null = null;
let identityPromise: Promise<Identity | null> | null = null;
let registeredUser = 0;
let identityGeneration = 0;

export function setE2EUser(userId: number | null): void {
  if (activeUser !== userId) {
    activeUser = userId;
    registeredUser = 0;
    identityCache = null;
    identityPromise = null;
    identityGeneration += 1;
  }
}

export async function ensureE2EIdentity(): Promise<Identity | null> {
  if (!cryptoAvailable()) return null;
  if (identityCache) {
    if (activeUser && registeredUser !== activeUser) {
      await registerIdentity(identityCache);
    }
    return identityCache;
  }
  if (!identityPromise) {
    const generation = identityGeneration;
    identityPromise = createIdentity(activeUser)
      .then((identity) => {
        if (generation === identityGeneration) identityCache = identity;
        return identity;
      })
      .finally(() => {
        if (generation === identityGeneration) identityPromise = null;
      });
  }
  const identity = await identityPromise;
  if (identity) await registerIdentity(identity);
  return identity;
}

async function registerIdentity(identity: Identity): Promise<void> {
  if (!activeUser || registeredUser === activeUser) return;
  try {
    await apiRequest("/crypto/devices", {
      method: "POST",
      body: JSON.stringify({
        device_id: identity.deviceId,
        public_key: JSON.stringify(identity.publicJwk)
      })
    });
    registeredUser = activeUser;
  } catch {
    // Sin registro, este dispositivo puede descifrar lo suyo pero no enviar.
  }
}

async function fetchDevices(userId: number): Promise<DeviceKey[]> {
  const data = await apiRequest<{ items: DeviceKey[] }>(`/crypto/devices/${userId}`);
  return data.items;
}

export async function encryptDirectMessage(
  recipientId: number,
  text: string
): Promise<EncryptedMessage> {
  if (!text || !recipientId) return { body: text, body_cipher: "", encrypted: false };
  const identity = await ensureE2EIdentity();
  if (!identity || !activeUser) return { body: text, body_cipher: "", encrypted: false };
  try {
    const [recipientDevices, ownDevices] = await Promise.all([
      fetchDevices(recipientId),
      fetchDevices(activeUser)
    ]);
    return encryptEnvelope(identity, ownDevices, recipientDevices, text);
  } catch {
    return { body: text, body_cipher: "", encrypted: false };
  }
}

export async function decryptBody(bodyCipher?: string | null): Promise<string> {
  const raw = String(bodyCipher || "");
  if (!isEncrypted(raw)) return raw;
  const identity = await ensureE2EIdentity();
  if (!identity) return "Mensaje cifrado: este dispositivo no puede abrirlo.";
  return decryptEnvelope(identity, raw);
}

export async function decryptChatMessage<
  T extends { body?: string; body_cipher?: string; reply_to?: unknown }
>(message: T): Promise<T> {
  const reply = message.reply_to as { body?: string; body_cipher?: string } | null | undefined;
  if (!message.body_cipher && !reply?.body_cipher) return message;
  return {
    ...message,
    body: message.body_cipher ? await decryptBody(message.body_cipher) : message.body,
    ...(reply ? { reply_to: await decryptChatMessage(reply) } : {})
  } as T;
}

export async function decryptLastMessage<T extends { body?: string; body_cipher?: string }>(
  message: T | null | undefined
): Promise<T | null | undefined> {
  if (!message) return message;
  return decryptChatMessage(message);
}
