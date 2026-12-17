/** @type {import('tailwindcss').Config} */
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: v("bg"), panel: v("panel"), card: v("card"), line: v("line"), fg: v("fg"), muted: v("muted"),
        brand: { DEFAULT: "#3b82f6", 600: "#2563eb", 700: "#1d4ed8" }, cyan: { DEFAULT: "#22d3ee" },
        ok: "#10b981", warn: "#f59e0b", bad: "#ef4444",
      },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"], mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"] },
      boxShadow: { glow: "0 0 0 1px rgb(59 130 246 / .35), 0 8px 30px rgb(59 130 246 / .15)" },
      keyframes: { shimmer: { "100%": { transform: "translateX(100%)" } }, pulseRing: { "0%": { boxShadow: "0 0 0 0 rgb(239 68 68 / .5)" }, "100%": { boxShadow: "0 0 0 10px rgb(239 68 68 / 0)" } } },
      animation: { pulseRing: "pulseRing 1.6s ease-out infinite" },
    },
  },
  plugins: [],
};
