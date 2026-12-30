"""Back up local originals in a fresh candidate project, never in an existing Vault."""
import argparse
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

FOLDER = "02_原始资料_raw/附件"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def target(root, relative):
    parts = PurePosixPath(relative)
    if not parts.parts or parts.is_absolute() or ".." in parts.parts or "\\" in relative or ":" in relative:
        raise ValueError(f"target_outside_project: {relative}")
    result = (root / relative).resolve()
    if not result.is_relative_to(root):
        raise ValueError(f"target_outside_project: {relative}")
    return result


def canonical(source, fingerprint):
    ext = source.suffix.lower()
    if ext and not re.fullmatch(r"\.[\w-]+", ext):
        raise ValueError(f"unsupported_suffix: {source}")
    return f"{FOLDER}/{fingerprint}{ext}"


def check_format(path):
    """Container check only, never equate this to application-level readability."""
    required = {".xlsx": "xl/workbook.xml", ".docx": "word/document.xml", ".pptx": "ppt/presentation.xml"}
    ext = path.suffix.lower()
    if path.stat().st_size == 0:
        raise ValueError(f"attachment_empty: {path}")
    if ext in required:
        try:
            with zipfile.ZipFile(path) as z:
                if not {"[Content_Types].xml", required[ext]}.issubset(z.namelist()) or z.testzip():
                    raise ValueError(f"office_container_invalid: {path}")
        except (zipfile.BadZipFile, RuntimeError) as exc:
            raise ValueError(f"office_container_invalid: {path}") from exc
    elif ext == ".pdf":
        with path.open("rb") as stream:
            if b"%PDF-" not in stream.read(1024):
                raise ValueError(f"pdf_header_invalid: {path}")


def copy_original(src, dest, expected):
    if dest.exists():
        if not dest.is_file() or digest(dest) != expected:
            raise ValueError(f"attachment_collision: {dest}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with src.open("rb") as source, dest.open("xb") as output:
        shutil.copyfileobj(source, output)
    if digest(dest) != expected:
        raise ValueError(f"attachment_copy_mismatch: {dest}")


def attachments(pairs, notes):
    by_name = {a["canonical_path"].split("/")[-1]: a["canonical_path"]
               for a in notes if a["canonical_path"].lower().endswith(".md")}
    groups = {}
    for original, note in pairs:
        path = Path(original).resolve(strict=True)
        if note not in by_name:
            raise ValueError(f"unknown_referring_note: {note}")
        fingerprint = digest(path)
        location = canonical(path, fingerprint)
        item = groups.setdefault(location, {
            "asset_type": "ATTACHMENT", "source_path": str(path), "canonical_path": location,
            "sha256": fingerprint, "referring_notes": [], "required_tags_keywords": False,
        })
        if by_name[note] not in item["referring_notes"]:
            item["referring_notes"].append(by_name[note])
    return list(groups.values())


def check_links(text, note, expected):
    """Resolve inline Markdown file links as the destination note will resolve them."""
    body = re.sub(r"\A---\s*\n.*?\n---(?:\n|$)", "", text, count=1, flags=re.S)
    body = re.sub(r"(?ms)^ *(\x60{3}|~~~).*?^ *\1\s*$|\x60[^\x60\n]*\x60", "", body)
    for inner in re.findall(r"\[\[([^\]\n]+)\]\]", body):
        name = unquote(inner.replace(r"\|", "|").split("|", 1)[0].split("#", 1)[0]).strip()
        suffix = PurePosixPath(name).suffix.lower()
        # Stable note names often end in a decimal version like _v1.2.
        if (re.fullmatch(r"\.[a-z][a-z0-9]{0,12}", suffix) and suffix != ".md") or name.startswith("/") or "\\" in name or ":" in name:
            raise ValueError(f"attachment_wikilink_use_relative_markdown: {note} -> {name} 请登记原件并使用相对 Markdown 链接")
    found = set()
    for ref in re.findall(r"\]\(\s*(<[^>\n]+>|[^\s)]+)", body):
        link = unquote(ref.strip("<>").split("#", 1)[0])
        if not link or re.match(r"^(https?://|mailto:|data:)", link, flags=re.I):
            continue
        if link.startswith("/") or "\\" in link or ":" in link:
            raise ValueError(f"nonportable_link: {note} -> {link}")
        parts = list(PurePosixPath(note).parent.parts)
        for segment in PurePosixPath(link).parts:
            if segment == "..":
                if not parts:
                    raise ValueError(f"link_outside_project: {note} -> {link}")
                parts.pop()
            else:
                parts.append(segment)
        location = "/".join(parts)
        if location.startswith(FOLDER + "/") or PurePosixPath(link).suffix.lower() not in ("", ".md"):
            found.add(location)
    if found != expected:
        raise ValueError(f"attachment_link_mismatch: {note} -> {sorted(found ^ expected)}")


def readable_label(name):
    return name.replace("[", r"\[").replace("]", r"\]")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--candidate", required=True, type=Path, help="New project root outside all live Vaults")
    ap.add_argument("--source", type=Path, action="append", required=True)
    args = ap.parse_args()
    root = args.candidate.resolve()
    if any((part / ".obsidian").exists() for part in [root, *root.parents]):
        ap.error("候选库不得在现有 Obsidian 库内")
    rows = []
    for source in args.source:
        check_format(source)
        fingerprint = digest(source)
        relative = canonical(source, fingerprint)
        rows.append({"origin": str(source.resolve()), "canonical_path": relative,
                     "sha256": fingerprint, "link_for_two_level_note": f"[{readable_label(source.name)}](../../{relative})"})
    root.mkdir(parents=True, exist_ok=False)
    for row in rows:
        copy_original(Path(row["origin"]), target(root, row["canonical_path"]), row["sha256"])
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
