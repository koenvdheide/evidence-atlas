import { afterEach, describe, expect, it, vi } from "vitest";

import { fetchCompound, fetchCompounds } from "./api";

describe("api client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("uses structured FastAPI detail text for compound errors", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "compound not found" }), {
        status: 404,
        statusText: "Not Found",
        headers: { "content-type": "application/json" }
      })
    );

    await expect(fetchCompound("missing")).rejects.toThrow(
      "Failed to fetch compound missing: 404 Not Found - compound not found"
    );
  });

  it("uses structured message text for compound list errors", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ message: "database unavailable" }), {
        status: 503,
        statusText: "Service Unavailable",
        headers: { "content-type": "application/json" }
      })
    );

    await expect(fetchCompounds()).rejects.toThrow(
      "Failed to fetch compounds: 503 Service Unavailable - database unavailable"
    );
  });
});
