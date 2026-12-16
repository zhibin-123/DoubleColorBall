#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双色球五策略研究型预测。仅使用已有历史数据，不构成投注建议。"""
import json
import math
import random
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "predictions" / "latest.json"


def load_history():
    rows = []
    for path in sorted(DATA.glob("20[0-9][0-9].json")):
        obj = json.loads(path.read_text(encoding="utf-8"))
        rows.extend(obj["data"])
    rows.sort(key=lambda x: x["code"])
    # 去重并按期号排序
    unique = {r["code"]: r for r in rows}
    return [unique[k] for k in sorted(unique)]


def frequency(rows, field, maximum):
    c = Counter()
    for row in rows:
        values = row[field] if field == "red" else [row[field]]
        c.update(values)
    return {n: c[n] for n in range(1, maximum + 1)}


def gaps(rows, field, maximum):
    result = {}
    for n in range(1, maximum + 1):
        gap = 0
        for row in reversed(rows):
            values = row[field] if field == "red" else [row[field]]
            if n in values:
                break
            gap += 1
        result[n] = gap
    return result


def normalized(counter, maximum):
    vals = [counter[n] for n in range(1, maximum + 1)]
    lo, hi = min(vals), max(vals)
    if hi == lo:
        return {n: 0.5 for n in range(1, maximum + 1)}
    return {n: (counter[n] - lo) / (hi - lo)
            for n in range(1, maximum + 1)}


def weighted_pick(scores, count, rng):
    # 指数竞赛抽样：保留权重倾向，同时避免每次都只选固定热门号码
    ranked = []
    for n, score in scores.items():
        u = max(rng.random(), 1e-12)
        key = math.log(u) / max(0.03, score)
        ranked.append((key, n))
    ranked.sort(reverse=True)
    return sorted(n for _, n in ranked[:count])


def build_scores(history, strategy, maximum, field):
    recent30 = history[-30:]
    recent100 = history[-100:]
    long_freq = normalized(frequency(history, field, maximum), maximum)
    recent_freq = normalized(frequency(recent30, field, maximum), maximum)
    mid_freq = normalized(frequency(recent100, field, maximum), maximum)
    gap = gaps(history, field, maximum)
    gap_norm = normalized(gap, maximum)

    if strategy == "近期热号型":
        scores = {n: 0.78 * recent_freq[n] + 0.22 * mid_freq[n]
                  for n in range(1, maximum + 1)}
    elif strategy == "冷热均衡型":
        scores = {n: 0.45 * recent_freq[n] + 0.35 * long_freq[n]
                  + 0.20 * (1 - recent_freq[n])
                  for n in range(1, maximum + 1)}
    elif strategy == "长期统计型":
        scores = {n: 0.75 * long_freq[n] + 0.25 * mid_freq[n]
                  for n in range(1, maximum + 1)}
    elif strategy == "遗漏观察型":
        scores = {n: 0.55 * gap_norm[n] + 0.25 * long_freq[n]
                  + 0.20 * recent_freq[n]
                  for n in range(1, maximum + 1)}
    else:
        scores = {n: 0.35 * recent_freq[n] + 0.35 * long_freq[n]
                  + 0.30 * (1 - abs(recent_freq[n] - long_freq[n]))
                  for n in range(1, maximum + 1)}
    return scores


def main():
    history = load_history()
    if len(history) < 100:
        raise SystemExit("历史数据不足 100 期，停止生成预测。")

    latest = history[-1]
    strategies = [
        "近期热号型", "冷热均衡型", "长期统计型",
        "遗漏观察型", "分散组合型"
    ]
    predictions = []

    for i, name in enumerate(strategies):
        seed = f'{latest["code"]}-{name}'
        rng = random.Random(seed)

        red_scores = build_scores(history, name, 33, "red")
        blue_scores = build_scores(history, name, 16, "blue")

        red = weighted_pick(red_scores, 6, rng)
        blue = weighted_pick(blue_scores, 1, rng)[0]

        predictions.append({
            "strategy": name,
            "red": red,
            "blue": blue,
            "sum": sum(red)
        })

    result = {
        "generatedAt": latest["date"],
        "basedOnIssue": latest["code"],
        "historyCount": len(history),
        "predictions": predictions,
        "notice": "彩票开奖结果具有随机性，历史统计不代表未来概率优势。"
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(f"预测生成完成：使用 {len(history)} 期历史数据")
    print(f"预测依据：{latest['code']} 期")
    for i, p in enumerate(predictions, 1):
        red = " ".join(f'{n:02d}' for n in p["red"])
        print(f'{i}. {p["strategy"]}：红球 {red} + 蓝球 {p["blue"]:02d}')
    print(f"结果文件：{OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
