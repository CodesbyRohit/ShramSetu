import path from "node:path";
import { defineConfig } from "@playwright/test";

// Runs the real servers: FastAPI + PostgreSQL behind the production Next.js build.
const python = process.env.PYTHON ?? "python";
const database = process.env.TEST_DATABASE_URL ?? "postgresql+psycopg://shramsetu:shramsetu@127.0.0.1:5432/shramsetu_test";

export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/make-audio.ts",
  outputDir: "test-results",
  workers: 1,
  forbidOnly: !!process.env.CI,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3100",
    viewport: { width: 360, height: 740 }, // a common low-cost Android size
    permissions: ["microphone"],
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `${python} -m alembic upgrade head && ${python} -m uvicorn app.main:app --port 8100`,
      cwd: path.join(__dirname, "../backend"),
      env: { DATABASE_URL: database, ASR_PROVIDER: "fixture", EXTRACTION_PROVIDER: "offline_rules" },
      url: "http://127.0.0.1:8100/api/v1/health/ready",
    },
    {
      command: "npm run build && npm start -- --port 3100",
      env: { API_ORIGIN: "http://127.0.0.1:8100" },
      url: "http://localhost:3100",
      timeout: 180_000,
    },
  ],
});
