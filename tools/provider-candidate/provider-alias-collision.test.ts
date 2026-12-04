import { describe, expect, test } from "bun:test"
import { ModelsDev } from "@opencode-ai/core/models-dev"
import { Provider } from "../../src/provider/provider"

const base: ModelsDev.Model = {
  id: "example",
  name: "Example",
  release_date: "2026-01-01",
  attachment: false,
  reasoning: false,
  temperature: true,
  tool_call: true,
  cost: { input: 2, output: 10, cache_read: 0.1, cache_write: 2.5 },
  limit: { context: 1000000, output: 1000 },
  modalities: { input: ["text"], output: ["text"] },
  experimental: { modes: { fast: { provider: { body: { service_tier: "priority" } } } } },
}
const explicit: ModelsDev.Model = {
  ...base,
  id: "example-fast",
  name: "Explicit fast",
  cost: { input: 1, output: 5, cache_read: 0.05, cache_write: 1.25 },
  limit: { context: 500000, output: 1000 },
  experimental: undefined,
}
const provider = (models: Record<string, ModelsDev.Model>): ModelsDev.Provider => ({
  id: "offline-fixture",
  name: "Offline catalog fixture",
  env: [],
  npm: "@ai-sdk/openai-compatible",
  api: "http://127.0.0.1:1/v1",
  models,
})

describe("explicit catalog models retain precedence over generated mode aliases", () => {
  for (const order of ["explicit-first", "explicit-last"] as const) {
    test(order + ": compares every public model field, including prices", () => {
      const input = provider(order === "explicit-first" ? { "example-fast": explicit, example: base } : { example: base, "example-fast": explicit })
      const original = structuredClone(input)
      const result = Provider.fromModelsDevProvider(input)
      const literal = Provider.fromModelsDevProvider(provider({ "example-fast": explicit }))
      expect(result.models["example-fast"]).toEqual(literal.models["example-fast"])
      expect(result.models["example-fast"].api.id).toBe("example-fast")
      expect(result.models["example-fast"].cost).toEqual({ input: 1, output: 5, cache: { read: 0.05, write: 1.25 } })
      expect(result.models["example-fast"].limit.context).toBe(500000)
      expect(input).toEqual(original)
    })
  }
  test("model enumeration order does not affect the complete converted provider", () => {
    expect(Provider.fromModelsDevProvider(provider({ example: base, "example-fast": explicit }))).toEqual(
      Provider.fromModelsDevProvider(provider({ "example-fast": explicit, example: base })),
    )
  })
  test("noncolliding mode retains the original API ID, options and prices", () => {
    const generated = Provider.fromModelsDevProvider(provider({ example: base })).models["example-fast"]
    expect(generated.api.id).toBe("example")
    expect(generated.options.serviceTier).toBe("priority")
    expect(generated.cost.input).toBe(2)
    expect(generated.cost.output).toBe(10)
  })
  test("mode-specific prices and headers remain available when there is no literal collision", () => {
    const custom: ModelsDev.Model = { ...base, experimental: { modes: { fast: { cost: { input: 0.5, output: 3 }, provider: { headers: { "x-fixture": "yes" } } } } } }
    const generated = Provider.fromModelsDevProvider(provider({ example: custom })).models["example-fast"]
    expect(generated.cost.input).toBe(0.5)
    expect(generated.cost.output).toBe(3)
    expect(generated.headers["x-fixture"]).toBe("yes")
  })
  test("slash-containing literal IDs remain literal", () => {
    const input = provider({ "vendor/model-fast": { ...explicit, id: "vendor/model-fast" }, "vendor/model": { ...base, id: "vendor/model" } })
    expect(Provider.fromModelsDevProvider(input).models["vendor/model-fast"].api.id).toBe("vendor/model-fast")
  })
  test("a deprecated literal is not resurrected by an active generated mode", () => {
    const input = provider({ "example-fast": { ...explicit, status: "deprecated" }, example: base })
    expect(Provider.fromModelsDevProvider(input).models["example-fast"].status).toBe("deprecated")
  })
  test("a genuine literal price change is retained, never normalized away", () => {
    const before = Provider.fromModelsDevProvider(provider({ example: base, "example-fast": explicit })).models["example-fast"]
    const after = Provider.fromModelsDevProvider(provider({ "example-fast": { ...explicit, cost: { input: 3, output: 7 } }, example: base })).models["example-fast"]
    expect(after.cost.input).toBe(3)
    expect(after.cost.output).toBe(7)
    expect(after).not.toEqual(before)
  })
})
