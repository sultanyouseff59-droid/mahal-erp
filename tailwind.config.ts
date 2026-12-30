import type { Config } from "tailwindcss";
const c = (n: string) => `rgb(var(--${n}) / <alpha-value>)`;
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      boxShadow: { card: "0 8px 30px -12px rgba(0,0,0,.45)" },
      colors: { bg: c("bg"), panel: c("panel"), panel2: c("panel2"), line: c("line"), ink: c("ink"), mute: c("mute"), accent: c("accent"), accentink: c("accentink"), ok: c("ok"), warn: c("warn"), bad: c("bad"), field: c("field"), soft: c("soft"), lav: c("lav"), lav2: c("lav2"), hot: c("hot"), warnbg: c("warnbg"), warntx: c("warntx"), okbg: c("okbg"), badbg: c("badbg"), orgbg: c("orgbg"), overbg: c("overbg") },
    },
    fontFamily: { sans: ["MahalUI", "MahalUIAr", "Segoe UI", "Tahoma", "Arial", "sans-serif"] },
  },
  plugins: [],
};
export default config;
