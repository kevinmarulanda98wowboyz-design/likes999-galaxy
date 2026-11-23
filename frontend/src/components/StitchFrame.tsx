import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, avatarFor, coverFor, type User } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import inicioHtml from "../stitch/inicio.html?raw";
import comunidadHtml from "../stitch/comunidad.html?raw";
import explorarHtml from "../stitch/explorar.html?raw";
import perfilesHtml from "../stitch/perfiles.html?raw";
import perfilPublicoHtml from "../stitch/perfil-publico.html?raw";
import recompensasHtml from "../stitch/recompensas.html?raw";
import planesHtml from "../stitch/planes.html?raw";
import notificacionesHtml from "../stitch/notificaciones.html?raw";
import ajustesHtml from "../stitch/ajustes.html?raw";
import cuentaHtml from "../stitch/cuenta.html?raw";
import herramientasHtml from "../stitch/herramientas.html?raw";
import serviciosHtml from "../stitch/servicios.html?raw";
import directorioHtml from "../stitch/directorio.html?raw";
import misionesHtml from "../stitch/misiones.html?raw";
import torneosHtml from "../stitch/torneos.html?raw";
import soporteHtml from "../stitch/soporte.html?raw";
import adminHtml from "../stitch/admin.html?raw";

export type StitchPage =
  | "inicio"
  | "comunidad"
  | "explorar"
  | "perfiles"
  | "perfil-publico"
  | "recompensas"
  | "planes"
  | "notificaciones"
  | "ajustes"
  | "cuenta"
  | "herramientas"
  | "servicios"
  | "directorio"
  | "misiones"
  | "torneos"
  | "soporte"
  | "admin";

const PAGES: Record<StitchPage, string> = {
  inicio: inicioHtml,
  comunidad: comunidadHtml,
  explorar: explorarHtml,
  perfiles: perfilesHtml,
  "perfil-publico": perfilPublicoHtml,
  recompensas: recompensasHtml,
  planes: planesHtml,
  notificaciones: notificacionesHtml,
  ajustes: ajustesHtml,
  cuenta: cuentaHtml,
  herramientas: herramientasHtml,
  servicios: serviciosHtml,
  directorio: directorioHtml,
  misiones: misionesHtml,
  torneos: torneosHtml,
  soporte: soporteHtml,
  admin: adminHtml,
};

type StitchMessage = {
  type?: string;
  path?: string;
  user?: User;
  following?: boolean;
  message?: string;
  key?: string;
  id?: number;
  payload?: unknown;
  items?: unknown[];
  unread?: number;
};

export function StitchFrame({ page }: { page: StitchPage }) {
  const { user, logout } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const { id } = useParams();
  const frameRef = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);
  const [profile, setProfile] = useState<User | null>(null);
  const srcDoc = useMemo(() => PAGES[page], [page]);

  useEffect(() => {
    if (page !== "perfil-publico" || !id) {
      setProfile(null);
      return;
    }
    let active = true;
    api.profile(Number(id))
      .then((data) => {
        if (active) setProfile(data.profile);
      })
      .catch(() => {
        if (active) setProfile(null);
      });
    return () => {
      active = false;
    };
  }, [page, id]);

  useEffect(() => {
    const onMessage = (event: MessageEvent<StitchMessage>) => {
      if (event.source !== frameRef.current?.contentWindow) return;
      const data = event.data || {};
      if (data.type === "stitch:ready") {
        setReady(true);
        return;
      }
      if (data.type === "stitch:navigate" && data.path) {
        navigate(data.path.replace(/^\/v2/, "") || "/");
        return;
      }
      if (data.type === "stitch:back") {
        navigate(-1);
        return;
      }
      if (data.type === "stitch:toast") {
        push(data.message || "Listo", "success");
        return;
      }
      if (data.type === "stitch:logout") {
        void logout().then(() => navigate("/entrar"));
        return;
      }
      if (data.type === "stitch:notifications-seen") {
        void api.seen().catch(() => undefined);
        return;
      }
      if (data.type === "stitch:follow" && data.id) {
        const following = Boolean(profile);
        const action = following ? api.unfollow(data.id) : api.follow(data.id);
        void action
          .then(() => {
            frameRef.current?.contentWindow?.postMessage(
              { type: "stitch:follow-state", following: !following },
              "*"
            );
          })
          .catch(() => undefined);
        return;
      }
      if (data.type === "stitch:claim" && data.key) {
        void api.claim(data.key)
          .then((result) => {
            frameRef.current?.contentWindow?.postMessage(
              { type: "stitch:claim-ok", credits: result.credits, balance: result.balance },
              "*"
            );
          })
          .catch(() => {
            frameRef.current?.contentWindow?.postMessage(
              { type: "stitch:toast", message: "Esta mision aun no esta disponible" },
              "*"
            );
          });
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [logout, navigate, profile, push]);

  useEffect(() => {
    if (!ready) return;
    let active = true;
    const frame = frameRef.current?.contentWindow;
    const postPayload = (post: Awaited<ReturnType<typeof api.home>>["feed"][number]) => ({
      ...post,
      author: { ...post.author, displayName: post.author.display_name, avatarUrl: avatarFor(post.author) },
    });
    if (page === "inicio" || page === "comunidad") {
      const request = page === "inicio" ? api.home() : api.feed(12).then((data) => ({ feed: data.items, wallet: null }));
      void request
        .then((data) => {
          if (!active) return;
          frame?.postMessage(
            {
              type: "stitch:home",
              payload: {
                wallet: "wallet" in data ? data.wallet : null,
                feed: data.feed.map(postPayload),
              },
            },
            "*"
          );
        })
        .catch(() => undefined);
    }
    if (page === "notificaciones") {
      void api.notifications()
        .then((data) => {
          if (!active) return;
          frame?.postMessage(
            {
              type: "stitch:notifications",
              unread: data.unread,
              items: data.items.map((item) => ({
                ...item,
                actor: item.actor ? { ...item.actor, avatarUrl: avatarFor(item.actor) } : undefined,
              })),
            },
            "*"
          );
        })
        .catch(() => undefined);
    }
    return () => {
      active = false;
    };
  }, [ready, page, user]);

  useEffect(() => {
    if (!ready) return;
    const shown = page === "perfil-publico" ? profile : user;
    if (!shown) return;
    const payload = {
      id: shown.id,
      displayName: shown.display_name,
      handle: shown.handle,
      gameUid: shown.game_uid,
      avatarUrl: avatarFor(shown),
      coverUrl: coverFor(shown),
      squad: shown.squad,
      country: shown.country,
      credits: shown.credits_balance || 0,
      followers: shown.followers_count || 0,
      following: shown.following_count || 0,
    };
    frameRef.current?.contentWindow?.postMessage({ type: "stitch:user", user: payload }, "*");
  }, [ready, user, profile, page]);

  return (
    <div className="stitch-shell">
      <iframe
        ref={frameRef}
        className="stitch-frame"
        title={`GRIID 2.0 ${page}`}
        srcDoc={srcDoc}
      />
    </div>
  );
}
