export function GriidBell({ size = 22 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M21 43h22c-3-4-4-8-4-17
        0-6-3-10-7-11v-3h-2v3
        c-5 1-8 5-8 11 0 9-1 13-4 17Z"
        fill="#D7AD55"
        stroke="#FFE2A0"
        strokeWidth="2"
      />
      <path
        d="M27 48c1 4 3 6 5 6s4-2 5-6"
        stroke="#FFE2A0"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path d="m26 8 6-5 6 5-2 2h-8Z" fill="#F4D58A" />
    </svg>
  );
}
