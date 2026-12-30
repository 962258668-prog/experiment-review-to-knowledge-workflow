"""按已目视确认的 PDF 页与矩形裁取原件 PNG。"""

import argparse
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from index_pdf import file_sha256


OUTPUT_NAME = re.compile(r"[\w-]+\.png\Z", re.IGNORECASE)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def plan_crops(source, index, items, pymupdf):
    if (type(index.get("page_count")) is not int
            or len(source) != index["page_count"]):
        raise ValueError("索引与 PDF 页数不一致")
    if not isinstance(items, list) or not items:
        raise ValueError("裁图清单须为非空数组")
    crops = []
    names = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"pdf_page", "clip_pt", "asset"}:
            raise ValueError("每个裁图须填写 pdf_page、clip_pt、asset")
        number, clip, asset = item["pdf_page"], item["clip_pt"], item["asset"]
        if type(number) is not int or not 1 <= number <= len(source):
            raise ValueError(f"PDF 页序无效：{number}")
        if (not isinstance(asset, str) or not OUTPUT_NAME.fullmatch(asset)
                or asset.casefold() in names
                or re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])\.png", asset, re.I)):
            raise ValueError(f"PNG 文件名无效或重复：{asset}")
        if (not isinstance(clip, list) or len(clip) != 4
                or any(type(value) not in (int, float) or not math.isfinite(value) for value in clip)):
            raise ValueError(f"{asset} 须填写四个有限的 PDF 点坐标")
        page = source[number - 1]
        rect = pymupdf.Rect(clip)
        if rect.is_empty or not page.rect.contains(rect) or rect == page.rect:
            raise ValueError(f"{asset} 的裁切区须为页面内部的有效局部矩形")
        names.add(asset.casefold())
        crops.append((number, rect, asset))
    return crops


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="本地来源 PDF")
    parser.add_argument("--index", required=True, type=Path, help="与来源匹配的 PDF 定位索引")
    parser.add_argument("--clips", required=True, type=Path, help="逐图裁切 JSON")
    parser.add_argument("--output", required=True, type=Path, help="已存在父目录下的新备图目录")
    parser.add_argument("--dpi", type=int, default=216)
    args = parser.parse_args(argv)
    try:
        import pymupdf
    except ImportError:
        parser.error("未找到已经获准用于本任务的 PyMuPDF 时，请用现有查看器裁取局部 PNG")
    try:
        destination = args.output.resolve()
        if destination.exists() or not destination.parent.is_dir() or not 72 <= args.dpi <= 600:
            raise ValueError("输出须为新目录，dpi 须在 72–600 之间")
        index = load_json(args.index)
        if not isinstance(index, dict) or file_sha256(args.pdf) != index.get("source_sha256"):
            raise ValueError("PDF 与定位索引哈希不匹配")
        with pymupdf.open(args.pdf) as pdf:
            crops = plan_crops(pdf, index, load_json(args.clips), pymupdf)
            with TemporaryDirectory(prefix=".pdf-clips-", dir=destination.parent) as temp:
                staged = Path(temp) / "images"
                staged.mkdir()
                for number, rect, name in crops:
                    pdf[number - 1].get_pixmap(dpi=args.dpi, clip=rect, alpha=False).save(staged / name)
                if destination.exists():
                    raise ValueError("输出目录已存在")
                staged.rename(destination)
    except (OSError, TypeError, ValueError, OverflowError, RuntimeError) as error:
        parser.error(str(error))
    print(json.dumps({"count": len(crops), "dpi": args.dpi, "assets": [name for _, _, name in crops]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
