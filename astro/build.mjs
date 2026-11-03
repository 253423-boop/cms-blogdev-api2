import { spawnSync } from "node:child_process";

const { API2_SNAPSHOT_PATH: input, API2_OUTPUT_PATH: output, API2_SITE_TYPE: type } = process.env;

if (!input || !output || !["blogdev", "landing"].includes(type)) {
  throw new Error("Faltan entradas de build controladas por API 2.");
}

const result = spawnSync(process.execPath, ["./node_modules/astro/bin/astro.mjs", "build"], {
  stdio: "inherit",
  env: process.env,
});

if (result.status !== 0) {
  process.exit(result.status ?? 1);
}
