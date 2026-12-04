import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [binaryPath, parserPath, outputPath] = process.argv.slice(2);
if (!outputPath) throw new Error("Expected a binary, pinned Acorn module, and output path.");
const { tokenizer, parseExpressionAt } = await import(pathToFileURL(parserPath).href);
const binary = readFileSync(binaryPath);
const namespace = binary.indexOf("models-dev:");
const marker = "()=>typeof{";
const start = binary.indexOf(marker, namespace);
const end = binary.indexOf("ModelsDev.fetchAndWrite", start);
if (namespace < 0 || start < 0 || end < 0 || end - start > 32 * 1024 * 1024)
  throw new Error("The OpenCode 1.19.6 compiled catalog signature was not found.");
const source = binary.toString("utf8", start + marker.length - 1, end);
const options = { ecmaVersion: "latest" };

function objectEnd(text) {
  let depth = 0;
  for (const token of tokenizer(text, options)) {
    if (token.type.label === "{") depth++;
    if (token.type.label === "}" && --depth === 0) return token.end;
  }
  throw new Error("Unclosed compiled catalog object.");
}

function literal(node) {
  switch (node.type) {
    case "Literal":
      if (!node.regex && !node.bigint) return node.value;
      break;
    case "ArrayExpression":
      return node.elements.map(literal);
    case "ObjectExpression": {
      const result = Object.create(null);
      for (const prop of node.properties) {
        if (prop.type !== "Property" || prop.kind !== "init" || prop.computed || prop.method || prop.shorthand)
          throw new Error("Nonliteral catalog property.");
        result[prop.key.type === "Identifier" ? prop.key.name : literal(prop.key)] = literal(prop.value);
      }
      return result;
    }
    case "UnaryExpression": {
      const value = literal(node.argument);
      if (typeof value === "number" && node.operator === "!") return !value;
      if (typeof value === "number" && node.operator === "-") return -value;
      break;
    }
  }
  throw new Error(`Unexpected catalog expression: ${node.type}`);
}

const firstEnd = objectEnd(source);
// Bun duplicates the object in the typeof check and the actual return value.
const returnValue = source.slice(firstEnd).match(/^\s*>\s*"u"\s*\?\s*void 0\s*:\s*(?=\{)/);
if (!returnValue) throw new Error("Unexpected compiled catalog expression.");
const object = source.slice(firstEnd + returnValue[0].length);
const catalog = literal(parseExpressionAt(object.slice(0, objectEnd(object)), 0, options));
if (Object.keys(catalog).length < 30 || !catalog.openai?.models || !catalog.anthropic?.models)
  throw new Error("Incomplete compiled model catalog.");
writeFileSync(outputPath, JSON.stringify(catalog) + "\n", { flag: "wx" });
