import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    fs: {
      allow: [".", "../docs"]
    }
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/vitest.setup.ts"]
  }
});
