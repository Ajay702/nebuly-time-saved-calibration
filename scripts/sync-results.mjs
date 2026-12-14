// Copies the committed evaluation results into public/ so the page can fetch them (no model calls, no network).
import { copyFileSync, mkdirSync, existsSync } from "node:fs";
const src = "results/report.json";
if (!existsSync(src)) {
  console.error("results/report.json is missing: run `python3 -m timecal.eval` first");
  process.exit(1);
}
mkdirSync("public/data", { recursive: true });
copyFileSync(src, "public/data/report.json");
