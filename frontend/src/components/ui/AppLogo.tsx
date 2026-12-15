/** The app icon (a bold S whose top end bounces into a ball), the same art as public/icon.svg. */
export function AppLogo({ size = 40 }: { size?: number }) {
  return (
    <svg className="app-logo" width={size} height={size} viewBox="0 0 1024 1024" aria-hidden="true">
      <defs>
        <linearGradient id="app-logo-bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#3a74ff" />
          <stop offset="1" stopColor="#1546cc" />
        </linearGradient>
      </defs>
      <rect width="1024" height="1024" rx="228" fill="url(#app-logo-bg)" />
      <path
        d="M640 380c-30-60-90-92-160-92-90 0-150 50-150 116 0 150 330 100 330 250 0 74-70 122-168 122-82 0-146-34-176-96"
        fill="none"
        stroke="#fff"
        strokeWidth="110"
        strokeLinecap="round"
      />
      <circle cx="726" cy="262" r="70" fill="#ffc531" />
    </svg>
  );
}
