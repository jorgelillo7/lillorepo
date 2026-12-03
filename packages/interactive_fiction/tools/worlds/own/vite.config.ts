import { defineConfig } from "vite";

/** Folders outside this one that the page may read (room files, worlds), from OWN3D_ALLOW, colon-separated. */
const allow = (process.env.OWN3D_ALLOW ?? "").split(":").filter(Boolean);

export default defineConfig({
  server: { port: 5320, strictPort: true, fs: { allow: [".", "../../..", ...allow] } },
});
