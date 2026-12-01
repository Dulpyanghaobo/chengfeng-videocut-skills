#!/usr/bin/env node
import { createRequire } from "node:module";

// Registration needs only Node, not the toolkit's SVG renderer or npm dependencies.
const { main } = createRequire(import.meta.url)("../../bin/install-local-skills.cjs");
main(process.argv.slice(2), {
  names: ["auto-video-edit", "auto-video-assets", "auto-video-motion"],
});
