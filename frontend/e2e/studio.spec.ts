import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";

test("batch upload keeps successful songs and retries only transient failures", async ({
  page,
  request,
}) => {
  const songs = await (await request.get("/api/songs")).json();
  const names: string[] = [];
  await page.route("**/api/songs?mode=hi", async (route) => {
    const file = route
      .request()
      .postDataBuffer()!
      .toString()
      .match(/filename="([^"]+)"/)![1];
    names.push(file);
    if (file === "second.mp3" && names.length === 2)
      return route.fulfill({ status: 503, body: "offline" });
    await route.fulfill({ json: songs[0] });
  });
  await page.goto("/");
  await page.getByLabel("Lyric language").selectOption("hi");
  await page.locator("input[type=file]").setInputFiles(
    ["first.mp3", "second.mp3", "third.mp3"].map((name) => ({
      name,
      mimeType: "audio/mpeg",
      buffer: Buffer.from("clip"),
    })),
  );
  await expect(page.getByRole("alert")).toContainText("second.mp3");
  await expect(page.locator(".library")).toBeVisible();
  await page.getByText("Retry upload").click();
  await expect(page.locator(".sheet")).toBeVisible();
  expect(names).toEqual(["first.mp3", "second.mp3", "third.mp3", "second.mp3"]);
});

test("keyboard cues, A–B playback, saved rhythm grid, review, hearing a shape and print", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.locator(".entry a").first().click();
  const audio = page.locator("audio");
  await expect(page.locator(".sheet")).toBeVisible();
  const position = () => audio.evaluate((p: HTMLAudioElement) => p.currentTime);
  await expect
    .poll(() => audio.evaluate((p: HTMLAudioElement) => p.readyState))
    .toBeGreaterThan(0);
  await page.keyboard.press("ArrowRight");
  await expect.poll(position).toBeGreaterThan(0);
  await page.keyboard.press("ArrowLeft");
  await expect.poll(position).toBeLessThan(0.1);
  await page.keyboard.press("[");
  await page.getByLabel("Seek").fill("0.65");
  await page.getByLabel("Seek").blur();
  await page.keyboard.press("]");
  await expect(page.getByLabel("Clear loop")).toBeVisible();
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(position, { intervals: [40] }).toBeGreaterThan(0.35);
  await expect.poll(position, { intervals: [40] }).toBeLessThan(0.28);
  await page.getByLabel("Pause").click();
  await page.keyboard.press("Escape");
  await expect(page.locator(".loopWindow")).toHaveCount(0);
  await page.getByLabel("Playback speed").selectOption("0.75");
  await page.getByLabel("Chord arrangement").selectOption("rhythm");
  await page.getByRole("button", { name: "Grid", exact: true }).click();
  await page.reload();
  await expect(page.getByLabel("Playback speed")).toHaveValue("0.75");
  await expect(page.getByLabel("Chord arrangement")).toHaveValue("rhythm");
  await expect(page.locator(".gridSheet")).toBeVisible();
  const held = page.locator(".sustain").first();
  await held.click();
  await expect(page.locator(".playingBar .sustain").first()).toBeVisible();
  await expect(page.locator(".lyric")).toHaveCount(0);
  await page.getByRole("button", { name: "Review", exact: true }).click();
  await expect(page.getByLabel("Chord arrangement")).toHaveValue("full");
  await page.getByLabel("Next flagged chord").click();
  await page.getByRole("button", { name: "Correct", exact: true }).click();
  await expect(page.locator(".editor")).toBeVisible();
  await page.getByRole("button", { name: /^Hear / }).click();
  const time = page.getByLabel("Start (s)");
  const start = Number(await time.inputValue());
  await page.getByRole("button", { name: "+50 ms" }).click();
  expect(Number(await time.inputValue())).toBeCloseTo(start + 0.05, 3);
  await page.getByText("Snap to beat").click();
  await page.getByLabel("Close editor").click();
  await page.getByRole("button", { name: "Done", exact: true }).click();
  await page.getByRole("button", { name: "Review", exact: true }).click();
  await page.emulateMedia({ media: "print" });
  await expect(page.locator("footer")).toBeHidden();
  await expect(page.locator(".sheet")).toBeVisible();
  await expect(page.locator(".toolbar")).toBeHidden();
  expect(errors).toEqual([]);
});

