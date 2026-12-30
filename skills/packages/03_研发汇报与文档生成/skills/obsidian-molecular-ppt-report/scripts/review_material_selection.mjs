#!/usr/bin/env node
import fs from "node:fs/promises";
import path from "node:path";

function args(argv) { const o = {}; for (let i = 0; i < argv.length; i++) { if (!argv[i].startsWith("--")) continue; const k = argv[i].slice(2); o[k] = argv[i + 1]?.startsWith("--") || argv[i + 1] === undefined ? true : argv[++i]; } return o; }
function md(items, title) {
  const lines = [`# ${title}`, ``, `Decision values: include | exclude | pending | need_user_material`, ``, `## Counts`, ``, `| category | count |`, `|---|---|`, `| total | ${items.length} |`, `| delivery package | ${items.filter(x => x.role === "delivery_package").length} |`, `| raw registration | ${items.filter(x => x.role === "raw_registration").length} |`, `| knowledge card | ${items.filter(x => x.role === "knowledge_card").length} |`, `| stage management | ${items.filter(x => x.role === "stage_management").length} |`];
  const types = ["OBS", "ISS", "FND", "RULE", "REF", "STG", "RM", "ACT", "DEC", "CHG"];
  lines.push(``, `| primary type | count |`, `|---|---|`);
  for (const type of types) lines.push(`| ${type} | ${items.filter(x => (x.primary_type || "").toUpperCase() === type).length} |`);
  lines.push(``, `## Item-level review`, ``, `| decision | role | primary type | linked types | title | date | status | ID | file_id | proposed use | reviewer note |`, `|---|---|---|---|---|---|---|---|---|---|---|`);
  for (const x of items) lines.push(`| ${x.decision} | ${x.role} | ${x.primary_type || "OTHER"} | ${(x.types || []).join(", ")} | ${(x.title || "").replace(/\|/g, "\\|")} | ${x.experiment_date || ""} | ${x.status || "unresolved"} | ${(x.id || x.ids?.[0] || "")} | ${(x.file_ids || []).join(", ")} | ${(x.slide_use || "").replace(/\|/g, "\\|")} | ${(x.reviewer_note || "").replace(/\|/g, "\\|")} |`);
  return lines.join("\n") + "\n";
}
const a = args(process.argv.slice(2));
if (!a.inventory || !a.out) { console.error("Usage: node review_material_selection.mjs --inventory <material_inventory.json> --out <dir> [--selection <selection.json>]"); process.exit(2); }
const inv = JSON.parse(await fs.readFile(path.resolve(String(a.inventory)), "utf8"));
const selection = a.selection ? JSON.parse(await fs.readFile(path.resolve(String(a.selection)), "utf8")) : null;
const selected = new Map((selection?.items || []).map(x => [x.id || x.path, x]));
const items = inv.items.map(x => ({ ...x, ...(selected.get(x.id || x.path) || {}), decision: selected.get(x.id || x.path)?.decision || "pending", reviewer_note: selected.get(x.id || x.path)?.reviewer_note || "", slide_use: selected.get(x.id || x.path)?.slide_use || "" }));
const out = path.resolve(String(a.out)); await fs.mkdir(out, { recursive: true });
if (!selection) {
  const template = { schema: "obsidian-material-selection/v1", inventory: path.resolve(String(a.inventory)), instructions: "用户审核每条材料后填写 decision、reviewer_note 和 slide_use；不要在这里补写实验事实。", items: items.map(x => ({ id: x.id || x.path, path: x.path, decision: "pending", reviewer_note: "", slide_use: "" })) };
  await fs.writeFile(path.join(out, "material_review_template.json"), JSON.stringify(template, null, 2), "utf8");
  await fs.writeFile(path.join(out, "material_review_template.md"), md(items, "Material Review Template"), "utf8");
  console.log(JSON.stringify({ output: out, readyForDeck: false, pending: items.length, message: "Fill material_review_template.json and rerun with --selection." }, null, 2));
  process.exit(0);
}
const valid = new Set(["include", "exclude", "pending", "need_user_material"]);
const invalid = items.filter(x => !valid.has(x.decision));
if (invalid.length) { console.error(`Invalid decisions: ${invalid.map(x => x.id || x.path).join(", ")}`); process.exit(3); }
const included = items.filter(x => x.decision === "include");
const excluded = items.filter(x => x.decision !== "include");
const pending = items.filter(x => ["pending", "need_user_material"].includes(x.decision));
const manifest = { schema: "obsidian-approved-material-manifest/v1", generatedAt: new Date().toISOString(), sourceInventory: path.resolve(String(a.inventory)), readyForDeck: pending.length === 0 && included.length > 0, counts: { total: items.length, include: included.length, exclude: items.filter(x => x.decision === "exclude").length, pending: items.filter(x => x.decision === "pending").length, need_user_material: items.filter(x => x.decision === "need_user_material").length }, includedItems: included, excludedItems: excluded, reviewPolicy: "Only includedItems may be used to build the deck; excluded and unresolved items remain traceability records and must not drive conclusions." };
await fs.writeFile(path.join(out, "approved_material_manifest.json"), JSON.stringify(manifest, null, 2), "utf8");
await fs.writeFile(path.join(out, "material_review_summary.md"), md(items, "Material Review Result"), "utf8");
console.log(JSON.stringify({ output: out, readyForDeck: manifest.readyForDeck, counts: manifest.counts }, null, 2));
