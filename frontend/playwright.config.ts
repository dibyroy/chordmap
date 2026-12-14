import { defineConfig } from "@playwright/test";
import os from "node:os";
import fs from "node:fs";
import path from "node:path";
const data = fs.mkdtempSync(path.join(os.tmpdir(), "chordmap-test-"));
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 60000,
  use: {
    baseURL: "http://127.0.0.1:3098",
    launchOptions: { executablePath: process.env.CHROMIUM },
  },
  webServer: {
    cwd: "../backend",
    command: "uv run --frozen --extra dev uvicorn api.main:app --port 3098",
    url: "http://127.0.0.1:3098/api/songs",
    env: { CHORDMAP_DATA: data },
  },
});
