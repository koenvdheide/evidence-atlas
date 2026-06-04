import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    fs: {
      allow: [".", "../docs"]
    }
  },
  test: {
    environment: "jsdom",
    testTimeout: 10000,
    setupFiles: ["./src/vitest.setup.ts"]
  }
});
