#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""保存每期预测，并在下一期开奖后自动核对。"""
import json
import random
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PRED_DIR = DATA / "predictions"
LATEST_FILE = PRED_DIR / "latest.json"
HISTORY_FILE = PRED_DIR / "history.json"

sys.path.insert(0, str(ROOT / "scripts"))
from predict import load_history, build_scores, weighted_pick

STRATEGIES = [
    "近期热号型", "冷热均衡型", "长期统计型",
    "遗漏观察型", "分散组合型"
]


def read_json(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def make_prediction(history):
    latest = history[-1]
    predictions = []

    for name in STRATEGIES:
        rng = random.Random(f'{latest["code"]}-{name}')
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

    return {
        "basedOnIssue": latest["code"],
        "basedOnDate": latest["date"],
        "historyCount": len(history),
        "predictions": predictions,
        "notice": "彩票开奖结果具有随机性，历史统计不代表未来概率优势。"
    }


def evaluate(prediction, actual):
    actual_red = set(actual["red"])
    results = []

    for item in prediction["predictions"]:
        hits = sorted(set(item["red"]) & actual_red)
        blue_hit = item["blue"] == actual["blue"]
        results.append({
            "strategy": item["strategy"],
            "redHits": len(hits),
            "matchedRed": hits,
            "blueHit": blue_hit
        })

    return results


def main():
    PRED_DIR.mkdir(parents=True, exist_ok=True)
    history = load_history()
    if len(history) < 100:
        raise SystemExit("历史数据不足 100 期，停止追踪。")

    issue_map = {row["code"]: i for i, row in enumerate(history)}
    latest_draw = history[-1]
    ledger = read_json(HISTORY_FILE, {"records": []})
    records = ledger["records"]

    # 兼容首次启用：把已有 latest.json 纳入追踪
    old_latest = read_json(LATEST_FILE, None)
    if old_latest:
        base = old_latest.get("basedOnIssue")
        known = {r["basedOnIssue"] for r in records}
        if base and base not in known:
            records.append({
                "basedOnIssue": base,
                "basedOnDate": old_latest.get("generatedAt")
                    or old_latest.get("basedOnDate"),
                "targetIssue": None,
                "status": "pending",
                "predictions": old_latest["predictions"]
            })

    completed_now = 0

    # 核对所有已有待开奖记录；每条预测只核对紧接着的一期
    for record in records:
        if record.get("status") != "pending":
            continue

        base = record["basedOnIssue"]
        if base not in issue_map:
            record["status"] = "unverifiable"
            record["note"] = "预测依据期号不在当前历史数据中"
            continue

        target_index = issue_map[base] + 1
        if target_index >= len(history):
            continue

        actual = history[target_index]
        record["targetIssue"] = actual["code"]
        record["actual"] = {
            "date": actual["date"],
            "red": actual["red"],
            "blue": actual["blue"]
        }
        record["results"] = evaluate(record, actual)
        record["status"] = "completed"
        completed_now += 1

    # 当前最新期号已有预测就不重复生成；否则生成并保存新一期预测
    current_issue = latest_draw["code"]
    current_record = next(
        (r for r in records if r["basedOnIssue"] == current_issue), None
    )

    if current_record is None:
        prediction = make_prediction(history)
        current_record = {
            "basedOnIssue": current_issue,
            "basedOnDate": latest_draw["date"],
            "targetIssue": None,
            "status": "pending",
            "predictions": prediction["predictions"]
        }
        records.append(current_record)
        print(f"已生成新预测：依据 {current_issue} 期")
    else:
        prediction = {
            "basedOnIssue": current_issue,
            "basedOnDate": current_record.get("basedOnDate"),
            "historyCount": len(history),
            "predictions": current_record["predictions"],
            "notice": "彩票开奖结果具有随机性，历史统计不代表未来概率优势。"
        }
        print(f"已存在 {current_issue} 期预测，不重复生成")

    # 更新最新预测文件
    LATEST_FILE.write_text(
        json.dumps(prediction, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )

    # 原子写入历史台账
    temp_file = HISTORY_FILE.with_suffix(".tmp")
    temp_file.write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )
    temp_file.replace(HISTORY_FILE)

    print(f"最新开奖：{current_issue}（{latest_draw['date']}）")
    print(f"本次完成核对：{completed_now} 期")
    print(f"历史预测记录：{len(records)} 条")
    print(f"历史文件：{HISTORY_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
