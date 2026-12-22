import type { RemoteConfig } from "./remoteConfig";
import { decryptChatMessage, decryptLastMessage, encryptDirectMessage } from "./e2e.ts";

export type DirectorySort = "recent" | "oldest" | "newest" | "random";

export type DirectoryPage = {
  items: User[];
  total: number;
  offset: number;
  limit: number;
  sort: DirectorySort;
  seed?: number;
};

export type User = {
  id: number;
  email?: string;
  display_name: string;
  handle?: string;
  handle_updated_at?: string | null;
  handle_next_change_at?: string | null;
  avatar: string;
  cover?: string;
  frame?: string;
  bio?: string;
  country?: string;
  play_style?: string;
  main_mode?: string;
  squad?: string;
  game_uid?: string;
  is_verified: boolean;
  is_moderator?: boolean;
  is_private?: boolean;
  is_online?: boolean;
  last_seen_at?: string | null;
  followers_count: number;
  following_count: number;
  likes_received_count: number;
  credits_balance?: number;
  muted_until?: string | null;
  mute_reason?: string;
  created_at?: string;
};

export type ReactionCount = {
  key: string;
  label: string;
  emoji: string;
  tone: string;
  count: number;
};

export type ReactionState = {
  post_id: number;
  liked: boolean;
  likes: number;
  reaction: string;
  breakdown: ReactionCount[];
};

export type CommandCategory = "adb" | "brevent" | "setedit" | "sensitivity" | "other";
export type CommandFormat = "shell" | "key_value" | "preset";
export type CommandRisk = "safe" | "advanced" | "dangerous";

export type CommandEntry = {
  id: number;
  label: string;
  text: string;
  note: string;
  position: number;
};

export type CommandInfo = {
  category: CommandCategory;
  format: CommandFormat;
  risk: CommandRisk;
  requirements: string[];
  summary: string;
  revert_text: string;
  tested_on: string;
  android_min: string;
  android_max: string;
  source_url: string;
  copy_count: number;
  entries: CommandEntry[];
};

export type Post = {
  id: number;
  user_id: number;
  body: string;
  game_uid?: string;
  region?: string;
  created_at: string;
  media_url?: string;
  media?: PostMedia[];
  kind?: "post" | "command";
  command?: CommandInfo | null;
  visibility?: "public" | "private";
  blurhash?: string;
  music?: PostMusic | null;
  clip_url?: string;
  clip_poster_url?: string;
  clip_seconds?: number;
  likes: number;
  comments_count: number;
  shares?: number;
  views?: number;
  my_reaction: string;
  reactions?: ReactionCount[];
  saved: boolean;
  author: User;
  comments_preview: Comment[];
};

export type PostMedia = {
  url: string;
  kind: string;
  position: number;
  /** Dimensiones reales si la publicacion las trae; ``null`` si se miden al cargar. */
  width?: number | null;
  height?: number | null;
  blurhash?: string;
};

export type PostMusic = {
  provider: string;
  license_name?: string;
  license_url?: string;
  credit_line?: string;
  credit_required?: boolean;
  track_id: string;
  title: string;
  artists: string;
  start_seconds: number;
  end_seconds: number;
  license_status: string;
  usage_scope: string;
};

export type MusicLicense = {
  id: string;
  name: string;
  url: string;
  status: string;
};

export type MusicTrack = {
  id: string;
  title: string;
  artists: string[];
  genres: string[];
  moods: string[];
  uses?: string[];
  category?: string;
  bpm: number | null;
  duration_seconds: number | null;
  image_url: string;
  preview_url: string;
  preview_available: boolean;
  original_url?: string;
  original_available?: boolean;
  is_preview_only: boolean;
  source: string;
  provider?: string;
  allowed?: boolean;
  rejection_reason?: string;
  credit_required?: boolean;
  license?: MusicLicense;
  terms?: { commercial: boolean | null; credit: string; share_alike: boolean | null };
  attribution?: string;
  credit_line?: string;
  source_page?: string;
  page_url?: string;
};

export type MusicFilters = {
  provider: string;
  source: "provider" | "hints";
  genre: Array<{ id: string; label: string; track_count: number | null }>;
  mood: Array<{ id: string; label: string; track_count: number | null }>;
  use: Array<{ id: string; label: string; track_count: number | null }>;
  energy: Array<{ id: string; label: string; track_count: number | null }>;
  tone: Array<{ id: string; label: string; track_count: number | null }>;
};

export type Comment = {
  id: number;
  body: string;
  created_at: string;
  likes?: number;
  liked?: boolean;
  author: User;
};

export type StoryMusic = {
  track_id: string;
  title: string;
  artists: string;
  start_seconds: number;
  end_seconds: number;
  license_status: string;
  usage_scope: string;
  preview_url?: string;
  provider?: string;
  license_id?: string;
  license_name?: string;
  license_url?: string;
  credit_required?: boolean;
  credit_line?: string;
  attribution?: string;
  page_url?: string;
};

export type StoryAudio = {
  provider: "itunes" | "deezer";
  trackId: string;
  previewUrl: string;
  startMs: number;
  title: string;
  artist: string;
  artwork: string;
  store: string;
};

export type Story = {
  id: number;
  body: string;
  media_url: string;
  poster_url?: string;
  media_kind?: "image" | "video";
  layers?: unknown[];
  audio?: StoryAudio | null;
  visibility?: string;
  views?: number;
  viewers_count?: number;
  expired?: boolean;
  highlighted?: boolean;
  can_manage?: boolean;
  reactions?: Record<string, number>;
  my_reaction?: string | null;
  music?: StoryMusic | null;
  created_at: string;
  expires_at: string;
  viewed: boolean;
  author: User;
};

export type StoryHighlight = {
  id: number;
  title: string;
  cover: string;
  stories: Story[];
  count: number;
  created_at: string;
  updated_at: string;
};

export type StoryViewerEntry = {
  user: User;
  viewed_at: string;
  follows_you: boolean;
  you_follow: boolean;
};

export type Mission = {
  key: string;
  label: string;
  detail: string;
  icon?: string;
  goal: number;
  credits: number;
  progress: number;
  complete: boolean;
  claimed: boolean;
  pct: number;
};

export type MissionCategory = {
  key: string;
  label: string;
  items: Mission[];
  done: number;
  total: number;
  reset_seconds: number;
  period: string;
};

export type MissionSnapshot = {
  categories: Record<string, MissionCategory>;
  order: string[];
};

export type Notification = {
  id: string;
  kind: string;
  title: string;
  body: string;
  link: string;
  actor?: Partial<User>;
  created_at: string;
  read: boolean;
  source: "app" | "social";
};

export type Reward = {
  id: number;
  key: string;
  name: string;
  description: string;
  cost_credits: number;
  kind: string;
  payload: string;
  stock: number;
  active: boolean;
};

export type Tournament = {
  id: number;
  slug: string;
  name: string;
  description: string;
  mode: string;
  max_participants: number;
  participants: number;
  starts_at: string | null;
  status: string;
  registered: boolean;
  created_at: string;
};

export type Ticket = {
  id: number;
  subject: string;
  category: string;
  priority: string;
  status: string;
  created_at: string;
  updated_at: string;
  author: User;
  messages?: TicketMessage[];
};

export type TicketMessage = {
  id: number;
  body: string;
  is_staff: boolean;
  author: Partial<User>;
  created_at: string;
};

export type Conversation = {
  id: number;
  other: User;
  last_message: {
    id: number;
    body: string;
    body_cipher?: string;
    audio_url?: string;
    audio_duration_ms?: number;
    image_url?: string;
    image_width?: number;
    image_height?: number;
    sender_id: number;
    created_at: string;
  } | null;
  unread: number;
  pinned?: boolean;
  archived?: boolean;
  muted?: boolean;
  updated_at: string;
};

export type MessageReply = {
  id: number;
  body: string;
  body_cipher?: string;
  audio_url?: string;
  audio_duration_ms?: number;
  image_url?: string;
  image_width?: number;
  image_height?: number;
  sender_id: number;
  sender?: Partial<User> & { display_name?: string; displayName?: string };
};

export type ChatImage = {
  url: string;
  width: number;
  height: number;
};

