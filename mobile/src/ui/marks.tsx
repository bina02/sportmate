import Svg, { Circle, Defs, LinearGradient, Path, Rect, Stop, Text as SvgText } from "react-native-svg";

/** The app icon (a bold S whose top end bounces into a ball), the same art as the web's icon.svg. */
export function AppLogo({ size = 40 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 1024 1024">
      <Defs>
        <LinearGradient id="app-logo-bg" x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor="#3a74ff" />
          <Stop offset="1" stopColor="#1546cc" />
        </LinearGradient>
      </Defs>
      <Rect width="1024" height="1024" rx="228" fill="url(#app-logo-bg)" />
      <Path
        d="M640 380c-30-60-90-92-160-92-90 0-150 50-150 116 0 150 330 100 330 250 0 74-70 122-168 122-82 0-146-34-176-96"
        fill="none"
        stroke="#fff"
        strokeWidth="110"
        strokeLinecap="round"
      />
      <Circle cx="726" cy="262" r="70" fill="#ffc531" />
    </Svg>
  );
}

/** LINE's speech-bubble mark, white with the word in LINE green, for green LINE buttons. */
export function LineMark({ size = 22 }: { size?: number }) {
  return (
    <Svg width={size} height={(size * 28) / 30} viewBox="0 0 30 28">
      <Path
        d="M15 1C7.3 1 1 6 1 12.2c0 5.5 4.9 10.1 11.6 11-.3 1.3-1 3-1.9 3.9 2.6-.3 7-2.6 10.5-5.6 3.8-2 6.8-5.4 6.8-9.3C29 6 22.7 1 15 1z"
        fill="#fff"
      />
      <SvgText x="15" y="15.6" textAnchor="middle" fontWeight="900" fontSize="7.6" fill="#06C755">
        LINE
      </SvgText>
    </Svg>
  );
}

/** The X (formerly Twitter) logo, white, for the "share on X" button. */
export function XMark({ size = 16 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      <Path
        d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"
        fill="#fff"
      />
    </Svg>
  );
}

/** Google's standard multicolor "G", as its sign-in branding guidelines require. */
export function GoogleG({ size = 18 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 48 48">
      <Path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <Path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <Path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <Path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </Svg>
  );
}
