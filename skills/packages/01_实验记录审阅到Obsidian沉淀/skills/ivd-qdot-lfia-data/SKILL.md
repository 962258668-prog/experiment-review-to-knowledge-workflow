---
name: ivd-qdot-lfia-data
description: Electronic Excel experiment-record and data-processing automation for IVD R&D work focused on quantum-dot lateral flow immunoassay (QD-LFIA). Use when Codex needs to maintain user-defined raw data recognition, processing, reporting, or table-formatting rules; generate fully electronic experiment records from the template; ask missing-record follow-up questions; apply section 6 experimental-design rules including structured-vs-simple test judgment; or process fluorescence/strip-reader assay data.
---

# IVD QD-LFIA Data Automation

## Core Workflow

1. Treat user-supplied rules as authoritative.
2. Before processing data, read `references/rules-readme.md`, identify every confirmed rule that applies to the current task, and convert those rules into an execution checklist. Confirmed rules are mandatory: do not merely record or mention them; implement them or mark the final experiment-record generation as blocked with the reason.
3. Run the pre-processing checklist in `references/rules-readme.md` before calculating or reporting derived results, including raw `NO`/design-order matching and confirmation of whether Data/鏁版嵁-profile position signal extraction is needed.
4. If the user provides a new recognition, recording, or processing rule, update `references/rules-readme.md` before applying the rule to future work.
5. Keep the boundary between raw data recognition, experiment metadata, processing logic, derived metrics, and reporting explicit.
6. Preserve raw input files. Do not overwrite raw data; write the final experiment-record workbook to a separate user-facing output folder. Bundled generation scripts default to the current working directory's `work/generated` folder when `-OutPath` is omitted, but ordinary skill use should pass an explicit final `-OutPath` when available and avoid leaving intermediate workbook/CSV files as deliverables. Do not keep generated workbook/CSV examples inside the skill folder.
7. When a required rule or confirmation is missing, first extract and restate the important information the user has already supplied, then judge executability as `executable`, `executable_with_reminders`, or `blocked`. Ask only the minimum blocking follow-up questions needed to move from `blocked` to executable. Do not default to asking the user to fill a table; use CSV/Excel collection templates only when the user explicitly wants a table or the missing mapping is too large for efficient conversational capture. If a non-blocking field is absent, record it as `鏈～鍐檂 or explicitly remind the user in the final delivery; do not create a separate intermediate file just to collect it. If a temporary assumption is used, label it clearly and never present final scientific conclusions from it.
8. For experiment records, use `assets/experiment-record-template.xlsx` as the Excel template baseline. Output workbooks must keep `sheet1=涓婚〉`, `sheet2=鍘熷鏁版嵁`, and `sheet3=澶勭悊濂界殑鏁版嵁`; the template notes-source checklist is a rule/checklist source only and is not kept as an output sheet. Keep `鍘熷鏁版嵁` as an unformatted value copy of the analyzed raw data: no added widths, borders, fills, filters, freezes, conditional formatting, or other beautification.
9. If the user has not provided content required by the experiment record template or its notes-source checklist, use the referenced pre-generation follow-up checklist in `references/rules-readme.md` to distinguish blocking from non-blocking omissions. Ask about blocking omissions before generating the workbook; for non-blocking omissions, fill the workbook with the confirmed placeholder value or explicit not-applicable value according to the confirmed rules and explicitly remind the user in the final response.
10. Before producing a final Excel experiment record, perform the referenced missing-item check from `references/rules-readme.md` internally and classify executability as `executable`, `executable_with_reminders`, or `blocked`. Do not stop to deliver a separate missing-item summary when the record is executable; generate the final experiment-record workbook directly and include only a concise missing-item/reminder summary in the final response. If blocked, do not generate a misleading workbook; ask the minimum blocking questions.
11. Treat experiment records as fully electronic. Do not ask about or remind users of non-electronic record requirements.
12. For section `6.瀹為獙璁捐`, apply the experimental-design rules in `references/rules-readme.md`. First judge from the R&D user's input whether the experiment is a structured design or a simple reagent-performance test. If the input includes clear experimental objects, factors, levels, and effects, treat it as structured design: apply the three elements and six principles, then ask for the experimental group and control group and record them in section 6. If the experiment has no variables or control group and is only a simple reagent-performance test, use the simplified design path and capture the test object, purpose, conditions, steps, evaluation indicators, and judgment method.
12a. Before writing homepage sections 5, 6, 7, 8, or 9, perform a content-source audit: write only information supplied in the current user request, confirmed mapping/design files, recognized raw data fields, or a deliberately selected preset. Do not carry historical sample-case materials, factors, groups, test order, design principles, or chart conditions into a new experiment. If the user supplies terms such as process, reaction temperature, low/high samples, or groups for the current experiment, use them normally; the rule is source-based, not a forbidden-word check.
13. For confirmed quantum-dot immunofluorescence reader CSV files, read Chinese headers with an appropriate Chinese encoding when needed, treat one row as one reagent-card test, use NO/NO. as the true test order, and never assume row order alone matches the experiment design. For project blocks, if valid data exists and only project 1 has valid data, use project 1 directly for T, C, T/C, and previously required fields. If one row contains valid data for multiple project blocks, treat the card as a multiplex reagent card with multiple T/C line pairs from one chromatography run, and ask what project 1, project 2, etc. detect before analysis.
14. For reader peak profiles, find the first-row header named `Data` or `鏁版嵁` and treat that column as peak point 1, build the profile from consecutive values starting there, stop at the first signal value of `0`, and ask whether the R&D user needs a position-specific raw light signal value. T, C, and T/C are already written by the instrument and should be extracted directly without extra processing.
15. If the reader CSV `NO` range is known but the experiment-design mapping is not yet confirmed, first ask interactive questions to collect the blocking mapping logic, grouping, and repeat rules. Use `scripts/new_design_mapping_template.ps1` only when the R&D user explicitly asks for a table or when many `NO` rows make conversational capture inefficient and the user accepts a batch template. Do not treat an empty template as confirmed mapping; a future `DesignMappingPath` must include `MappingConfirmed` set to TRUE/YES/1/confirmed for every used `NO`.
16. Use `scripts/new_reader_csv_experiment_record_draft.ps1` only as an internal workbook-construction helper after the project block, `NO`-to-design mapping, and Data/profile position signal requirements are confirmed. The script requires an explicit position-signal decision: pass `-SignalPosition` when confirmed positions should be included, or `-NoSignalPosition` when the R&D user confirmed no position signal column is needed. Because the helper name and baseline output are draft-oriented, the skill user must complete the required homepage sections, confirmed formulas/formatting, validation, and reminder summary before presenting the workbook as the final experiment record. Do not deliver the helper output itself as the final record when required final-record content is still missing.
17. After creating any experiment-record workbook, validate its boundary with `scripts/validate_experiment_record_workbook.ps1`: sheet order, dimensions, `澶勭悊濂界殑鏁版嵁` header, and, when a source CSV is available, exact `鍘熷鏁版嵁` sheet vs source CSV consistency via `-SourceCsvPath` and the `raw_data_comparison` result. This validation does not validate scientific conclusions, formulas, or QC thresholds.
18. For table beautification, workbook formatting, or homepage result-presentation requests, read rules `R-0030` through `R-0047`, the `table_beautification_format_rule` draft entry, and the "琛ㄦ牸缇庡寲涓庢牸寮忚姹傞噰闆嗘竻鍗? in `references/rules-readme.md`. Apply confirmed basics only: Microsoft YaHei workbook font, homepage titles in blue 11 pt bold in column A, homepage subitems as bold short labels with colons followed by the indented content on the next row, but when a section has no finer content or the item label duplicates the section title, write the content or main table directly below the title starting in column B. Preserve required items with `鏈～鍐檂 unless explicitly `涓嶉€傜敤`, write ordinary narrative as one sentence per row without manual line breaks or merged cells, keep table cells without automatic wrapping, use horizontal merges within the same row when long table text would otherwise be hidden, avoid custom row-height changes, and output explicit numbering fields such as `NO`, material item number, experiment group number, and repeat number as Excel numeric cells. In section 6, keep the factor-level table limited to variables; choose level columns from the variable with the most levels, fill absent levels with `\`, write the overall experiment size below the table, and do not output `瀹為獙绫诲瀷` as a worksheet item because it is only an internal conversation judgment. In `澶勭悊濂界殑鏁版嵁`, when repeats exist, place average columns after the direct test-data columns and precision columns after average columns; use Excel formulas `AVERAGE(...)` and `STDEV.S(...)/AVERAGE(...)`, not static values. Outside `鍘熷鏁版嵁`, display T and C without decimals, T/C with two decimals, precision as one-decimal percentages, and apply the confirmed four-color precision conditional formatting with both whole-cell fills and matching text colors. For homepage section 9, ask which variables, conditions, effects, and analysis method the R&D user wants; for any user-requested analysis, cite data from `澶勭悊濂界殑鏁版嵁`, use averages when repeats exist, describe the condition/factor/effect relationship, and place the corresponding Excel formulas, analysis result table, or Excel-native chart below or beside the cited table so the cited data use is visible. Chart and analysis type must follow the user's request and are not limited to linear fitting. Treat experiment materials as visible/tangible physical items only, such as instruments, reagent cards, antigens, antibodies, and samples; do not list reaction temperature, operations, operating modes, or time settings as materials. Record any additional user-confirmed table-formatting requirement before applying it, then verify it was actually applied before final delivery.

## Updating Rules During Conversation

1. Classify each user statement as one of: raw data recognition, experiment record field, data processing, quality control, output/reporting, or workflow governance.
2. Decide whether the statement creates a new rule, revises an existing rule, deprecates a rule, or answers an unresolved question.
3. Check the "缂栧彿瑙勮寖" section, then assign the next available `R-####` ID for new rules. Keep existing IDs when revising or deprecating rules.
4. Record draft information as `draft` when any trigger, input field, formula, threshold, output, or exception is incomplete.
5. Promote a rule to `confirmed` only when the user has stated it as operationally reliable.
6. If two confirmed rules conflict, do not silently choose one. Record the conflict in `references/rules-readme.md` and ask the user to resolve it before using either rule for affected outputs.
7. After updating the README, summarize the exact rule IDs changed.