export type ChatMessage = {
  id: number;
  body: string;
  body_cipher?: string;
  audio_url?: string;
  audio_duration_ms?: number;
  image_url?: string;
  image_width?: number;
  image_height?: number;
  sender_id: number;
  mine: boolean;
  delivered?: boolean;
  read?: boolean;
  created_at: string;
  reply_to?: MessageReply | null;
  pending?: boolean;
  failed?: boolean;
};

export type ReferralStats = {
  code: string;
  invited: number;
  pending: number;
  activated: number;
  earned: number;
};

export type Plan = {
  code: string;
  name: string;
  price_usd: number;
  likes_per_day: number;
  published_likes?: number;
  uid_queries_per_day: number | null;
  uid_queries_label: string;
  history: string;
  support: string;
  recommended: boolean;
  tagline: string;
};


export type ResellerPlan = {
  code: string;
  name: string;
  requests_per_day: number;
  price_usd: number;
  tagline: string;
  recommended: boolean;
  current: boolean;
  checkout_enabled: boolean;
  checkout_note: string;
};

export type ResellerLicense = {
  client_id: number;
  license_id: number;
  client_name: string;
  plan_tier: string;
  status: string;
  expires_at: string;
  daily_limit: number;
  reserved_today: number;
  remaining_today: number;
  quota_day: string;
  plan: { code: string; name: string; requests_per_day: number; price_usd: number; tagline: string; recommended: boolean } | null;
  key_active: boolean;
  key_prefix: string;
  key_issued_at: string | null;
  last_used_at: string | null;
  api_status: string;
};

export type ResellerOrder = {
  id: number;
  reference: string;
  service: string;
  uid: string;
  region: string;
  created_at: string;
  amount: number;
  status: string;
  status_text: string;
  tone: string;
  confirmed: boolean;
  simulated: boolean;
  error_code: string;
  response: string;
};

export type ResellerStats = {
  generated_at: string;
  hours: Array<{ hour: number; label: string; orders: number; amount: number }>;
  daily: Array<{ date: string; orders: number; amount: number }>;
  orders_total: number;
  orders_today: number;
  quota_reserved_today: number;
  remaining_today: number;
  daily_limit: number;
  empty: boolean;
};

export type ResellerPayload = {
  license: ResellerLicense | null;
  keys: ResellerLicense[];
  plans: ResellerPlan[];
  orders: ResellerOrder[];
  stats: ResellerStats;
  payment_enabled: boolean;
  contract_note: string;
};

export type WalletPolicy = {
  currency_name: string;
  welcome_bonus_credits: number;
  ad_reward_credits: number;
  ad_max_per_day: number;
  ad_min_watch_seconds: number;
  send_cost_credits: number;
  send_likes: number;
  send_cooldown_seconds: number;
  max_sends_per_day: number;
};

export type WalletAdState = {
  claimed_today: number;
  remaining_today: number;
  reward_credits: number;
  max_per_day: number;
  min_watch_seconds: number;
  mode: "simulated" | "external" | "disabled" | string;
  provider_configured: boolean;
  provider_flow_ready?: boolean;
  provider?: string;
  provider_missing?: string[];
  provider_note: string;
};

export type RewardedAdAvailability = {
  available: boolean;
  configured: boolean;
  provider: "gam" | "adsterra" | "none" | string;
  mode: "external" | "disabled" | string;
  missing: string[];
  reward_credits: number;
  max_per_day: number;
  min_watch_seconds: number;
  ssv_callback_path: string;
  callback_path: string;
};

export type RewardedAdSession = {
  provider: string;
  token: string;
  expires_in_seconds: number;
  min_watch_seconds: number;
  reward_credits: number;
  max_per_day: number;
  ssv_callback_path: string;
  callback_path: string;
};

export type RewardedAdStatus = {
  transaction_id: string;
  provider: string;
  status: "pending" | "confirmed" | "rejected" | "duplicate" | string;
  credits: number;
};

export type RewardedAdHistoryItem = {
  provider: string;
  transaction_id: string;
  status: string;
  credits: number;
  balance_after: number;
  created_at: string | null;
};

export type WalletPayload = {
  balance: number;
  earned_total: number;
  spent_total: number;
  ledger_count: number;
  policy: WalletPolicy;
  ads: WalletAdState;
  ledger: Array<{
    id: number;
    reason: string;
    amount: number;
    balance_after: number;
    reference: string;
    created_at: string | null;
  }>;
};

export type HistoryPayload = {
  balance: number;
  page?: { limit: number; offset: number; has_more: boolean };
  requests: Array<{
    id: number;
    uid: string;
    region: string;
    amount: number;
    likes_added: number | null;
    status: string;
    status_text: string;
    tone: string;
    cost: number | null;
    created_at: string;
  }>;
  ledger: Array<{
    id: number;
    reason: string;
    amount: number;
    balance_after: number;
    reference: string;
    created_at: string | null;
  }>;
  stats: {
    posts: number;
    in_feed: number;
    likes: number;
    followers: number;
    following: number;
    credits: number;
    movements: number;
    requests: number;
  };
};

export type SpaceKind = "group" | "clan";

export type SpaceMember = {
  user: User;
  role: string;
  role_label: string;
  joined_at: string;
};

export type SpacePost = {
  id: number;
  body: string;
  media_url?: string;
  created_at: string;
  author: Partial<User> & { display_name?: string; displayName?: string; avatarUrl?: string };
};

export type SpaceMessage = {
  id: number;
  body: string;
  audio_url?: string;
  audio_duration_ms?: number;
  image_url?: string;
  image_width?: number;
  image_height?: number;
  sender_id: number;
  mine: boolean;
  created_at: string;
  reply_to?: MessageReply | null;
  sender: Partial<User> & { display_name?: string; displayName?: string; avatarUrl?: string };
};

export type SpaceApplication = {
  id: number;
  direction: "request" | "invite";
  status: string;
  message: string;
  created_at: string;
  user: User;
};

export type CommunityToolCategory =
  | "apps"
  | "comandos"
  | "sensibilidad"
  | "configuracion"
  | "mapas"
  | "otros";

export type CommunityToolAnalysisStatus = "basic_ok" | "pending" | "reported" | "blocked";

export type CommunityTool = {
  id: number;
  name: string;
  description: string;
  category: CommunityToolCategory;
  category_label: string;
  version: string;
  tags: string[];
  file_name: string;
  extension: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  downloads: number;
  rating: number;
  rating_count: number;
  report_count: number;
  analysis_status: CommunityToolAnalysisStatus;
  analysis_note: string;
  status: string;
  created_at: string;
  updated_at: string;
  author: Partial<User> & { display_name?: string; displayName?: string; avatarUrl?: string };
  is_owner: boolean;
  my_rating: number;
  my_report: boolean;
  download_url: string;
};

export type CommunityToolStorage = {
  used_bytes: number;
  global_limit_bytes: number;
  user_used_bytes: number;
  user_limit_bytes: number;
  user_files: number;
  user_max_files: number;
  user_uploads_today: number;
  daily_uploads: number;
  max_file_bytes: number;
};

export type CommunityToolList = {
  items: CommunityTool[];
  total: number;
  limit: number;
  offset: number;
  categories: Array<{ key: CommunityToolCategory; label: string }>;
  storage: CommunityToolStorage;
};

export type Space = {
  id: number;
  kind: SpaceKind;
  kind_label: string;
  slug: string;
  name: string;
  tag: string;
  description: string;
  category: string;
  visibility: "public" | "private";
  join_mode: "open" | "request" | "invite";
  invite_code?: string;
  invite_valid?: boolean;
  region: string;
  min_kd: number;
  schedule: string;
  rules: string;
  emblem: string;
  banner: string;
  member_limit: number;
  member_count: number;
  post_count: number;
  online_count: number;
  owner: Partial<User> & { display_name?: string; displayName?: string; avatarUrl?: string };
  owner_id: number;
  my_role: string;
  my_role_label: string;
  membership_status: "none" | "pending" | "invited" | "active";
  can_manage: boolean;
  can_admin: boolean;
  is_member: boolean;
  created_at: string;
  members?: SpaceMember[];
  posts?: SpacePost[];
  messages?: SpaceMessage[];
  applications?: SpaceApplication[];
};

// Canonical prefix. The backend aliases /api/v2 for backwards compatibility,
// but new frontend code must not generate legacy calls.
/**
 * La APK (Capacitor) no comparte origen con el backend: dentro del WebView
 * `location.origin` es https://localhost. Por eso, en nativo, las llamadas van
 * a la URL absoluta del backend y `CapacitorHttp` las ejecuta de forma nativa
 * (sin CORS). En web todo sigue siendo relativo a `/api/v1/v2`.
 */
