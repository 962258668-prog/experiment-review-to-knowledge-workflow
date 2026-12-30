#!/usr/bin/env python3
"""Create a review-only knowledge-card change set and independent card reviews."""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any


TYPE_LABELS = {
    "OBS": "现象卡", "ISS": "开放问题卡", "FND": "证据结论卡",
    "RULE": "经验规则卡", "REF": "外部知识卡",
}

TYPE_HEADINGS = {
    "OBS": "观察与边界", "ISS": "问题与下一步", "FND": "结论与证据边界",
    "RULE": "适用条件与行动规则", "REF": "外部知识与适用边界",
}

FIELD_LABELS = {
    "project": "项目（project）", "platform": "平台（platform）", "stage": "阶段（stage）",
    "process_step": "流程步骤（process_step）", "evidence_level": "证据等级（evidence_level）",
    "observation": "观察（observation）", "boundary": "边界（boundary）",
    "next_step": "下一步（next_step）", "conclusion": "结论（conclusion）",
    "evidence_boundary": "证据边界（evidence_boundary）", "problem": "问题（problem）",
    "hypotheses": "假设（hypotheses）", "decision_rule": "判定规则（decision_rule）",
    "identity_card_registry": "身份卡注册表（identity_card_registry）",
    "machine_source": "机器版身份卡（machine_source）",
    "human_review_copy": "人工审阅版身份卡（human_review_copy）",
    "validation": "校验结果（validation）", "handling": "处理方式（handling）",
    "snapshot_rule": "快照规则（snapshot_rule）",
    "source_refs": "来源引用（source_refs）", "related_cards": "关联卡片（related_cards）",
    "created_at": "创建时间（created_at）", "updated_at": "更新时间（updated_at）",
    "owner": "负责人（owner）", "supersedes": "替代对象（supersedes）",
    "superseded_by": "被替代对象（superseded_by）", "claim": "主张（claim）",
    "body": "卡片正文（body）", "tags": "标签（tags）", "keywords": "关键词（keywords）",
}


def field_label(key: str) -> str:
    return FIELD_LABELS.get(key, f"字段（{key}）")


