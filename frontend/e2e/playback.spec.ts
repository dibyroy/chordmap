import { test, expect } from "@playwright/test";

test("the lyric playhead and bar clock follow the audio position, seeks and meter changes", async ({
  page,
  request,
}) => {
  const songs = await (await request.get("/api/songs")).json();
  const song = songs.find((s: { sample: string }) => s.sample === "fishin");
  await page.goto("/#" + song.id);
  const cursor = page.locator(".sheetCursor");
  const seek = page.getByLabel("Seek", { exact: true });
  const parts = page.locator(".lyric");
  await expect(parts.first()).toBeVisible();
  const point = await parts.evaluateAll((els) =>
    els
      .map((e) => {
        const target = e as HTMLElement;
        return {
          a: Number(target.dataset.from),
          b: Number(target.dataset.until),
        };
      })
      .find(({ a, b }) => b - a > 0.4 && a > 2),
  );
  expect(point).toBeTruthy();
  const { a, b } = point!;
  const scrub = async (t: number) => {
    await seek.fill(t.toFixed(2));
    await seek.blur();
  };
  const offset = () =>
    cursor.evaluate((el) => {
      const r = el.getBoundingClientRect();
      const word = Array.from(document.querySelectorAll(".lyric.active")).find(
        (e) => {
          const w = e.getBoundingClientRect();
          return (
            r.top <= w.top + 4 &&
            r.bottom >= w.bottom - 4 &&
            r.left >= w.left - 2 &&
            r.left <= w.right + 2
          );
        },
      );
      return word ? r.left - word.getBoundingClientRect().left : -1;
    });
  await scrub(a + (b - a) * 0.15);
  await expect.poll(offset).toBeGreaterThanOrEqual(0);
  const sung = page.locator(".sung .playingBar");
  await expect(sung.locator(".measureLyrics")).toBeVisible();
  const currentTick = page.locator(".countTicks [aria-current]");
  await expect(sung.locator(".beatNow")).toHaveText(
    (await currentTick.innerText()).trim(),
  );
  const start = await offset();
  await scrub(a + (b - a) * 0.75);
  await expect.poll(offset).toBeGreaterThan(start);
  const beatTimes = () =>
    page
      .locator(".measureBeats button")
      .evaluateAll((nodes) =>
        nodes.map((n) => Number(n.getAttribute("data-time"))),
      );
  const withLyrics = await beatTimes();
  const target = sung.locator(".measureBeats button").first();
  const expected = Number(await target.getAttribute("data-time"));
  await target.click();
  await expect
    .poll(() => page.locator("audio").evaluate((el) => el.currentTime))
    .toBeCloseTo(expected, 2);
  await expect(sung.locator(".beatNow")).toHaveText("1");
  await page.getByLabel("Playback speed").selectOption("0.5");
  await scrub(a + 0.04);
  await page.getByRole("button", { name: "Play", exact: true }).click();
  const pos = await cursor.evaluate((n) => n.getAttribute("style"));
  await expect
    .poll(() => cursor.evaluate((n) => n.getAttribute("style")))
    .not.toEqual(pos);
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  const grid = page.getByRole("button", { name: "Grid", exact: true });
  await grid.click();
  expect(await beatTimes()).toEqual(withLyrics);
  await expect(page.locator(".measureLyrics")).toHaveCount(0);
  const meter = page.getByLabel("Time signature");
  await meter.selectOption("4/4");
  const playing = page.locator(".meterBar.playingBar");
  await expect(playing.locator(".measureBeats button")).toHaveCount(4);
  await playing.locator(".measureBeats button").nth(2).click();
  await expect(page.locator(".countTicks [aria-current]")).toHaveText("3");
  await expect(playing.locator(".beatNow")).toHaveText("3");
  await page.getByRole("button", { name: "Set beat 1" }).click();
  await expect(playing.locator(".beatNow")).toHaveText("1");
  await meter.selectOption("3/4");
  await expect(playing.locator(".measureBeats button")).toHaveCount(3);
  await meter.selectOption("6/8");
  await page.getByLabel("Detected pulse unit").selectOption("3");
  await expect(playing.locator(".measureBeats button")).toHaveCount(6);
  await page.reload();
  await expect(meter).toHaveValue("6/8");
  await expect(page.getByLabel("Detected pulse unit")).toHaveValue("3");
  await page.getByRole("button", { name: "Reset beat 1" }).click();
  await grid.click();
  await scrub(a + (b - a) * 0.5);
  await expect.poll(offset).toBeGreaterThanOrEqual(0);
  await page.emulateMedia({ media: "print" });
  await expect(cursor).toBeHidden();
});
