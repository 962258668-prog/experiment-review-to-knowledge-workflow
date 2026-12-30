#!/usr/bin/env node
import fs from "node:fs/promises";
import path from "node:path";

function args(argv) { const o = {}; for (let i = 0; i < argv.length; i++) { if (!argv[i].startsWith("--")) continue; const k = argv[i].slice(2); o[k] = argv[i + 1]?.startsWith("--") || argv[i + 1] === undefined ? true : argv[++i]; } return o; }
function walkText(value, out = []) { if (typeof value === "string") out.push(value); else if (Array.isArray(value)) value.forEach(x => walkText(x, out)); else if (value && typeof value === "object") Object.values(value).forEach(x => walkText(x, out)); return out; }
const a = args(process.argv.slice(2));
if (!a.manifest || !a.artifact) { console.error("Usage: node validate_deck_scope.mjs --manifest <approved_material_manifest.json> --artifact <inspect.ndjson|debug-proto.json|text.txt> [--forbid <term1,term2>]"); process.exit(2); }
const manifest = JSON.parse(await fs.readFile(path.resolve(String(a.manifest)), "utf8"));
const raw = await fs.readFile(path.resolve(String(a.artifact)), "utf8");
const text = raw.toLowerCase();
const allowed = new Set((manifest.includedItems || []).flatMap(x => [x.id, ...(x.ids || []), ...(x.file_ids || [])]).filter(Boolean).map(String));
const excluded = new Set((manifest.excludedItems || []).flatMap(x => [x.id, ...(x.ids || []), ...(x.file_ids || [])]).filter(Boolean).map(String));
const defaultTerms = ["rt-lamp", "mix-b", "引物/探针", "四路线阶段汇报"];
const forbidden = [...new Set([...(a.forbid ? String(a.forbid).split(",") : []), ...defaultTerms].map(x => x.trim().toLowerCase()).filter(Boolean))];
const forbiddenHits = forbidden.filter(t => text.includes(t));
const excludedHits = [...excluded].filter(id => text.includes(id.toLowerCase()));
const includedMissing = [...allowed].filter(id => id && (id.startsWith("OBS-") || id.startsWith("ISS-") || id.startsWith("FND-") || id.startsWith("RULE-") || id.startsWith("REF-") || id.startsWith("STG-") || id.startsWith("RM-") || id.startsWith("ACT-") || id.startsWith("DEC-") || id.startsWith("CHG-") || id.startsWith("HND-") || id.startsWith("EXP-")) && !text.includes(id.toLowerCase()));
const result = { schema: "obsidian-deck-scope-report/v1", readyForDeck: manifest.readyForDeck === true, forbiddenHits, excludedHits, includedIdMissingFromArtifact: includedMissing, pass: manifest.readyForDeck === true && forbiddenHits.length === 0 && excludedHits.length === 0, note: "This validates material scope and traceability only; it does not analyze experimental or bioinformatics data." };
console.log(JSON.stringify(result, null, 2));
if (!result.pass) process.exit(1);
