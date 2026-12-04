// Original conversion excerpts: OpenCode 1.19.6; see source-fixture-LICENSE.
const SOURCE_HASH='b09bc42cc9f8887bf4efa8638dfcae32997ff9cc710022478a4c13b57f0c6eec'
import assert from 'node:assert/strict'
const ModelV2={ID:{make:(v:string)=>v}}
const ProviderV2={ID:{make:(v:string)=>v}}
// Variants are irrelevant to the name/cost collision exercised here.
const ProviderTransform={reasoningVariants:()=>({}),variants:()=>({})}
const mapValues=(obj:any, fn:any)=>Object.fromEntries(Object.entries(obj).map(([k,v])=>[k,fn(v)]))
const mergeDeep=()=>{throw new Error('Fixture must not depend on a replacement merge implementation')}
const isRecord=(x:any)=>x!==null&&typeof x==='object'
function cost(c: ModelsDev.Model["cost"]): Model["cost"] {
  const result: Model["cost"] = {
    input: c?.input ?? 0,
    output: c?.output ?? 0,
    cache: {
      read: c?.cache_read ?? 0,
      write: c?.cache_write ?? 0,
    },
  }
  if (c?.tiers) {
    result.tiers = c.tiers.map((item) => ({
      input: item.input,
      output: item.output,
      cache: {
        read: item.cache_read ?? 0,
        write: item.cache_write ?? 0,
      },
      tier: item.tier,
    }))
  }
  if (c?.context_over_200k) {
    result.experimentalOver200K = {
      cache: {
        read: c.context_over_200k.cache_read ?? 0,
        write: c.context_over_200k.cache_write ?? 0,
      },
      input: c.context_over_200k.input,
      output: c.context_over_200k.output,
    }
  }
  return result
}


function cloudflareGatewayNpm(providerID: string, modelID: string) {
  if (providerID !== "cloudflare-ai-gateway") return undefined
  if (modelID.startsWith("openai/")) return "@ai-sdk/openai"
  if (modelID.startsWith("anthropic/")) return "@ai-sdk/anthropic"
  return undefined
}

function fromModelsDevModel(provider: ModelsDev.Provider, model: ModelsDev.Model): Model {
  const base: Model = {
    id: ModelV2.ID.make(model.id),
    providerID: ProviderV2.ID.make(provider.id),
    name: model.name,
    family: model.family,
    api: {
      id: model.id,
      url: model.provider?.api ?? provider.api ?? "",
      npm:
        cloudflareGatewayNpm(provider.id, model.id) ??
        model.provider?.npm ??
        provider.npm ??
        "@ai-sdk/openai-compatible",
    },
    status: model.status ?? "active",
    headers: {},
    options: {},
    cost: cost(model.cost),
    limit: {
      context: model.limit.context,
      input: model.limit.input,
      output: model.limit.output,
    },
    capabilities: {
      temperature: model.temperature ?? false,
      reasoning: model.reasoning ?? false,
      attachment: model.attachment ?? false,
      toolcall: model.tool_call ?? true,
      input: {
        text: model.modalities?.input?.includes("text") ?? false,
        audio: model.modalities?.input?.includes("audio") ?? false,
        image: model.modalities?.input?.includes("image") ?? false,
        video: model.modalities?.input?.includes("video") ?? false,
        pdf: model.modalities?.input?.includes("pdf") ?? false,
      },
      output: {
        text: model.modalities?.output?.includes("text") ?? false,
        audio: model.modalities?.output?.includes("audio") ?? false,
        image: model.modalities?.output?.includes("image") ?? false,
        video: model.modalities?.output?.includes("video") ?? false,
        pdf: model.modalities?.output?.includes("pdf") ?? false,
      },
      interleaved: typeof model.interleaved === "string" ? { field: model.interleaved } : (model.interleaved ?? false),
    },
    release_date: model.release_date ?? "",
    variants: {},
  }

  const variants = ProviderTransform.reasoningVariants(model, base) ?? ProviderTransform.variants(base)

  return {
    ...base,
    variants: mapValues(variants, (v) => v),
  }
}