export const BACKEND_ORIGIN = "https://griid.online";
export const API_BASE = "/api/v1/v2";

function isNativeApp(): boolean {
  if (typeof window === "undefined") return false;
  const capacitor = (window as unknown as { Capacitor?: { isNativePlatform?: () => boolean } }).Capacitor;
  return Boolean(capacitor?.isNativePlatform?.());
}

export const NATIVE_APP = isNativeApp();
const BASE = NATIVE_APP ? `${BACKEND_ORIGIN}${API_BASE}` : API_BASE;

const COOKIE_KEY = "griid.native.cookies";

/** Une el `Set-Cookie` de una respuesta con el tarro actual (solo nativo). */
export function mergeCookie(jar: string, setCookie: string | null): string {
  if (!setCookie) return jar;
  const pairs = new Map<string, string>();
  for (const part of jar.split(";")) {
    const [name, ...rest] = part.trim().split("=");
    if (name) pairs.set(name, rest.join("="));
  }
  for (const chunk of setCookie.split(/,(?=\s*[A-Za-z0-9_-]+=)/)) {
    const [pair] = chunk.split(";");
    const [name, ...rest] = pair.trim().split("=");
    if (name) pairs.set(name.trim(), rest.join("="));
  }
  return Array.from(pairs.entries()).map(([name, value]) => `${name}=${value}`).join("; ");
}

function readCookieJar(): string {
  try {
    return window.localStorage.getItem(COOKIE_KEY) || "";
  } catch {
    return "";
  }
}

function writeCookieJar(jar: string) {
  try {
    window.localStorage.setItem(COOKIE_KEY, jar);
  } catch {
    /* sin almacenamiento: la sesión vivirá lo que viva la pestaña */
  }
}

/** Convierte rutas de media del backend en URLs absolutas dentro de la APK. */
export function toBackendUrl(path: string): string {
  if (!NATIVE_APP || !path.startsWith("/") || path.startsWith("//")) return path;
  return `${BACKEND_ORIGIN}${path}`;
}

/** URL pública de una ruta web (nunca https://localhost dentro de la APK). */
export function publicUrl(path: string): string {
  const clean = path.startsWith("/") ? path : `/${path}`;
  if (NATIVE_APP) {
    if (clean.startsWith("/v2/")) return `${BACKEND_ORIGIN}${clean}`;
    return `${BACKEND_ORIGIN}/v2${clean}`;
  }
  return new URL(`${import.meta.env.BASE_URL.replace(/\/$/, "")}${clean}`, window.location.origin).toString();
}

/** Resuelve una ruta de media sin confundir assets locales con uploads. */
export function resolveMedia(path?: string | null): string {
  if (!path) return "";
  if (path.startsWith("/static/")) return toBackendUrl(path);
  if (path.startsWith("/v2/assets/")) {
    const base = import.meta.env?.BASE_URL || "/";
    return `${base}${path.slice("/v2/".length)}`;
  }
  return path;
}

function absolutizeMedia(value: unknown): unknown {
  if (typeof value === "string") {
    return value.startsWith("/static/") || value.startsWith("/v2/assets/") ? resolveMedia(value) : value;
  }
  if (Array.isArray(value)) return value.map(absolutizeMedia);
  if (value && typeof value === "object") {
    for (const [key, entry] of Object.entries(value as Record<string, unknown>)) {
      (value as Record<string, unknown>)[key] = absolutizeMedia(entry);
    }
  }
  return value;
}

let csrf = "";
const DEVICE_KEY = "griid:device";

function deviceFingerprint(): string {
  if (typeof window === "undefined") return "";
  try {
    const existing = window.localStorage.getItem(DEVICE_KEY);
    if (existing) return existing;
    const created = typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
    window.localStorage.setItem(DEVICE_KEY, created);
    return created;
  } catch {
    return "";
  }
}

const ERROR_MESSAGES: Record<string, string> = {
  cuenta_ya_vinculada: "Esa cuenta ya está vinculada a tu perfil.",
  cuenta_ya_en_pool: "Esa cuenta ya está en el pool.",
  alias_ocupado: "Ese nombre de cuenta ya está en uso.",
  vincula_tu_cuenta: "Primero vincula una cuenta de Garena.",
  sin_cuentas_disponibles: "No hay cuentas disponibles para ese UID hoy.",
  par_usado_hoy: "Esa cuenta ya dio like a ese UID hoy.",
  tu_cuenta_no_puede_likearse: "No puedes pedir likes para la misma cuenta que los envía.",
  creditos_insuficientes: "No tienes créditos suficientes para este pedido.",
  pool_no_disponible: "El pool no está disponible en este momento.",
  garena_like_no_disponible:
    "Garena no está entregando likes ahora mismo. No se cobraron créditos; inténtalo más tarde.",
  nivel_bajo: "La cuenta no alcanza el nivel mínimo para dar likes.",
  sso_rechazado: "Garena rechazó el enlace. Pudo caducar o ya usarse; genera uno nuevo.",
  sso_invalido: "El enlace de Garena no es válido o ya se usó. Genera uno nuevo.",
  sso_no_configurado: "La vinculación con Garena no está configurada.",
  sso_sin_uid: "Garena no devolvió el UID de la cuenta.",
  sso_missing: "El enlace no trae un código de Garena válido.",
  sso_denied:
    "Cancelaste el permiso en Garena. Vuelve a intentarlo y pulsa Aceptar para vincular la cuenta.",
  sso_error: "Garena devolvió un error al autorizar. Genera un enlace nuevo.",
  sso_expired: "El enlace de Garena caducó. Genera uno nuevo.",
  sso_consumed: "Ese enlace ya se usó. Genera uno nuevo.",
  eat_failed: "Garena no devolvió el token de juego. Reintenta.",
  eat_expired: "Garena tardó demasiado en entregar el token. Reintenta.",
  token_incomplete:
    "Garena no devolvió open_id y access_token. Genera un enlace nuevo.",
  jwt_invalid:
    "Garena emitió el JWT pero no confirmó el perfil. Genera un enlace nuevo.",
  scope_missing: "El enlace no trae permiso de juego. Genera uno nuevo.",
  platform_mismatch: "Esta cuenta ya no inicia sesión con la plataforma vinculada.",
  major_login_version: "La versión del cliente cambió. Estamos actualizando.",
  major_login_500:
    "Garena confirmó la caída del login de juego (HTTP 5xx). No es tu cuenta: intenta de nuevo más tarde.",
  sso_en_proceso: "Ese enlace se está procesando. Espera un momento.",
  url_invalida: "Pega la URL final completa de Garena (debe incluir eat= o code=).",
  alias_invalido: "El nombre de cuenta solo admite letras, números, guion y guion bajo.",
  datos_invalidos: "Revisa los datos del formulario."
};

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function setCsrf(value: string) {
  csrf = value || "";
}

export function getCsrf() {
  return csrf;
}

type NativeResponse = { status: number; headers?: Record<string, string>; data?: unknown };

type NativeHttpPlugin = {
  request: (options: {
    url: string;
    method: string;
    headers?: Record<string, string>;
    data?: string;
    responseType?: string;
  }) => Promise<NativeResponse>;
};

function nativeHttp(): NativeHttpPlugin | null {
  if (!NATIVE_APP) return null;
  const plugins = (window as unknown as { Capacitor?: { Plugins?: { CapacitorHttp?: NativeHttpPlugin } } }).Capacitor?.Plugins;
  return plugins?.CapacitorHttp ?? null;
}

function headerValue(headers: Record<string, string> | undefined, name: string): string | null {
  if (!headers) return null;
  const key = Object.keys(headers).find((entry) => entry.toLowerCase() === name.toLowerCase());
  return key ? headers[key] : null;
}

