"""
策略 B 对比实验折线图：横轴为相似度阈值（默认 50~90），纵轴为准确率与 F1；坐标轴标签为中文。

依赖 matplotlib。由 ``merge_strategy_B_results.write_merged_reports`` 在合并宽表后自动调用，
也可单独运行::

    py -3 plot_strategy_B_linecharts.py --wide path/to/result_strategy_B_merged_wide.csv --out-dir .
"""

from __future__ import annotations

import argparse
import csv
import math
import os


def write_threshold_lineplots(
    merged_wide_csv: str,
    out_dir: str,
    *,
    threshold_min: int = 50,
    threshold_max: int = 90,
) -> str:
    """
    读取 ``result_strategy_B_merged_wide.csv``，为每个 pair_label 绘制准确率/F1 子图，
    并保存一张合成的 PNG。
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = [
        "Microsoft YaHei",
        "SimHei",
        "DengXian",
        "PingFang SC",
        "Arial Unicode MS",
        "Noto Sans CJK SC",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False

    merged_wide_csv = os.path.abspath(merged_wide_csv)
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)

    with open(merged_wide_csv, newline="", encoding="utf-8", errors="replace") as f:
        rows = list(csv.reader(f))
    if len(rows) < 2:
        raise ValueError("宽表无数据，无法绘图")

    header = rows[0]
    idx = {name: i for i, name in enumerate(header)}
    need = (
        "pair_label",
        "threshold",
        "acc_current",
        "acc_baseline",
        "F1_current",
        "F1_baseline",
    )
    for k in need:
        if k not in idx:
            raise ValueError(f"宽表缺少列: {k}")

    def parse_float(cell: str) -> float | None:
        s = (cell or "").strip()
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None

    by_pair: dict[str, list[tuple[int, float | None, float | None, float | None, float | None]]] = {}
    for r in rows[1:]:
        if len(r) <= max(idx.values()):
            continue
        try:
            pl = r[idx["pair_label"]].strip()
            th = int(float(r[idx["threshold"]]))
        except (ValueError, IndexError):
            continue
        if th < threshold_min or th > threshold_max:
            continue

        ac = parse_float(r[idx["acc_current"]])
        ab = parse_float(r[idx["acc_baseline"]])
        fc = parse_float(r[idx["F1_current"]])
        fb = parse_float(r[idx["F1_baseline"]])
        if all(v is None for v in (ac, ab, fc, fb)):
            continue
        by_pair.setdefault(pl, []).append((th, ac, ab, fc, fb))

    if not by_pair:
        raise ValueError(
            f"阈值范围 [{threshold_min}, {threshold_max}] 内无可绘制数据，请检查合并宽表: {merged_wide_csv}"
        )

    pairs_sorted = sorted(by_pair.keys())
    n = len(pairs_sorted)
    fig, axes = plt.subplots(n, 2, figsize=(10, 3.2 * max(n, 1)), squeeze=False)

    xticks = list(range(threshold_min, threshold_max + 1, 5))

    for row_i, pl in enumerate(pairs_sorted):
        pts = sorted(by_pair[pl], key=lambda x: x[0])
        xs = [p[0] for p in pts]
        acc_c = [p[1] for p in pts]
        acc_b = [p[2] for p in pts]
        f1_c = [p[3] for p in pts]
        f1_b = [p[4] for p in pts]

        ax_acc = axes[row_i][0]
        ax_f1 = axes[row_i][1]

        def _has_vals(vals: list[float | None]) -> bool:
            return any(v is not None and not math.isnan(v) for v in vals)

        if _has_vals(acc_c):
            ax_acc.plot(
                xs,
                [v if v is not None else float("nan") for v in acc_c],
                "o-",
                label="当前版",
                linewidth=2,
                markersize=5,
            )
        if _has_vals(acc_b):
            ax_acc.plot(
                xs,
                [v if v is not None else float("nan") for v in acc_b],
                "s--",
                label="原版",
                linewidth=2,
                markersize=5,
            )
        ax_acc.set_xlabel("相似度阈值")
        ax_acc.set_ylabel("准确率（%）")
        ax_acc.set_title(f"{pl} — 准确率")
        ax_acc.set_xlim(threshold_min - 0.5, threshold_max + 0.5)
        ax_acc.set_xticks(xticks)
        ax_acc.legend(loc="best")
        ax_acc.grid(True, alpha=0.3)

        if _has_vals(f1_c):
            ax_f1.plot(
                xs,
                [v if v is not None else float("nan") for v in f1_c],
                "o-",
                label="当前版",
                linewidth=2,
                markersize=5,
            )
        if _has_vals(f1_b):
            ax_f1.plot(
                xs,
                [v if v is not None else float("nan") for v in f1_b],
                "s--",
                label="原版",
                linewidth=2,
                markersize=5,
            )
        ax_f1.set_xlabel("相似度阈值")
        ax_f1.set_ylabel("F1 分数")
        ax_f1.set_title(f"{pl} — F1")
        ax_f1.set_xlim(threshold_min - 0.5, threshold_max + 0.5)
        ax_f1.set_xticks(xticks)
        ax_f1.legend(loc="best")
        ax_f1.grid(True, alpha=0.3)

    fig.suptitle(f"对比实验：阈值 {threshold_min}～{threshold_max}", fontsize=14, y=1.01)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    out_path = os.path.join(
        out_dir, f"result_strategy_B_lineplot_{threshold_min}-{threshold_max}.png"
    )
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out_path


def main() -> None:
    ap = argparse.ArgumentParser(description="由合并宽表生成阈值–准确率/F1 折线图")
    ap.add_argument("--wide", required=True, help="result_strategy_B_merged_wide.csv 路径")
    ap.add_argument("--out-dir", default="", help="PNG 输出目录（默认同 wide 所在目录）")
    ap.add_argument("--t-min", type=int, default=50, help="最小阈值（含）")
    ap.add_argument("--t-max", type=int, default=90, help="最大阈值（含）")
    args = ap.parse_args()
    od = args.out_dir.strip() or os.path.dirname(os.path.abspath(args.wide))
    p = write_threshold_lineplots(
        args.wide,
        od,
        threshold_min=args.t_min,
        threshold_max=args.t_max,
    )
    print("已保存:", p)


if __name__ == "__main__":
    main()
