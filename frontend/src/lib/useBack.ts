import { useCallback } from "react";
import { useNavigate } from "react-router-dom";

/**
 * Vuelve a la pantalla anterior y usa una ruta conocida cuando la pagina se
 * abrio directamente (por ejemplo, desde un enlace compartido).
 */
export function useBack(fallback = "/"): () => void {
  const navigate = useNavigate();
  return useCallback(() => {
    const index = (window.history.state as { idx?: number } | null)?.idx ?? 0;
    if (index > 0) navigate(-1);
    else navigate(fallback);
  }, [fallback, navigate]);
}
