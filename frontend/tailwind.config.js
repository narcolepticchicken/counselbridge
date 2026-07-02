/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ["class"],
  content: [
    "./index.html",
    "./src/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          DEFAULT: "#1e293b", // slate-800
          foreground: "#f8fafc", // slate-50
        },
        secondary: {
          DEFAULT: "#78716c", // warm gray (stone-500)
          foreground: "#fafaf9", // stone-50
        },
        accent: {
          DEFAULT: "#d97706", // amber-600
          foreground: "#fffbeb", // amber-50
        },
        success: {
          DEFAULT: "#059669", // emerald-600
          foreground: "#ecfdf5", // emerald-50
        },
        warning: {
          DEFAULT: "#f59e0b", // amber-500
          foreground: "#fffbeb", // amber-50
        },
        danger: {
          DEFAULT: "#dc2626", // red-600
          foreground: "#fef2f2", // red-50
        },
        background: "#f8fafc", // slate-50
        foreground: "#0f172a", // slate-900
        card: {
          DEFAULT: "#ffffff",
          foreground: "#0f172a",
        },
        border: "#e2e8f0", // slate-200
        input: "#e2e8f0",
        ring: "#d97706",
        muted: {
          DEFAULT: "#f1f5f9", // slate-100
          foreground: "#64748b", // slate-500
        },
        destructive: {
          DEFAULT: "#dc2626",
          foreground: "#fef2f2",
        },
        popover: {
          DEFAULT: "#ffffff",
          foreground: "#0f172a",
        },
      },
      borderRadius: {
        lg: "0.625rem",
        md: "0.375rem",
        sm: "0.25rem",
      },
      fontFamily: {
        sans: [
          "Inter",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
      },
      fontSize: {
        "2xs": ["0.625rem", { lineHeight: "0.875rem" }],
      },
      keyframes: {
        "accordion-down": {
          from: { height: "0" },
          to: { height: "var(--radix-accordion-content-height)" },
        },
        "accordion-up": {
          from: { height: "var(--radix-accordion-content-height)" },
          to: { height: "0" },
        },
      },
      animation: {
        "accordion-down": "accordion-down 0.2s ease-out",
        "accordion-up": "accordion-up 0.2s ease-out",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
