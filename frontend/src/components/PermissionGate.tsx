import { useCallback, useEffect, useRef, useState } from "react";
import { App as CapacitorApp } from "@capacitor/app";
import { Icon } from "./Icon";
import { Modal } from "./UI";
import { NATIVE_APP } from "../lib/api";
import {
  nativePermissionStatus,
  openNativePermissionSettings,
  requestNativePermissions,
  type NativePermissionKey,
  type NativePermissionStatus
} from "../lib/nativeNotifications";

const ITEMS: Array<{ key: NativePermissionKey; title: string; body: string }> = [
  {
    key: "notifications",
    title: "Notificaciones",
    body: "Avisos de mensajes, seguidores y actividad, con sonido."
  },
  {
    key: "media",
    title: "Fotos y videos",
    body: "Para elegir imágenes y clips de tu galería al publicar."
  },
  {
    key: "microphone",
    title: "Micrófono",
    body: "Para grabar notas de voz en el chat."
  }
];

function isGranted(status: NativePermissionStatus, key: NativePermissionKey): boolean {
  if (key === "media") return status.media === "granted" || status.media === "partial";
  return status[key] === "granted";
}

export function PermissionGate() {
  const [status, setStatus] = useState<NativePermissionStatus | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const dismissed = useRef(false);

  const check = useCallback(async () => {
    if (!NATIVE_APP) return;
    const next = await nativePermissionStatus();
    setStatus(next);
    if (next.missing.length === 0) {
      setOpen(false);
      return;
    }
    if (!dismissed.current) {
      setFailed(false);
      setOpen(true);
    }
  }, []);

  useEffect(() => {
    if (!NATIVE_APP) return;
    const timer = window.setTimeout(() => void check(), 900);
    let remove: (() => void) | undefined;
    void CapacitorApp.addListener("resume", () => void check()).then((handle) => {
      remove = () => void handle.remove();
    }).catch(() => undefined);
    return () => {
      window.clearTimeout(timer);
      remove?.();
    };
  }, [check]);

  if (!NATIVE_APP || !status || !open) return null;

  const missing = ITEMS.filter((item) => !isGranted(status, item.key));
  const allMissingAfterRequest = failed && missing.length > 0;

  const request = async () => {
    setBusy(true);
    setFailed(false);
    try {
      const next = await requestNativePermissions(["notifications", "media", "microphone"]);
      setStatus(next);
      if (next.missing.length === 0) {
        setOpen(false);
      } else {
        setFailed(true);
      }
    } finally {
      setBusy(false);
    }
  };

  const close = () => {
    dismissed.current = true;
    setOpen(false);
  };

  return (
    <Modal
      open={open}
      onClose={close}
      title="Activa los permisos de GRIID"
      footer={
        <div style={{ display: "flex", gap: 10, width: "100%", justifyContent: "flex-end", flexWrap: "wrap" }}>
          <button type="button" className="btn ghost" onClick={close} disabled={busy}>
            Ahora no
          </button>
          {allMissingAfterRequest ? (
            <button type="button" className="btn primary" onClick={() => void openNativePermissionSettings()} disabled={busy}>
              Abrir ajustes
            </button>
          ) : (
            <button type="button" className="btn primary" onClick={() => void request()} disabled={busy}>
              {busy ? "Activando…" : "Activar permisos"}
            </button>
          )}
        </div>
      }
    >
      <p style={{ margin: "0 0 14px", color: "var(--muted, #9ca3af)", lineHeight: 1.45 }}>
        Para que GRIID funcione completo, activa lo que falte. Puedes cambiar estos permisos cuando quieras.
      </p>
      <div style={{ display: "grid", gap: 10 }}>
        {ITEMS.map((item) => {
          const granted = isGranted(status, item.key);
          return (
            <div
              key={item.key}
              style={{
                display: "flex",
                gap: 12,
                alignItems: "flex-start",
                padding: "12px 14px",
                borderRadius: 14,
                border: `1px solid ${granted ? "rgba(52,211,153,.35)" : "rgba(245,158,11,.45)"}`,
                background: granted ? "rgba(52,211,153,.08)" : "rgba(245,158,11,.08)"
              }}
            >
              <span style={{ color: granted ? "#34d399" : "#f59e0b", display: "inline-flex", marginTop: 1 }}>
                <Icon name={granted ? "check_circle" : "error"} size={20} />
              </span>
              <span style={{ display: "grid", gap: 2 }}>
                <strong style={{ fontSize: 14 }}>{item.title}</strong>
                <small style={{ color: "var(--muted, #9ca3af)", lineHeight: 1.4 }}>{item.body}</small>
              </span>
            </div>
          );
        })}
      </div>
      {allMissingAfterRequest ? (
        <p style={{ margin: "14px 0 0", color: "#fbbf24", lineHeight: 1.45, fontSize: 13 }}>
          Android bloqueó uno o más permisos. Ábrelos en Ajustes y activa Notificaciones, Fotos y videos y Micrófono.
        </p>
      ) : null}
    </Modal>
  );
}