## Rule Capture

When the user describes a new rule, record it in `references/rules-readme.md` with:

- Rule ID
- Status: `confirmed`, `draft`, or `deprecated`
- Scope: raw data recognition, experiment record, processing, quality control, reporting, or file output
- Trigger condition
- Procedure
- Output fields or files
- Notes, examples, and unresolved questions

Prefer short, testable rules. Split broad instructions into multiple rules when they affect different stages of the workflow.

Use the "蹇€熻鍒欓噰闆嗘ā鏉? and "瑙勫垯褰曞叆绀轰緥" sections in `references/rules-readme.md` when converting informal user instructions into structured entries. If the user gives only part of a rule, preserve the partial rule as `draft` and add the missing pieces to the unresolved questions table.

Before running bundled scripts, check the "鍙墽琛岃剼鏈笌閫傜敤杈圭晫" section in `references/rules-readme.md` for each script's allowed outputs and stop conditions.

## Working With Excel Files

Use `scripts/extract_xlsx_text.ps1` to inspect Excel templates or raw `.xlsx` files before turning workbook content into rules. The script reads workbook XML only; it does not modify the source file. Prefer this script when extracting worksheet names, non-empty cell coordinates, row text, template headings, or notes that need to be recorded in `references/rules-readme.md`.

Example:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/extract_xlsx_text.ps1 -Path assets/experiment-record-template.xlsx
```

## Working With Reader CSV Files

Use `scripts/inspect_reader_csv.ps1` to inspect confirmed quantum-dot immunofluorescence reader CSV files. The script recognizes structure only: encoding, row count, `NO` order, project blocks, Data/鏁版嵁 peak start, first signal value of `0`, and required follow-up items. It does not produce final processed results.

Example:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/inspect_reader_csv.ps1 -Path raw-reader-export.csv
powershell -ExecutionPolicy Bypass -File scripts/inspect_reader_csv.ps1 -Path raw-reader-export.csv -OutputFormat markdown
powershell -ExecutionPolicy Bypass -File scripts/inspect_reader_csv.ps1 -Path raw-reader-export.csv -SignalPosition 200 -OutputFormat markdown
```

