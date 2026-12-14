import { afterEach, expect, it, vi } from "vitest";
import { api } from "./api";

afterEach(() => vi.unstubAllGlobals());

it.each([
  [502, "text/html", "<html>Bad Gateway</html>", "reach ChordMap", true],
  [503, "application/json", "upstream connect error", "reach ChordMap", true],
  [504, "text/plain", "", "too long", true],
  [413, "text/plain", "payload too large", "too large", false],
  [403, "text/html", "Forbidden", "Access", false],
  [200, "text/html", "<html>proxy</html>", "unexpected response", true],
  [200, "application/json", "{}", "unexpected response", true],
  [200, "application/json", "", "unexpected response", true],
  [
    422,
    "application/json; charset=utf-8",
    '{"detail":"Unreadable audio"}',
    "Unreadable audio",
    false,
  ],
] as const)(
  "handles %i %s upload responses",
  async (status, type, raw, text, retryable) => {
    vi.stubGlobal(
      "fetch",
      async () =>
        new Response(raw, { status, headers: { "Content-Type": type } }),
    );
    await expect(api("", "POST", new FormData())).rejects.toMatchObject({
      message: expect.stringContaining(text),
      retryable,
    });
  },
);

it("distinguishes lost connectivity from invalid audio", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
  );
  await expect(api()).rejects.toMatchObject({
    retryable: true,
    message: expect.stringContaining("reach ChordMap"),
  });
});