export function fromModelsDevProviderOriginal(provider: ModelsDev.Provider): Info {
  const models: Record<string, Model> = {}
  for (const [key, model] of Object.entries(provider.models)) {
    models[key] = fromModelsDevModel(provider, model)
    for (const [mode, opts] of Object.entries(model.experimental?.modes ?? {})) {
      const id = `${model.id}-${mode}`
      const base = fromModelsDevModel(provider, model)
      models[id] = {
        ...base,
        id: ModelV2.ID.make(id),
        name: `${model.name} ${mode[0].toUpperCase()}${mode.slice(1)}`,
        cost: opts.cost ? mergeDeep(base.cost, cost(opts.cost)) : base.cost,
        options: modeOptions(base, opts.provider?.body),
        headers: opts.provider?.headers ?? base.headers,
      }
    }
  }
  return {
    id: ProviderV2.ID.make(provider.id),
    source: "custom",
    name: provider.name,
    env: [...(provider.env ?? [])],
    options: {},
    models,
  }
}
export function fromModelsDevProviderPatched(provider: ModelsDev.Provider): Info {
  const models: Record<string, Model> = {}
  for (const [key, model] of Object.entries(provider.models)) {
    models[key] = fromModelsDevModel(provider, model)
    for (const [mode, opts] of Object.entries(model.experimental?.modes ?? {})) {
      const id = `${model.id}-${mode}`
      if (Object.hasOwn(provider.models, id)) continue
      const base = fromModelsDevModel(provider, model)
      models[id] = {
        ...base,
        id: ModelV2.ID.make(id),
        name: `${model.name} ${mode[0].toUpperCase()}${mode.slice(1)}`,
        cost: opts.cost ? mergeDeep(base.cost, cost(opts.cost)) : base.cost,
        options: modeOptions(base, opts.provider?.body),
        headers: opts.provider?.headers ?? base.headers,
      }
    }
  }
  return {
    id: ProviderV2.ID.make(provider.id),
    source: "custom",
    name: provider.name,
    env: [...(provider.env ?? [])],
    options: {},
    models,
  }
}

function modeOptions(model: Model, body: Record<string, unknown> | undefined) {
  if (!body) return model.options
  const options = Object.fromEntries(
    Object.entries(body).map(([key, value]) => [key.replace(/_([a-z])/g, (_, char) => char.toUpperCase()), value]),
  )
  const reasoning = body.reasoning
  if (model.api.npm !== "@ai-sdk/openai" || !isRecord(reasoning) || typeof reasoning.mode !== "string") return options
  const { reasoning: _, ...rest } = options
  return { ...rest, reasoningMode: reasoning.mode }
}

let assertions=0
function eq(a:any,b:any){assert.deepEqual(a,b);assertions++}
const base={id:'example',name:'Example',cost:{input:2,output:10},limit:{context:1000000,output:1000},experimental:{modes:{fast:{provider:{body:{service_tier:'priority'}}}}}}
const explicit={id:'example-fast',name:'example-fast',cost:{input:1,output:5},limit:{context:500000,output:1000}}
const p=(models:any)=>({id:'offline-fixture',name:'Fixture',models})
const first=p({'example-fast':explicit,'example':base}),last=p({'example':base,'example-fast':explicit})
const inputBefore=JSON.stringify(first)
eq(fromModelsDevProviderOriginal(first).models['example-fast'].api.id,'example')
eq(fromModelsDevProviderOriginal(last).models['example-fast'].api.id,'example-fast')
const a=fromModelsDevProviderPatched(first),b=fromModelsDevProviderPatched(last)
eq(a,b)
eq(a.models['example-fast'].api.id,'example-fast')
eq(a.models['example-fast'].cost.input,1)
eq(a.models['example-fast'].cost.output,5)
eq(a.models['example-fast'].limit.context,500000)
eq(a.models['example-fast'].options,{})
eq(Object.keys(a.models).sort(),['example','example-fast'])
eq(JSON.stringify(first),inputBefore)
const onlyBase=p({'example':base}),oldAlias=fromModelsDevProviderOriginal(onlyBase),newAlias=fromModelsDevProviderPatched(onlyBase)
eq(oldAlias,newAlias)
eq(newAlias.models['example-fast'].options.serviceTier,'priority')
const slash=p({'vendor/model-fast':{...explicit,id:'vendor/model-fast'},'vendor/model':{...base,id:'vendor/model'}})
eq(fromModelsDevProviderPatched(slash).models['vendor/model-fast'].api.id,'vendor/model-fast')
eq(fromModelsDevProviderPatched(slash).models['vendor/model-fast'].cost.input,1)
const changed=p({'example':base,'example-fast':{...explicit,cost:{input:3,output:7}}})
eq(fromModelsDevProviderPatched(changed).models['example-fast'].cost.input,3)
assert.notDeepEqual(fromModelsDevProviderPatched(changed).models['example-fast'],a.models['example-fast']);assertions++
console.log(JSON.stringify({status:'passed',assertions,production_changed:false,binary_rebuilt:false,source_function_sha256:SOURCE_HASH}))