export type ApiRequestOptions = RequestInit & { skipCsrf?: boolean; root?: boolean };

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const headers = new Headers(options.headers || {});
  const method = (options.method || "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD" && !options.skipCsrf) {
    headers.set("X-CSRF-Token", csrf);
  }
  const device = deviceFingerprint();
  if (device) headers.set("X-Device-Fingerprint", device);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const plugin = nativeHttp();
  const canUseNative = Boolean(plugin) && !(options.body instanceof FormData);
  let status = 0;
  let type = "";
  let rawPayload: unknown = null;

  try {
    if (canUseNative && plugin) {
      // Petición nativa (sin CORS). El plugin devuelve las cabeceras reales, así
      // que la cookie de sesión HttpOnly se puede guardar y reenviar.
      const jar = readCookieJar();
      const dict: Record<string, string> = {};
      headers.forEach((value, key) => {
        dict[key] = value;
      });
      if (jar && !("Cookie" in dict)) dict.Cookie = jar;
      const body = typeof options.body === "string" ? options.body : undefined;
      const result = await plugin.request({
        url: options.root ? `${BACKEND_ORIGIN}${path}` : `${BASE}${path}`,
        method,
        headers: dict,
        data: body,
        responseType: "json"
      });
      status = result.status;
      type = headerValue(result.headers, "content-type") || "";
      rawPayload = result.data ?? null;
      const setCookie = headerValue(result.headers, "set-cookie");
      const next = mergeCookie(jar, setCookie);
      if (next) writeCookieJar(next);
    } else {
      const jar = readCookieJar();
      if (jar && !headers.has("Cookie")) headers.set("Cookie", jar);
      const response = await fetch(options.root ? path : `${BASE}${path}`, {
        ...options,
        headers,
        credentials: NATIVE_APP ? "omit" : "same-origin"
      });
      status = response.status;
      type = response.headers.get("content-type") || "";
      rawPayload = type.includes("application/json") ? await response.json() : null;
      const next = mergeCookie(jar, response.headers.get("set-cookie"));
      if (next) writeCookieJar(next);
    }
  } catch (reason) {
    if (reason instanceof Error && /abort|cancel/i.test(reason.name + " " + reason.message)) {
      throw reason;
    }
    throw new Error(
      "Sin conexión. Revisa tu internet y vuelve a intentarlo."
    );
  }

  const parsed = rawPayload as Record<string, { code?: string; message?: string } | string> | null;
  const payload = NATIVE_APP && parsed ? (absolutizeMedia(parsed) as typeof parsed) : parsed;
  if (status < 200 || status >= 300) {
    const body = payload as {
      detail?: { code?: string; error?: string; message?: string } | string;
      message?: string;
    } | null;
    const detail = body?.detail;
    const detailList = Array.isArray(detail)
      ? (detail as Array<{ msg?: string }>)
      : [];
    const detailCode =
      detail && !Array.isArray(detail) && typeof detail === "object"
        ? detail.code || detail.error || ""
        : "";
    const code = detailCode || "error";
    const friendly = detailCode ? ERROR_MESSAGES[detailCode] : "";
    const validation = detailList[0]?.msg || "";
    const message =
      (detail && !Array.isArray(detail) && typeof detail === "object"
        ? detail.message
        : typeof detail === "string"
          ? detail
          : "") ||
      friendly ||
      validation ||
      (detailList.length ? ERROR_MESSAGES.datos_invalidos : "") ||
      body?.message ||
      `HTTP ${status}`;
    if (status === 401 && !path.startsWith("/admin/")) {
      window.dispatchEvent(new CustomEvent("griid:unauthorized"));
    }
    throw new ApiError(status, code, message);
  }
  return payload as T;
}

export type BoostPolicy = {
  cost: number;
  likes: number;
  cooldown_seconds: number;
  max_per_day: number;
  currency: string;
};

export type BoostChainLayer = {
  capa: number;
  nombre: string;
  estado: string;
  motivo: string;
  cuota: { limite: number; usado: number | null; restante: number | null };
};

export type BoostEndpointProvenance = {
  procedencia: string;
  verificado: boolean;
  verificado_en: string;
};

export type BoostProvider = {
  name: string;
  dry_run: boolean;
  real_delivery: boolean;
  delivery_ready: boolean;
  delivery_reason: string;
  delivery_note: string;
  note: string;
  chain?: BoostChainLayer[];
  /** T-57: la prueba tecnica y el cobro son puertas distintas. */
  test_dispatch_ready?: boolean;
  test_dispatch_reason?: string;
  endpoints?: Record<string, BoostEndpointProvenance>;
  procedencia_warning?: string;
};

export type BoostHistoryRow = {
  id: number;
  uid: string;
  region: string;
  amount: number;
  likes_added: number | null;
  status: string;
  status_text: string;
  tone: string;
  simulated: boolean;
  cost: number | null;
  created_at: string;
};

export type BoostState = {
  balance: number;
  uid: string;
  region: string;
  policy: BoostPolicy;
  sends_today: number;
  cooldown_remaining: number;
  can_send: boolean;
  reason: string;
  provider: BoostProvider;
  history: BoostHistoryRow[];
};

export type PublicLikeGoogle = {
  redirigible: boolean | null;
  motivo: string;
  authorize_url: string;
};

export type PublicLikeMailer = {
  email_habilitado: boolean | null;
  autoconfirm: boolean | null;
  estado: string;
};

export type PublicLikeStatus = {
  vinculado: boolean;
  estado: "activo" | "needs_relink" | "revocado" | "sin_cuenta";
  relink_requerido: boolean;
  fallback: "operador" | "denegar" | "cola";
  fallback_operador: boolean;
  fallback_implementado: boolean;
  google?: PublicLikeGoogle;
  mailer?: PublicLikeMailer;
};

export type GarenaPoolStatus = {
  vinculado: boolean;
  uid: string;
  region: string;
  cuentas: number;
  cuentas_activas: number;
  cuentas_totales: number;
  cuentas_relink: number;
  cuentas_usuario: number;
  cuentas_usuario_activas?: number;
  cuentas_usuario_relink: number;
  capacidad: number;
  capacidad_hoy: number;
  capacidad_objetivo: number;
  limite_diario: number;
  sospechosas: number;
  cost: number;
  balance: number;
  aliases: string[];
  accounts: GarenaPoolAccount[];
};

export type GarenaPoolAccount = {
  alias: string;
  uid: string;
  nivel: number | null;
  region: string;
  status: string;
  state?: string;
  retry_at?: number | null;
  external_uid?: string;
  lock_region?: string;
  jwt_exp?: number | null;
  failures?: number;
  last_error?: string;
};

export type GarenaPoolPreflight = {
  verdict: string;
  uid?: string;
  account_id?: string;
  region?: string;
  platform?: string;
  main_active_platform?: string;
  scope?: string[];
  major_login?: string;
  detail?: string;
  guardado?: string;
};

export type GarenaPoolOrder = {
  ok: boolean;
  order_id: number;
  estado: string;
  objetivo: number;
  target_uid?: string;
  region?: string;
  disponibles: number;
  cost: number;
  balance: number;
  cuentas: number;
  capacidad: number;
  capacidad_objetivo: number;
};

export type GarenaPoolOrderStatus = {
  ok: boolean;
  order_id: number;
  estado: string;
  objetivo: number;
  entregados: number;
  target_uid: string;
  region: string;
  cost: number;
  reembolsado: number;
  net_cost: number;
  creado: number;
  likes_before: number | null;
  likes_after: number | null;
  remaining_seconds: number;
};

export type BoostResult = {
  accepted: boolean;
  uid: string;
  region: string;
  likes: number;
  cost: number;
  credits_balance: number;
  cooldown_seconds: number;
  sends_today: number;
  max_sends_per_day: number;
  operation_id: string;
  status: string;
  simulated: boolean;
  confirmed: boolean;
  delivered_likes: number;
  observed_likes: number | null;
  measured_likes?: number | null;
  refund?: { refunded: boolean; amount: number; reason?: string } | null;
  uncertain: boolean;
  replayed: boolean;
};

export type BoostSendPayload = { result: BoostResult; state: BoostState };

function json(body: unknown, method = "POST"): RequestInit {
  return { method, body: JSON.stringify(body) };
}

