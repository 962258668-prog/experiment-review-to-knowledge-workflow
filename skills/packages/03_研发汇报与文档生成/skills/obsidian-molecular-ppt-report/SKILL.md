---
name: obsidian-molecular-ppt-report
description: 从 Obsidian 实验数据库中的交付包、原始记录登记和已批准知识卡制作可追溯的分子 POCT 研发汇报 PPT，并按用户要求组织项目结构与重点。
---

# Obsidian Molecular PPT Report

## 制作前确认汇报对象

开始制作报告前，必须先询问使用者本次主要汇报或阅读对象，并等待明确答复；上下文已有对象时也要带入简短确认。同一报告任务已完成这次确认时沿用结果，不因切换Skill重复询问。按共享入口的RPT-COMMON-008执行，未确认前不开始成稿；本门禁优先于一般的已知上下文直接匹配条款。

Use this skill when the user asks for an R&D presentation built from an Obsidian experiment database, especially for molecular amplification routes such as RAA/RPA, LAMP, RT-RAA, or RT-LAMP.

## Obsidian archive mode

When a user asks to沉淀 or归档 a completed PPT, copy the PPT as an intact artifact into the project's `05_阶段管理/阶段汇报/` directory and create a stage-report registration with the PPT version, SHA-256, report date, original experiment-date range, covered routes, source indexes, related decision record, and standard non-empty YAML arrays `tags` and `keywords`. Before creating that STG registration, read the [标签与关键词适用范围合同](../ivd-obsidian-publisher/references/terminology-metadata-scope-contract.md) and [标签与关键词治理合同](../ivd-obsidian-publisher/references/terminology-governance-contract.md); only write approved canonical terms allowed for STG, and route unmatched terms to the `candidate` human-review gate. The PPT is a user-reviewed integrated deliverable built from reviewed experiment packages and approved knowledge cards; do not re-review its pages, slice it into knowledge cards, or infer new scientific conclusions during archiving.

Register post-report decisions separately in `05_阶段管理/决策记录/`. A decision source registration is not an effective decision. After the user confirms the decision content, split it into post-decision experiment actions; use `$ivd-decision-action-reconciliation` to generate candidate experiment-to-action updates after published evidence becomes available, and stop at the human confirmation gate before formal write-back.

## Operating mode

For report drafting, substantive revision, continuous material collection, or delivery, read [共享报告规则入口](references/shared-report-rules.md) and load only the applicable phase, audience, and object rules. After the required audience confirmation, reuse the remaining known context and record the actual rule version. Archive-only requests follow the archive contract above without loading these writing or audience rules; shared rules do not widen source access or bypass material approval.

Work locally and treat the specified Obsidian database as the source of record. Use the user's prompts to decide emphasis, audience, date range, routes, and depth. Do not re-review or re-interpret Tencent Docs正文 when a corresponding Obsidian handoff, raw registration, or approved knowledge card already exists. Tencent URLs/file IDs are used for matching, traceable hyperlinks, and source navigation.

### Source discovery and pre-production material review

When the user provides experiment-record links, first use the links only to obtain the registered keyword and/or `file_id`. Use those identifiers to locate the corresponding Obsidian materials; do not read Tencent Docs正文 unless the user explicitly asks for it. If a requested Takara, DRDP, product, or literature source is not present in Obsidian, stop at the evidence gap and ask the user to provide the material rather than searching externally.

Before any PPT construction, prepare a readable, review-oriented material inventory for the user to screen. Group the hits at minimum into:

- delivery/handoff packages and raw-record registrations;
- knowledge cards, separated by type such as `OBS`, `ISS`, `FND`, `RULE`, and `REF`;
- stage-management materials, separated by type such as `STG`, `RM`, `ACT`, `DEC`, and `CHG`.

For each item, show its stable ID/path, original experiment date when applicable, publication or approval state, linked `file_id`, route/topic, key evidence or role, and proposed slide use. Also show totals by category and clearly mark duplicates, state conflicts, missing approval, out-of-scope items, and items needing user confirmation. Keep the presentation compact and scannable so the user can quickly decide what to retain, exclude, or request.

The user's screening and corrections at this stage are the authoritative material gate. Do not start PPT construction until the user has confirmed the material set when a pre-production review is requested. Apply exclusions and corrections to the evidence index and carry only the confirmed set into the deck. Do not reintroduce excluded routes or experiments merely because they are related.

Use the reusable scripts in `scripts/` for this gate:

1. `build_material_inventory.mjs` scans local Obsidian metadata and produces `material_inventory.json` and a readable Markdown inventory. It accepts user-provided keywords/file_ids and skips Tencent正文 caches.
2. `review_material_selection.mjs` creates `material_review_template.json`. The user assigns every item `include`, `exclude`, `pending`, or `need_user_material`; rerunning with the completed selection creates `approved_material_manifest.json`.
3. `build_deck_from_manifest.mjs` refuses to build unless `readyForDeck` is true and uses only `includedItems`. Existing project-specific builders may reuse its manifest contract and the v12 visual components.
4. `validate_deck_scope.mjs` checks the exported artifact for excluded IDs, forbidden terms, and missing traceability IDs.
5. `render_deck_qa.mjs` renders or inspects the deck and writes `qa_report.json` / `qa_report.md` for layout and export hygiene.

