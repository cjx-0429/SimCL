"""
三路融合消融实验一键编排脚本。

说明
----
在**同一批已生成的 uCFG（DOT 文件）**上，顺序跑以下 5 个消融变体，保证除相似度
计算方式外所有条件完全一致：

  full        — 完整三路融合（自适应权重，论文主模型）
  gk_only     — 仅 SimGK，去掉结构与路径特征
  gk_struct   — SimGK + 结构特征，去掉路径特征
  gk_path     — SimGK + 路径特征，去掉结构特征
  fixed_equal — 三路等权融合（1/3, 1/3, 1/3），验证自适应权重的作用

前提
----
- 数据目录下已有 ``*!.dot`` 文件（即 main.py 的前两步已完成）；
- 不需要重跑 Java/Python/C# 解析或 JsonToDot，直接复用现有 DOT。

用法示例
--------
  # 使用默认数据目录（finaldataset/similar）
  py -3 run_ablation_experiment.py

  # 指定数据目录（与 main.py --data 一致）
  py -3 run_ablation_experiment.py --data D:\\simCL\\SimCL\\finaldataset\\similar_current

  # 只画图（CSV 已存在，跳过实验）
  py -3 run_ablation_experiment.py --only-plot

  # 指定阈值范围
  py -3 run_ablation_experiment.py --thresholds range:0:101:5
"""

from __future__ import annotations

import argparse
import csv
import os
import subprocess
import sys
import time

_SIMCL_ROOT = os.path.dirname(os.path.abspath(__file__))
_SIM_DIR    = os.path.join(_SIMCL_ROOT, "SimilarityDetection")

# 消融变体定义：(环境变量值, 展示名, 输出文件名后缀)
ABLATION_VARIANTS: list[tuple[str, str, str]] = [
    ("full",        "完整融合(自适应权重)", "full"),
    ("gk_only",     "仅SimGK",            "gk_only"),
    ("gk_struct",   "SimGK+结构特征",      "gk_struct"),
    ("gk_path",     "SimGK+路径特征",      "gk_path"),
    ("fixed_equal", "三路等权融合",         "fixed_equal"),
]

DEFAULT_DATA = os.path.join(_SIMCL_ROOT, "finaldataset", "similar_current")


def _run_variant(
    ablation: str,
    csv_path: str,
    data_dir: str,
    thresholds: str,
    dry_run: bool = False,
) -> None:
    env = os.environ.copy()
    env["SIMCL_DATA_ROOT"]  = data_dir
    env["SIMCL_RESULT_CSV"] = csv_path
    env["SIMCL_RUN_TAG"]    = ablation
    env["SIMCL_ABLATION"]   = ablation
    env["SIMCL_THRESHOLDS"] = thresholds
    cmd = [sys.executable, "finalExperiment.py"]
    if dry_run:
        print(f"  [dry-run] SIMCL_ABLATION={ablation} → {csv_path}")
        return
    subprocess.run(cmd, cwd=_SIM_DIR, check=True, env=env)


def _merge_ablation_csvs(csv_paths: list[str], out_path: str) -> None:
    """将多个消融 CSV 纵向合并（带表头）写到 out_path。"""
    header = [
        "features", "acc", "precision", "recall", "F1",
        "TP", "TN", "FP", "FN", "threshold",
        "method", "pair_label", "run_tag",
    ]
    rows: list[list[str]] = [header]
    for p in csv_paths:
        if not os.path.isfile(p):
            print(f"  [警告] CSV 不存在，跳过: {p}")
            continue
        with open(p, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.reader(f):
                if row and any(c.strip() for c in row):
                    rows.append(row)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    print(f"  合并 CSV ({len(rows) - 1} 行): {out_path}")


def main() -> None:
    ap = argparse.ArgumentParser(description="三路融合消融实验编排")
    ap.add_argument("--data",    default=DEFAULT_DATA, help="数据目录（已有 *!.dot）")
    ap.add_argument("--out-dir", default="",           help="CSV 与图片输出目录（默认同 --data）")
    ap.add_argument(
        "--thresholds",
        default="range:0:101:5",
        help="阈值列表（同 SIMCL_THRESHOLDS，默认 range:0:101:5）",
    )
    ap.add_argument(
        "--variants",
        default="",
        help="逗号分隔的变体名，仅跑指定变体（默认全跑）。例: full,gk_only",
    )
    ap.add_argument("--only-plot", action="store_true", help="跳过实验，仅合并 CSV 并绘图")
    ap.add_argument("--dry-run",   action="store_true", help="只打印命令，不执行")
    ap.add_argument("--t-min", type=int, default=50, help="折线图横轴最小阈值（含）")
    ap.add_argument("--t-max", type=int, default=90, help="折线图横轴最大阈值（含）")
    args = ap.parse_args()

    data_dir = os.path.abspath(args.data)
    out_dir  = os.path.abspath(args.out_dir) if args.out_dir.strip() else data_dir
    os.makedirs(out_dir, exist_ok=True)

    if not os.path.isdir(data_dir) and not args.only_plot:
        raise SystemExit(f"数据目录不存在: {data_dir}")

    want = {v.strip() for v in args.variants.split(",") if v.strip()} if args.variants.strip() else set()
    variants = [v for v in ABLATION_VARIANTS if not want or v[0] in want]
    if not variants:
        raise SystemExit(f"未找到有效变体，请检查 --variants 参数: {args.variants}")

    # 每个变体对应一个 CSV
    csv_map = {
        ablation: os.path.join(out_dir, f"result_ablation_{suffix}.csv")
        for ablation, _, suffix in variants
    }

    print("=" * 70)
    print("SimCL 三路融合消融实验")
    print(f"数据目录: {data_dir}")
    print(f"输出目录: {out_dir}")
    print(f"阈值设置: {args.thresholds}")
    print(f"变体列表: {[a for a, _, _ in variants]}")
    print("=" * 70)

    if not args.only_plot:
        t0 = time.time()
        for ablation, label, _ in variants:
            out_csv = csv_map[ablation]
            print(f"\n>>> 变体: {label}  (SIMCL_ABLATION={ablation})", flush=True)
            print(f"    输出: {out_csv}")
            _run_variant(
                ablation,
                out_csv,
                data_dir,
                args.thresholds,
                dry_run=args.dry_run,
            )
        if not args.dry_run:
            print(f"\n全部变体完成，耗时 {time.time() - t0:.1f} s")

    if args.dry_run:
        print("\n[dry-run] 合并与绘图步骤将在正式运行时执行")
        return

    # 合并
    merged_csv = os.path.join(out_dir, "result_ablation_merged.csv")
    print("\n>>> 合并消融 CSV …")
    _merge_ablation_csvs(list(csv_map.values()), merged_csv)

    # 绘图
    print("\n>>> 生成折线图 …")
    try:
        from plot_ablation_linecharts import write_ablation_lineplots
        plot_path = write_ablation_lineplots(
            merged_csv,
            out_dir,
            threshold_min=args.t_min,
            threshold_max=args.t_max,
        )
        print(f"  折线图: {plot_path}")
    except ImportError:
        print("  未安装 matplotlib，跳过绘图。请执行: pip install matplotlib")
    except Exception as e:
        print(f"  绘图失败: {e}")

    print("\n完成。消融结果文件:")
    for ablation, _, _ in variants:
        print(f"  {csv_map[ablation]}")
    print(f"  合并: {merged_csv}")


if __name__ == "__main__":
    main()
