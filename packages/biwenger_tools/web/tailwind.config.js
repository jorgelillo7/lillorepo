/** Tailwind v3 config for the Biwenger web; compiled by //tools/bazel:tailwind.bzl. */
const plugin = require("tailwindcss/plugin");
const { darkPalette } = require("../../../tools/bazel/tailwind_dark_palette.js");

// The site's tokens, light and dark (DESIGN.md § Tokens). Components in
// tailwind.input.css and the `ink`, `brand`… utilities below read them.
const tokens = {
  light: {
    "--bg": "#f3f6f3", "--surface": "#ffffff", "--surface-2": "#eef2ee",
    "--line": "#dfe5e0", "--line-strong": "#7f8c84",
    "--ink": "#151c18", "--ink-2": "#3f4b44", "--ink-3": "#5d6a62",
    "--bar": "#14532f", "--on-bar": "#ffffff", "--on-bar-2": "#cfe6d7",
    "--brand-fill": "#17603a", "--on-brand": "#ffffff", "--brand-ink": "#17603a",
    "--brand-soft": "#e2f1e6", "--brand-line": "#9ccfae",
    "--gold": "#f6c033", "--on-gold": "#2b1d00", "--gold-ink": "#7a5200", "--gold-soft": "#fcf1cf",
    "--danger-ink": "#b42318", "--danger-soft": "#fdecea",
    "--warn-ink": "#8a4b00", "--warn-soft": "#fdf0d5",
    "--blue-ink": "#1e4fa3", "--blue-soft": "#e3ecfb",
    "--purple-ink": "#6b2a9e", "--purple-soft": "#f1e7fb",
    "--overlay-shadow": "0 12px 32px rgb(21 28 24 / 0.18)",
    // Names the rulebook page's own styles read.
    "--page-bg": "var(--bg)", "--page-text": "var(--ink)", "--card-bg": "var(--surface)",
    "--card-border": "var(--line)", "--nav-text": "var(--ink-2)", "--nav-text-strong": "var(--ink)",
    "--accent": "#17603a", "--accent-bright": "#2f9e5f", "--focus": "#17603a",
    "--tab-bg": "var(--surface-2)", "--tab-text": "var(--ink-3)", "--rule": "var(--line)",
    "--yes": "#2f9e5f", "--no": "#d1352b", "--lift": "0%", "--sink": "0%",
  },
  dark: {
    "--bg": "#0b120e", "--surface": "#131c17", "--surface-2": "#1a2620",
    "--line": "#26332b", "--line-strong": "#6b7d72",
    "--ink": "#edf2ee", "--ink-2": "#c3cfc7", "--ink-3": "#93a399",
    "--bar": "#0f2a1b", "--on-bar": "#ffffff", "--on-bar-2": "#a9cbb6",
    "--brand-fill": "#4fcb86", "--on-brand": "#06200f", "--brand-ink": "#6fdc9c",
    "--brand-soft": "#143222", "--brand-line": "#2f6b48",
    "--gold": "#f6c033", "--on-gold": "#2b1d00", "--gold-ink": "#f8d067", "--gold-soft": "#3a2e0b",
    "--danger-ink": "#ff9d92", "--danger-soft": "#3a1613",
    "--warn-ink": "#f5c069", "--warn-soft": "#3a2a0a",
    "--blue-ink": "#a3c4ff", "--blue-soft": "#16253f",
    "--purple-ink": "#d7b6ff", "--purple-soft": "#2a1b3b",
    "--overlay-shadow": "0 12px 32px rgb(0 0 0 / 0.55)",
    "--accent": "#1f7a4a", "--accent-bright": "#4fcb86", "--focus": "#6fdc9c",
    "--yes": "#4fcb86", "--no": "#ff8073", "--lift": "35%", "--sink": "100%",
  },
};

// Dark mode follows the system; see DESIGN.md § Dark mode.
const palette = darkPalette({
  families: ["gray", "green", "red", "amber", "purple", "blue", "yellow", "orange"],
  neutral: "gray",
  // Cards sit on `white`; 50/100 stay distinguishable for hovers and chips.
  darkNeutral: {
    50: "#18221c", 100: "#1e2a23", 200: "#2c3a32", 300: "#435248", 400: "#66766c",
    500: "#93a399", 600: "#c3cfc7", 700: "#dde5df", 800: "#edf2ee", 900: "#f6f9f7",
    950: "#ffffff",
  },
  darkWhite: "#131c17",
  tokens,
  darkRules: {
    ".prose": {
      "--tw-prose-body": "var(--tw-prose-invert-body)",
      "--tw-prose-headings": "var(--tw-prose-invert-headings)",
      "--tw-prose-lead": "var(--tw-prose-invert-lead)",
      "--tw-prose-links": "var(--tw-prose-invert-links)",
      "--tw-prose-bold": "var(--tw-prose-invert-bold)",
      "--tw-prose-counters": "var(--tw-prose-invert-counters)",
      "--tw-prose-bullets": "var(--tw-prose-invert-bullets)",
      "--tw-prose-hr": "var(--tw-prose-invert-hr)",
      "--tw-prose-quotes": "var(--tw-prose-invert-quotes)",
      "--tw-prose-quote-borders": "var(--tw-prose-invert-quote-borders)",
      "--tw-prose-captions": "var(--tw-prose-invert-captions)",
      "--tw-prose-code": "var(--tw-prose-invert-code)",
      "--tw-prose-pre-code": "var(--tw-prose-invert-pre-code)",
      "--tw-prose-pre-bg": "var(--tw-prose-invert-pre-bg)",
      "--tw-prose-th-borders": "var(--tw-prose-invert-th-borders)",
      "--tw-prose-td-borders": "var(--tw-prose-invert-td-borders)",
    },
    // Photos and covers keep their own colours but stop glaring.
    'img:not([src$=".svg"], .brand__mark)': { filter: "brightness(.92)" },
  },
});

// The light grey ramp, tinted towards the pitch green so the pages still
// written in `gray-*` utilities sit on the same neutrals as the tokens. After
// the palette plugin, so it wins on `:root`; the dark ramp is `darkNeutral`.
const LIGHT_NEUTRAL = {
  50: "246 248 246", 100: "238 242 238", 200: "223 229 224", 300: "201 210 203",
  400: "148 161 153", 500: "93 106 98", 600: "76 88 80", 700: "56 67 60",
  800: "35 44 38", 900: "21 28 24", 950: "11 16 13",
};
const lightNeutral = plugin(({ addBase }) => {
  addBase({
    ":root": Object.fromEntries(
      Object.entries(LIGHT_NEUTRAL).map(([shade, rgb]) => [`--c-gray-${shade}`, rgb]),
    ),
  });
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
        gold: { DEFAULT: token("gold"), ink: token("gold-ink"), soft: token("gold-soft") },
        danger: { DEFAULT: token("danger-ink"), soft: token("danger-soft") },
        warn: { DEFAULT: token("warn-ink"), soft: token("warn-soft") },
      },
      fontFamily: {
        sans: ["Figtree", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        display: ["Oswald", "Arial Narrow", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [require("@tailwindcss/typography"), palette.plugin, lightNeutral],
};
