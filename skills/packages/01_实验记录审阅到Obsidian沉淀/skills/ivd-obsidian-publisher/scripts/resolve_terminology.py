from __future__ import annotations

import argparse
import json
from pathlib import Path


DEFAULT_LIBRARY = Path(__file__).resolve().parents[1] / "references" / "terminology-governance-library.json"


def normalized(value: str) -> str:
    return " ".join(str(value).strip().split()).casefold()


def main() -> None:
    parser = argparse.ArgumentParser(description="Resolve approved IVD tags and keywords without mutating the library.")
    parser.add_argument("--library", type=Path, default=DEFAULT_LIBRARY)
    parser.add_argument("--kind", choices=["tag", "keyword"], required=True)
    parser.add_argument("--term", action="append", required=True)
    parser.add_argument("--document-type")
    args = parser.parse_args()

    library = json.loads(args.library.read_text(encoding="utf-8"))
    rows = library["tags" if args.kind == "tag" else "keywords"]
    canonical_index = {normalized(row["canonical"]): row for row in rows}
    synonym_index = {
        normalized(synonym): row
        for row in rows
        for synonym in row.get("synonyms", [])
    }

    output = []
    failed = False
    for requested in args.term:
        row = canonical_index.get(normalized(requested))
        match = "canonical"
        if row is None:
            row = synonym_index.get(normalized(requested))
            match = "synonym" if row else "none"
        if row is None:
            failed = True
            output.append({
                "requested": requested,
                "match": "none",
                "status": "candidate_required",
                "canonical": None,
            })
            continue
        allowed = not args.document_type or args.document_type in row.get("allowed_document_types", [])
        approved = row.get("status") == "approved"
        if not allowed or not approved:
            failed = True
        output.append({
            "requested": requested,
            "match": match,
            "canonical": row["canonical"],
            "id": row["tag_id" if args.kind == "tag" else "keyword_id"],
            "category": row.get("category"),
            "status": row.get("status"),
            "document_type_allowed": allowed,
        })

    print(json.dumps({"kind": args.kind, "document_type": args.document_type, "results": output}, ensure_ascii=False, indent=2))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
