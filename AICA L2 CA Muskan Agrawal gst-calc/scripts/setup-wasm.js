// Some Windows PCs block the native Next.js compiler ("Application Control policy").
// Next.js then falls back to a WebAssembly compiler, but looks for it inside its own
// folder. This copies it there after "npm install". Other systems are not affected.
const fs = require("node:fs");
const path = require("node:path");

if (process.platform === "win32") {
  const from = path.dirname(require.resolve("@next/swc-wasm-nodejs/package.json"));
  const next = path.dirname(require.resolve("next/package.json"));
  fs.cpSync(from, path.join(next, "wasm", "@next", "swc-wasm-nodejs"), { recursive: true });
}
