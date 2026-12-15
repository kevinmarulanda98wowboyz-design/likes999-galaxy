export function MessengerGlyph({
  size = 22,
  className = ""
}: {
  size?: number;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      className={className}
      fill="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="griid-message" x1="8" y1="8" x2="56" y2="56">
          <stop stopColor="#B78AFF" />
          <stop offset="1" stopColor="#6335A9" />
        </linearGradient>
      </defs>
      <path
        d="M11 28C11 16 20 9 32 9s21 7 21 19-9 19-21 19c-4 0-7-.7-10-2l-10 7 2-12c-2-3-3-7-3-12Z"
        fill="url(#griid-message)"
        stroke="#D7B5FF"
        strokeWidth="2"
      />
      <path
        d="M23 29h2l4-6 5 13 4-7h4"
        stroke="#FFE6A0"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
