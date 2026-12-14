import { expect, test } from "@playwright/test";

test("a plain gateway outage preserves the upload for a manual retry", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 760 });
  await page.goto("/");
  await page.locator(".entry a").first().waitFor();
  const language = page.getByLabel("Lyric language");
  await language.selectOption("hi");

  const received: string[] = [];
  await page.route("**/api/songs?mode=*", async (route) => {
    const request = route.request();
    received.push(new URL(request.url()).searchParams.get("mode")!);
    expect(
      request.postDataBuffer()?.includes(Buffer.from("test audio bytes")),
    ).toBeTruthy();
    if (received.length === 1)
      await route.fulfill({
        status: 503,
        contentType: "text/plain",
        body: "upstream connect error or disconnect/reset before headers",
      });
    else await route.continue();
  });
  await page.locator("input[type=file]").setInputFiles({
    name: "take.mp3",
    mimeType: "audio/mpeg",
    buffer: Buffer.from("test audio bytes"),
  });
  const notice = page.getByRole("alert");
  await expect(notice).toContainText("Can’t reach ChordMap");
  await expect(notice).not.toContainText(/upstream|unexpected token|json/i);
  const retry = notice.getByRole("button", { name: "Retry upload" });
  await expect(retry).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320,
  );
  await language.selectOption("auto");
  expect(received).toEqual(["hi"]);
  await retry.click();
  // A real FastAPI validation error should replace the retry prompt.
  await expect(notice).toContainText("readable");
  await expect(retry).toHaveCount(0);
  expect(received).toEqual(["hi", "hi"]);
});
