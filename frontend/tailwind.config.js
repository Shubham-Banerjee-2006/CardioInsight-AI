/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ['"Inter Variable"', "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"] },
      colors: {
        navy: { 950: "#06142A", 900: "#0B1F3A", 800: "#12294A", 700: "#1C3A63", 600: "#2B4F80", 100: "#E3E9F2", 50: "#F1F5FA" },
        teal: { 50: "#E8F8F9", 100: "#C9EEF1", 500: "#14B1BF", 600: "#0E9AA7", 700: "#0B7F8A", 800: "#0A6670" },
        mint: { 50: "#ECF8F2", 500: "#2E9E73", 600: "#238360", 700: "#1B684B" },
        warn: { 50: "#FEF6E7", 100: "#FDE8BF", 500: "#D97706", 600: "#B45F04", 700: "#8F4A03" },
        danger: { 50: "#FDEDED", 500: "#DC2626", 600: "#B91C1C", 700: "#991B1B" },
      },
      boxShadow: { card: "0 1px 2px rgba(11,31,58,.05), 0 4px 16px rgba(11,31,58,.05)", pop: "0 10px 30px rgba(11,31,58,.14)" },
      borderRadius: { xl: "0.875rem", "2xl": "1.125rem" },
      keyframes: {
        fadeIn: { from: { opacity: 0, transform: "translateY(4px)" }, to: { opacity: 1, transform: "none" } },
        shimmer: { "100%": { transform: "translateX(100%)" } },
      },
      animation: { "fade-in": "fadeIn .25s ease-out both" },
    },
  },
  plugins: [],
};
