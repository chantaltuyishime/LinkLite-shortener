import { cp, mkdir, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontendDir = path.dirname(fileURLToPath(import.meta.url));
const projectDir = path.resolve(frontendDir, "..");
const outputDir = path.join(frontendDir, "dist");
const configuredApiUrl = process.env.LINKLITE_API_BASE_URL;
const apiBaseUrl = configuredApiUrl || (process.env.VERCEL ? "" : "http://127.0.0.1:8000");

if (!apiBaseUrl) {
  throw new Error("Set LINKLITE_API_BASE_URL to the deployed Django API URL.");
}

const parsedApiUrl = new URL(apiBaseUrl);
if (!["http:", "https:"].includes(parsedApiUrl.protocol)) {
  throw new Error("LINKLITE_API_BASE_URL must use HTTP or HTTPS.");
}
if (process.env.VERCEL && parsedApiUrl.protocol !== "https:") {
  throw new Error("Vercel builds require an HTTPS LINKLITE_API_BASE_URL.");
}
if (parsedApiUrl.pathname !== "/" || parsedApiUrl.username || parsedApiUrl.password || parsedApiUrl.search || parsedApiUrl.hash) {
  throw new Error("LINKLITE_API_BASE_URL must be an origin without credentials, paths, or query values.");
}

await rm(outputDir, { recursive: true, force: true });
await mkdir(path.join(outputDir, "assets"), { recursive: true });
await cp(path.join(frontendDir, "index.html"), path.join(outputDir, "index.html"));
await cp(path.join(frontendDir, "app.js"), path.join(outputDir, "assets", "app.js"));
await cp(path.join(projectDir, "static", "css", "style.css"), path.join(outputDir, "assets", "style.css"));
await writeFile(
  path.join(outputDir, "config.js"),
  `window.LINKLITE_CONFIG = ${JSON.stringify({ apiBaseUrl: parsedApiUrl.origin + parsedApiUrl.pathname.replace(/\\/$/, "") })};\n`,
  "utf8",
);