test("a broken event stream still reaches a playable draft and preserves the audio element on completion", async ({
  page,
  request,
}) => {
  const songs = await (await request.get("/api/songs")).json();
  const song = songs.find((s: { sample: string }) => s.sample === "fishin");
  const base = "/api/songs/" + song.id;
  const done = await (await request.get(base)).json();
  const initial = {
    ...song,
    stage: "Transcribing vocals",
    status: "running",
    started: Date.now() / 1000 - 6,
  };
  const draft = {
    ...initial,
    draft: true,
    through: 12,
    revision: 3,
    live: { lines: [{ start: 7.25, text: "A test phrase" }], wordCount: 3 },
    analysis: { ...done.analysis, words: [] },
  };
  let state = 0;
  await page.route("**/api/songs", (route) =>
    route.fulfill({
      json: [
        [initial, { ...draft, live: undefined, analysis: undefined }, done][
          state
        ],
      ],
    }),
  );
  await page.route("**" + base, (route) =>
    route.fulfill({ json: [initial, draft, done][state] }),
  );
  await page.route("**" + base + "/events", (route) => route.abort());
  await page.goto("/#" + song.id);
  await expect(page.getByRole("status")).toContainText("Transcribing vocals");
  state = 1;
  await expect(page.getByText("Play chords now")).toBeVisible({
    timeout: 12000,
  });
  await expect(page.locator(".liveLine time")).toHaveText("0:07");
  await expect(page.locator(".liveLine span")).toHaveText("A test phrase");
  await page.reload();
  await expect(page.getByText(/Vocals through 0:12/)).toBeVisible();
  await page.getByText("Play chords now").click();
  await expect(page.getByLabel("Pause")).toBeVisible();
  const media = await page.locator("audio").elementHandle();
  await expect(
    page.getByRole("button", { name: "Edit", exact: true }),
  ).toHaveCount(0);
  state = 2;
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.locator(".lyric").first()).toBeVisible();
  expect(
    await media!.evaluate((el) => el === document.querySelector("audio")),
  ).toBeTruthy();
  await expect(
    page.getByRole("button", { name: "Edit", exact: true }),
  ).toBeVisible();
});

test("reduced motion still shows the partial stem on mobile and skips the reveal", async ({
  page,
  request,
}) => {
  const [song] = await (await request.get("/api/songs")).json();
  const base = "/api/songs/" + song.id;
  const done = await (await request.get(base)).json();
  const mix = Array.from({ length: 1024 }, (_, i) => [-i, i]).flat();
  const live = {
    tracks: { mix, bass: mix.slice(0, 1024) },
    separated: song.duration / 2,
  };
  const running = {
    ...song,
    status: "running",
    stage: "Separating instruments",
    revision: 1,
    live,
  };
  let ready = false;
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 375, height: 780 });
  await page.route("**/api/songs", (r) =>
    r.fulfill({ json: [ready ? done : running] }),
  );
  await page.route("**" + base, async (r) => {
    if (ready) await new Promise((resolve) => setTimeout(resolve, 250));
    await r.fulfill({ json: ready ? done : running });
  });
  await page.route("**" + base + "/events", (r) => r.abort());
  await page.goto("/#" + song.id);
  const wave = page.locator(".analysisWave canvas");
  await expect(wave).toHaveAttribute("data-stem-bins", "512");
  await expect(
    page.getByRole("button", { name: "Vocals", exact: true }),
  ).toBeDisabled();
  await expect(page.locator(".scanCursor")).toHaveCSS("left", /\d+px/);
  const still = await wave.screenshot();
  expect(await wave.screenshot()).toEqual(still);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    375,
  );
  ready = true;
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  // Finish the first detail request even when the queue becomes empty.
  await expect(page.locator(".sheet")).toBeVisible({ timeout: 3000 });
  expect(await page.locator(".forming").count()).toBe(0);
});

