export function extractCode(input: string): string | null {
  const value = input.trim();
  if (!value) return null;

  if (value.startsWith("{")) {
    try {
      const parsed = JSON.parse(value) as { code?: unknown; eat?: unknown };
      const code = parsed.code ?? parsed.eat;
      if (typeof code === "string" && code.trim()) return code.trim();
    } catch {
      // sigue con URL o code crudo
    }
  }

  try {
    const url = new URL(value);
    const code = url.searchParams.get("code") ?? url.searchParams.get("eat");
    if (code) return code;
  } catch {
    // no es URL absoluta
  }

  const match = value.match(/[?&#](?:code|eat)=([A-Za-z0-9._~-]{8,})/);
  if (match) return match[1];

  if (/^[A-Za-z0-9._~-]{8,}$/.test(value)) return value;
  return null;
}