export const api = {
  appConfig: () => apiRequest<RemoteConfig>("/app-config"),
  session: () => apiRequest<{ authenticated: boolean; user: User | null; csrf: string; unread?: number; unread_messages?: number }>("/session"),
  presence: () => apiRequest<{ ok: boolean; online: boolean; window_seconds: number }>("/presence"),
  accountOptions: () => apiRequest<{ avatars: Array<{key:string;label:string}>; frames: Array<{key:string;label:string;art?:string;requires_verified?:boolean;selectable?:boolean}>; covers: Array<{key:string;label:string}>; countries: Array<{key:string;label:string}>; play_styles: Array<{key:string;label:string}>; main_modes: Array<{key:string;label:string}> }>("/account/options"),
  updateAccount: (body: Record<string, unknown>) => apiRequest<{ user: User }>("/account", json(body, "PATCH")),
  changePassword: (body: { current_password: string; new_password: string }) => apiRequest<{ ok: boolean }>("/account/password", json(body)),
  register: (body: Record<string, unknown>) => apiRequest<{ user: User; csrf: string; bonus: number }>("/auth/register", json(body)),
  referrals: () => apiRequest<ReferralStats & { ok: boolean }>("/referrals"),
  login: (body: { email: string; password: string }) => apiRequest<{ user: User; csrf: string }>("/auth/login", json(body)),
  requestPasswordReset: (email: string) => apiRequest<{ ok: boolean; message: string; expires_in: number; resend_after: number }>("/auth/password-reset/request", json({ email })),
  verifyPasswordReset: (body: { email: string; code: string }) => apiRequest<{ ok: boolean; token: string; expires_in: number }>("/auth/password-reset/verify", json(body)),
  confirmPasswordReset: (body: { token: string; new_password: string }) => apiRequest<{ ok: boolean }>("/auth/password-reset/confirm", json(body)),
  logout: () => apiRequest<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  home: () => apiRequest<{ viewer: User | null; feed: Post[]; stories: Story[]; wallet: { balance: number; followers: number; following: number } | null; missions: MissionSnapshot | null; notifications: Notification[] }>("/home"),
  feed: (limit = 30, scope: "all" | "official" | "videos" | "following" = "all") => apiRequest<{ items: Post[]; scope?: string }>(`/feed?limit=${limit}&scope=${scope}`),
  getPost: (id: number) => apiRequest<{ post: Post }>(`/posts/${id}`),
  musicStatus: () =>
    apiRequest<{
      configured: boolean;
      provider: string;
      preview_playback: string;
      genres_hint: string[];
      license_policy: {
        commercial_only: boolean;
        allow_share_alike: boolean;
        verified_only: boolean;
        allowed_licenses: string[];
        credit_required: string[];
      };
      rate_limit: { per_minute: number; per_day: number } | null;
    }>("/music/status"),
  musicSearch: (
    q: string,
    genre = "",
    limit = 20,
    extra: { mood?: string; energy?: string; tone?: string; use?: string; cursor?: string } = {}
  ) => {
    const params = new URLSearchParams({ q, genre, limit: String(limit) });
    for (const [name, value] of Object.entries(extra)) {
      if (value) params.set(name, value);
    }
    return apiRequest<{
      query: string;
      provider: string;
      tracks: MusicTrack[];
      cursor: string;
      more: boolean;
      total: number | null;
      filtered_out: number;
      preview_playback: boolean;
    }>(`/music/search?${params.toString()}`);
  },
  musicFilters: () => apiRequest<MusicFilters>("/music/filters"),
  musicTrack: (id: string) =>
    apiRequest<{ track: MusicTrack }>(`/music/tracks/${encodeURIComponent(id)}`),
  musicSimilar: (id: string, limit = 20, cursor = "") =>
    apiRequest<{ tracks: MusicTrack[]; cursor: string; more: boolean; filtered_out: number }>(
      `/music/tracks/${encodeURIComponent(id)}/similar?limit=${limit}&cursor=${encodeURIComponent(cursor)}`
    ),
  musicGenres: () => apiRequest<{ genres: Array<{ id: string; name: string; image_url: string }> }>("/music/genres"),
  copyrightPolicy: () =>
    apiRequest<{
      statement: string;
      statement_version: string;
      max_clip_seconds: number;
      library_optional: boolean;
      original_audio_preserved: boolean;
      automatic_blocking: boolean;
      claims_actions: string[];
      notes: string[];
    }>("/copyright/policy"),
  fileCopyrightClaim: (body: {
    target_type: "post" | "story";
    target_id: number;
    claimant_name: string;
    claimant_contact: string;
    reason: string;
    good_faith: boolean;
  }) => apiRequest<{ ok: boolean; claim: { id: number; status: string } }>("/copyright/claims", json(body)),
  post: (body: Record<string, unknown>) => apiRequest<{ post: Post }>("/posts", json(body)),
  createCommand: (body: Record<string, unknown>) => apiRequest<{ ok: boolean; post: Post }>("/commands", json(body)),
  copyCommand: (id: number) => apiRequest<{ ok: boolean; copy_count: number }>(`/commands/${id}/copy`, { method: "POST" }),
  deletePost: (id: number) => apiRequest<{ ok: boolean }>(`/posts/${id}`, { method: "DELETE" }),
  react: (id: number, kind: string) => apiRequest<{ ok: boolean; state: ReactionState }>(`/posts/${id}/reaction`, json({ kind })),
  likePost: (id: number, kind = "like") => apiRequest<{ ok: boolean; state: ReactionState }>(`/posts/${id}/likes`, json({ kind })),
  unlikePost: (id: number) => apiRequest<{ ok: boolean; state: ReactionState }>(`/posts/${id}/likes`, { method: "DELETE" }),
  likeStatus: (id: number) => apiRequest<{ post_id: number; likes: number; liked: boolean; reaction: string; breakdown: Array<{ key: string; count: number }> }>(`/posts/${id}/likes`),
  likedPosts: () => apiRequest<{ items: Array<Record<string, unknown>> }>("/me/likes"),
  savePost: (id: number) => apiRequest<{ state: unknown }>(`/posts/${id}/save`, { method: "POST" }),
  sharePost: (id: number) => apiRequest<{ ok: boolean }>(`/posts/${id}/share`, { method: "POST" }),
  viewPost: (id: number) => apiRequest<{ views: number; counted: boolean }>(`/posts/${id}/view`, { method: "POST" }),
  viewPhoto: (id: number, index: number) =>
    apiRequest<{ views: number; counted: boolean; post_views: number }>(
      `/posts/${id}/photo-view?index=${Math.max(0, Math.trunc(index))}`,
      { method: "POST" }
    ),
  comments: (id: number) => apiRequest<{ items: Comment[] }>(`/posts/${id}/comments`),
  comment: (id: number, body: string) => apiRequest<{ comment: number }>(`/posts/${id}/comments`, json({ body })),
  deleteComment: (id: number) => apiRequest<{ ok: boolean }>(`/comments/${id}`, { method: "DELETE" }),
  likeComment: (id: number) =>
    apiRequest<{ ok: boolean; state: { comment_id: number; liked: boolean; likes: number } }>(
      `/comments/${id}/like`,
      { method: "POST" }
    ),
  stories: () => apiRequest<{ items: Story[] }>("/stories"),
  storyArchive: () => apiRequest<{ items: Story[] }>("/stories/archive"),
  storyHighlights: (userId: number) =>
    apiRequest<{ items: StoryHighlight[] }>(`/stories/highlights?user_id=${userId}`),
  createStoryHighlight: (title: string, storyIds: number[]) =>
    apiRequest<{ ok: boolean; highlight: StoryHighlight }>(
      "/stories/highlights",
      json({ title, story_ids: storyIds })
    ),
  updateStoryHighlight: (id: number, body: { title?: string; story_ids?: number[] }) =>
    apiRequest<{ ok: boolean; highlight: StoryHighlight }>(
      `/stories/highlights/${id}`,
      json(body, "PATCH")
    ),
  deleteStoryHighlight: (id: number) =>
    apiRequest<{ ok: boolean }>(`/stories/highlights/${id}`, { method: "DELETE" }),
  storyViewers: (id: number) =>
    apiRequest<{ items: StoryViewerEntry[]; total: number; views: number }>(
      `/stories/${id}/viewers`
    ),
  createStory: (body: {
    body: string;
    media_url?: string;
    poster_url?: string;
    media_kind?: "image" | "video";
    layers?: unknown[];
    audio?: StoryAudio | null;
    visibility?: "public" | "followers" | "private";
    rights_declared?: boolean;
    music?: {
      track_id: string;
      title?: string;
      artists?: string;
      start_seconds: number;
      end_seconds: number;
    } | null;
  }) => apiRequest<{ story: Story }>("/stories", json(body)),
  uploadStoryMedia: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiRequest<{ media_key: string; media_kind: "image" | "video" }>("/uploads/story-media", {
      method: "POST",
      body: form
    });
  },
  uploadImage: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiRequest<{ url: string }>("/uploads/image", { method: "POST", body: form });
  },
  uploadStoryImage: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiRequest<{ media_key: string }>("/uploads/story-image", {
      method: "POST",
      body: form
    });
  },
  uploadVideo: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiRequest<{ url: string }>("/uploads/video", { method: "POST", body: form });
  },
  uploadAudio: (file: Blob, durationMs: number) => {
    const type = file.type || "audio/webm";
    const extension = type.includes("ogg")
      ? "ogg"
      : type.includes("mp4") || type.includes("aac")
        ? "m4a"
        : type.includes("wav")
          ? "wav"
          : "webm";
    const form = new FormData();
    form.append("file", file, `nota-de-voz.${extension}`);
    form.append("duration_ms", String(Math.max(0, Math.round(durationMs))));
    return apiRequest<{ ok: boolean; url: string; duration_ms: number }>("/uploads/audio", {
      method: "POST",
      body: form
    });
  },
  viewStory: (id: number) => apiRequest<{ ok: boolean; views?: number }>(`/stories/${id}/view`, { method: "POST" }),
  reactStory: (id: number, kind = "heart") =>
    apiRequest<{ ok: boolean; reactions: Record<string, number>; my_reaction: string | null }>(
      `/stories/${id}/reaction`,
      json({ kind })
    ),
  unreactStory: (id: number) =>
    apiRequest<{ ok: boolean; reactions: Record<string, number>; my_reaction: string | null }>(
      `/stories/${id}/reaction`,
      { method: "DELETE" }
    ),
  deleteStory: (id: number) => apiRequest<{ ok: boolean }>(`/stories/${id}`, { method: "DELETE" }),
  profile: (id: number) => apiRequest<{ profile: User; is_owner: boolean; is_following: boolean; restricted: boolean; posts: Post[]; commands: Post[]; stories: Story[]; highlights: StoryHighlight[]; stats: Record<string, number>; activity: Record<string, number> }>(`/profiles/${id}`),
  profileCommands: (id: number, category = "", limit = 30) => apiRequest<{ items: Post[]; restricted?: boolean }>(`/profiles/${id}/commands?category=${encodeURIComponent(category)}&limit=${limit}`),
  commands: (category = "", limit = 30) => apiRequest<{ items: Post[]; category: string }>(`/commands?category=${encodeURIComponent(category)}&limit=${limit}`),
  follow: (id: number) => apiRequest<{ following: boolean }>(`/profiles/${id}/follow`, { method: "POST" }),
  unfollow: (id: number) => apiRequest<{ following: boolean }>(`/profiles/${id}/follow`, { method: "DELETE" }),
  followingIds: () => apiRequest<{ items: number[] }>("/me/following/ids"),
  followers: (id: number) => apiRequest<{ items: Array<Partial<User>> }>(`/profiles/${id}/followers`),
  following: (id: number) => apiRequest<{ items: Array<Partial<User>> }>(`/profiles/${id}/following`),
  leaderboard: (metric: string) => apiRequest<{ metric: string; items: Array<{ user: User; score: number; followers: number; likes: number; activity: Record<string, number> }> }>(`/leaderboard?metric=${metric}`),
  directory: (
    q = "",
    verified = false,
    options: { sort?: DirectorySort; seed?: number; limit?: number; offset?: number } = {}
  ) => {
    const params = new URLSearchParams({ q, verified: String(verified) });
    if (options.sort) params.set("sort", options.sort);
    if (options.seed !== undefined) params.set("seed", String(options.seed));
    if (options.limit !== undefined) params.set("limit", String(options.limit));
    if (options.offset !== undefined) params.set("offset", String(options.offset));
    return apiRequest<DirectoryPage>(`/directory?${params.toString()}`);
  },
  onlineUsers: (limit = 20, scope: "all" | "contacts" = "all") =>
    apiRequest<{ items: User[] }>(`/directory/online?limit=${limit}&scope=${scope}`),
  search: (q: string) => apiRequest<{ users: User[]; posts: Post[]; rewards: Reward[] }>(`/search?q=${encodeURIComponent(q)}`),
  notifications: () => apiRequest<{ items: Notification[]; unread: number }>("/notifications"),
  seen: () => apiRequest<{ ok: boolean }>("/notifications/seen", { method: "POST" }),
  pushKey: () =>
    apiRequest<{
      enabled: boolean;
      public_key: string;
      fcm_enabled?: boolean;
      fcm_client_enabled?: boolean;
    }>("/push/public-key"),
  pushSubscribe: (body: { endpoint: string; p256dh: string; auth: string }) =>
    apiRequest<{ ok: boolean }>("/push/subscribe", json(body)),
  pushUnsubscribe: (body: { endpoint: string }) =>
    apiRequest<{ ok: boolean }>("/push/unsubscribe", json(body)),
  pushDevice: (body: { token: string; platform?: string; app_version?: string }) =>
    apiRequest<{ ok: boolean }>("/push/device", json(body)),
  pushDeviceRemove: (body: { token: string }) =>
    apiRequest<{ ok: boolean }>("/push/device/remove", json(body)),
  missions: () => apiRequest<{ snapshot: MissionSnapshot; balance: number }>("/missions"),
  claim: (key: string) => apiRequest<{ credits: number; balance: number }>(`/missions/${key}/claim`, { method: "POST" }),
  wallet: () => apiRequest<WalletPayload>("/wallet"),
  boostState: () => apiRequest<BoostState>("/likes/boost"),
  boostSend: (body: { uid: string; idempotency_key: string }) =>
    apiRequest<BoostSendPayload>("/likes/boost", json(body)),
  publicLikeStatus: () =>
    apiRequest<PublicLikeStatus>("/api/v1/public/like/status", { root: true }),
  publicLikeLink: (body: { email: string; password: string }) =>
    apiRequest<{ ok: boolean; vinculado: boolean; provider: string }>(
      "/api/v1/public/like/link",
      { ...json(body), root: true }
    ),
  publicLikeLinkRefresh: (refresh_token: string) =>
    apiRequest<{ ok: boolean; vinculado: boolean; provider: string; rotado: boolean }>(
      "/api/v1/public/like/link/refresh",
      { ...json({ refresh_token }), root: true }
    ),
  publicLikeLinkGoogle: (id_token: string) =>
    apiRequest<{ ok: boolean; vinculado: boolean; provider: string }>(
      "/api/v1/public/like/link/google",
      { ...json({ id_token }), root: true }
    ),
  garenaPoolStatus: () =>
    apiRequest<GarenaPoolStatus>("/api/v1/public/like/pool/status", { root: true }),
  garenaPoolPreflight: (url: string) =>
    apiRequest<GarenaPoolPreflight>("/api/v1/public/like/link/preflight", {
      ...json({ url }),
      root: true,
    }),
  garenaPoolLink: (url: string, alias = "", redirect = "") =>
    apiRequest<{
      ok: boolean;
      vinculado: boolean;
      uid: string;
      region: string;
      alias: string;
      nivel: number | null;
      already?: boolean;
      replay?: boolean;
    }>(
      "/api/v1/public/like/link/sso",
      {
        ...json({
          url,
          ...(alias ? { alias } : {}),
          ...(redirect ? { redirect } : {})
        }),
        root: true
      }
    ),
  garenaPoolDelete: (alias: string) =>
    apiRequest<{ ok: boolean; alias: string }>(
      `/api/v1/public/like/pool/accounts/${encodeURIComponent(alias)}`,
      { method: "DELETE", root: true }
    ),
  garenaPoolOrder: (body: { uid: string }) =>
    apiRequest<GarenaPoolOrder>(
      "/api/v1/public/like/pool/order",
      { ...json(body), root: true }
    ),
  garenaPoolOrderStatus: (orderId: number) =>
    apiRequest<GarenaPoolOrderStatus>(
      `/api/v1/public/like/pool/orders/${orderId}`,
      { root: true }
    ),
  rewardedAdAvailability: () => apiRequest<RewardedAdAvailability>("/ads/rewarded/availability"),
  rewardedAdSession: () => apiRequest<RewardedAdSession>("/ads/rewarded/session", json({ csrf_token: getCsrf() })),
  rewardedAdStatus: (transactionId: string, provider?: string) => {
    const query = new URLSearchParams({ transaction_id: transactionId });
    if (provider) query.set("provider", provider);
    return apiRequest<RewardedAdStatus>(`/ads/rewarded/status?${query.toString()}`);
  },
  rewardedAdHistory: () => apiRequest<{ items: RewardedAdHistoryItem[] }>("/ads/rewarded/history"),
  adStart: () => apiRequest<{ ok: boolean; token: string }>("/cuenta/anuncio/iniciar", { ...json({ csrf_token: getCsrf() }), root: true }),
  adClaim: (token: string) => apiRequest<{ ok: boolean; credits: number; balance: number }>("/cuenta/anuncio/cobrar", { ...json({ csrf_token: getCsrf(), token }), root: true }),
  plans: () => apiRequest<{ items: Plan[]; checkout_enabled: boolean; payment_mode: string; provider_authorized: boolean }>("/plans"),
  checkout: (code: string) => apiRequest<{ url: string }>(`/plans/${code}/checkout`, { method: "POST" }),
  reseller: () => apiRequest<ResellerPayload>("/reseller"),
  resellerOrders: (q = "", status = "") => {
    const query = new URLSearchParams();
    if (q) query.set("q", q);
    if (status) query.set("status", status);
    return apiRequest<{ items: ResellerOrder[] }>(`/reseller/orders${query.toString() ? `?${query.toString()}` : ""}`);
  },
  resellerStats: () => apiRequest<ResellerStats>("/reseller/stats"),
  createResellerKey: (name: string) => apiRequest<{ ok: boolean; api_key: string; rotated: boolean; license: ResellerLicense }>("/reseller/keys", json({ name })),
  revokeResellerKey: (id: number) => apiRequest<{ ok: boolean; license: ResellerLicense }>(`/reseller/keys/${id}/revoke`, { method: "POST" }),
  history: () => apiRequest<HistoryPayload>("/history"),
  historyPage: (limit = 50, offset = 0) => apiRequest<HistoryPayload>(`/history?limit=${limit}&offset=${offset}`),
  walletLedger: (id: number) => apiRequest<{ id: number; reason: string; amount: number; balance_after: number; reference: string; created_at: string | null }>(`/wallet/ledger/${id}`),
  rewards: () => apiRequest<{ items: Reward[]; redemptions: Array<{ id: number; item_id: number; cost_credits: number; status: string; created_at: string }>; balance: number | null }>("/rewards"),
  redeem: (id: number, key: string) => apiRequest<{ balance: number; item?: Reward; redemption_id?: number; already_processed?: boolean }>(`/rewards/${id}/redeem`, json({ idempotency_key: key })),
  spaces: (params: { kind?: string; q?: string; category?: string } = {}) => {
    const query = new URLSearchParams();
    if (params.kind) query.set("kind", params.kind);
    if (params.q) query.set("q", params.q);
    if (params.category) query.set("category", params.category);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest<{ items: Space[] }>(`/spaces${suffix}`);
  },
  space: (id: number, inviteCode = "") => {
    const suffix = inviteCode ? `?invite=${encodeURIComponent(inviteCode)}` : "";
    return apiRequest<{ space: Space }>(`/spaces/${id}${suffix}`);
  },
  createSpace: (body: Record<string, unknown>) => apiRequest<{ space: Space }>("/spaces", json(body)),
  updateSpace: (id: number, body: Record<string, unknown>) => apiRequest<{ space: Space }>(`/spaces/${id}`, json(body, "PATCH")),
  deleteSpace: (id: number) => apiRequest<{ ok: boolean }>(`/spaces/${id}`, { method: "DELETE" }),
  joinSpace: (id: number, inviteCode = "") => apiRequest<{ status: string; space: Space }>(`/spaces/${id}/join`, json({ invite_code: inviteCode })),
  spaceInviteLink: (id: number, rotate = false) => apiRequest<{ invite_code: string; space_id: number; kind: SpaceKind }>(`/spaces/${id}/invite${rotate ? "?rotate=true" : ""}`, { method: "POST" }),
  leaveSpace: (id: number) => apiRequest<{ status: string; space: Space }>(`/spaces/${id}/leave`, { method: "POST" }),
  spaceMembers: (id: number) => apiRequest<{ items: SpaceMember[] }>(`/spaces/${id}/members`),
  spaceApplications: (id: number) => apiRequest<{ items: SpaceApplication[] }>(`/spaces/${id}/applications`),
  requestSpaceAccess: (id: number, message = "") => apiRequest<{ application: SpaceApplication; already_pending?: boolean }>(`/spaces/${id}/applications`, json({ direction: "request", message })),
  inviteToSpace: (id: number, userId: number, message = "") => apiRequest<{ application: SpaceApplication; already_pending?: boolean }>(`/spaces/${id}/applications`, json({ direction: "invite", user_id: userId, message })),
  resolveSpaceApplication: (id: number, applicationId: number, status: "accepted" | "rejected", role = "") => apiRequest<{ application: SpaceApplication; space: Space }>(`/spaces/${id}/applications/${applicationId}/resolve`, json({ status, role })),
  spacePosts: (id: number) => apiRequest<{ items: SpacePost[] }>(`/spaces/${id}/posts`),
  createSpacePost: (id: number, body: string, mediaUrl = "") => apiRequest<{ post: SpacePost }>(`/spaces/${id}/posts`, json({ body, media_url: mediaUrl })),
  spaceMessages: (id: number) => apiRequest<{ space: Space; items: SpaceMessage[] }>(`/spaces/${id}/messages`),
  sendSpaceMessage: (
    id: number,
    body: string,
    audio?: { url: string; durationMs: number },
    replyToId?: number,
    image?: ChatImage
  ) =>
    apiRequest<{ message: SpaceMessage }>(
      `/spaces/${id}/messages`,
      json({
        body,
        audio_url: audio?.url || "",
        audio_duration_ms: audio?.durationMs || 0,
        image_url: image?.url || "",
        image_width: image?.width || 0,
        image_height: image?.height || 0,
        reply_to_id: replyToId ?? null
      })
    ),
  readSpace: (id: number) => apiRequest<{ ok: boolean }>(`/spaces/${id}/read`, { method: "POST" }),
  setSpaceRole: (id: number, userId: number, role: string) => apiRequest<{ member: SpaceMember }>(`/spaces/${id}/members/${userId}`, json({ role }, "PATCH")),
  kickSpaceMember: (id: number, userId: number) => apiRequest<{ ok: boolean }>(`/spaces/${id}/members/${userId}`, { method: "DELETE" }),
  spaceInvitations: () => apiRequest<{ items: Array<{ application: SpaceApplication; space: Space }> }>("/spaces/invitations"),
  communityTools: (params: { q?: string; category?: string; sort?: string; mine?: boolean; limit?: number; offset?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.q) query.set("q", params.q);
    if (params.category) query.set("category", params.category);
    if (params.sort) query.set("sort", params.sort);
    if (params.mine) query.set("mine", "true");
    if (params.limit) query.set("limit", String(params.limit));
    if (params.offset) query.set("offset", String(params.offset));
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest<CommunityToolList>(`/community-tools${suffix}`);
  },
  communityTool: (id: number) => apiRequest<{ tool: CommunityTool; storage: CommunityToolStorage }>(`/community-tools/${id}`),
  createCommunityTool: (form: FormData) => apiRequest<{ tool: CommunityTool }>("/community-tools", { method: "POST", body: form }),
  updateCommunityTool: (id: number, body: Record<string, unknown>) => apiRequest<{ tool: CommunityTool }>(`/community-tools/${id}`, json(body, "PATCH")),
  deleteCommunityTool: (id: number) => apiRequest<{ ok: boolean }>(`/community-tools/${id}`, { method: "DELETE" }),
  rateCommunityTool: (id: number, score: number) => apiRequest<{ tool: CommunityTool }>(`/community-tools/${id}/rating`, json({ score })),
  reportCommunityTool: (id: number, reason: string, details = "") => apiRequest<{ already_reported: boolean; tool: CommunityTool }>(`/community-tools/${id}/reports`, json({ reason, details })),
  communityToolDownloadUrl: (id: number) => `${NATIVE_APP ? BACKEND_ORIGIN : ""}${API_BASE}/community-tools/${id}/download`,
  conversations: async (q = "") => {
    const query = q ? `?q=${encodeURIComponent(q)}` : "";
    const data = await apiRequest<{ items: Conversation[] }>(`/conversations${query}`);
    return {
      ...data,
      items: await Promise.all(
        data.items.map(async (item) => ({
          ...item,
          last_message: (await decryptLastMessage(item.last_message)) ?? null
        }))
      )
    };
  },
  startConversation: (userId: number) => apiRequest<{ conversation: Conversation }>("/conversations", json({ user_id: userId })),
  messages: async (id: number) => {
    const data = await apiRequest<{ conversation: Conversation; items: ChatMessage[] }>(
      `/conversations/${id}/messages`
    );
    return {
      ...data,
      items: await Promise.all(data.items.map((item) => decryptChatMessage(item)))
    };
  },
  sendMessage: async (
    id: number,
    body: string,
    audio?: { url: string; durationMs: number },
    replyToId?: number,
    image?: ChatImage,
    recipientId?: number
  ) => {
    const encrypted = recipientId
      ? await encryptDirectMessage(recipientId, body)
      : { body, body_cipher: "", encrypted: false };
    // Si el destinatario no tiene una clave E2E (por ejemplo, una versión
    // anterior), el mensaje viaja sin cifrar en vez de bloquear el chat.
    const data = await apiRequest<{ message: ChatMessage }>(
      `/conversations/${id}/messages`,
      json({
        body: encrypted.body,
        body_cipher: encrypted.body_cipher,
        audio_url: audio?.url || "",
        audio_duration_ms: audio?.durationMs || 0,
        image_url: image?.url || "",
        image_width: image?.width || 0,
        image_height: image?.height || 0,
        reply_to_id: replyToId ?? null
      })
    );
    return { ...data, message: await decryptChatMessage(data.message) };
  },
  readConversation: (id: number) => apiRequest<{ ok: boolean }>(`/conversations/${id}/read`, { method: "POST" }),
  updateConversationPreferences: (
    id: number,
    body: { pinned?: boolean; archived?: boolean; muted?: boolean; deleted?: boolean }
  ) => apiRequest<{ conversation: Conversation }>(`/conversations/${id}/preferences`, json(body, "PATCH")),
  userSearch: (q: string) => apiRequest<{ items: User[] }>(`/users/search?q=${encodeURIComponent(q)}`),
  tournaments: () => apiRequest<{ items: Tournament[] }>("/tournaments"),
  registerTournament: (id: number, team_name = "") => apiRequest<{ tournament: Tournament }>(`/tournaments/${id}/register`, json({ team_name })),
  unregisterTournament: (id: number) => apiRequest<{ ok: boolean }>(`/tournaments/${id}/register`, { method: "DELETE" }),
  tools: () => apiRequest<{ items: Array<{ key: string; name: string; description: string; available: boolean; mode: string }> }>("/tools"),
  uid: (uid: string, region = "") => apiRequest<{ uid: string; source: unknown; cache: unknown; fetch: { status: string; detail: string; error_code: string | null; profile: Record<string, unknown> | null; data_status?: string } }>("/tools/uid", json({ uid, region })),
  ping: () => apiRequest<{ ok: boolean; server_time: string }>("/tools/ping"),
  services: () => apiRequest<{ items: Array<{ key: string; name: string; description: string; href: string; status: string }> }>("/services"),
  tickets: () => apiRequest<{ items: Ticket[] }>("/support/tickets"),
  ticket: (id: number) => apiRequest<{ ticket: Ticket }>(`/support/tickets/${id}`),
  createTicket: (body: Record<string, unknown>) => apiRequest<{ ticket: Ticket }>("/support/tickets", json(body)),
  replyTicket: (id: number, body: string) => apiRequest<{ ticket: Ticket }>(`/support/tickets/${id}/messages`, json({ body })),
  supportStatus: () => apiRequest<{ status: string; open_tickets: number; channels: Array<{ key: string; label: string; available: boolean; reason?: string }> }>("/support/status"),
  report: (body: Record<string, unknown>) => apiRequest<{ report_id: number }>("/reports", json(body)),
  adminLogin: (body: { username: string; password: string }) => apiRequest<{ csrf: string; username: string; role?: string; must_change_password?: boolean }>("/admin/login", json(body)),
  adminSession: () => apiRequest<{ authenticated: boolean; csrf: string; username: string; role?: string; must_change_password?: boolean }>("/admin/session"),
  adminAppConfig: () => apiRequest<{ config: RemoteConfig }>("/admin/app-config"),
  adminSaveAppConfig: (config: RemoteConfig) => apiRequest<{ ok: boolean; config: RemoteConfig }>("/admin/app-config", json(config, "PUT")),
  adminLogout: () => apiRequest<{ ok: boolean }>("/admin/logout", { method: "POST" }),
  adminMetrics: () => apiRequest<Record<string, number | string | boolean>>("/admin/metrics"),
  adminUsers: (q = "") => apiRequest<{ items: User[] }>(`/admin/users?q=${encodeURIComponent(q)}`),
  adminModerate: (id: number, body: Record<string, unknown>) => apiRequest<{ user: User }>(`/admin/users/${id}/moderate`, json(body)),
  adminReports: () => apiRequest<{ items: Array<Record<string, unknown>> }>("/admin/reports"),
  adminResolveReport: (id: number, body: Record<string, unknown>) => apiRequest<{ ok: boolean }>(`/admin/reports/${id}/resolve`, json(body)),
  adminRewards: () => apiRequest<{ items: Reward[] }>("/admin/rewards"),
  adminCreateReward: (body: Record<string, unknown>) => apiRequest<{ item: Reward }>("/admin/rewards", json(body)),
  adminTournaments: () => apiRequest<{ items: Tournament[] }>("/admin/tournaments"),
  adminCreateTournament: (body: Record<string, unknown>) => apiRequest<{ tournament: Tournament }>("/admin/tournaments", json(body)),
  adminTickets: () => apiRequest<{ items: Ticket[] }>("/admin/tickets"),
  adminTicket: (id: number) => apiRequest<{ ticket: Ticket }>(`/admin/tickets/${id}`),
  adminReplyTicket: (id: number, body: string) => apiRequest<{ ticket: Ticket }>(`/admin/tickets/${id}/reply`, json({ body })),
  adminTicketStatus: (id: number, status: string) => apiRequest<{ ok: boolean }>(`/admin/tickets/${id}`, json({ status }, "PATCH")),
  adminAudit: () => apiRequest<{ items: Array<Record<string, unknown>> }>("/admin/audit")
};

