from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml


DEFAULT_LIBRARY = Path(__file__).resolve().parents[1] / "references" / "terminology-governance-library.json"
DEFAULT_VAULT_LIBRARY_RELATIVE = Path("06_索引与日志") / "术语治理库" / "terminology-governance-library.json"
EXEMPT_TYPES = {"RAW", "TEMPLATE", "UNKNOWN"}
CARD_TYPES = {"OBS", "ISS", "FND", "RULE", "REF"}


def normalized(value: Any) -> str:
    return " ".join(str(value).strip().split()).casefold()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def parse_markdown(path: Path) -> tuple[dict[str, Any], str | None]:
    text = path.read_text(encoding="utf-8-sig")
    match = re.match(r"(?s)^---\s*\r?\n(.*?)\r?\n---(?:\r?\n|$)", text)
    if not match:
        return {}, "missing_frontmatter"
    try:
        data = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        return {}, f"yaml_error: {exc}"
    if not isinstance(data, dict):
        return {}, "frontmatter_not_mapping"
    return data, None


def document_type(path: Path, data: dict[str, Any]) -> str:
    rel = path.as_posix()
    name = path.name.casefold()

    # Directory meaning must win over example fields embedded in templates.
    if "08_模板_templates" in rel or "/templates/" in rel.casefold():
        return "TEMPLATE"
    if name == "readme.md":
        return "DERIVED"

    card_type = str(data.get("card_type") or "").strip().upper()
    if card_type in CARD_TYPES:
        return card_type

    raw_type = str(data.get("type") or "").strip()
    type_value = raw_type.casefold()
    type_map = (
        ("raw", "RAW"),
        ("template", "TEMPLATE"),
        ("unknown", "UNKNOWN"),
        ("knowledge-source", "SRC"),
        ("handoff", "HND"),
        ("decision-record", "DEC"),
        ("decision-action", "ACT"),
        ("roadmap", "RM"),
        ("stage-report", "STG"),
        ("joint-review", "JR"),
        ("change", "CHG"),
        ("design-input-baseline", "DIR"),
    )
    for needle, result in type_map:
        if needle in type_value:
            return result

    if raw_type.upper() in CARD_TYPES:
        return raw_type.upper()
    if type_value in {
        "project-entry",
        "project-overview",
        "route-overview",
        "route",
        "project-workflow-map",
        "index",
        "log",
        "mapping",
        "registry",
    }:
        return "DERIVED"

    if "02_原始资料_raw/实验记录" in rel:
        return "RAW"
    if "02_原始资料_raw/外部资料" in rel:
        return "SRC"
    if "03_交付包_handoff" in rel:
        return "HND"
    folder_map = (
        ("现象卡_OBS", "OBS"),
        ("开放问题_ISS", "ISS"),
        ("证据结论_FND", "FND"),
        ("经验规则_RULE", "RULE"),
        ("外部知识_REF", "REF"),
        ("变更集", "CHG"),
        ("决策记录", "DEC"),
        ("决策后实验行动", "ACT"),
        ("阶段路线图", "RM"),
        ("阶段汇报", "STG"),
        ("联合审阅", "JR"),
    )
    for folder, result in folder_map:
        if folder in rel:
            return result
    if "06_索引与日志" in rel:
        return "DERIVED"
    return "UNKNOWN"


