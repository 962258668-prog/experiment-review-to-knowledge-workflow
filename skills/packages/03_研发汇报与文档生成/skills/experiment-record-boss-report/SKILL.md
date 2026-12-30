---
name: experiment-record-boss-report
description: Create boss-facing HTML progress review reports for IVD R&D projects from confirmed stage snapshots, experiment records, Gantt sheets, links, and performance images. Use when Codex needs to turn an approved IVD stage state into a logical management report with conclusions, evidence, concrete experiment-record hyperlinks, selective embedded images, and next-step plans; do not use the report to change project route state.
---

# Experiment Record Boss Report

## 制作前确认汇报对象

开始制作报告前，必须先询问使用者本次主要汇报或阅读对象，并等待明确答复；上下文已有对象时也要带入简短确认。同一报告任务已完成这次确认时沿用结果，不因切换Skill重复询问。按共享入口的RPT-COMMON-008执行，未确认前不开始成稿；本门禁优先于一般的已知上下文直接匹配条款。

## Purpose

Use this skill to turn IVD R&D experiment records into a boss-facing HTML progress review. The report should explain project progress, evidence-backed conclusions, key performance data, and next plans. Do not write a timeline-style lab notebook summary.

Before drafting or editing a report, read `references/report-rules.md` and convert the applicable rules into an internal checklist.

For drafting, substantive revision, continuous collection, or delivery, also read [共享报告规则入口](references/shared-report-rules.md), load the applicable phase rules plus management/a matching management-object profile, and record the actual rule version. After the required audience confirmation, reuse the remaining known context; this skill remains restricted to management reports and does not become a hospital or general technical-report skill.

## Default Boundaries

- Serve IVD R&D boss-facing periodic progress reviews, not general lab weekly reports.
- Output HTML by default.
- Use concrete experiment-record links from the Gantt sheet or record files. Do not substitute the Gantt master sheet for a specific experiment record.
- In a project lifecycle workflow, treat the confirmed stage snapshot and effective project state as the primary source. Use handoff packages as evidence indexes, not as permission to promote candidate conclusions.
- Never modify the project roadmap, project state, route status, gate status, or handoff package status while generating a report.
- For QD-LFIA or quantum-dot reports, never use visible-light strip intensity as performance evidence.
- Embed only images that support assay performance, quality control, or project-progress conclusions. Do not embed every image from the records.

## Workflow

1. Identify the current user request and any latest correction instructions. Treat newer user instructions as overriding previous report content.
2. Inventory the available files: Gantt/project sheet, experiment records, current HTML report, and image assets.
3. Extract task status, dates, task names, and experiment-record hyperlinks from the Gantt sheet. Use `scripts/extract_xlsx_hyperlinks.ps1` when links are stored in Excel hyperlinks.
4. Extract experiment purpose, background, key result, confirmed data, and candidate performance images from each experiment record.
5. Build a conclusion-evidence-link map. Organize by progress logic, not by experiment date.
6. Draft or update the HTML report with sections such as:
   - Core progress conclusion
   - FAM single-card evidence
   - DIG single-card evidence
   - Key performance data
   - Supporting materials and QC concerns
   - FAM/DIG multiplex-card next plan
7. Select images only when they directly support performance, QC, or a progress conclusion. Use `scripts/embed_html_images.ps1` to embed selected local image references for portable HTML delivery.
8. Link key conclusions, figure titles, data tables, and next-step nodes to their concrete experiment records.
9. Validate the report against the checklist in `references/report-rules.md` before delivery.

## Project lifecycle input boundary

Before drafting, verify that the project-state/stage snapshot and evidence index belong to the approved organization/project identity scope. The allowed subproject scope must come from the approved identity card. This public Skill does not embed project names. Shared organizational identity does not permit mixing evidence, route status, or conclusions across subprojects. The identity card supplies attribution only, not experiment names, keywords, evidence, or management conclusions.

When this skill is invoked after a stage retrospective, read these inputs first when available:

- `project-state.yaml` for the current effective stage and route status.
- The effective stage snapshot and its `data_cutoff`.
- `evidence-index.json` for published handoff packages and source references.
- The approved `roadmap-diff` and `next-stage-charter`.

Use only `effective`/`published` material for management conclusions. Treat `draft`, `candidate`, `superseded`, `retracted`, and `proposed` material as excluded or pending; do not silently use it as current progress. If a key conclusion lacks a confirmed snapshot, report the evidence gap and link the underlying record rather than upgrading the conclusion.

If no project state or stage snapshot is supplied, run in standalone report mode from the Gantt and experiment records. Label the report boundary clearly and do not claim that the project total roadmap or stage gate has been updated.

This report is a downstream presentation artifact. It may summarize, link, and visually explain confirmed conclusions, but it must not create a new technical conclusion, close a risk, switch a route, or start the next stage. Those changes belong to the stage retrospective and project-state update workflow.

## Script Use

### Extract Excel Hyperlinks

Use when a Gantt workbook contains an "实验记录链接" column or task names with hyperlinks:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/extract_xlsx_hyperlinks.ps1 -Path gantt.xlsx -OutputFormat markdown
```

The script is read-only. If a workbook is open or locked, copy it to a temporary/workspace path first and parse the copy without modifying the original.

### Embed HTML Images

Use after manually deciding which images belong in the report. The script embeds existing local `<img src="...">` references into a portable HTML copy:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/embed_html_images.ps1 -HtmlPath report.html -OutPath report.embedded.html
```

It skips remote URLs and existing `data:` images. Use the output summary to verify no local image references remain for the images intended to be embedded.

## Report Standards

- Lead with the management conclusion: what is now proven enough to advance, what evidence supports it, and what remains pending.
- Use data-backed language. Do not infer final product validation from early feasibility or single-card performance work.
- Distinguish completed, in-progress, and pending validation nodes.
- Mention QC issues only when they affect interpretation or next work; do not expand into unsupported root-cause speculation.
- Keep links and images portable and purposeful.
