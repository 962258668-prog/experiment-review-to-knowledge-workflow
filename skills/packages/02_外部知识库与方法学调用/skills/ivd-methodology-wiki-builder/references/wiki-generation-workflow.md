# 从原文到审核稿

用于新建或扩写学习页、知识卡和登记页。先由大模型和人工确定来源与语义内容，再由脚本生成固定格式，最后运行结构校验和原文复核。目录和栏目以[标题与层级模板](wiki-heading-template.md)为准。单项已审核页面的点修可沿用现有文件路径及稳定 ID。

## 既有 Markdown 修订

已完成 PDF→Markdown 的标准按主入口的“既有 Markdown 修订入口”执行。先核实正文和覆盖登记的完成范围，再复用现有段落、图解、附件及精确来源定位，补齐独立使用卡、Wiki 链接和总结模块。仅发现明确缺口时回查对应原页。清单生成器保留旧卡输入兼容行为。新卡或升级卡使用 `usage`、`source_images` 完整结构，这两项共同提供时启用 `independent_v1` 校验；仅提供一项会报告输入不完整。

## 1. 索引和原文定位

每个 PDF 来源先运行定位索引脚本。索引脚本使用本机已安装的 pypdf，当前版本 6.14.2 标注 BSD-3-Clause 许可。索引记录原件哈希、从 1 起算的物理页序、PDF 内置页标签、书签和可提取的章节及编号对象线索。清单中引用的 PDF 必须有与原件匹配的索引。

```powershell
python -B -X utf8 scripts/index_pdf.py "原文绝对路径.pdf" --output "新建索引路径.json"
```

| 记录 | 填写方式 |
|---|---|
| 印刷页 | 从原文页面核实。封面、罗马数字页及分册按实际标识记录。 |
| PDF 页 | 按索引物理页序填写。单页填 `[n]`，范围填 `[n,m]`。 |
| 查看器页标签 | 用于辅助定位。与印刷页码分别处理。 |
| 编号对象线索 | 按原文渲染结果逐项核对，补录文本抽取遗漏的图、表、公式、案例和注释。 |
| 无可提取文本的页 | 标记需视觉检查。通过获准的 OCR 或人工阅读继续核查，按实际证据登记覆盖或问题。 |
| 非 PDF 来源 | 按章节、页、工作表、单元格等记录适用的原文位置。 |

### 原图备图

从原件定位各图的可见边界，按图号、原图图题、同页顺序和必要脚注确认裁切。同页两幅图各有一项裁切记录。裁图放在工作区，登记稳定文件名。

已有获准用于本任务的 PyMuPDF 时，可用 `scripts/crop_pdf_figures.py` 按人工确认的矩形批量裁出 PNG。本机核查的版本 1.28.2 标注 AGPL-3.0 或 Artifex 商业许可，按实际版本和用途核查授权后选用，否则使用已获准的本地查看器截图。脚本依据提供的裁切框处理，图号、边界和图题以渲染原页为准。

```powershell
python -B -X utf8 scripts/crop_pdf_figures.py "原文.pdf" --index "PDF定位索引.json" --clips "逐图裁切.json" --output "原图PNG"
```

`逐图裁切.json` 是数组。每项填 `{"pdf_page": 23, "clip_pt": [36, 100, 540, 425], "asset": "STD-Figure-2-p013.png"}`。页序从 1 起，坐标用按页面实际旋转方向显示后的 PDF 点，左上为原点，依次是左、上、右、下。脚本核对原 PDF 和索引的哈希，输出到新目录；逐图回看用于确认内容与可读性。

## 2. 结构化清单