def build_indexes(rows: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    canonical = {normalized(row.get("canonical", "")): row for row in rows if row.get("canonical")}
    synonyms: dict[str, dict[str, Any]] = {}
    for row in rows:
        for synonym in row.get("synonyms", []):
            key = normalized(synonym)
            if key and key not in canonical:
                synonyms[key] = row
    return canonical, synonyms


def validate_field(
    *,
    source: str,
    doc_type: str,
    field: str,
    value: Any,
    canonical_index: dict[str, dict[str, Any]],
    synonym_index: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    if not isinstance(value, list) or not value:
        return [{"source": source, "document_type": doc_type, "field": field, "code": "nonempty_array_required"}]
    if any(not isinstance(item, str) or not item.strip() for item in value):
        issues.append({"source": source, "document_type": doc_type, "field": field, "code": "nonempty_string_items_required"})
        return issues
    if len(value) != len(set(value)):
        issues.append({"source": source, "document_type": doc_type, "field": field, "code": "duplicate_values"})

    for term in value:
        if field == "tags" and re.search(r"\s", term):
            issues.append(
                {
                    "source": source,
                    "document_type": doc_type,
                    "field": field,
                    "term": term,
                    "code": "obsidian_tag_whitespace_forbidden",
                }
            )
        canonical_row = canonical_index.get(normalized(term))
        synonym_row = synonym_index.get(normalized(term))
        if canonical_row is None:
            if synonym_row is not None:
                issues.append(
                    {
                        "source": source,
                        "document_type": doc_type,
                        "field": field,
                        "term": term,
                        "code": "synonym_not_allowed_for_new_content",
                        "canonical": synonym_row.get("canonical"),
                    }
                )
            else:
                issues.append(
                    {
                        "source": source,
                        "document_type": doc_type,
                        "field": field,
                        "term": term,
                        "code": "candidate_required",
                    }
                )
            continue

        canonical = str(canonical_row.get("canonical") or "")
        if term != canonical:
            issues.append(
                {
                    "source": source,
                    "document_type": doc_type,
                    "field": field,
                    "term": term,
                    "code": "canonical_exact_value_required",
                    "canonical": canonical,
                }
            )
        if canonical_row.get("status") != "approved":
            issues.append(
                {
                    "source": source,
                    "document_type": doc_type,
                    "field": field,
                    "term": term,
                    "code": "term_not_approved",
                    "status": canonical_row.get("status"),
                }
            )
        if doc_type not in canonical_row.get("allowed_document_types", []):
            issues.append(
                {
                    "source": source,
                    "document_type": doc_type,
                    "field": field,
                    "term": term,
                    "code": "document_type_not_allowed",
                }
            )
    return issues


def validate_library_terms(library: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for row in library.get("tags", []):
        canonical = str(row.get("canonical") or "")
        if re.search(r"\s", canonical):
            issues.append(
                {
                    "source": "terminology_library",
                    "field": "tags",
                    "term": canonical,
                    "term_id": row.get("tag_id"),
                    "code": "obsidian_tag_canonical_whitespace_forbidden",
                }
            )
    return issues


def validate_record(
    *,
    source: str,
    doc_type: str,
    data: dict[str, Any],
    tag_indexes: tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]],
    keyword_indexes: tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]],
) -> list[dict[str, Any]]:
    if doc_type in EXEMPT_TYPES:
        return []
    issues: list[dict[str, Any]] = []
    if "review_version" in data and (not isinstance(data["review_version"], str) or not data["review_version"].strip()):
        issues.append({"source": source, "field": "review_version", "code": "review_version_text_required"})
    issues.extend(
        validate_field(
            source=source,
            doc_type=doc_type,
            field="tags",
            value=data.get("tags"),
            canonical_index=tag_indexes[0],
            synonym_index=tag_indexes[1],
        )
    )
    issues.extend(
        validate_field(
            source=source,
            doc_type=doc_type,
            field="keywords",
            value=data.get("keywords"),
            canonical_index=keyword_indexes[0],
            synonym_index=keyword_indexes[1],
        )
    )
    return issues


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Obsidian terminology metadata against the approved governance library.")
    parser.add_argument("--library", type=Path, default=DEFAULT_LIBRARY)
    parser.add_argument("--vault-library", type=Path, help="Vault library copy that must be byte-identical to --library.")
    parser.add_argument("--project-directory", type=Path, help="Scan every Markdown file below a project directory.")
    parser.add_argument("--markdown", type=Path, action="append", default=[], help="Validate one Markdown file; repeat as needed.")
    parser.add_argument("--json", type=Path, action="append", default=[], help="Validate one JSON asset; repeat as needed.")
    parser.add_argument("--document-type", help="Document type for explicit JSON inputs.")
    args = parser.parse_args()

    issues: list[dict[str, Any]] = []
    if not args.library.is_file():
        issues.append({"source": str(args.library), "code": "skill_library_missing"})
        library: dict[str, Any] = {"tags": [], "keywords": []}
    else:
        library = json.loads(args.library.read_text(encoding="utf-8"))
        issues.extend(validate_library_terms(library))

    library_hash = sha256(args.library) if args.library.is_file() else None
    vault_library_hash = None
    if args.vault_library:
        if not args.vault_library.is_file():
            issues.append({"source": str(args.vault_library), "code": "vault_library_missing"})
        else:
            vault_library_hash = sha256(args.vault_library)
            if library_hash != vault_library_hash:
                issues.append(
                    {
                        "source": str(args.vault_library),
                        "code": "library_hash_mismatch",
                        "skill_sha256": library_hash,
                        "vault_sha256": vault_library_hash,
                    }
                )

    tag_indexes = build_indexes(list(library.get("tags", [])))
    keyword_indexes = build_indexes(list(library.get("keywords", [])))

    markdown_files: list[Path] = list(args.markdown)
    if args.project_directory:
        if not args.project_directory.is_dir():
            issues.append({"source": str(args.project_directory), "code": "project_directory_missing"})
        else:
            markdown_files.extend(sorted(args.project_directory.rglob("*.md")))
    markdown_files = list(dict.fromkeys(path.resolve() for path in markdown_files))

    type_counts: dict[str, int] = {}
    exempt_count = 0
    required_count = 0
    for path in markdown_files:
        if not path.is_file():
            issues.append({"source": str(path), "code": "markdown_missing"})
            continue
        data, parse_issue = parse_markdown(path)
        doc_type = document_type(path, data)
        type_counts[doc_type] = type_counts.get(doc_type, 0) + 1
        if doc_type in EXEMPT_TYPES:
            exempt_count += 1
        else:
            required_count += 1
        if parse_issue and doc_type not in EXEMPT_TYPES:
            issues.append({"source": str(path), "document_type": doc_type, "code": parse_issue})
            continue
        issues.extend(
            validate_record(
                source=str(path),
                doc_type=doc_type,
                data=data,
                tag_indexes=tag_indexes,
                keyword_indexes=keyword_indexes,
            )
        )

    for path in args.json:
        if not path.is_file():
            issues.append({"source": str(path), "code": "json_missing"})
            continue
        if not args.document_type:
            issues.append({"source": str(path), "code": "document_type_required_for_json"})
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            issues.append({"source": str(path), "code": "json_error", "detail": str(exc)})
            continue
        if not isinstance(data, dict):
            issues.append({"source": str(path), "code": "json_root_not_object"})
            continue
        doc_type = args.document_type.upper()
        issues.extend(
            validate_record(
                source=str(path.resolve()),
                doc_type=doc_type,
                data=data,
                tag_indexes=tag_indexes,
                keyword_indexes=keyword_indexes,
            )
        )

    result = {
        "passed": not issues,
        "library": str(args.library.resolve()) if args.library.exists() else str(args.library),
        "skill_library_sha256": library_hash,
        "vault_library_sha256": vault_library_hash,
        "markdown_files": len(markdown_files),
        "required_documents": required_count,
        "exempt_documents": exempt_count,
        "document_type_counts": dict(sorted(type_counts.items())),
        "json_files": len(args.json),
        "issue_count": len(issues),
        "issues": issues,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if not issues else 1)


if __name__ == "__main__":
    main()