def yaml_inline(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def plain(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (str, int, float)):
        return str(value)
    if isinstance(value, list):
        return "；".join(plain(item) for item in value)
    if isinstance(value, dict):
        return "；".join(f"{field_label(str(key))}：{plain(item)}" for key, item in value.items())
    return str(value)


def render_value(value: Any, level: int = 0) -> list[str]:
    if value in (None, "", [], {}):
        return []
    if isinstance(value, list):
        return [f"- {plain(item)}" for item in value]
    if isinstance(value, dict):
        lines: list[str] = []
        heading = min(6, 3 + level)
        for key, item in value.items():
            if isinstance(item, (dict, list)):
                lines.extend(["#" * heading + f" {field_label(str(key))}", ""])
                lines.extend(render_value(item, level + 1))
            else:
                lines.append(f"- **{field_label(str(key))}**：{plain(item)}")
            lines.append("")
        return lines
    return [plain(value)]


def render_business(value: Any) -> list[str]:
    if not isinstance(value, dict) or not value:
        return []
    labels = {
        "business_unit": "事业部（business_unit）", "project_group": "项目群（project_group）",
        "product_line": "产品线（product_line）", "business_objective": "业务目标（business_objective）",
        "evidence_use": "证据用途（evidence_use）", "decision_impact": "决策影响（decision_impact）",
        "impact_scope": "影响范围（impact_scope）", "reuse_scope": "复用范围（reuse_scope）",
        "stakeholders": "关联角色（stakeholders）", "transfer_status": "转化状态（transfer_status）",
    }
    lines = ["| 字段 | 建议值 |", "|---|---|"]
    for key, item in value.items():
        lines.append(f"| {labels.get(key, key)} | {plain(item).replace('|', '\\|')} |")
    return lines


def render_identity(value: Any) -> list[str]:
    if not isinstance(value, dict) or not value:
        return []
    labels = {
        "identity_card_id": "身份卡编号（identity_card_id）",
        "identity_card_version": "身份卡版本（identity_card_version）",
        "identity_card_status": "身份卡状态（identity_card_status）",
        "department_path": "部门路径（department_path）",
        "team": "团队（team）", "platform": "平台（platform）",
        "subproject": "子项目（subproject）", "owner": "负责人（owner）",
        "approved_by": "批准人（approved_by）",
    }
    lines = ["| 字段 | 快照值 |", "|---|---|"]
    for key, item in value.items():
        lines.append(f"| {labels.get(key, key)} | {plain(item).replace('|', '\\|')} |")
    return lines


def render_card_review(card: dict[str, Any], action: str) -> str:
    card_id = str(card.get("card_id") or card.get("candidate_id"))
    candidate_id = str(card.get("candidate_id") or card_id)
    card_type = str(card["card_type"]).upper()
    title = str(card["title"])
    status = str(card.get("status") or "pending_user_approval")
    status_label = str(card.get("status_label") or "等待用户审核确认（pending_user_approval）")
    tags = card["tags"]
    keywords = card["keywords"]
    existing_aliases = card.get("aliases") or []
    if isinstance(existing_aliases, str):
        existing_aliases = [existing_aliases]
    aliases = list(dict.fromkeys([card_id] + [str(item) for item in existing_aliases]))
    frontmatter = [
        "---",
        f"card_id: {yaml_inline(card_id)}",
        f"candidate_id: {yaml_inline(candidate_id)}",
        f"card_type: {card_type}",
        f"card_type_label: {yaml_inline(TYPE_LABELS[card_type] + '（' + card_type + '）')}",
        f"title: {yaml_inline(title)}",
        f"aliases: {yaml_inline(aliases)}",
        f"status: {status}",
        f"status_label: {yaml_inline(status_label)}",
        *([f"review_version: {yaml_inline(card['review_version'])}"] if "review_version" in card else []),
        f"action: {action}",
        f"tags: {yaml_inline(tags)}",
        f"keywords: {yaml_inline(keywords)}",
    ]
    for key in ("approved_by", "approved_at", "approval_scope",
                "project", "platform", "stage", "process_step", "evidence_level",
                "business", "source_refs", "related_cards", "created_at", "updated_at",
                "owner", "supersedes", "superseded_by"):
        if key in card:
            frontmatter.append(f"{key}: {yaml_inline(card[key])}")
    if card.get("identity"):
        frontmatter.append(f"identity: {yaml_inline(card['identity'])}")
    if card.get("identity_metadata_processing"):
        frontmatter.append(f"identity_metadata_processing: {yaml_inline(card['identity_metadata_processing'])}")
    frontmatter.extend(["---", ""])

    lines = frontmatter + [
        f"# {card_type}｜{TYPE_LABELS[card_type]}：{title}",
        "",
        f"## {TYPE_HEADINGS[card_type]}",
        "",
    ]
    if card.get("claim"):
        lines.extend([f"**主张**：{plain(card['claim'])}", ""])
    lines.extend(render_value(card.get("body")))
    lines.extend([
        "",
        "## 身份与元数据处理",
        "",
    ])
    lines.extend(render_identity(card.get("identity")))
    if card.get("identity_metadata_processing"):
        lines.extend(["", "- **身份卡与元数据处理说明（identity_metadata_processing）**："])
        lines.extend(render_value(card["identity_metadata_processing"], level=1))
    lines.extend([
        "",
        "## 组织与业务元数据",
        "",
    ])
    lines.extend(render_business(card.get("business")))
    lines.extend([
        "",
        "## 来源与关联",
        "",
        f"- 候选编号：{candidate_id}",
        f"- 拟议动作：{action}",
        f"- 来源：{plain(card.get('source_refs'))}",
        f"- 拟议关联：{plain(card.get('related_cards'))}",
        f"- 拟发布文件：{card_type}_{safe_filename_component(title)}__{card_id}.md",
        "",
    ])
    return "\n".join(lines)


def render_review_index(cards: list[dict[str, Any]], changes: list[dict[str, Any]]) -> str:
    lines = [
        "---",
        "type: knowledge-card-review",
        'title: "候选知识卡标签、关键词与内容审核表"',
        "status: pending_user_approval",
        'status_label: "等待用户审核确认（pending_user_approval）"',
        "---",
        "",
        "# 候选知识卡审核表",
        "",
        "JSON仅作为机器底稿。本表仅作可选导航；知识卡必须以各自的逐卡Markdown独立审核，标签和关键词在每张卡的 YAML 元数据或 Obsidian 属性视图中审核。",
        "",
        "| 候选卡 | 类型 | 动作 | 标签（tags） | 关键词（keywords） | 审核状态 |",
        "|---|---|---|---|---|---|",
    ]
    action_by_id = {item["card_id"]: item["action"] for item in changes}
    for card in cards:
        card_id = str(card.get("card_id") or card.get("candidate_id"))
        candidate_id = str(card.get("candidate_id") or card_id)
        card_type = str(card["card_type"]).upper()
        review_name = f"{card_type}_{safe_filename_component(str(card['title']))}__{safe_filename_component(candidate_id)}.md"
        tags = "<br>".join(card["tags"])
        keywords = "<br>".join(card["keywords"])
        lines.append(
            f"| [{candidate_id}]({review_name})<br>{card['title']} | "
            f"{TYPE_LABELS[card_type]}（{card_type}） | {action_by_id[card_id]} | "
            f"{tags} | {keywords} | 待确认 |"
        )
    lines.extend([
        "",
        "## 审核记录",
        "",
        "| 审核范围 | 审核结论 | 修改内容 | 审核人 | 审核日期 |",
        "|---|---|---|---|---|",
        "| 全部候选卡正文 | 待确认 |  |  |  |",
        "| 全部标签和关键词 | 待确认 |  |  |  |",
        "",
    ])
    return "\n".join(lines)


def frontmatter(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    block = parts[1]
    try:
        import yaml  # type: ignore

        value = yaml.safe_load(block)
        return value if isinstance(value, dict) else {}
    except ImportError:
        result: dict[str, Any] = {}
        for line in block.splitlines():
            match = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
            if not match:
                continue
            key, value = match.groups()
            value = value.strip()
            try:
                result[key] = json.loads(value)
            except json.JSONDecodeError:
                result[key] = value.strip("'\"")
        return result


def safe_filename_component(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value.strip())
    value = re.sub(r"\s+", "_", value)
    value = re.sub(r"_+", "_", value).strip(" ._")
    if not value:
        raise SystemExit("知识卡 title 无法生成有效中文文件名")
    return value[:100].rstrip(" ._")


def existing_record(path: Path, metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        "path": str(path),
        "card_id": metadata.get("card_id"),
        "card_type": metadata.get("card_type"),
        "title": metadata.get("title"),
        "status": metadata.get("status"),
        "review_version": metadata.get("review_version"),
        "aliases": metadata.get("aliases") or [],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("candidates", type=Path, help="JSON array of candidate cards")
    parser.add_argument("vault_or_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--review-markdown", type=Path,
                        help="可选：生成供导航使用的汇总 Markdown；不作为逐卡审核入口")
    parser.add_argument("--cards-dir", type=Path,
                        help="生成全部独立逐卡可读 Markdown 的目录")
    parser.add_argument("--card-id", action="append", default=[],
                        help="可选：只渲染指定 card_id；可重复传入多个，用于单卡增量复审")
    parser.add_argument("--candidate-id", action="append", default=[],
                        help="可选：只渲染指定 candidate_id；可重复传入多个，用于单卡增量复审")
    args = parser.parse_args()

    candidates = json.loads(args.candidates.read_text(encoding="utf-8"))
    if not isinstance(candidates, list):
        raise SystemExit("候选输入必须是 JSON 数组")
    if args.card_id or args.candidate_id:
        requested_cards = set(args.card_id)
        requested_candidates = set(args.candidate_id)
        candidates = [
            card for card in candidates
            if (not requested_cards or str(card.get("card_id") or "") in requested_cards)
            and (not requested_candidates or str(card.get("candidate_id") or "") in requested_candidates)
        ]
        if not candidates:
            raise SystemExit("--card-id/--candidate-id 未命中候选卡")

    existing: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in sorted(args.vault_or_dir.rglob("*.md")):
        metadata = frontmatter(path)
        card_id = str(metadata.get("card_id") or "").strip()
        if card_id:
            existing[card_id].append(existing_record(path, metadata))

    changes = []
    ambiguities = []
    seen_candidates: set[str] = set()
    for card in candidates:
        if not isinstance(card, dict):
            raise SystemExit("每张候选卡必须是 JSON 对象")
        card_id = str(card.get("card_id") or card.get("candidate_id") or "").strip()
        card_type = str(card.get("card_type") or "").upper()
        title = str(card.get("title") or "").strip()
        if not card_id or card_type not in TYPE_LABELS:
            raise SystemExit("每张候选卡必须有 card_id/candidate_id 和合法 card_type")
        if not title or not re.search(r"[\u3400-\u9fff]", title):
            raise SystemExit(f"{card_id} 缺少非空中文 title")
        if "review_version" in card and (not isinstance(card["review_version"], str) or not card["review_version"].strip()):
            raise SystemExit(f"{card_id} 的 review_version 必须是非空文本，核对原版本并加引号")
        if card_id in seen_candidates:
            raise SystemExit(f"候选输入包含重复稳定 ID，拒绝静默覆盖: {card_id}")
        seen_candidates.add(card_id)
        for key in ("tags", "keywords"):
            values = card.get(key)
            if not isinstance(values, list) or not values or any(not isinstance(value, str) or not value.strip() for value in values):
                raise SystemExit(f"{card_id} 的 {key} 必须是非空字符串数组")
            normalized = [value.strip() for value in values]
            if len(normalized) != len(set(normalized)):
                raise SystemExit(f"{card_id} 的 {key} 不得包含重复值")

        matches = list(existing.get(card_id, []))
        requested_path = str(card.get("target_existing_path") or "").strip()
        selected = []
        if requested_path:
            selected = [item for item in matches if Path(item["path"]).resolve() == Path(requested_path).resolve()]
            if len(selected) != 1:
                raise SystemExit(f"{card_id} 的 target_existing_path 未唯一命中既有卡片: {requested_path}")

        if not matches:
            action = "add"
            current = None
            needs_selection = False
        elif len(matches) == 1 or selected:
            action = "update_review"
            current = (selected or matches)[0]
            needs_selection = False
        else:
            action = "ambiguous_existing"
            current = None
            needs_selection = True
            ambiguities.append({"card_id": card_id, "instances": matches})

        display_label = f"{card_type}｜{TYPE_LABELS[card_type]}：{title}"
        target_filename = f"{card_type}_{safe_filename_component(title)}__{card_id}.md"
        candidate_id = str(card.get("candidate_id") or card_id)
        review_filename = f"{card_type}_{safe_filename_component(title)}__{safe_filename_component(candidate_id)}.md"
        changes.append({
            "action": action,
            "card_id": card_id,
            "display_label": display_label,
            "target_filename": target_filename,
            "review_filename": review_filename,
            "candidate": card,
            "existing": current,
            "existing_matches": matches,
            "needs_existing_version_selection": needs_selection,
        })

    result = {
        "schema_version": "1.1",
        "status": "pending_user_approval",
        "status_label": "等待用户审核确认（pending_user_approval）",
        "changes": changes,
        "ambiguities": ambiguities,
        "ambiguity_count": len(ambiguities),
        "approval_scope": None,
        "write_allowed": False,
    }
    if args.review_markdown:
        result["review_markdown"] = str(args.review_markdown)
    if args.cards_dir:
        result["card_review_dir"] = str(args.cards_dir)
        review_targets = [args.cards_dir / item["review_filename"] for item in changes]
        if args.review_markdown:
            review_targets.append(args.review_markdown)
        existing_targets = [path for path in review_targets if path.exists()]
        if existing_targets:
            raise SystemExit("审阅 Markdown 已存在，拒绝覆盖: " + "; ".join(str(path) for path in existing_targets))
    elif args.review_markdown and args.review_markdown.exists():
        raise SystemExit("审阅 Markdown 已存在，拒绝覆盖: " + str(args.review_markdown))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.review_markdown:
        args.review_markdown.parent.mkdir(parents=True, exist_ok=True)
        args.review_markdown.write_text(render_review_index(candidates, changes), encoding="utf-8")
    if args.cards_dir:
        args.cards_dir.mkdir(parents=True, exist_ok=True)
        for card, change in zip(candidates, changes):
            target = args.cards_dir / change["review_filename"]
            target.write_text(render_card_review(card, change["action"]), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "count": len(changes), "ambiguity_count": len(ambiguities)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
