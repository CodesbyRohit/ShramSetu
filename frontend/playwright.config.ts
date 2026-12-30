import path from "node:path";
import { defineConfig } from "@playwright/test";

// Real servers: FastAPI and PostgreSQL behind the production Next.js build.
//   3100: offline demo mode.   3101: the live Gemini adapter, pointed at e2e/provider-stub.mjs.
const python = process.env.PYTHON ?? "python";
const database = process.env.TEST_DATABASE_URL ?? "postgresql+psycopg://shramsetu:shramsetu@127.0.0.1:5432/shramsetu_test";
const backend = path.join(__dirname, "../backend");
const limits = { MAX_NEW_WORKERS_PER_HOUR: "100000", MAX_WRONG_CODES_PER_15_MIN: "100000", MAX_NOTES_PER_DAY_TOTAL: "100000" };
const web = (port: number, api: number) => ({
  command: `npm run build && npm start -- --port ${port}`,
  env: { API_ORIGIN: `http://127.0.0.1:${api}`, NEXT_DIST_DIR: `.next-${port}` },
  url: `http://localhost:${port}`,
  timeout: 180_000,
});

export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/make-audio.ts",
  outputDir: "test-results",
  workers: 1,
  forbidOnly: !!process.env.CI,
  reporter: [["list"]],
  use: {
    viewport: { width: 360, height: 740 }, // a common low-cost Android size
    permissions: ["microphone"],
    trace: "retain-on-failure",
  },
  projects: [
    { name: "demo mode", testIgnore: /live\.spec/, use: { baseURL: "http://localhost:3100" } },
    { name: "live adapter, stand-in provider", testMatch: /live\.spec/, use: { baseURL: "http://localhost:3101" } },
  ],
  webServer: [
    { command: "node e2e/provider-stub.mjs", url: "http://127.0.0.1:8199/mode/ok" },
    {
      command: `${python} -m alembic upgrade head && ${python} -m uvicorn app.main:app --port 8100`,
      cwd: backend,
      env: { ...limits, DATABASE_URL: database, ASR_PROVIDER: "fixture", EXTRACTION_PROVIDER: "offline_rules" },
      url: "http://127.0.0.1:8100/api/v1/health/ready",
    },
    {
      command: `${python} -m uvicorn app.main:app --port 8101`,
      cwd: backend,
      env: {
        ...limits, DATABASE_URL: database, ASR_PROVIDER: "gemini", EXTRACTION_PROVIDER: "gemini",
        GEMINI_API_KEY: "not-a-real-key", GEMINI_BASE_URL: "http://127.0.0.1:8199",
      },
      url: "http://127.0.0.1:8101/api/v1/health/ready",
    },
    web(3100, 8100),
    web(3101, 8101),
  ],
});
