import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode
} from "react";
import { useSwipeDismiss } from "./swipeDismiss";

type ToastKind = "success" | "error" | "info";
type ToastAction = { label: string; onClick: () => void };
type Toast = { id: number; message: string; kind: ToastKind; action?: ToastAction };

const ToastContext = createContext<{
  push: (message: string, kind?: ToastKind, action?: ToastAction) => void;
} | null>(null);

const TOAST_MS = 4000;

function ToastItem({ item, dismiss }: { item: Toast; dismiss: (id: number) => void }) {
  const swipe = useSwipeDismiss({ onDismiss: () => dismiss(item.id) });

  useEffect(() => {
    if (swipe.dragging || swipe.dismissing) return;
    const timer = window.setTimeout(() => dismiss(item.id), TOAST_MS);
    return () => window.clearTimeout(timer);
  }, [dismiss, item.id, swipe.dismissing, swipe.dragging]);

  return (
    <div
      className={`toast toast-${item.kind} ${swipe.dragging ? "dragging" : ""}`.trim()}
      style={swipe.style}
      role={item.kind === "error" ? "alert" : "status"}
      {...swipe.handlers}
      onClickCapture={swipe.onClickCapture}
    >
      <span className="toast-dot" />
      <span className="toast-message">{item.message}</span>
      {item.action ? (
        <button
          type="button"
          className="toast-action"
          onClick={() => {
            item.action?.onClick();
            dismiss(item.id);
          }}
        >
          {item.action.label}
        </button>
      ) : null}
      <button type="button" className="toast-close" aria-label="Cerrar aviso" onClick={() => dismiss(item.id)}>
        ×
      </button>
    </div>
  );
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const counter = useRef(0);

  const dismiss = useCallback((id: number) => {
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);

  const push = useCallback((message: string, kind: ToastKind = "info", action?: ToastAction) => {
    const id = ++counter.current;
    setItems((current) => [...current, { id, message, kind, action }].slice(-3));
  }, []);

  const value = useMemo(() => ({ push }), [push]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toast-stack" aria-live="polite">
        {items.map((item) => (
          <ToastItem key={item.id} item={item} dismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const value = useContext(ToastContext);
  if (!value) throw new Error("useToast debe usarse dentro de ToastProvider");
  return value;
}
