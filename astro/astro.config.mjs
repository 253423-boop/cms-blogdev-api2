import { defineConfig } from "astro/config";

export default defineConfig({ output: "static", outDir: process.env.API2_OUTPUT_PATH });
