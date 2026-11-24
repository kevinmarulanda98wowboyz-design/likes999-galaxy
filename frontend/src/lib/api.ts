export type User = {
  id: number;
  email?: string;
  display_name: string;
  handle?: string;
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
  followers_count: number;
  following_count: number;
  likes_received_count: number;
  credits_balance?: number;
  muted_until?: string | null;
  mute_reason?: string;
  created_at?: string;
};

export type Post = {
  id: number;
  user_id: number;
  body: string;
  game_uid?: string;
  region?: string;
  created_at: string;
  media_url?: string;
  clip_url?: string;
  clip_poster_url?: string;
  likes: number;
  comments_count: number;
  my_reaction: string;
  saved: boolean;
  author: User;
  comments_preview: Comment[];
};

export type Comment = {
  id: number;
  body: string;
  created_at: string;
  author: User;
};

export type Story = {
  id: number;
  body: string;
  media_url: string;
  created_at: string;
  expires_at: string;
  viewed: boolean;
  author: User;
};

export type Mission = {
  key: string;
  label: string;
  detail: string;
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
  last_message: { id: number; body: string; sender_id: number; created_at: string } | null;
  unread: number;
  updated_at: string;
};

export type ChatMessage = {
  id: number;
  body: string;
  sender_id: number;
  mine: boolean;
  read?: boolean;
  created_at: string;
};

