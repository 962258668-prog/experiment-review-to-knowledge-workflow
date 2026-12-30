"""Rank comparable models from a locally verified evidence CSV (Python 3)."""
import argparse
import csv
import math
import sys
from datetime import date
from itertools import groupby
from pathlib import Path
from urllib.parse import urlparse

DIMENSIONS = ("reasoning", "factual")


def load_scores(path):
    scores = {}
    setups = {}
    required = {"model"} | {
        dim + suffix for dim in DIMENSIONS
        for suffix in ("", "_source", "_date", "_setup")
    }
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("证据表缺少必要表头")
        for line, row in enumerate(reader, 2):
            if None in row or None in row.values():
                raise ValueError(f"第 {line} 行字段数量错误")
            model = row["model"].strip()
            if not model or model in scores:
                raise ValueError(f"第 {line} 行模型名为空或重复")
            scores[model] = {}
            for dim in DIMENSIONS:
                value = row[dim].strip()
                if not value:
                    continue
                score = float(value)
                url = urlparse(row[dim + "_source"].strip())
                setup = row[dim + "_setup"].strip()
                date.fromisoformat(row[dim + "_date"].strip())
                if not math.isfinite(score) or url.scheme not in {"https", "http"} or not url.hostname:
                    raise ValueError(f"第 {line} 行分数或来源无效")
                if not setup or setups.setdefault(dim, setup) != setup:
                    raise ValueError(f"第 {line} 行评测设置缺失或不可比，请分表")
                scores[model][dim] = score
            if not scores[model]:
                raise ValueError(f"第 {line} 行没有可用分数")
    if not scores:
        raise ValueError("请先录入有来源的模型成绩")
    return scores


def rank_dimension(common, dim, direction):
    ordered = sorted(common, key=lambda name: common[name][dim], reverse=direction == "higher")
    ranks = {}
    start = 1
    for _, group in groupby(ordered, key=lambda name: common[name][dim]):
        tied = list(group)
        rank = start + (len(tied) - 1) / 2
        ranks.update(dict.fromkeys(tied, rank))
        start += len(tied)
    return ranks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    for dim in DIMENSIONS:
        parser.add_argument("--" + dim, choices=("higher", "lower"), default="higher")
    args = parser.parse_args()
    try:
        scores = load_scores(args.csv)
    except (ValueError, OSError, csv.Error) as error:
        parser.exit(2, f"证据表错误：{error}\n")
    common = {name: values for name, values in scores.items() if len(values) == 2}
    ranks = [rank_dimension(common, dim, getattr(args, dim)) for dim in DIMENSIONS]
    mean = {name: sum(rank[name] for rank in ranks) / 2 for name in common}
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["model", *DIMENSIONS, "reasoning_rank", "factual_rank", "mean_rank", "status"])
    for name in sorted(scores, key=lambda key: (mean.get(key, math.inf), key)):
        writer.writerow([name, *(scores[name].get(dim, "") for dim in DIMENSIONS),
                         *(rank.get(name, "") for rank in ranks), mean.get(name, ""),
                         "共同集" if name in common else "仅单项"])


if __name__ == "__main__":
    main()
