import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const here = fileURLToPath(new URL(".", import.meta.url));
const vendor = join(here, "../app/web/static/vendor");
const modules = join(here, "node_modules");
mkdirSync(vendor, { recursive: true });

execFileSync(process.execPath, [
  join(modules, "tailwindcss/lib/cli.js"),
  "--config", join(here, "tailwind.config.cjs"),
  "--input", join(here, "input.css"),
  "--output", join(vendor, "tailwind.min.css"),
  "--minify",
], { cwd: here, stdio: "inherit" });

for (const [source, target] of [
  ["chart.js/dist/chart.umd.js", "chart.umd.min.js"],
  ["chart.js/LICENSE.md", "chart.LICENSE.txt"],
  ["@kurkle/color/LICENSE.md", "chart-color.LICENSE.txt"],
  ["tailwindcss/LICENSE", "tailwind.LICENSE.txt"],
]) {
  copyFileSync(join(modules, source), join(vendor, target));
}

const files = [
  ["tailwind.min.css", "tailwindcss", "3.4.17"],
  ["chart.umd.min.js", "chart.js", "4.4.4"],
];
const metadata = files.map(([filename, name, version]) => ({
  filename, name, version,
  sha256: createHash("sha256").update(readFileSync(join(vendor, filename))).digest("hex"),
}));
writeFileSync(join(vendor, "local-assets.meta.json"), JSON.stringify(metadata, null, 2) + "\n");
