import { expect, test } from "@playwright/test";
test("practice an analyzed recording, edit, undo, transpose and export", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator(".entry a").first().click();
  await expect(page.locator(".lyric").first()).toBeVisible();
  await expect(page.locator(".instrumental").first()).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await expect(page.locator(".sheet")).toHaveScreenshot("sheet.png", {
    maxDiffPixelRatio: 0.005,
  });
  const word = page.locator(".lyric").first();
  await word.click();
  await expect(word).toHaveClass(/active/);
  await expect(page.locator(".chord.active")).toHaveCount(1);
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect
    .poll(() =>
      page.locator("audio").evaluate((el: HTMLAudioElement) => el.currentTime),
    )
    .toBeGreaterThan(11.2);
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await page.locator(".chord").nth(1).click();
  await expect(page.locator(".diagram svg[role=img]")).toBeVisible();
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  const originalChord = page.locator(".chord").nth(1);
  const start = await originalChord.getAttribute("data-start");
  const before = await originalChord.innerText();
  await originalChord.click();
  const matches = page.getByRole("group", { name: "Other chord matches" });
  await expect(matches.locator("button")).toHaveCount(2);
  const choice = matches.locator("button").first();
  const suggested = await choice.innerText();
  expect(suggested).not.toBe(before);
  await choice.click();
  await expect(page.getByLabel("Chord", { exact: true })).toHaveValue(
    suggested,
  );
  await page.getByText("Apply", { exact: true }).click();
  await expect(originalChord).toHaveText(suggested);
  await expect(originalChord).toHaveAttribute("data-start", start!);
  await page.getByLabel("Undo").click();
  await expect(originalChord).toHaveText(before);
  await word.click();
  await page.getByLabel("Word", { exact: true }).fill("Sustained");
  await page.getByText("Apply", { exact: true }).click();
  await expect(word).toHaveText("Sustained");
  await page.getByLabel("Undo").click();
  await expect(word).not.toHaveText("Sustained");
  await page.getByLabel("Redo").click();
  await expect(word).toHaveText("Sustained");
  const idBefore = page.url().split("#")[1];
  const ref = (await (await page.request.get("/api/songs/" + idBefore)).json())
    .analysis.words[0];
  for (const t of [0.33, 0.66].map(
    (f) => ref.start + (ref.end - ref.start) * f,
  )) {
    await page.getByText("Add chord").click();
    await page.getByLabel("Chord", { exact: true }).fill("F#maj7/C#");
    await page.getByLabel("Start (s)").fill(String(t));
    await page.getByText("Apply", { exact: true }).click();
    await expect(page.locator(".editor")).toHaveCount(0);
  }
  await page.getByLabel("Transpose up").click();
  await expect(
    page.locator(".chord").filter({ hasText: "Gmaj7/D" }),
  ).toHaveCount(2);
  for (const width of [320, 390, 768, 1360]) {
    await page.setViewportSize({ width, height: 860 });
    const issues = await page.evaluate(() => {
      const nodes = [...document.querySelectorAll(".chord")],
        rects = nodes.map((n) => n.getBoundingClientRect());
      const overlap = rects.some((r, i) =>
        rects
          .slice(i + 1)
          .some(
            (b) =>
              r.left < b.right &&
              r.right > b.left &&
              r.bottom > b.top &&
              r.top < b.bottom,
          ),
      );
      const offset = nodes.some((n, i) => {
        const lyric = n
          .parentElement!.querySelector(".lyric")
          ?.getBoundingClientRect();
        return (
          lyric &&
          (Math.abs(lyric.left - rects[i].left) > 1 ||
            rects[i].bottom > lyric.top + 1)
        );
      });
      return [
        overlap,
        !!offset,
        document.documentElement.scrollWidth > innerWidth,
      ];
    });
    expect(issues).toEqual([false, false, false]);
  }
  await page.reload();
  await expect(word).toHaveText("Sus");
  await page.getByText("Export", { exact: true }).click();
  const dl = page.waitForEvent("download");
  await page.getByText("JSON", { exact: true }).click();
  const file = await (await dl).path();
  const data = JSON.parse((await import("node:fs")).readFileSync(file, "utf8"));
  expect(data.analysis.words[0].text).toBe("Sustained");
  expect(data.analysis.chords.some((c) => c.symbol === "F#maj7/C#")).toBe(true);
});
test("reject malformed audio", async ({ page }) => {
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles({
    name: "broken.mp3",
    mimeType: "audio/mpeg",
    buffer: Buffer.from("text"),
  });
  await expect(page.getByRole("alert")).toContainText("readable");
});

