/** LINE's speech-bubble mark, white with the word in LINE green, for green LINE buttons. */
export function LineMark({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={(size * 28) / 30} viewBox="0 0 30 28" aria-hidden="true">
      <path
        d="M15 1C7.3 1 1 6 1 12.2c0 5.5 4.9 10.1 11.6 11-.3 1.3-1 3-1.9 3.9 2.6-.3 7-2.6 10.5-5.6 3.8-2 6.8-5.4 6.8-9.3C29 6 22.7 1 15 1z"
        fill="#fff"
      />
      <text x="15" y="15.6" textAnchor="middle" fontWeight="900" fontSize="7.6" fill="#06C755">
        LINE
      </text>
    </svg>
  );
}