When a deck builder has already exported PNG/layout previews, pass that directory with `--rendered <preview-dir>` to `render_deck_qa.mjs`; this reuses the existing previews and avoids treating a valid export as an unrendered deck. The generated inventory and review template report per-type counts for `OBS/ISS/FND/RULE/REF` and `STG/RM/ACT/DEC/CHG` so the user can screen the source set quickly.

The manifest format is defined in [references/material-review-manifest.md](references/material-review-manifest.md). This skill's scripts handle evidence metadata and presentation QA only; they do not analyze bioinformatics data and do not perform biosafety review.

Before drafting, build a lightweight evidence index with, at minimum:

- project and route
- original experiment date (`experiment_date`)
- experiment name, Tencent URL and `file_id`
- Obsidian raw registration, handoff/delivery package, and knowledge-card IDs
- publication/approval state and any state conflict
- key observed data
- conclusion strength and evidence boundary
- suggested slide use

If an index already exists, update it incrementally. Do not duplicate a full source search for every deck.

## Date and evidence rules

1. Order experiments by the original raw-record `experiment_date`. Never substitute handoff creation, card approval, or publication dates.
2. Distinguish facts, observations, calculations, hypotheses, recommendations, and unresolved questions.
3. Do not promote exploratory evidence into formal claims. A single lowest positive point is not a formal LoD; a record-level abnormal fraction is not a validated false-positive rate; a strip signal or gel band does not establish product identity without the needed confirmation.
4. When local status text conflicts with publication metadata, use conservative wording such as "已登记资料", "已批准知识卡", or "已审核联合复审证据". Do not silently alter experimental facts.
5. Preserve units, replicate counts, sample mapping, controls, and the distinction between direct and indirect evidence.

## Default deck structure

Unless the user specifies another structure, use the following default where it fits the matched audience strategy; adjust technical depth and main-text/appendix allocation without dropping evidence needed for judgment:

1. Cover: project, audience, and original experiment-date range.
2. Contents: list routes/chapters and the question each chapter answers.
3. One chapter per route or project. Keep the same logical skeleton within each chapter:
   - method and detection chain
   - chronological experiment progression
   - project results and key numbers
   - evidence boundary, risk, or unresolved issue
   - next experiment and decision criteria
   - dedicated evidence/source page
4. Closing: cross-route status, management decision, and the three most important next actions.

The user may request a finer-grained technical deck. In that case, add pages rather than compressing away experimental logic. Make the work visible through variables changed, controls, repeat structure, reagent or primer preparation, environment changes, and why each experiment was run.

## Exception and contamination investigations

For false-positive or contamination topics, explain the chain of reasoning, not only the final result:

- phenotype: representative T-line/T/C or other raw readout, with experiment date and source
- hypothesis for each experiment
- intervention: primer redesign or dry-powder synthesis, stock/mix reconstitution, reagent/water change, room or lab change, high-standard reagent preparation and nucleic-acid extraction, opening/aerosol challenge, and parallel readouts when applicable
- observed result and what it rules in or out
- current ranked causes, unresolved confounding, control logic, and release/closure criteria
- impact on specificity, commercial value, repeatability, and downstream experiment cost

Do not call a control “solved” when multiple variables changed together or when product identity remains unconfirmed.

## Sources and notes

Every chapter needs a source page with clickable Tencent links. Link titles should include the experiment name and original experiment date. Speaker notes should list the Obsidian paths/IDs and state that the deck used published/approved local assets without re-parsing Tencent正文. Include a final sources/traceability page when the source set is large, grouped by route and date.

Use the evidence-index schema in [references/evidence-index.md](references/evidence-index.md) when creating or updating the reusable index.

## Production and delivery

Use the available Presentations/PPTX skill and `@oai/artifact-tool` JavaScript workflow. Reuse the established baseline deck structure and editable components when available: cover, contents, chapter divider, metric cards, timeline, result comparison, callout, next-step, evidence links, and Sources notes.

Default to rapid delivery after the factual and structural checks pass:

- ensure the PPTX exports and opens
- check slide count, order, key text, dates, numbers, links, and source notes
- fix material or layout defects that could affect readability or interpretation during the internal production QA pass; do not treat the user's pre-production material screening as a post-export slide review
- apply the shared media-and-delivery rule to preserve required local images/videos and their relationships; perform content/data, file/link, display, and playback checks separately
- repair known errors affecting use or judgment before delivery, including required media loss; when tools prevent a display or playback check, state the unverified item rather than treating structural checks as playback verification

### Post-export production QA

The material screening gate occurs before PPT construction. After the user-confirmed material set is used to generate the deck, perform a technical QA pass covering:

- factual scope: only the reviewed Obsidian packages/cards and approved management records are used;
- exclusions: routes, primer/probe work, controls, or prior reports explicitly excluded by the user do not appear in analysis or conclusions;
- evidence strength: exploratory observations, internal traceability points, hypotheses, and formal claims remain clearly separated;
- layout: title wrapping, text overflow, footer/source collision, chart labels, undefined or stale labels, and overlapping shapes;
- traceability: slide notes and final source page retain Obsidian IDs and the permitted Tencent `file_id` references.

If QA finds an implementation error, correct the source index, slide script, or deck, then re-export and re-render the affected slides. This is production verification, not a replacement for the user's pre-production material screening. The final delivery should state that the deck was built from the user-confirmed material set.

Do not overwrite previous deck versions. Save the new deck and build script with a new versioned name.