test("upload a new MP3 through the worker, cache, retry and delete it", async ({
  page,
  request,
}) => {
  test.skip(!process.env.AUDIO_E2E, "Set AUDIO_E2E=1 to run local inference.");
  test.setTimeout(600000);
  const cp = await import("node:child_process");
  const clip = cp.execFileSync("ffmpeg", [
    "-v",
    "error",
    "-i",
    "../backend/samples/fishin.mp3",
    "-ss",
    "7",
    "-t",
    "18",
    "-metadata",
    "title=Worker test",
    "-f",
    "mp3",
    "pipe:1",
  ]);
  await page.goto("/");
  const file = { name: "worker.mp3", mimeType: "audio/mpeg", buffer: clip };
  await page.locator("input[type=file]").setInputFiles(file);
  await expect(page.locator(".progress")).toBeVisible();
  await page.getByText("Cancel", { exact: true }).click();
  await page.getByText("Try again", { exact: true }).click();
  await expect(page.locator(".progress .signal")).toBeVisible();
  await expect(page.locator(".phases [aria-current]")).toHaveCount(1);
  await expect(page.locator(".forming canvas.signal")).toBeVisible({
    timeout: 500000,
  });
  await expect(page.locator(".forming")).toHaveCount(0);

  await expect(page.locator(".lyric").first()).toBeVisible({ timeout: 500000 });
  await expect(page.locator(".chord").first()).toBeVisible();
  const id = page.url().split("#")[1];
  await page.getByText("Library", { exact: true }).click();
  await page.locator("input[type=file]").setInputFiles(file);
  await expect(page.locator(".sheet")).toBeVisible();
  expect(page.url()).toContain(id);
  await expect(page.locator(".forming")).toHaveCount(0);
  const entry = await (await request.get("/api/songs/" + id)).json();
  expect(entry.analysis.words.length).toBeGreaterThan(5);
  expect(entry.analysis.chords.length).toBeGreaterThan(1);
  expect(
    entry.analysis.chords.some(
      (c: { alternatives: string[] }) => c.alternatives.length === 2,
    ),
  ).toBe(true);
  console.log(
    "Audio test",
    entry.analysis.words.length,
    entry.analysis.chords.length,
    entry.analysis.seconds,
    entry.analysis.warnings,
  );
  expect((await request.delete("/api/songs/" + id)).ok()).toBeTruthy();
});

test("starts dark, preserves a light theme choice and respects reduced motion", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await page.goto("/");
  const root = page.locator("html");
  await expect(root).toHaveAttribute("data-theme", "dark");
  const signal = page.locator(".hero canvas");
  await expect(signal).toBeVisible();
  const capture = () =>
    signal.evaluate((c: HTMLCanvasElement) => c.toDataURL());
  await expect
    .poll(() => signal.evaluate((c: HTMLCanvasElement) => c.width))
    .toBeGreaterThan(320);
  const still = await capture();
  await page.evaluate(
    () =>
      new Promise((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(resolve)),
      ),
  );
  expect(await capture()).toEqual(still);
  await page.getByLabel("Switch theme").click();
  await expect(root).toHaveAttribute("data-theme", "light");
  expect(await capture()).not.toEqual(still);
  await page.reload();
  await expect(root).toHaveAttribute("data-theme", "light");
  await page.locator(".entry a").first().click();
  await expect(page.locator(".lyric").first()).toBeVisible();
  await expect(page.locator(".forming")).toHaveCount(0);
});

test("keeps the library and practice tools within a phone viewport", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 320, height: 760 });
  await page.goto("/");
  await expect(page.locator(".entry a").first()).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Upload audio" }),
  ).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320,
  );
  await page.locator(".entry a").first().click();
  await expect(page.locator(".lyric").first()).toBeVisible();
  await page.getByRole("button", { name: "Review", exact: true }).click();
  await expect(page.locator(".notice").first()).toBeVisible();
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.locator(".chord").nth(1).click();
  await expect(page.locator(".editor")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320,
  );
});

test("offers languages on upload and on a saved sheet without overwriting it on cancel", async ({
  page,
}) => {
  await page.goto("/");
  const picker = page.getByLabel("Lyric language");
  await expect(picker).toHaveValue("auto");
  await picker.selectOption("hi");
  await expect(picker).toHaveValue("hi");
  await page.locator(".entry a").first().click();
  await expect(page.locator('.sheet .lyric[lang="en"]').first()).toBeVisible();
  await page.locator("button[aria-label^='Options']").click();
  await page.getByRole("button", { name: "Reanalyze" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expect(picker).toHaveValue("auto");
  await expect(dialog).toContainText("Roman letters");
  await picker.selectOption("mixed");
  await expect(dialog).toContainText("each passage");
  await picker.selectOption("instrumental");
  await expect(dialog).toContainText("Skip lyric transcription");
  await dialog.getByText("Cancel").click();
  await expect(dialog).toHaveCount(0);
  await expect(page.locator(".sheet")).toBeVisible();
});