Use default JSON output for automation and `-OutputFormat markdown` for an R&D-readable recognition summary. When using the inspector output, follow the "鍘熷鏁版嵁璇嗗埆鎽樿妯℃澘" in `references/rules-readme.md`. Respect the `processing_gate`: `recognition_only` means only recognition summaries, missing-confirmation checklists, draft NO mapping, or explicitly labeled position-signal previews are allowed.
Use `-SignalPosition` for position-signal previews. `-BackgroundPosition` is accepted only as a compatibility alias and should not be used in new examples. When follow-up is needed after reader CSV recognition, ask in the order defined by "璇绘暟浠?CSV 璇嗗埆鍚庣殑鏍囧噯杩介棶椤哄簭"; do not skip project block, NO mapping, or position-signal gates.

## Creating Design Mapping Templates

Use `scripts/new_design_mapping_template.ps1` after recognizing a reader CSV `NO` range only when the R&D user explicitly needs a structured table or accepts batch collection for a large experiment-design mapping. The template is only a blank collection aid; it is not confirmed mapping until the user fills every relevant `NO` row and sets `MappingConfirmed` to TRUE/YES/1/confirmed.

Example:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/new_design_mapping_template.ps1 -NoMin 1 -NoMax 60 -OutPath work/generated/design_mapping_NO1-60_template.csv
```

If `-OutPath` is omitted, the script writes to `work/generated` under the current working directory.

## Creating Draft Experiment Records / Creating Final Experiment Records From Reader CSV

This section keeps the legacy heading phrase for validator compatibility, but the operational behavior is final-record generation: intermediate helper workbooks are internal only.

Use `scripts/new_reader_csv_experiment_record_draft.ps1` as an internal workbook-construction helper when the user asks to generate a final Excel experiment record from a confirmed reader CSV and the required gates have been met: project block, `NO`-matched experiment design, and optional Data/profile signal positions. The helper preserves the analyzed CSV in the raw-data sheet and creates the processed-data sheet with direct T, C, T/C extraction, confirmed position-signal columns, and repeat average/precision formula columns when repeats are present. Continue from that helper output to complete the final homepage record, formatting, validation, and reminder summary.
 Before using the helper, check the script boundary section in `references/rules-readme.md` (`可执行脚本与适用边界`) and the reader CSV follow-up section (`读数仪 CSV 识别后的标准追问顺序`).
Example for the current recorded case:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/new_reader_csv_experiment_record_draft.ps1 -Path raw-reader-export.csv -ProjectNumber 1 -SignalPosition 200 -DesignMappingPreset case-20260609110536
```

