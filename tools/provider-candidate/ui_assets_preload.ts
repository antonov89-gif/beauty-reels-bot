// Test-only resolution of the real UI assets already built by script/build.ts.
// Source execution otherwise has no generated virtual module and falls back to
// app.opencode.ai. Do not mock HTTP, auth, responses or the UI implementation.
import { plugin } from "bun"
import path from "node:path"

const dist = path.resolve(process.cwd(), "../app/dist")
const names = (await Array.fromAsync(new Bun.Glob("**/*").scan({ cwd: dist, onlyFiles: true })))
  .filter((name) => !name.endsWith(".map"))
  .sort()
if (!names.includes("index.html")) throw new Error("Real built Web UI is missing")
const assets = Object.fromEntries(names.map((name) => [name, path.join(dist, name)]))
plugin({
  name: "candidate-real-built-ui-assets",
  setup(build) {
    build.onResolve({ filter: /^opencode-web-ui\.gen\.ts$/ }, () => ({ path: "built-ui", namespace: "candidate-ui" }))
    build.onLoad({ filter: /.*/, namespace: "candidate-ui" }, () => ({
      contents: `export default ${JSON.stringify(assets)}`,
      loader: "js",
    }))
  },
})
