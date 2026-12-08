// Generate Appendix A of docs/specification.md.
//
// The script reads the Reference Model (RM 1.1.0) and BASE (1.2.0) from their BMM
// files, and the decision for each attribute from docs/rm-decisions.yaml. It writes
// one table for each class, between the two markers in the document.
//
// The script fails when an attribute of a listed class has no decision.
//
// Run: node scripts/rm-appendix.ts

import { readFileSync, writeFileSync } from "node:fs"
import { parse } from "yaml"

const root = new URL("../", import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), "utf8")

type Property = {
  readonly _type: string
  readonly name: string
  readonly type?: string
  readonly is_mandatory?: boolean
  readonly cardinality?: { readonly lower?: number; readonly upper?: number; readonly upper_unbounded?: boolean }
  readonly type_def?: Record<string, unknown>
}
type BmmClass = {
  readonly name: string
  readonly documentation?: string
  readonly ancestors?: ReadonlyArray<string>
  readonly is_abstract?: boolean
  readonly properties?: Record<string, Property>
}
type Decision = { readonly treatment: string; readonly columns?: string; readonly reason?: string }
type ClassDecisions = {
  readonly section: string
  readonly all?: Decision
  readonly attributes?: Record<string, Decision>
}

const bmm = (path: string) => JSON.parse(read(path)) as {
  readonly class_definitions?: Record<string, BmmClass>
  readonly primitive_types?: Record<string, BmmClass>
}
const rm = bmm("sources/openehr-bmm/openehr_rm_1.1.0.bmm.json")
const base = bmm("sources/openehr-bmm/openehr_base_1.2.0.bmm.json")
const classes: Record<string, BmmClass> = {
  ...base.primitive_types,
  ...base.class_definitions,
  ...rm.primitive_types,
  ...rm.class_definitions,
}
const decisions = (parse(read("docs/rm-decisions.yaml")) as { classes: Record<string, ClassDecisions> }).classes

// A generic ancestor such as "Interval<T>" names the class "Interval".
const plain = (name: string) => name.replace(/<.*$/, "")

// The class and its ancestors, nearest first.
const lineage = (name: string): ReadonlyArray<string> => {
  const order: Array<string> = []
  const queue = [name]
  while (queue.length > 0) {
    const next = plain(queue.shift() ?? "")
    if (next === "" || order.includes(next)) continue
    order.push(next)
    queue.push(...(classes[next]?.ancestors ?? []))
  }
  return order
}

// Every attribute of the class, its own first. A redefinition hides the inherited one.
const attributes = (name: string) => {
  const found = new Map<string, { readonly declaredIn: string; readonly property: Property }>()
  for (const cls of lineage(name)) {
    for (const [attribute, property] of Object.entries(classes[cls]?.properties ?? {})) {
      if (!found.has(attribute)) found.set(attribute, { declaredIn: cls, property })
    }
  }
  return found
}

const decisionFor = (name: string, attribute: string): Decision | undefined => {
  for (const cls of lineage(name)) {
    const entry = decisions[cls]
    if (entry === undefined) continue
    const own = entry.attributes?.[attribute]
    if (own !== undefined) return own
    if (entry.all !== undefined) return entry.all
  }
  return undefined
}

const typeName = (definition: unknown): string => {
  if (typeof definition === "string") return definition
  const value = definition as Record<string, unknown>
  if (typeof value.root_type === "string") {
    const parameters = (value.generic_parameters as ReadonlyArray<unknown> | undefined) ?? []
    return `${value.root_type}<${parameters.map(typeName).join(", ")}>`
  }
  if (typeof value.container_type === "string") {
    return `${value.container_type}<${typeName(value.type ?? value.type_def)}>`
  }
  return typeName(value.type ?? "?")
}

const occurrences = (property: Property) => {
  if (property._type === "P_BMM_CONTAINER_PROPERTY") {
    const cardinality = property.cardinality ?? {}
    return `${cardinality.lower ?? 0}..${cardinality.upper_unbounded === true ? "*" : (cardinality.upper ?? "*")}`
  }
  return property.is_mandatory === true ? "1..1" : "0..1"
}

const typeOf = (property: Property) => typeName(property.type_def ?? property.type ?? "?")

// The first paragraph of the class documentation, as one line.
const summary = (documentation: string | undefined) =>
  (documentation ?? "").split(/\n\s*\n/)[0]?.replace(/\s+/g, " ").replaceAll("|", "\\|").trim() ?? ""

const cell = (text: string | undefined) => (text ?? "").replaceAll("|", "\\|").replace(/\s+/g, " ").trim()

const missing: Array<string> = []
const lines: Array<string> = []
let section = ""
for (const [name, entry] of Object.entries(decisions)) {
  const cls = classes[name]
  if (cls === undefined) {
    missing.push(`${name}: not a class of RM 1.1.0 or BASE 1.2.0`)
    continue
  }
  if (entry.section !== section) {
    section = entry.section
    lines.push(`### ${section}`, "")
  }
  const ancestors = (cls.ancestors ?? []).filter((ancestor) => ancestor !== "Any")
  lines.push(`#### ${name}${cls.is_abstract === true ? " (abstract)" : ""}`, "")
  const text = summary(cls.documentation)
  if (text !== "") lines.push(`> ${text}`, "")
  if (ancestors.length > 0) lines.push(`Inherits from ${ancestors.map((a) => `\`${a}\``).join(", ")}.`, "")
  const all = attributes(name)
  if (all.size === 0) {
    lines.push(entry.all === undefined ? "No attributes of its own." : `No attributes. ${entry.all.treatment}: ${cell(entry.all.reason)}`, "")
    continue
  }
  lines.push("| attribute | from | occurrences | type | treatment | columns | reason |", "|---|---|---|---|---|---|---|")
  for (const [attribute, { declaredIn, property }] of all) {
    const decision = decisionFor(name, attribute)
    if (decision === undefined) {
      missing.push(`${name}.${attribute}`)
      continue
    }
    const from = declaredIn === name ? "" : declaredIn
    const columns = decision.columns === undefined ? "" : `\`${decision.columns}\``
    lines.push(
      `| \`${attribute}\` | ${from} | ${occurrences(property)} | \`${cell(typeOf(property))}\` | ${decision.treatment} | ${columns} | ${cell(decision.reason)} |`,
    )
  }
  lines.push("")
}

if (missing.length > 0) {
  console.error(`No decision for:\n  ${missing.join("\n  ")}`)
  process.exit(1)
}

const target = new URL("docs/specification.md", root)
const begin = "<!-- BEGIN GENERATED APPENDIX: node scripts/rm-appendix.ts -->"
const end = "<!-- END GENERATED APPENDIX -->"
const document = readFileSync(target, "utf8")
const start = document.indexOf(begin)
const stop = document.indexOf(end)
if (start < 0 || stop < start) {
  console.error(`The document has no markers:\n  ${begin}\n  ${end}`)
  process.exit(1)
}
writeFileSync(target, `${document.slice(0, start + begin.length)}\n\n${lines.join("\n")}\n${document.slice(stop)}`)
console.log(`Wrote ${Object.keys(decisions).length} classes into docs/specification.md`)
