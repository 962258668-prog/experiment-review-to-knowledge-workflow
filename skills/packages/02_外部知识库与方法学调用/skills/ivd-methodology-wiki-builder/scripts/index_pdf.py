"""生成 PDF 的逐页定位索引，供方法学 Wiki 建库使用。"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


SECTION = re.compile(r"^\s*(\d+(?:\.\d+)+)\s+([A-Za-z\u3400-\u9fff].+)$")
OBJECT = re.compile(
    r"^\s*(?:Figure|Fig\.|Table|Equation|Example|图|表|公式|式|案例|示例)\s*"
    r"(?:[A-Z]?\d+(?:[.-]\d+)*|\(\d+\)|（\d+）)(?=[\s.：:、]|$)",
    re.I,
)
REGION = re.compile(r"^\s*(?:Chapter\s+\d+|Appendix\s+[A-Z]|第\s*\d+\s*章|附录\s*[A-Z])\b", re.I)


def file_sha256(path):
    with path.open("rb") as source:
        digest = hashlib.sha256()
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
        return digest.hexdigest()


def page_candidates(text):
    candidates = []
    for line in text.splitlines():
        clean = " ".join(line.split())
        if any(pattern.match(clean) for pattern in (SECTION, OBJECT, REGION)):
            candidates.append(clean[:180])
    return list(dict.fromkeys(candidates))


def bookmarks(reader, items):
    result = []
    for item in items:
        if isinstance(item, list):
            result.extend(bookmarks(reader, item))
        else:
            page = reader.get_destination_page_number(item)
            if page is not None:
                result.append({"title": str(item.title), "pdf_page": page + 1})
    return result


def index_pdf(path):
    from pypdf import PdfReader

    digest = file_sha256(path)
    reader = PdfReader(path)
    try:
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("PDF 需要口令，无法生成索引")
        labels = reader.page_labels
        pages = []
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            pages.append({
                "pdf_page": number,
                "viewer_label": labels[number - 1],
                "text_status": "text_found" if text.strip() else "needs_visual_review",
                "candidates": page_candidates(text),
            })
        outline = bookmarks(reader, reader.outline)
    finally:
        reader.close()
    if file_sha256(path) != digest:
        raise ValueError("PDF 在索引生成期间发生变化，请重试")
    return {
        "schema_version": 1,
        "source_sha256": digest,
        "file_name": path.name,
        "page_count": len(pages),
        "bookmarks": outline,
        "pages": pages,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="原始 PDF 路径")
    parser.add_argument("--output", type=Path, required=True, help="新建的 JSON 索引路径")
    args = parser.parse_args(argv)
    if not args.pdf.is_file() or args.pdf.suffix.casefold() != ".pdf":
        parser.error("请输入存在的 PDF 文件")
    try:
        from pypdf.errors import PdfReadError
    except ImportError:
        parser.error("需要当前 Python 环境已有 pypdf")
    try:
        index = index_pdf(args.pdf)
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(index, output, ensure_ascii=False, indent=2)
            output.write("\n")
    except (OSError, ValueError, PdfReadError) as error:
        parser.error(str(error))
    unknown = sum(page["text_status"] == "needs_visual_review" for page in index["pages"])
    print(f"索引包含 {index['page_count']} 页，其中 {unknown} 页无可提取文本。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