If `-OutPath` is omitted, the script writes a helper workbook to `work/generated` under the current working directory. For ordinary final-record generation, pass an explicit `-OutPath` in the user-facing output folder and do not present `work/generated` files as deliverables.

For future experiments, prefer a user-confirmed design-mapping CSV with a `NO` column, condition columns, and `MappingConfirmed` set for every used `NO`:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/new_reader_csv_experiment_record_draft.ps1 -Path raw-reader-export.csv -ProjectNumber 1 -NoSignalPosition -DesignMappingPath design-mapping.csv
```

Treat the helper output as an internal construction state, not as the delivered record. Do not use this script to infer missing experiment metadata, choose a project block automatically, add unconfirmed position-signal columns, omit the position-signal decision, or calculate final section 7 conclusions. After helper generation, complete only the content supported by user-provided information, confirmed mapping/design files, recognized raw data fields, or deliberately selected presets.

Validate the generated workbook structure before presenting it as the final experiment record:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/validate_experiment_record_workbook.ps1 -Path work/generated/experiment_record_draft.xlsx -SourceCsvPath raw-reader-export.csv -ExpectedProcessedHeader "NO,瀹為獙鏉′欢,T,C,T/C" -PreviewProcessedRows "1,2"
```

## Working With Output Formatting

Use rules `R-0030` through `R-0047`, the `table_beautification_format_rule` draft entry, and the "琛ㄦ牸缇庡寲涓庢牸寮忚姹傞噰闆嗘竻鍗? in `references/rules-readme.md` when the user provides workbook, table-formatting, or homepage result-presentation requirements. Confirmed basics are usable for experiment-record drafts: Microsoft YaHei, blue 11 pt bold homepage section titles in column A, homepage subitems as bold short labels with colons and indented content on the next row, no repeated same-name label when a section has no finer content, required entries retained with `鏈～鍐檂 or explicit `涓嶉€傜敤`, bordered tables for structured materials/design/data blocks, table cells without automatic wrapping, horizontal merges for long table fields, no `瀹為獙绫诲瀷` item in section 6, `澶勭悊濂界殑鏁版嵁` repeat statistics as Excel formulas, confirmed T/C and precision number formats, confirmed precision conditional formatting with whole-cell fills and matching text colors, section 9 design-result relation tables using confirmed effects and averages for repeated tests, section 9 analysis citation tables plus matching Excel formulas, analysis result tables, or Excel-native charts for any user-requested analysis, and no formatting added to `鍘熷鏁版嵁`.
 Use the table beautification capture checklist (`表格美化与格式要求采集清单`) only when new formatting requirements need to be captured.