写作前按原文顺序建立[信息单元覆盖登记](readable-wiki-template.md#7-建立可追溯的覆盖登记)，为全范围文件和每个可区分的实质内容预留定位。起草后补充正文实际位置及处置，交付前按[双向核验规则](source-extraction-and-qa.md#两轮核验)逐项验收。模板生成的对象登记继续作为结构索引；尚未完成信息单元核对的范围须标出。中间材料与正文分开交付，学习正文仍须承载可独立阅读的内容。

从[清单模板](../assets/wiki-manifest-template.json)复制一份到任务目录，将示例值替换为经核对的材料。清单路径相对其自身所在目录解析。先盘点目标库已有的稳定 ID 和同名页面，再分配本批的 ID；同一语义沿用原有 ID。

| 字段 | 作用 |
|---|---|
| `schema_version` | 当前填整数 `1`。 |
| `standard` | `code`、`title`、`edition`。 |
| `sources` | 每项用 `id`、`title`、`path`，可写 `edition`。PDF 必须附 `pdf_index`。 |
| `parts` | 每章或附录填写 `id`、`kind`、`number`、`title`、`intro`、`sections`、`objects`、`cards`、`tags`。可加 `checks`；有章首导读的章节可加 `lead`（`locator`、`blocks`）。`kind` 为 `chapter` 或 `appendix`，编号分别为正整数或大写字母。 |
| `sections` | 按原文顺序填写 `key`、`level`、`title`、`locator`、`blocks`。有原文编号时填 `number`。原文一级小节从层级 2 开始。仅作分组、且紧接下级小节的标题可填空正文块。 |
| `objects` | 原文编号对象各填一项 `key`、`label`、`locator`，并用 `section` 指向所属小节的 `key`，或用 `issue_id` 对应问题。可填 `card_ids`。编号图、编号表和关键表格填写 `presentation`。小节覆盖行自动生成。`objects` 为空表示本章经核对没有需单列的对象。 |
| `cards` | 填 `id`、`type`、`title`、`section`、`locator`、`blocks`、`tags`，可加 `related_ids`、`keywords`。新卡和升级卡填写 `usage.scenarios`、`usage.method` 非空列表，以及至少一项 `source_images`（`asset`、`locator`、`caption`、`explanation`）；各图片同时在顶层 `assets` 登记。每卡一个可独立回答的问题，卡型沿用六类规则。 |
| `tags` | 章节、附录学习页及知识卡必填。从目标术语表选取规范标签，按[标签与关键词规则](card-taxonomy-and-metadata.md#标签与关键词)填写非空列表。重跑旧清单时需补齐该字段。 |
| `locator` | 用 `source_id` 关联来源，`printed` 为印刷页或文档页，`pdf` 为 PDF 物理页序，`section` 为原文章节或其他精确定位。 |
| `issues` | 每项填 `id`、`title`、`locator`、`description`、`impact`、`follow_up`。 |
| `assets` | 获准复用的局部附件路径，原始 PDF 在来源登记中链接。 |

编号图表的呈现字段如下。重跑旧清单时补齐当前范围内的标签与图表呈现字段。

| 呈现方式 | 清单填写及生成结果 |
|---|---|
| 原文裁图 | PDF 编号图用原图 PNG。presentation.mode 填 source_image。images 按原文顺序填写，每项包含已登记的 asset 文件名和 locator。编号图无法取得原图时用 issue，并关联问题。单张 PDF 裁图定位到一页，跨页对象覆盖每个登记页。生成器为学习页嵌入、source_images 和覆盖登记分别从引用该图片的 Markdown 文件目录计算相对路径。其他获准的裁图仍可用 JPEG 或 WebP。 |
| 重绘或中文整理表 | mode 填 redrawn，填写 reason，并在所属小节完成重绘或表格。 |
| 文字说明 | mode 填 text，填写 reason，并在所属小节完成解释。 |
| 待解决 | mode 填 issue，填写 reason，并关联问题登记。 |

正文块使用 `{"text":"一段解释"}`、`{"steps":["步骤一","步骤二"]}` 或 `{"table":{"columns":["项目","含义"],"rows":[["一","二"]]}}`。让生成器给步骤加编号、给表格设定分隔线。正文可包含数学公式和指向清单已登记附件的 Obsidian 嵌入。手工编写的图片嵌入也使用相对该 Markdown 文件的路径，保留原有有效的别名或显示宽度。标题层级和正式导航关系由模板与清单字段生成。来源解释和自编示例要显式标明。

## 3. 生成与验证

```powershell
python -B -X utf8 scripts/generate_wiki.py "清单路径.json" --output "工作库之外的新目录"
python -B -X utf8 scripts/validate_vault.py "生成的审核稿目录" --glossary "目标库术语表路径.md" --strict-reading --strict-attachments --format json
```

生成器输出章节或附录学习页、知识卡、来源与覆盖登记、问题登记和本批概览。它统一文件名、YAML、标题、表格列、双向链接及审核状态。写出前在暂存目录核查清单、来源和所有静态链接，生成内容不自动覆盖目标库文件。概览只反映本批范围，不能作为整项标准已完成的依据。

将审核稿纳入工作库前，对照全库索引检查稳定 ID、标题与别名冲突。入库后再运行全库校验。逐页对照 PDF 与覆盖登记，核对章节是否遗漏、图表和公式是否准确、别名与链接能否定位至唯一目标。自动检查通过不能替代用户审核。
