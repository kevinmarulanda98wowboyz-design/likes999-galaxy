import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, setCsrf, type User } from "./api";
import { unregisterNativePush } from "./nativePush";
import { ensureE2EIdentity, setE2EUser } from "./e2e.ts";

type SessionState = {
  loading: boolean;
  user: User | null;
  csrf: string;
  unread: number;
  unreadMessages: number;
  refresh: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: Record<string, unknown>) => Promise<void>;
  logout: () => Promise<void>;
};

const SessionContext = createContext<SessionState | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [csrf, setLocalCsrf] = useState("");
  const [unread, setUnread] = useState(0);
  const [unreadMessages, setUnreadMessages] = useState(0);

  const refresh = useCallback(async () => {
    try {
      const data = await api.session();
      setUser(data.user);
      setLocalCsrf(data.csrf);
      setUnread(data.unread || 0);
      setUnreadMessages(data.unread_messages || 0);
      setCsrf(data.csrf);
    } catch {
      setUser(null);
      setLocalCsrf("");
      setUnread(0);
      setUnreadMessages(0);
      setCsrf("");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const onUnauthorized = () => {
      setUser(null);
      setLocalCsrf("");
      setUnread(0);
      setUnreadMessages(0);
      setCsrf("");
    };
    window.addEventListener("griid:unauthorized", onUnauthorized);
    return () => window.removeEventListener("griid:unauthorized", onUnauthorized);
  }, [refresh]);

  const userId = user?.id;
  useEffect(() => {
    setE2EUser(userId ?? null);
    if (userId) void ensureE2EIdentity();
  }, [userId]);

  useEffect(() => {
    if (!userId) return;
    const ping = () => {
      void api.presence().catch(() => undefined);
    };
    const interval = window.setInterval(ping, 60_000);
    const onVisible = () => {
      if (document.visibilityState === "visible") ping();
    };
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("focus", ping);
    return () => {
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("focus", ping);
    };
  }, [userId]);

  const login = useCallback(async (email: string, password: string) => {
    const data = await api.login({ email, password });
    setUser(data.user);
    setLocalCsrf(data.csrf);
    setCsrf(data.csrf);
    await refresh();
  }, [refresh]);

  const register = useCallback(async (payload: Record<string, unknown>) => {
    const data = await api.register(payload);
    setUser(data.user);
    setLocalCsrf(data.csrf);
    setCsrf(data.csrf);
    await refresh();
  }, [refresh]);

  const logout = useCallback(async () => {
    try {
      await unregisterNativePush();
    } catch {
      // El cierre de sesión local no depende del push.
    }
    try {
      await api.logout();
    } finally {
      setUser(null);
      setLocalCsrf("");
      setUnread(0);
      setUnreadMessages(0);
      setCsrf("");
      setE2EUser(null);
    }
  }, []);

  const value = useMemo(
    () => ({ loading, user, csrf, unread, unreadMessages, refresh, login, register, logout }),
    [loading, user, csrf, unread, unreadMessages, refresh, login, register, logout]
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession debe usarse dentro de SessionProvider");
  return value;
}