export type Plan = {
  code: string;
  name: string;
  price_usd: number;
  likes_per_day: number;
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

export type HistoryPayload = {
  balance: number;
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
  sender_id: number;
  mine: boolean;
  created_at: string;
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

const BASE = "/api/v2";
let csrf = "";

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

type Options = RequestInit & { skipCsrf?: boolean };

async function request<T>(path: string, options: Options = {}): Promise<T> {
  const headers = new Headers(options.headers || {});
  const method = (options.method || "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD" && !options.skipCsrf) {
    headers.set("X-CSRF-Token", csrf);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${BASE}${path}`, {
    ...options,
    headers,
    credentials: "same-origin"
  });
  const type = response.headers.get("content-type") || "";
  const payload = type.includes("application/json") ? await response.json() : null;
  if (!response.ok) {
    const detail = payload?.detail;
    const code = typeof detail === "object" ? detail?.code || "error" : "error";
    const message = typeof detail === "object" ? detail?.message || "Error" : detail || `HTTP ${response.status}`;
    if (response.status === 401 && !path.startsWith("/admin/")) {
      window.dispatchEvent(new CustomEvent("griid:unauthorized"));
    }
    throw new ApiError(response.status, code, message);
  }
  return payload as T;
}

function json(body: unknown, method = "POST"): RequestInit {
  return { method, body: JSON.stringify(body) };
}

export const api = {
  session: () => request<{ authenticated: boolean; user: User | null; csrf: string; unread?: number }>("/session"),
  accountOptions: () => request<{ avatars: Array<{key:string;label:string}>; frames: Array<{key:string;label:string}>; covers: Array<{key:string;label:string}>; countries: Array<{key:string;label:string}>; play_styles: Array<{key:string;label:string}>; main_modes: Array<{key:string;label:string}> }>("/account/options"),
  updateAccount: (body: Record<string, unknown>) => request<{ user: User }>("/account", json(body, "PATCH")),
  changePassword: (body: { current_password: string; new_password: string }) => request<{ ok: boolean }>("/account/password", json(body)),
  register: (body: Record<string, unknown>) => request<{ user: User; csrf: string; bonus: number }>("/auth/register", json(body)),
  login: (body: { email: string; password: string }) => request<{ user: User; csrf: string }>("/auth/login", json(body)),
  logout: () => request<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  home: () => request<{ viewer: User | null; feed: Post[]; stories: Story[]; wallet: { balance: number; followers: number; following: number } | null; missions: MissionSnapshot | null; notifications: Notification[] }>("/home"),
  feed: (limit = 30, scope: "all" | "official" | "videos" | "following" = "all") => request<{ items: Post[]; scope?: string }>(`/feed?limit=${limit}&scope=${scope}`),
  getPost: (id: number) => request<{ post: Post }>(`/posts/${id}`),
  post: (body: Record<string, unknown>) => request<{ post: Post }>("/posts", json(body)),
  deletePost: (id: number) => request<{ ok: boolean }>(`/posts/${id}`, { method: "DELETE" }),
  react: (id: number, kind: string) => request<{ state: unknown }>(`/posts/${id}/reaction`, json({ kind })),
  savePost: (id: number) => request<{ state: unknown }>(`/posts/${id}/save`, { method: "POST" }),
  sharePost: (id: number) => request<{ ok: boolean }>(`/posts/${id}/share`, { method: "POST" }),
  comments: (id: number) => request<{ items: Comment[] }>(`/posts/${id}/comments`),
  comment: (id: number, body: string) => request<{ comment: number }>(`/posts/${id}/comments`, json({ body })),
  deleteComment: (id: number) => request<{ ok: boolean }>(`/comments/${id}`, { method: "DELETE" }),
  stories: () => request<{ items: Story[] }>("/stories"),
  createStory: (body: { body: string; media_url?: string }) => request<{ story: Story }>("/stories", json(body)),
  uploadImage: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ url: string }>("/uploads/image", { method: "POST", body: form });
  },
  uploadVideo: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ url: string }>("/uploads/video", { method: "POST", body: form });
  },
  viewStory: (id: number) => request<{ ok: boolean }>(`/stories/${id}/view`, { method: "POST" }),
  deleteStory: (id: number) => request<{ ok: boolean }>(`/stories/${id}`, { method: "DELETE" }),
  profile: (id: number) => request<{ profile: User; is_owner: boolean; is_following: boolean; restricted: boolean; posts: Post[]; stories: Story[]; stats: Record<string, number>; activity: Record<string, number> }>(`/profiles/${id}`),
  follow: (id: number) => request<{ following: boolean }>(`/profiles/${id}/follow`, { method: "POST" }),
  unfollow: (id: number) => request<{ following: boolean }>(`/profiles/${id}/follow`, { method: "DELETE" }),
  followers: (id: number) => request<{ items: Array<Partial<User>> }>(`/profiles/${id}/followers`),
  following: (id: number) => request<{ items: Array<Partial<User>> }>(`/profiles/${id}/following`),
  leaderboard: (metric: string) => request<{ metric: string; items: Array<{ user: User; score: number; followers: number; likes: number; activity: Record<string, number> }> }>(`/leaderboard?metric=${metric}`),
  directory: (q = "", verified = false) => request<{ items: User[] }>(`/directory?q=${encodeURIComponent(q)}&verified=${verified}`),
  search: (q: string) => request<{ users: User[]; posts: Post[]; rewards: Reward[] }>(`/search?q=${encodeURIComponent(q)}`),
  notifications: () => request<{ items: Notification[]; unread: number }>("/notifications"),
  seen: () => request<{ ok: boolean }>("/notifications/seen", { method: "POST" }),
  missions: () => request<{ snapshot: MissionSnapshot; balance: number }>("/missions"),
  claim: (key: string) => request<{ credits: number; balance: number }>(`/missions/${key}/claim`, { method: "POST" }),
  wallet: () => request<{ balance: number; ledger: Array<{ id: number; reason: string; amount: number; balance_after: number; reference: string; created_at: string }> }>("/wallet"),
  plans: () => request<{ items: Plan[]; checkout_enabled: boolean; payment_mode: string; provider_authorized: boolean }>("/plans"),
  checkout: (code: string) => request<{ url: string }>(`/plans/${code}/checkout`, { method: "POST" }),
  reseller: () => request<ResellerPayload>("/reseller"),
  resellerOrders: (q = "", status = "") => {
    const query = new URLSearchParams();
    if (q) query.set("q", q);
    if (status) query.set("status", status);
    return request<{ items: ResellerOrder[] }>(`/reseller/orders${query.toString() ? `?${query.toString()}` : ""}`);
  },
  resellerStats: () => request<ResellerStats>("/reseller/stats"),
  createResellerKey: (name: string) => request<{ ok: boolean; api_key: string; rotated: boolean; license: ResellerLicense }>("/reseller/keys", json({ name })),
  revokeResellerKey: (id: number) => request<{ ok: boolean; license: ResellerLicense }>(`/reseller/keys/${id}/revoke`, { method: "POST" }),
  history: () => request<HistoryPayload>("/history"),
  rewards: () => request<{ items: Reward[]; redemptions: Array<{ id: number; item_id: number; cost_credits: number; status: string; created_at: string }>; balance: number | null }>("/rewards"),
  redeem: (id: number, key: string) => request<{ balance: number; item: Reward; already_processed?: boolean }>(`/rewards/${id}/redeem`, json({ idempotency_key: key })),
  spaces: (params: { kind?: string; q?: string; category?: string } = {}) => {
    const query = new URLSearchParams();
    if (params.kind) query.set("kind", params.kind);
    if (params.q) query.set("q", params.q);
    if (params.category) query.set("category", params.category);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return request<{ items: Space[] }>(`/spaces${suffix}`);
  },
  space: (id: number) => request<{ space: Space }>(`/spaces/${id}`),
  createSpace: (body: Record<string, unknown>) => request<{ space: Space }>("/spaces", json(body)),
  updateSpace: (id: number, body: Record<string, unknown>) => request<{ space: Space }>(`/spaces/${id}`, json(body, "PATCH")),
  deleteSpace: (id: number) => request<{ ok: boolean }>(`/spaces/${id}`, { method: "DELETE" }),
  joinSpace: (id: number) => request<{ status: string; space: Space }>(`/spaces/${id}/join`, { method: "POST" }),
  leaveSpace: (id: number) => request<{ status: string; space: Space }>(`/spaces/${id}/leave`, { method: "POST" }),
  spaceMembers: (id: number) => request<{ items: SpaceMember[] }>(`/spaces/${id}/members`),
  spaceApplications: (id: number) => request<{ items: SpaceApplication[] }>(`/spaces/${id}/applications`),
  requestSpaceAccess: (id: number, message = "") => request<{ application: SpaceApplication; already_pending?: boolean }>(`/spaces/${id}/applications`, json({ direction: "request", message })),
  inviteToSpace: (id: number, userId: number, message = "") => request<{ application: SpaceApplication }>(`/spaces/${id}/applications`, json({ direction: "invite", user_id: userId, message })),
  resolveSpaceApplication: (id: number, applicationId: number, status: "accepted" | "rejected", role = "") => request<{ application: SpaceApplication; space: Space }>(`/spaces/${id}/applications/${applicationId}/resolve`, json({ status, role })),
  spacePosts: (id: number) => request<{ items: SpacePost[] }>(`/spaces/${id}/posts`),
  createSpacePost: (id: number, body: string, mediaUrl = "") => request<{ post: SpacePost }>(`/spaces/${id}/posts`, json({ body, media_url: mediaUrl })),
  spaceMessages: (id: number) => request<{ space: Space; items: SpaceMessage[] }>(`/spaces/${id}/messages`),
  sendSpaceMessage: (id: number, body: string) => request<{ message: SpaceMessage }>(`/spaces/${id}/messages`, json({ body })),
  readSpace: (id: number) => request<{ ok: boolean }>(`/spaces/${id}/read`, { method: "POST" }),
  setSpaceRole: (id: number, userId: number, role: string) => request<{ member: SpaceMember }>(`/spaces/${id}/members/${userId}`, json({ role }, "PATCH")),
  kickSpaceMember: (id: number, userId: number) => request<{ ok: boolean }>(`/spaces/${id}/members/${userId}`, { method: "DELETE" }),
  spaceInvitations: () => request<{ items: Array<{ application: SpaceApplication; space: Space }> }>("/spaces/invitations"),
  conversations: () => request<{ items: Conversation[] }>("/conversations"),
  startConversation: (userId: number) => request<{ conversation: Conversation }>("/conversations", json({ user_id: userId })),
  messages: (id: number) => request<{ conversation: Conversation; items: ChatMessage[] }>(`/conversations/${id}/messages`),
  sendMessage: (id: number, body: string) => request<{ message: ChatMessage }>(`/conversations/${id}/messages`, json({ body })),
  readConversation: (id: number) => request<{ ok: boolean }>(`/conversations/${id}/read`, { method: "POST" }),
  userSearch: (q: string) => request<{ items: User[] }>(`/users/search?q=${encodeURIComponent(q)}`),
  tournaments: () => request<{ items: Tournament[] }>("/tournaments"),
  registerTournament: (id: number, team_name = "") => request<{ tournament: Tournament }>(`/tournaments/${id}/register`, json({ team_name })),
  unregisterTournament: (id: number) => request<{ ok: boolean }>(`/tournaments/${id}/register`, { method: "DELETE" }),
  tools: () => request<{ items: Array<{ key: string; name: string; description: string; available: boolean; mode: string }> }>("/tools"),
  uid: (uid: string, region = "") => request<{ uid: string; source: unknown; cache: unknown; fetch: { status: string; detail: string; error_code: string | null; profile: Record<string, unknown> | null; data_status?: string } }>("/tools/uid", json({ uid, region })),
  ping: () => request<{ ok: boolean; server_time: string }>("/tools/ping"),
  services: () => request<{ items: Array<{ key: string; name: string; description: string; href: string; status: string }> }>("/services"),
  tickets: () => request<{ items: Ticket[] }>("/support/tickets"),
  ticket: (id: number) => request<{ ticket: Ticket }>(`/support/tickets/${id}`),
  createTicket: (body: Record<string, unknown>) => request<{ ticket: Ticket }>("/support/tickets", json(body)),
  replyTicket: (id: number, body: string) => request<{ ticket: Ticket }>(`/support/tickets/${id}/messages`, json({ body })),
  supportStatus: () => request<{ status: string; open_tickets: number; channels: Array<{ key: string; label: string; available: boolean; reason?: string }> }>("/support/status"),
  report: (body: Record<string, unknown>) => request<{ report_id: number }>("/reports", json(body)),
  adminLogin: (body: { username: string; password: string }) => request<{ csrf: string; username: string }>("/admin/login", json(body)),
  adminSession: () => request<{ authenticated: boolean; csrf: string; username: string }>("/admin/session"),
  adminLogout: () => request<{ ok: boolean }>("/admin/logout", { method: "POST" }),
  adminMetrics: () => request<Record<string, number | string | boolean>>("/admin/metrics"),
  adminUsers: (q = "") => request<{ items: User[] }>(`/admin/users?q=${encodeURIComponent(q)}`),
  adminModerate: (id: number, body: Record<string, unknown>) => request<{ user: User }>(`/admin/users/${id}/moderate`, json(body)),
  adminReports: () => request<{ items: Array<Record<string, unknown>> }>("/admin/reports"),
  adminResolveReport: (id: number, body: Record<string, unknown>) => request<{ ok: boolean }>(`/admin/reports/${id}/resolve`, json(body)),
  adminRewards: () => request<{ items: Reward[] }>("/admin/rewards"),
  adminCreateReward: (body: Record<string, unknown>) => request<{ item: Reward }>("/admin/rewards", json(body)),
  adminTournaments: () => request<{ items: Tournament[] }>("/admin/tournaments"),
  adminCreateTournament: (body: Record<string, unknown>) => request<{ tournament: Tournament }>("/admin/tournaments", json(body)),
  adminTickets: () => request<{ items: Ticket[] }>("/admin/tickets"),
  adminTicket: (id: number) => request<{ ticket: Ticket }>(`/admin/tickets/${id}`),
  adminReplyTicket: (id: number, body: string) => request<{ ticket: Ticket }>(`/admin/tickets/${id}/reply`, json({ body })),
  adminTicketStatus: (id: number, status: string) => request<{ ok: boolean }>(`/admin/tickets/${id}`, json({ status }, "PATCH")),
  adminAudit: () => request<{ items: Array<Record<string, unknown>> }>("/admin/audit")
};

export const asset = (name: string) => `${import.meta.env.BASE_URL}assets/stitch/${name}`;
export const uploadAsset = (path: string) => path || "";
export const avatarFor = (user?: Partial<User> | null, seed = 1) => {
  const raw = user?.avatar || "";
  if (raw.startsWith("/") || raw.startsWith("http") || raw.startsWith("data:")) return raw;
  const id = Number(user?.id || seed);
  return asset(`avatar-${(id % 5) + 1}.png`);
};
export const coverFor = (user?: Partial<User> | null) => {
  const raw = user?.cover || "";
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
