"""Prepare a complete chat draft, verify source-plan coverage, or format QD readouts."""
import argparse
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import sys


def display(row):
    """Use explicitly identified QD fields only. No division, imputation or rescaling."""
    result = dict(row)
    for key, places in (("T", 0), ("C", 0), ("T/C", 2)):
        if key not in row or row[key] is None or row[key] == "":
            continue
        number = Decimal(str(row[key]))
        if not number.is_finite():
            raise ValueError("非有限值，请保留异常标记并核实 " + key)
        result[key] = str(number.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))
    return result


def check_plans(rows, review, handoff=None):
    if not isinstance(rows, list):
        raise ValueError("原始计划必须为按来源排序的数组")
    position = 0
    seen = set()
    for row in rows:
        location, plan = row["location"], row["plan"]
        if not location.strip() or not plan.strip() or (location, plan) in seen:
            raise ValueError("原计划来源或内容为空、重复")
        seen.add((location, plan))
        for token in (location, plan):
            found = review.find(token, position)
            if found < 0:
                raise ValueError("审阅稿缺少原计划或顺序不符 " + location)
            position = found + len(token)
    if handoff is not None and handoff.get("experimenter_plans", []) != rows:
        raise ValueError("HND 实验者计划与来源的条数、顺序、定位或内容不一致")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--review", type=Path)
    mode.add_argument("--qdot", type=Path)
    parser.add_argument("--plans", type=Path)
    parser.add_argument("--handoff", type=Path)
    args = parser.parse_args()
    load = lambda p: json.loads(p.read_text(encoding="utf-8-sig"))
    if args.qdot:
        if args.plans or args.handoff:
            parser.error("量子点展示与计划核对分开执行")
        print(json.dumps([display(r) for r in load(args.qdot)], ensure_ascii=False))
        return
    text = args.review.read_text(encoding="utf-8-sig")
    if not text.strip():
        parser.error("审阅稿为空")
    if args.handoff and not args.plans:
        parser.error("核对交付包时须独立提供原表计划")
    if args.plans:
        check_plans(load(args.plans), text, load(args.handoff) if args.handoff else None)
    sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