For homepage narrative, write one sentence per row without manual line breaks or merged cells. For homepage tables and result-citation tables, keep column A reserved for major section titles only; start tables at column B or later. For tables, do not enable automatic wrapping; if disabling wrapping would hide a field, choose horizontal merge width according to the amount of text so the content displays in one line while preserving row height. Do not write custom row heights or solve overflow by increasing row height. Output explicit numbering fields such as `NO`, material item numbers, experiment group numbers, and repeat numbers as Excel numeric cells unless doing so would violate raw-data preservation. For factor-level tables, include only variables and put non-variable details such as experiment object, effects, grouping, and design principles in separate labeled entries. For any formatting area still not confirmed, keep the basic draft workbook format rather than inventing a final style.

Formatting rules remain `draft` until the user states an operational rule clearly. Do not turn a sample style choice into a universal rule unless the user confirms that it should apply generally.

Use `scripts/new_table_format_requirements_template.ps1` when the user needs a CSV template for collecting table-formatting requirements. The template is only a collection aid; rows become usable rules only after the R&D user fills concrete requirements and sets `RequirementConfirmed` for the relevant rows.

Example:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/new_table_format_requirements_template.ps1
```

Use `scripts/validate_table_format_requirements.ps1` to check a filled table-formatting requirements CSV before registering rules or applying formatting. The validator is read-only and reports `needs_input`, `needs_fix`, or `ready_to_register`; per rule `R-0031`, even `ready_to_register` still means the confirmed rows must be written into `references/rules-readme.md` before use. Use `-OutputFormat markdown` when presenting an R&D-readable summary in conversation; JSON remains the default automation output.

Example:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/validate_table_format_requirements.ps1 -Path work/generated/table_format_requirements_template.csv
powershell -ExecutionPolicy Bypass -File scripts/validate_table_format_requirements.ps1 -Path work/generated/table_format_requirements_template.csv -OutputFormat markdown
```

When the validator returns `ready_to_register`, use `scripts/new_table_format_rule_registration_draft.ps1` to generate README candidate rows for the rule registry, output-rules section, and change log. This script is also read-only: it does not edit `references/rules-readme.md` and does not apply workbook formatting. By default it derives the next `Rule ID` from `references/rules-readme.md`; use `-RulesReadmePath` for a nonstandard rule source or `-StartRuleId` only when manually overriding. Always verify `Rule ID`, scope, `ChangeDate`, and `R-0031` before copying candidate rows into the README.

Example:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/new_table_format_rule_registration_draft.ps1 -Path work/generated/table_format_requirements_template.csv -ChangeDate 2026-06-10 -OutputFormat markdown
```

## Summarizing Rule State

Use `scripts/summarize_rules_readme.ps1` for a read-only snapshot of the living rule source before continuing long rule-entry sessions. The JSON output is useful for automation; `-OutputFormat markdown` is better for a short conversational status. The summary reports rule count, latest and next `Rule ID`, status and scope counts, unresolved questions, key user questions, and recent change-log rows selected by date. It does not create, revise, deprecate, or apply rules.

Example:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/summarize_rules_readme.ps1
powershell -ExecutionPolicy Bypass -File scripts/summarize_rules_readme.ps1 -OutputFormat markdown -RecentChanges 5
```

## Validating Rule Updates

