import { resolve } from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  define: {
    "import.meta.env.VITE_EXTENSION_DEV_RELOAD": JSON.stringify(process.env.VITE_EXTENSION_DEV_RELOAD || "false"),
    "import.meta.env.VITE_EXTENSION_RELOAD_URL": JSON.stringify(process.env.VITE_EXTENSION_RELOAD_URL || ""),
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: {
      input: {
        "side-panel": resolve(__dirname, "side-panel.html"),
        "background/index": resolve(__dirname, "src/background/index.ts"),
        "content/index": resolve(__dirname, "src/content/index.ts"),
      },
      output: {
        entryFileNames: "[name].js",
        chunkFileNames: "assets/[name]-[hash].js",
        assetFileNames: "assets/[name]-[hash][extname]",
      },
    },
  },
});
