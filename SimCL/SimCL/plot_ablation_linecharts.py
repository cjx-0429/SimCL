"""
消融实验折线图生成模块。

读取 ``result_ablation_merged.csv``（纵向合并的多变体结果），
为每个 pair_label 生成一张图，图内包含两个子图：
  左：各消融变体的准确率（%）随阈值变化曲线
  右：各消融变体的 F1 分数随阈值变化曲线

横轴：相似度阈值（默认 50～90），纵轴标签使用汉字。

可由 run_ablation_experiment.py 自动调用，也可单独运行::

    py -3 plot_ablation_linecharts.py \\
        --merged result_ablation_merged.csv \\
        --out-dir . \\
        [--t-min 50] [--t-max 90]
"""

from __future__ import annotations

import argparse
import csv
import math
import os


# 变体显示顺序与颜色（与 run_ablation_experiment.py 中的 ABLATION_VARIANTS 对应）
_VARIANT_ORDER = ["full", "gk_only", "gk_struct", "gk_path", "fixed_equal"]

_VARIANT_STYLE: dict[str, dict] = {
    "full":        {"label": "完整融合(自适应权重)", "color": "#1f77b4", "ls": "-",  "marker": "o"},
    "gk_only":     {"label": "仅SimGK",             "color": "#d62728", "ls": "--", "marker": "s"},
    "gk_struct":   {"label": "SimGK+结构特征",       "color": "#2ca02c", "ls": "-.", "marker": "^"},
    "gk_path":     {"label": "SimGK+路径特征",       "color": "#ff7f0e", "ls": ":",  "marker": "D"},
    "fixed_equal": {"label": "三路等权融合",          "color": "#9467bd", "ls": "--", "marker": "P"},
}


def write_ablation_lineplots(
    merged_csv: str,
    out_dir: str,
    *,
    threshold_min: int = 50,
    threshold_max: int = 90,
) -> str:
    """
    读取合并 CSV，绘制每个 pair_label 的消融折线图，
    保存为一张 PNG 返回路径。
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = [
        "Microsoft YaHei", "SimHei", "DengXian",
        "PingFang SC", "Arial Unicode MS",
        "Noto Sans CJK SC", "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False

    merged_csv = os.path.abspath(merged_csv)
    out_dir    = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)

    # ── 读取 CSV ──────────────────────────────────────────────────────────
    with open(merged_csv, newline="", encoding="utf-8", errors="replace") as f:
        rows = list(csv.reader(f))
    if len(rows) < 2:
        raise ValueError(f"合并 CSV 无数据: {merged_csv}")

    header = rows[0]
    idx    = {name: i for i, name in enumerate(header)}

    def _need(col: str) -> None:
        if col not in idx:
            raise ValueError(f"合并 CSV 缺少列 '{col}'，请检查: {merged_csv}")

    for col in ("threshold", "acc", "F1", "pair_label", "run_tag"):
        _need(col)

    def _fval(cell: str) -> float | None:
        s = (cell or "").strip()
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None

    # 数据结构: {pair_label: {run_tag: [(threshold, acc, F1), ...]}}
    data: dict[str, dict[str, list[tuple[int, float | None, float | None]]]] = {}
    for r in rows[1:]:
        if len(r) <= max(idx.values()):
            continue
        try:
            th = int(float(r[idx["threshold"]]))
        except (ValueError, IndexError):
            continue
        if th < threshold_min or th > threshold_max:
            continue

        pl  = r[idx["pair_label"]].strip()
        tag = r[idx["run_tag"]].strip()
        acc = _fval(r[idx["acc"]])
        f1  = _fval(r[idx["F1"]])
        if acc is None and f1 is None:
            continue
        data.setdefault(pl, {}).setdefault(tag, []).append((th, acc, f1))

    if not data:
        raise ValueError(
            f"阈值范围 [{threshold_min}, {threshold_max}] 内无可绘制数据，"
            f"请检查: {merged_csv}"
        )

    pairs_sorted = sorted(data.keys())
    n_pairs      = len(pairs_sorted)
    xticks       = list(range(threshold_min, threshold_max + 1, 5))

    fig, axes = plt.subplots(
        n_pairs, 2,
        figsize=(11, 3.5 * max(n_pairs, 1)),
        squeeze=False,
    )
    fig.suptitle(
        f"三路融合消融实验  |  阈值 {threshold_min}～{threshold_max}",
        fontsize=14, y=1.01,
    )

    # 按 _VARIANT_ORDER 排序变体，未知变体追加在后
    def _variant_order_key(tag: str) -> int:
        try:
            return _VARIANT_ORDER.index(tag)
        except ValueError:
            return len(_VARIANT_ORDER)

    for row_i, pl in enumerate(pairs_sorted):
        ax_acc = axes[row_i][0]
        ax_f1  = axes[row_i][1]

        tag_data = data[pl]
        tags_sorted = sorted(tag_data.keys(), key=_variant_order_key)

        for tag in tags_sorted:
            pts   = sorted(tag_data[tag], key=lambda x: x[0])
            xs    = [p[0] for p in pts]
            accs  = [p[1] if p[1] is not None and not math.isnan(p[1]) else float("nan") for p in pts]
            f1s   = [p[2] if p[2] is not None and not math.isnan(p[2]) else float("nan") for p in pts]

            style = _VARIANT_STYLE.get(tag, {
                "label": tag,
                "color": None,
                "ls": "-",
                "marker": "x",
            })

            plot_kw = dict(
                label=style["label"],
                linestyle=style["ls"],
                marker=style["marker"],
                linewidth=1.8,
                markersize=5,
            )
            if style["color"]:
                plot_kw["color"] = style["color"]

            if any(not math.isnan(v) for v in accs):
                ax_acc.plot(xs, accs, **plot_kw)
            if any(not math.isnan(v) for v in f1s):
                ax_f1.plot(xs, f1s, **{**plot_kw, "label": style["label"]})

        for ax, ylabel, title_suffix in [
            (ax_acc, "准确率（%）", "准确率"),
            (ax_f1,  "F1 分数",    "F1 分数"),
        ]:
            ax.set_xlabel("相似度阈值")
            ax.set_ylabel(ylabel)
            ax.set_title(f"{pl}  —  {title_suffix}")
            ax.set_xlim(threshold_min - 0.5, threshold_max + 0.5)
            ax.set_xticks(xticks)
            ax.legend(loc="best", fontsize=8)
            ax.grid(True, alpha=0.3)

    fig.tight_layout(rect=[0, 0, 1, 0.97])
    out_path = os.path.join(
        out_dir,
        f"result_ablation_lineplot_{threshold_min}-{threshold_max}.png",
    )
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out_path


def main() -> None:
    ap = argparse.ArgumentParser(description="由消融合并 CSV 生成折线图")
    ap.add_argument("--merged",  required=True, help="result_ablation_merged.csv 路径")
    ap.add_argument("--out-dir", default="",    help="PNG 输出目录（默认同 merged 所在目录）")
    ap.add_argument("--t-min",   type=int, default=50, help="横轴最小阈值（含，默认 50）")
    ap.add_argument("--t-max",   type=int, default=90, help="横轴最大阈值（含，默认 90）")
    args = ap.parse_args()

    od = args.out_dir.strip() or os.path.dirname(os.path.abspath(args.merged))
    p  = write_ablation_lineplots(
        args.merged,
        od,
        threshold_min=args.t_min,
        threshold_max=args.t_max,
    )
    print("已保存:", p)


if __name__ == "__main__":
    main()