After updating `references/rules-readme.md`, `SKILL.md`, bundled assets, or `agents/openai.yaml`, run `scripts/validate_rules_readme.ps1` from the skill root. The script checks required README sections, key experiment-record rules, bundled assets, `agents/openai.yaml` metadata, rule IDs, draft placeholders, and the fully electronic record boundary.

For table-formatting rules, the validator also checks that any confirmed `杈撳嚭鎶ュ憡-琛ㄦ牸鏍煎紡` rule registered in the rule table has the same `Rule ID` represented in the output-rules section and change log. If you copy rows from `scripts/new_table_format_rule_registration_draft.ps1`, copy all three candidate row types before running the validator.

Example:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/validate_rules_readme.ps1
```

## Data Handling Boundaries

- Raw data recognition: identify file types, instrument outputs, naming conventions, worksheets, columns, units, and replicate structure. For confirmed quantum-dot immunofluorescence reader CSV files, apply the fixed-format rules: `NO`/`NO.` is test order, exported rows may be descending, T/C fields are mapped by project block, single valid project 1 is used without extra project-block questioning, multiple valid project blocks are treated as multiplex reagent-card data requiring project-meaning confirmation, the first-row `Data`/`鏁版嵁` header marks the first peak point, peak profiles stop at the first `0`, and raw data must be matched to the experiment-design card order before formal processing. Use the "鍘熷鏁版嵁涓庡疄楠岃璁￠『搴忓尮閰嶆鏌ユ竻鍗? before calculating or summarizing results. Treat the remaining draft raw-recognition table in `references/rules-readme.md` as candidate recognition elements until the user confirms them.
- Experiment record: capture sample information, batch/reagent information, test strip information, reader settings, incubation conditions, dilution schemes, operator notes, and timestamps when available. Use the Excel template asset and enforce the confirmed homepage sections, notes-source checklist requirements, section `6.瀹為獙璁捐` rules, section 7-9 rules, and three-sheet output structure in `references/rules-readme.md`. Keep `鍘熷鏁版嵁` identical to the analyzed raw export, and put T, C, T/C, optional confirmed Data/鏁版嵁-profile position signal values, and `NO`-matched experiment conditions in `澶勭悊濂界殑鏁版嵁`; treat the draft field table as candidate fields until the user confirms them.
- Processing: transform recognized raw signals into derived values according to confirmed rules. Treat the draft processing table in `references/rules-readme.md` as candidate processing elements until the user confirms formulas, thresholds, model choices, and exception handling.
- Quality control: flag invalid files, missing fields, outliers, failed controls, replicate problems, or rule conflicts. Treat the draft QC table in `references/rules-readme.md` as candidate quality gates until the user confirms thresholds, pass/fail rules, and failure actions.
- Reporting: produce user-facing summaries, tables, charts, workbook formatting, and processing logs without hiding assumptions. Treat the draft output table in `references/rules-readme.md` as candidate output requirements until the user confirms formats, fields, table beautification rules, charts, logs, and final-report gates.

## Current Rule Source

Use `references/rules-readme.md` as the living source of truth. This skill is intentionally incomplete until the user supplies the full QD-LFIA data recognition and processing rules over time.

## Final-Record Direct Generation Override

When the user asks to process reader CSV data, analyze QD-LFIA results, or create an experiment record, treat the final electronic Excel experiment-record workbook as the default user-facing deliverable. Run raw-data recognition, NO/design matching, position-signal extraction, missing-item checks, helper workbook generation, and validation as internal steps only.

Do not stop at or deliver intermediate extraction tables, recognition summaries, blank mapping templates, helper workbooks, or missing-item summaries when the request is executable. If the user's current message provides enough information to resolve project block, NO mapping, signal-position needs, analysis goal, and output format, continue directly to the final experiment-record workbook.

If a blocking item is still missing, ask only the minimum blocking follow-up question. Deliver an intermediate recognition or extraction artifact only when the user explicitly asks for it, or when final-record generation is blocked and the artifact is needed to explain the blocking issue. Label any such artifact as non-final.

For reader CSV experiment-record workflows, `scripts/inspect_reader_csv.ps1`, design-mapping templates, and `scripts/new_reader_csv_experiment_record_draft.ps1` are construction aids, not deliverables. The final answer should link the completed final workbook and any explicitly requested final companion outputs, plus a concise validation/reminder summary.
