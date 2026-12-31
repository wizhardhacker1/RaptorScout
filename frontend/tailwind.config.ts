import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0F1112",
        surface: "#181C1F",
        raised: "#22272B",
        ink: "#FFFFFF",
        mute: "#A7AEB3",
        line: "#2C3237",
      },
      fontFamily: {
        sans: ["var(--font-display)", "Avenir Next", "Segoe UI", "sans-serif"],
        display: ["var(--font-display)", "Avenir Next", "Segoe UI", "sans-serif"],
      },
      borderRadius: {
        panel: "1.25rem",
      },
    },
  },
  plugins: [],
};

export default config;
