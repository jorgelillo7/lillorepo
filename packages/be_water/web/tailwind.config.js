/** Tailwind v3 config for Be Water; compiled by //tools/bazel:tailwind.bzl. */
const { darkPalette } = require("../../../tools/bazel/tailwind_dark_palette.js");

// The site's tokens, light and dark (DESIGN.md § Tokens). Components in
// tailwind.input.css and the `ink`, `brand`… utilities below read them.
// `--tN-*` is mineralization class N: 0 unknown, 1 muy débil … 4 muy fuerte.
const tokens = {
  light: {
    "--bg": "#f3f7fa", "--surface": "#ffffff", "--surface-2": "#e9f0f5",
    "--line": "#d9e3ea", "--line-strong": "#7d8f9d",
    "--ink": "#0f2233", "--ink-2": "#3a4d5c", "--ink-3": "#566979",
    "--bar": "#0b3a66", "--on-bar": "#ffffff", "--on-bar-2": "#c5d9ea",
    "--brand-fill": "#0a5a9c", "--on-brand": "#ffffff", "--brand-ink": "#0a5a9c",
    "--brand-soft": "#e1eef8", "--brand-line": "#9cc3e3",
    "--fav": "#c0263e", "--fav-soft": "#fbe7ea",
    "--danger-ink": "#b42318", "--danger-soft": "#fdecea",
    "--warn-ink": "#8a4b00", "--warn-soft": "#fdf0d5",
    "--ok-ink": "#0f6e63", "--ok-soft": "#dcf1ec",
    "--focus": "#0a5a9c",
    "--overlay-shadow": "0 12px 32px rgb(15 34 51 / 0.18)",
    "--t0-ink": "#566979", "--t0-soft": "#e9eef2", "--t0-fill": "#8a9aa7",
    "--t1-ink": "#1b6aa0", "--t1-soft": "#e2f0fa", "--t1-fill": "#4ba3dd",
    "--t2-ink": "#0f6e63", "--t2-soft": "#dcf1ec", "--t2-fill": "#2fa591",
    "--t3-ink": "#8a5300", "--t3-soft": "#fbefd6", "--t3-fill": "#d99a2b",
    "--t4-ink": "#a3362a", "--t4-soft": "#fbe4e0", "--t4-fill": "#d0594b",
  },
  dark: {
    "--bg": "#08131d", "--surface": "#0f1e2b", "--surface-2": "#162838",
    "--line": "#22374a", "--line-strong": "#6a8296",
    "--ink": "#e8f0f6", "--ink-2": "#bccbd7", "--ink-3": "#8ea3b4",
    "--bar": "#0a2742", "--on-bar": "#ffffff", "--on-bar-2": "#a9c4dc",
    "--brand-fill": "#5fb0ee", "--on-brand": "#04192b", "--brand-ink": "#7cc0f2",
    "--brand-soft": "#12314c", "--brand-line": "#2b5578",
    "--fav": "#ff8b9b", "--fav-soft": "#3a1820",
    "--danger-ink": "#ff9d92", "--danger-soft": "#3a1613",
    "--warn-ink": "#f5c069", "--warn-soft": "#3a2a0a",
    "--ok-ink": "#63d1bd", "--ok-soft": "#0f3530",
    "--focus": "#7cc0f2",
    "--overlay-shadow": "0 12px 32px rgb(0 0 0 / 0.55)",
    "--t0-ink": "#9fb0bd", "--t0-soft": "#1b2b38", "--t0-fill": "#6d8091",
    "--t1-ink": "#7cc0f2", "--t1-soft": "#12314c", "--t1-fill": "#4ba3dd",
    "--t2-ink": "#63d1bd", "--t2-soft": "#0f3530", "--t2-fill": "#2fa591",
    "--t3-ink": "#f2c066", "--t3-soft": "#3a2a0a", "--t3-fill": "#d99a2b",
    "--t4-ink": "#ff9d8f", "--t4-soft": "#3d1a15", "--t4-fill": "#d0594b",
  },
};

// Dark mode follows the system; see DESIGN.md § Dark mode. Only `white` and
// the slate ramp are remapped: the templates are written in tokens.
const palette = darkPalette({
  families: ["slate"],
  neutral: "slate",
  darkNeutral: {
    50: "#08131d", 100: "#162838", 200: "#22374a", 300: "#3a5165", 400: "#6a8296",
    500: "#8ea3b4", 600: "#bccbd7", 700: "#d6e1ea", 800: "#e8f0f6", 900: "#f4f8fb",
    950: "#ffffff",
  },
  darkWhite: "#0f1e2b",
  tokens,
  // Bottle photos are shot on white; dim them so they do not glare.
  darkRules: { 'img:not([src$=".svg"], .brand__mark)': { filter: "brightness(.9)" } },
});

const token = (name) => `var(--${name})`;

module.exports = {
  content: {
    relative: true,
    files: ["./templates/**/*.html", "./static/**/*.js", "./**/*.py"],
  },
  theme: {
    extend: {
      colors: {
        ...palette.colors,
        bg: token("bg"),
        surface: { DEFAULT: token("surface"), 2: token("surface-2") },
        line: { DEFAULT: token("line"), strong: token("line-strong") },
        ink: { DEFAULT: token("ink"), 2: token("ink-2"), 3: token("ink-3") },
        brand: {
          DEFAULT: token("brand-ink"), fill: token("brand-fill"), on: token("on-brand"),
          soft: token("brand-soft"), line: token("brand-line"),
        },
        danger: { DEFAULT: token("danger-ink"), soft: token("danger-soft") },
        warn: { DEFAULT: token("warn-ink"), soft: token("warn-soft") },
        ok: { DEFAULT: token("ok-ink"), soft: token("ok-soft") },
      },
      fontFamily: {
        sans: ["Instrument Sans", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
      },
    },
  },
  plugins: [palette.plugin],
};
