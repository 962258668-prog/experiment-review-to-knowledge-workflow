# IVD Boss Report Rules

## Explicit Requirements

1. Structure the report by logic and progress conclusion, not by chronological experiment record.
2. Explain what has been run through, what data supports it, and what the next project step is.
3. Attach original experiment-record links to progress conclusions and key data.
4. Prefer links from the Gantt sheet column named "实验记录链接".
5. Do not request, verify, or depend on Tencent Docs login permission. The boss has their own access.
6. Do not point all links to the Gantt master sheet unless the user explicitly asks for the master sheet link.
7. If a future node genuinely lacks a concrete record link, mark it as "待补具体实验记录链接" or equivalent.
8. Use experiment images or data plots to explain FAM and DIG quantum-dot reagent-card performance when the image supports the conclusion.
9. Performance discussion should focus on linearity, sensitivity, background discrimination, detection range, QC material behavior, or similarly relevant metrics.
10. Output HTML by default. Select images that support performance, QC, or progress conclusions; carry selected local media according to the shared media-and-delivery rule, with embedding as the default. Do not import every image from the records.
11. Include next work for FAM/DIG multiplex card production, multiplex QC material preparation, and multiplex performance testing when relevant.
12. User corrections override prior report text immediately.
13. User-submitted experiment records for reporting are assumed to have concrete links; find them from the Gantt sheet or record files before marking them missing.
14. For quantum-dot reports, visible-light strip intensity must never be used as performance evidence.

## Implicit Requirements

1. Do not turn the report into a lab-record timeline.
2. Do not use "visible to the naked eye" strip intensity as quantum-dot reagent-card performance evidence.
3. Do not mix colloidal-gold interpretation logic with quantum-dot interpretation logic.
4. Do not include photos that only show shooting order, placement order, or intern test order unless they directly support quantum-dot reader data or performance.
5. Do not use visible-light photos to explain quantum-dot fluorescence signal strength unless the user explicitly says the photo has independent evidentiary value.
6. Do not emphasize issues the R&D team has judged non-critical, such as the particle-size issue in the source case.
7. Do not treat principle diagrams, labeling-principle diagrams, or conjugation-principle diagrams as tracer-output or performance-validation evidence.
8. Do not include EDC/NHS-style principle diagrams unless the user explicitly asks for reaction-principle explanation.
9. Do not add unconfirmed risk judgments, failure causes, or technical guesses for completeness.
10. Do not try to read login state, request access, or verify whether the boss can access Tencent Docs.
11. Do not link every item to the currently open page or Tencent Docs master sheet.
12. Do not use a master-sheet link as a substitute when a concrete experiment-record link has not yet been located; continue looking in the Gantt or record files.
13. Do not leave local `C:\...` image paths as final HTML image sources.
14. Do not deliver an HTML report that only opens completely on the current computer.
15. Do not retain old evidence cards, images, or wording after the user has rejected them.
16. Do not include temporary copied workbooks, parser intermediate files, or automation details in the boss report.
17. Do not write "supports next step" as "final product validation is complete".
18. Do not describe unfinished multiplex nodes as completed. Clearly separate completed, in-progress, and pending validation.

## Report Writing Guidance

- Title should name the project object and report purpose, for example "FAM/DIG 标签核酸扩增产物的量子点试剂卡检测性能推进报告".
- First viewport/first section should give the boss the answer: whether the single-card chain is run through, whether data supports multiplex entry, and what the current boundary is.
- Put "figure explanation + progress meaning" beside performance plots.
- Use tables for metrics such as linear interval, R2, lowest distinguishable concentration, negative-background multiple, and interpretation.
- QC sections should explain the effect on next work; avoid turning them into unsupported problem postmortems.
- Next plans should be executable: multiplex card production, multiplex QC preparation, multiplex testing, interpretation framework, and data backfill.

## Link Rules

- Parse hyperlinks from the Gantt workbook when possible.
- If the source workbook is open or locked, copy it to a workspace/temp file first; never modify the original record or Gantt workbook.
- Copy the hyperlink target as-is from the Gantt file. Do not verify Tencent Docs access.
- Link submitted experiment records to their concrete experiment-record URLs.
- Do not use the master Gantt URL to impersonate a concrete record.
- Use "待补具体实验记录链接" only for records that are confirmed not yet established or whose link is genuinely absent after checking the supplied files.

## Image Rules

- Keep plots or images that directly support a conclusion: linear fit plots, T/C response plots, sensitivity or background-discrimination plots, gel/QC images, and original figures that directly support a report claim.
- Remove visible-light strip-order photos, principle diagrams, and images unrelated to tracer output or assay performance.
- For quantum-dot reports, do not use visible-light strip intensity as evidence and avoid visible-light observation terms for performance.
- For HTML delivery, select purposeful evidence images and apply the shared media-and-delivery rule for embedding or an explicitly requested portable package. Selection does not mean importing every source image.
- Final HTML must not contain `file://` image sources or local absolute image paths for intended embedded evidence.

## Validation Checklist

- Report is organized by progress conclusions and evidence chain.
- Every key conclusion has data or image support.
- Key data and progress nodes link to concrete experiment records.
- No mistaken link points to only the Gantt master sheet.
- No Tencent Docs login, permission verification, or access testing is required.
- No colloidal-gold, naked-eye strip, or visible-light interpretation wording is used as quantum-dot performance evidence.
- No user-rejected image, topic, or wording remains.
- No non-critical issue is expanded against the user's instruction.
- HTML embeds only purposeful performance/QC/progress evidence images and does not depend on local absolute paths for those images.
- Next plan includes multiplex card production, multiplex QC material preparation, and multiplex performance testing when relevant.

## Project Lifecycle Boundary

- When a confirmed project state or stage snapshot is supplied, use it as the report's management-state source.
- Include only `effective` project state and `published` handoff conclusions as current progress; label other statuses as pending or excluded.
- Do not use the report to change roadmap versions, route status, risk status, gate status, or handoff status.
- If the report is generated standalone without a project snapshot, label the evidence boundary and do not claim that the total roadmap or stage gate was updated.
