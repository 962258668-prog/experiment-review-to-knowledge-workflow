#!/usr/bin/env node
import fs from "node:fs/promises";
import path from "node:path";
import { spawnSync } from "node:child_process";

function args(argv) { const o = {}; for (let i = 0; i < argv.length; i++) { if (!argv[i].startsWith("--")) continue; const k = argv[i].slice(2); o[k] = argv[i + 1]?.startsWith("--") || argv[i + 1] === undefined ? true : argv[++i]; } return o; }
function run(cmd, argv, cwd) { const r = spawnSync(cmd, argv, { cwd, encoding: "utf8", stdio: "pipe" }); return { code: r.status ?? 1, stdout: r.stdout || "", stderr: r.stderr || "" }; }
const a = args(process.argv.slice(2));
if (!a.pptx || !a.out) { console.error("Usage: node render_deck_qa.mjs --pptx <deck.pptx> --out <qa-dir> [--rendered <existing-render-dir>]"); process.exit(2); }
const pptx = path.resolve(String(a.pptx)); const out = path.resolve(String(a.out)); await fs.mkdir(out, { recursive: true });
const rendered = path.resolve(String(a.rendered || path.join(out, "rendered"))); await fs.mkdir(rendered, { recursive: true });
const warnings = []; const errors = []; const actions = [];
if (!a.rendered) {
  const pdf = path.join(out, `${path.basename(pptx, path.extname(pptx))}.pdf`);
  const soffice = process.env.SOFFICE || "soffice";
  const r = run(soffice, ["--headless", "--convert-to", "pdf", "--outdir", out, pptx], path.dirname(pptx));
  if (r.code !== 0) warnings.push(`LibreOffice render unavailable: ${r.stderr.trim() || r.stdout.trim()}`); else actions.push(`Rendered PDF: ${pdf}`);
  if (await fs.stat(pdf).catch(() => null)) {
    const pdftoppm = process.env.PDFTOPPM || "pdftoppm";
    const rr = run(pdftoppm, ["-png", "-r", "120", pdf, path.join(rendered, "slide")], out);
    if (rr.code !== 0) warnings.push(`pdftoppm unavailable: ${rr.stderr.trim() || rr.stdout.trim()}`); else actions.push("Rendered slide PNGs with pdftoppm");
  }
}
const files = await fs.readdir(rendered).catch(() => []);
const layoutFiles = files.filter(x => x.endsWith(".layout.json")); const pngs = files.filter(x => x.endsWith(".png"));
const allText = [];
for (const f of layoutFiles) { try { const obj = JSON.parse(await fs.readFile(path.join(rendered, f), "utf8")); allText.push(JSON.stringify(obj)); } catch { warnings.push(`Unreadable layout JSON: ${f}`); } }
const inspect = path.join(path.dirname(pptx), `${path.basename(pptx)}.inspect.ndjson`);
if (await fs.stat(inspect).catch(() => null)) allText.push(await fs.readFile(inspect, "utf8"));
const text = allText.join("\n");
for (const term of ["undefined", "NaN", "lorem ipsum", "placeholder", "TODO"]) if (text.toLowerCase().includes(term.toLowerCase())) warnings.push(`Suspicious text found: ${term}`);
if (!pngs.length && !layoutFiles.length) warnings.push("No rendered PNG or layout JSON found; visual QA still requires opening the rendered output.");
const report = { schema: "obsidian-deck-render-qa/v1", pptx, rendered, pngCount: pngs.length, layoutCount: layoutFiles.length, warnings, errors, actions, pass: errors.length === 0 && warnings.length === 0, note: "This validates export/render hygiene and visible layout signals only; it does not analyze experimental, bioinformatics, or biosafety content." };
await fs.writeFile(path.join(out, "qa_report.json"), JSON.stringify(report, null, 2), "utf8");
await fs.writeFile(path.join(out, "qa_report.md"), [`# Deck QA`, ``, `- pass: ${report.pass}`, `- PNGs: ${pngs.length}`, `- layouts: ${layoutFiles.length}`, ``, `## Warnings`, ...warnings.map(x => `- ${x}`), ``, `## Actions`, ...actions.map(x => `- ${x}`)].join("\n") + "\n", "utf8");
console.log(JSON.stringify(report, null, 2));
