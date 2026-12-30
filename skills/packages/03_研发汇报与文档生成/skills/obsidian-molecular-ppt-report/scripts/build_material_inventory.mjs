#!/usr/bin/env node
import fs from "node:fs/promises";
import path from "node:path";

const TYPE_PATTERNS = ["OBS", "ISS", "FND", "RULE", "REF", "STG", "RM", "ACT", "DEC", "CHG"];
const SKIP_DIRS = new Set([".git", "node_modules", "tencent_reads", "tencent_read", "tencent_review", "normalized", "sheet_read"]);

function args(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith("--")) continue;
    const key = a.slice(2);
    out[key] = argv[i + 1]?.startsWith("--") || argv[i + 1] === undefined ? true : argv[++i];
  }
  return out;
}
function list(v) { return !v ? [] : Array.isArray(v) ? v : String(v).split(",").map(s => s.trim()).filter(Boolean); }
async function walk(dir, out = []) {
  for (const e of await fs.readdir(dir, { withFileTypes: true })) {
    if (e.isDirectory() && !SKIP_DIRS.has(e.name) && !e.name.startsWith(".")) await walk(path.join(dir, e.name), out);
    else if (e.isFile() && [".md", ".yaml", ".yml"].includes(path.extname(e.name).toLowerCase()) && !["package.json", "package-lock.json", "tsconfig.json"].includes(e.name.toLowerCase())) out.push(path.join(dir, e.name));
  }
  return out;
}
function frontmatter(text) {
  const m = text.match(/^---\s*\r?\n([\s\S]*?)\r?\n---/);
  const result = {};
  if (!m) return result;
  for (const line of m[1].split(/\r?\n/)) {
    const hit = line.match(/^\s*([^:#]+):\s*(.*?)\s*$/);
    if (hit) result[hit[1].trim()] = hit[2].replace(/^['"]|['"]$/g, "");
  }
  return result;
}
function firstHeading(text, fallback) { return text.match(/^#{1,3}\s+(.+)$/m)?.[1]?.trim() || fallback; }
function ids(text) {
  const pattern = /\b(?:OBS|ISS|FND|RULE|REF|STG|RM|ACT|DEC|CHG|HND|HANDOFF|EXP|RAW)-[A-Z0-9][A-Z0-9_.-]*\b/gi;
  return [...new Set((text.match(pattern) || []).map(x => x.trim()))];
}
function fileIds(text) {
  const hits = [...text.matchAll(/(?:file[_ -]?id|fileId|腾讯文档标识)\s*[:：=]?\s*[`"']?([A-Za-z0-9_-]{8,32})/gi)];
  return [...new Set(hits.map(m => m[1]))];
}
function urls(text) { return [...new Set((text.match(/https?:\/\/docs\.qq\.com\/[A-Za-z0-9_/?=&.-]+/g) || []))]; }
function dateOf(name, fm, text) {
  const raw = fm.experiment_date || fm.date || name.match(/20\d{2}[-_]\d{2}[-_]\d{2}/)?.[0] || text.match(/20\d{2}[-年]\d{1,2}[-月]\d{1,2}/)?.[0];
  return raw ? String(raw).replace(/[年月]/g, "-").replace(/日/g, "") : null;
}
function kindOf(name, foundIds) {
  const n = name.toLowerCase();
  const types = TYPE_PATTERNS.filter(t => foundIds.some(id => id.toUpperCase().startsWith(`${t}-`)) || n.includes(t.toLowerCase()));
  if (types.length) return types;
  if (/handoff|交付包|delivery/.test(n)) return ["DELIVERY"];
  if (/raw|原始|experiment/.test(n)) return ["RAW"];
  return ["OTHER"];
}
function primaryType(name, foundIds) {
  const base = `${name}\n${foundIds.join("\n")}`;
  const hit = base.match(/\b(OBS|ISS|FND|RULE|REF|STG|RM|ACT|DEC|CHG|HND|HANDOFF|EXP|RAW)-[A-Z0-9]/i);
  if (hit) return hit[1].toUpperCase();
  if (/handoff|交付包|delivery/i.test(name)) return "DELIVERY";
  if (/raw|原始|experiment/i.test(name)) return "RAW";
  return "OTHER";
}
function roleOf(kinds, name) {
  if (/handoff|交付包|delivery/i.test(name)) return "delivery_package";
  if (/raw|原始|experiment/i.test(name)) return "raw_registration";
  if (kinds.some(k => ["STG", "RM", "ACT", "DEC", "CHG"].includes(k))) return "stage_management";
  if (kinds.some(k => ["OBS", "ISS", "FND", "RULE", "REF"].includes(k))) return "knowledge_card";
  if (kinds.includes("DELIVERY")) return "delivery_package";
  if (kinds.includes("RAW")) return "raw_registration";
  return "other";
}
function parseInput(value) {
  if (!value) return { records: [] };
  return JSON.parse(value);
}
function mdReport(inv) {
  const lines = [`# Material Inventory`, ``, `Generated: ${inv.generatedAt}`, `Source root: ${inv.vaultRoot}`, `Policy: ${inv.policy}`, ``, `## Totals`, ``];
  for (const [k, v] of Object.entries(inv.totals)) if (v && typeof v === "object") continue; else lines.push(`- ${k}: ${v}`);
  lines.push(``, `### Knowledge-card types`, ``);
  for (const [k, v] of Object.entries(inv.totals.knowledge_card_types || {})) lines.push(`- ${k}: ${v}`);
  lines.push(``, `### Stage-management types`, ``);
  for (const [k, v] of Object.entries(inv.totals.stage_management_types || {})) lines.push(`- ${k}: ${v}`);
  lines.push(``, `## Items`, ``, `| role | primary_type | linked types | title | date | file_id | status | path |`, `|---|---|---|---|---|---|---|---|`);
  for (const x of inv.items) lines.push(`| ${x.role} | ${x.primary_type || "OTHER"} | ${x.types.join(", ")} | ${x.title.replace(/\|/g, "\\|")} | ${x.experiment_date || ""} | ${x.file_ids.join(", ")} | ${x.status || "unresolved"} | ${x.path.replace(/\|/g, "\\|")} |`);
  return lines.join("\n") + "\n";
}

const a = args(process.argv.slice(2));
if (!a.vault || !a.out) {
  console.error("Usage: node build_material_inventory.mjs --vault <obsidian-root> --out <dir> [--input <json>] [--keywords <a,b>]");
  process.exit(2);
}
const vault = path.resolve(String(a.vault));
const input = a.input ? parseInput(await fs.readFile(path.resolve(String(a.input)), "utf8")) : { records: [] };
const records = input.records || input.items || [];
const queryTerms = [...new Set([...list(a.keywords), ...records.flatMap(r => [r.title, r.experiment_title, r.keyword, r.file_id, ...(r.keywords || [])].filter(Boolean).map(String))])];
const files = await walk(vault);
const items = [];
for (const file of files) {
  const raw = await fs.readFile(file, "utf8");
  const fm = frontmatter(raw);
  const rel = path.relative(vault, file).replaceAll("\\", "/");
  const title = fm.title || firstHeading(raw, path.basename(file, path.extname(file)));
  const foundIds = ids(`${path.basename(file)}\n${raw.slice(0, 20000)}`);
  const file_ids = fileIds(raw);
  const tencent_urls = urls(raw);
  const searchable = `${rel}\n${title}\n${foundIds.join(" ")}\n${file_ids.join(" ")}\n${tencent_urls.join(" ")}\n${raw.slice(0, 20000)}`.toLowerCase();
  const matched = queryTerms.length === 0 || queryTerms.some(q => searchable.includes(String(q).toLowerCase()));
  if (!matched) continue;
  const types = kindOf(path.basename(file), foundIds);
  const role = roleOf(types, path.basename(file));
  items.push({ id: foundIds[0] || null, ids: foundIds, path: rel, title, experiment_date: dateOf(path.basename(file), fm, raw), file_ids, tencent_urls, types, primary_type: primaryType(path.basename(file), foundIds), role, status: fm.status || fm.state || fm.publication_state || fm.approval_state || null, matched_terms: queryTerms.filter(q => searchable.includes(String(q).toLowerCase())), source: "local_obsidian_metadata" });
}
items.sort((x, y) => String(x.experiment_date || "9999").localeCompare(String(y.experiment_date || "9999")) || x.path.localeCompare(y.path));
const typeNames = ["OBS", "ISS", "FND", "RULE", "REF", "STG", "RM", "ACT", "DEC", "CHG"];
const type_totals = Object.fromEntries(typeNames.map(t => [t, items.filter(x => x.primary_type === t).length]));
const totals = { all: items.length, delivery_packages: items.filter(x => x.role === "delivery_package").length, raw_registrations: items.filter(x => x.role === "raw_registration").length, knowledge_cards: items.filter(x => x.role === "knowledge_card").length, stage_management: items.filter(x => x.role === "stage_management").length, other: items.filter(x => x.role === "other").length, knowledge_card_types: Object.fromEntries(typeNames.filter(t => ["OBS", "ISS", "FND", "RULE", "REF"].includes(t)).map(t => [t, type_totals[t]])), stage_management_types: Object.fromEntries(typeNames.filter(t => ["STG", "RM", "ACT", "DEC", "CHG"].includes(t)).map(t => [t, type_totals[t]])) };
const inventory = { schema: "obsidian-material-inventory/v1", generatedAt: new Date().toISOString(), vaultRoot: vault, policy: "Local Obsidian metadata only; Tencent URLs/file_ids are matching keys; no Tencent正文 or external search.", queryRecords: records, queryTerms, totals, type_totals, items };
const out = path.resolve(String(a.out));
await fs.mkdir(out, { recursive: true });
await fs.writeFile(path.join(out, "material_inventory.json"), JSON.stringify(inventory, null, 2), "utf8");
await fs.writeFile(path.join(out, "material_inventory.md"), mdReport(inventory), "utf8");
console.log(JSON.stringify({ output: out, totals, matched: items.length }, null, 2));
