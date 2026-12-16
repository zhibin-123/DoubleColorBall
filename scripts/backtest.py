#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""严格按时间顺序进行双色球 walk-forward 回测。"""
import json
import random
import sys
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from predict import load_history, build_scores, weighted_pick

START_INDEX = 200
RANDOM_TRIALS = 20
STRATEGIES = [
    "近期热号型", "冷热均衡型", "长期统计型",
    "遗漏观察型", "分散组合型"
]


def score_ticket(red, blue, actual):
    red_hits = len(set(red) & set(actual["red"]))
    blue_hit = int(blue == actual["blue"])
    return {
        "red_hits": red_hits,
        "blue_hit": blue_hit,
        "red_3plus": int(red_hits >= 3),
        "red_4plus": int(red_hits >= 4),
        "red_5plus": int(red_hits >= 5),
        "red6_blue": int(red_hits == 6 and blue_hit == 1),
        "red3plus_blue": int(red_hits >= 3 and blue_hit == 1)
    }


def new_stats():
    return defaultdict(float)


def add_result(stats, result):
    for key, value in result.items():
        stats[key] += value
    stats["tickets"] += 1


def summarize(stats):
    n = stats["tickets"]
    return {
        "tickets": int(n),
        "avgRedHits": round(stats["red_hits"] / n, 4),
        "blueHitRate": round(stats["blue_hit"] / n, 6),
        "red3PlusRate": round(stats["red_3plus"] / n, 6),
        "red4PlusRate": round(stats["red_4plus"] / n, 6),
        "red5PlusRate": round(stats["red_5plus"] / n, 6),
        "red6AndBlueRate": round(stats["red6_blue"] / n, 8),
        "red3PlusAndBlueRate": round(stats["red3plus_blue"] / n, 6)
    }


def main():
    history = load_history()
    if len(history) <= START_INDEX:
        raise SystemExit("历史数据不足，无法回测。")

    stats = {name: new_stats() for name in STRATEGIES}
    random_stats = new_stats()
    period_results = []

    total = len(history) - START_INDEX

    for target_index in range(START_INDEX, len(history)):
        past = history[:target_index]
        actual = history[target_index]
        period = {"issue": actual["code"], "strategies": {}}

        # 五种策略：只使用 target_index 之前的历史数据
        for name in STRATEGIES:
            rng = random.Random(f'{past[-1]["code"]}-{name}-walk-forward')
            red_scores = build_scores(past, name, 33, "red")
            blue_scores = build_scores(past, name, 16, "blue")
            red = weighted_pick(red_scores, 6, rng)
            blue = weighted_pick(blue_scores, 1, rng)[0]

            result = score_ticket(red, blue, actual)
            add_result(stats[name], result)
            period["strategies"][name] = {
                "red": red,
                "blue": blue,
                **result
            }

        # 随机基准：每期模拟 20 轮，每轮生成五组随机号码
        random_rng = random.Random(f'{actual["code"]}-random-baseline')
        random_hits = []
        for _ in range(RANDOM_TRIALS):
            for _ in STRATEGIES:
                red = sorted(random_rng.sample(range(1, 34), 6))
                blue = random_rng.randint(1, 16)
                result = score_ticket(red, blue, actual)
                add_result(random_stats, result)
                random_hits.append(result["red_hits"])

        period["randomBaseline"] = {
            "trials": RANDOM_TRIALS,
            "tickets": RANDOM_TRIALS * len(STRATEGIES),
            "avgRedHits": round(sum(random_hits) / len(random_hits), 4)
        }
        period_results.append(period)

        done = target_index - START_INDEX + 1
        if done % 500 == 0 or done == total:
            print(f"回测进度：{done}/{total}")

    output = {
        "method": "walk-forward：每期仅使用该期之前的历史数据",
        "firstTrainingCount": START_INDEX,
        "testedDraws": total,
        "randomTrialsPerDraw": RANDOM_TRIALS,
        "strategyResults": {
            name: summarize(value) for name, value in stats.items()
        },
        "randomBaseline": summarize(random_stats),
        "periods": period_results,
        "notice": "历史回测不代表未来中奖概率或收益。"
    }

    out = ROOT / "data" / "predictions" / "backtest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")

    print("\n========== 回测汇总 ==========")
    print(f"测试期数：{total}")
    print(f"随机基准模拟：每期 {RANDOM_TRIALS} 轮，每轮五组")
    for name, result in output["strategyResults"].items():
        print(
            f'{name}：平均红球命中 {result["avgRedHits"]}，'
            f'蓝球命中率 {result["blueHitRate"]:.2%}，'
            f'红球≥3个 {result["red3PlusRate"]:.2%}'
        )
    result = output["randomBaseline"]
    print(
        f'随机基准：平均红球命中 {result["avgRedHits"]}，'
        f'蓝球命中率 {result["blueHitRate"]:.2%}，'
        f'红球≥3个 {result["red3PlusRate"]:.2%}'
    )
    print(f"\n详细结果已保存：{out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