export const asset = (name: string) => `${import.meta.env.BASE_URL}assets/stitch/${name}`;
export const uploadAsset = (path: string) => resolveMedia(path);

const FRAME_ART: Record<string, string> = {
  "v2-premium-royal": "/static/design/noir/v2/frames/griid-frame-royal.png",
  "v2-premium-master": "/static/design/noir/v2/frames/griid-frame-master.png",
  "v2-premium-legendary": "/static/design/noir/v2/frames/griid-frame-legendary.png"
};

export const frameArtFor = (key?: string | null) => (key ? resolveMedia(FRAME_ART[key] || "") : "");
export const avatarFor = (user?: Partial<User> | null, seed = 1) => {
  const raw = resolveMedia(user?.avatar || "");
  if (raw.startsWith("/") || raw.startsWith("http") || raw.startsWith("data:")) return raw;
  const id = Number(user?.id || seed);
  return asset(`avatar-${(id % 5) + 1}-sm.jpg`);
};

export const postMediaFor = (url?: string) => {
  const resolved = resolveMedia(url);
  if (!resolved) return "";
  return /\/assets\/stitch\/avatar-[1-5]\.png$/.test(resolved) ? resolved.replace(/\.png$/, "-md.jpg") : resolved;
};

export const coverFor = (user?: Partial<User> | null) => {
  const raw = resolveMedia(user?.cover || "");
  if (raw.startsWith("/") || raw.startsWith("http") || raw.startsWith("data:")) return raw;
  return bannerFor(Number(user?.id || 0));
};
export const bannerFor = (seed = 0) => asset(`banner-${(Math.abs(seed) % 9) + 1}.png`);
export const formatDate = (value?: string | null) => {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString("es-CO", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
};
export const relative = (value?: string | null) => {
  if (!value) return "";
  const diff = Date.now() - new Date(value).getTime();
  const minutes = Math.max(0, Math.floor(diff / 60000));
  if (minutes < 1) return "ahora";
  if (minutes < 60) return `hace ${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `hace ${hours} h`;
  return `hace ${Math.floor(hours / 24)} d`;
};