test("real vocal job exposes a playable draft then saves lyrics, backs up and swaps sheets", async ({
  page,
  request,
}) => {
  test.skip(!process.env.AUDIO_E2E, "Set AUDIO_E2E=1 for local models.");
  test.setTimeout(300000);
  const buffer = execFileSync("ffmpeg", [
    "-v",
    "error",
    "-i",
    "../backend/samples/fishin.mp3",
    "-ss",
    "4",
    "-t",
    "28",
    "-metadata",
    "title=Early player",
    "-f",
    "mp3",
    "pipe:1",
  ]);
  await page.goto("/");
  await page
    .locator("input[type=file]")
    .setInputFiles({ name: "draft.mp3", mimeType: "audio/mpeg", buffer });
  await expect(
    page.locator('.analysisWave canvas[data-bins="1024"]'),
  ).toBeVisible({
    timeout: 60000,
  });
  await expect(
    page.locator('.analysisWave canvas:not([data-stem-bins="0"])'),
  ).toBeVisible({
    timeout: 90000,
  });
  const bass = page.getByRole("button", { name: "Bass", exact: true });
  await bass.click();
  await expect(bass).toHaveAttribute("aria-pressed", "true");
  await bass.click();
  await expect(bass).toHaveAttribute("aria-pressed", "false");
  await page.getByText("Play chords now").click({ timeout: 180000 });
  await expect(page.getByLabel("Pause")).toBeVisible();
  await expect(page.locator(".chord").first()).toBeVisible();
  const audio = await page.locator("audio").elementHandle();
  await expect(page.locator(".lyric").first()).toBeVisible({ timeout: 90000 });
  expect(
    await audio!.evaluate((el) => el === document.querySelector("audio")),
  ).toBeTruthy();
  await page.getByLabel("Pause").click();
  const route = "/api/songs/" + page.url().split("#")[1];
  await page.getByRole("button", { name: "Stems", exact: true }).click();
  await expect(page.locator(".deskRow.lane .audioTrace path")).toHaveCount(5);
  await expect(page.locator(".mapTicks button").first()).toBeVisible();
  await page.getByLabel("Playback speed").selectOption("0.75");
  await page.getByLabel("Seek in Bass").fill("5.25");
  await page.getByRole("button", { name: "Solo Bass" }).click();
  const source = () =>
    page
      .locator("audio")
      .evaluate((el) => el.readyState && new URL(el.currentSrc).pathname);
  await expect.poll(source).toBe(route + "/stem/bass");
  await expect
    .poll(() => audio!.evaluate((el) => el.currentTime))
    .toBeCloseTo(5.25, 1);
  expect(await audio!.evaluate((el) => el.playbackRate)).toBe(0.75);
  await page.getByLabel("Play", { exact: true }).click();
  await page.locator(".backing").click();
  await expect.poll(source).toBe(route + "/stem/instrumental");
  await expect(page.getByLabel("Pause")).toBeVisible();
  await page.locator(".resetMix").click();
  await expect.poll(source).toBe(route + "/audio");
  await page.getByLabel("Pause").click();
  expect(await audio!.evaluate((el) => el.currentTime)).toBeGreaterThan(5);
  await page.locator("button[aria-label^='Options']").click();
  await page.getByRole("button", { name: "Reanalyze" }).click();
  await page.getByLabel("Lyric language").selectOption("instrumental");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Reanalyze" })
    .click();
  await expect(page.locator(".progress")).toBeVisible();
  await expect(page.locator(".progress")).toHaveCount(0, { timeout: 90000 });
  await expect(page.locator(".lyric")).toHaveCount(0);
  await page.locator("button[aria-label^='Options']").click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Previous sheet" }).click();
  await expect(page.locator(".lyric").first()).toBeVisible();
  expect((await request.delete(route)).ok()).toBeTruthy();
});
