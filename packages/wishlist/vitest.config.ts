import { defineConfig } from "vitest/config";

// Wrangler bundles an imported .html file as its text; the tests load it the same way.
export default defineConfig({
  plugins: [
    {
      name: "html-as-text",
      transform: (code, id) => (id.endsWith(".html") ? `export default ${JSON.stringify(code)};` : undefined),
    },
  ],
});
