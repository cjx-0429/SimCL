"""
策略 B 一键编排：从同一「金标准」similar 目录复制出两份隔离副本，分别在当前仓与原版仓
跑全量管道（默认跳过 main 内嵌的单阈值实验），再对各自副本做多阈值扫描。

依赖：
  - 本脚本位于当前工程 SimCL 根目录（与 main.py 同级）。
  - 原版路径默认 ``C:\\Users\\86136\\Downloads\\SimCL\\SimCL``，且已同步 ``main.py``、
    ``cross_version_threshold_study.py`` 及对 ``finalExperiment.py`` 的阈值/CSV 补丁。

Windows 大目录复制默认使用 robocopy（退出码 < 8 为成功）。

用法示例::

    py -3 run_strategy_B_experiment.py --dry-run
    py -3 run_strategy_B_experiment.py --source-similar \"D:\\simCL\\SimCL\\finaldataset\\similar\"

仅重做阈值阶段（副本已存在且 DOT 齐全）::

    py -3 run_strategy_B_experiment.py --only-threshold

合并后会生成 ``result_strategy_B_merged_*.csv`` 与默认阈值 50～90 的折线图（需 ``pip install matplotlib``）。
使用 ``--skip-plots`` 可跳过作图；``--skip-merge`` 仍不合并、不画图。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time

DEFAULT_CURRENT_ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BASELINE_ROOT = r"C:\Users\86136\Downloads\SimCL\SimCL"
DEFAULT_SOURCE_SIMILAR = os.path.join(DEFAULT_CURRENT_ROOT, "finaldataset", "similar")
DEFAULT_CURRENT_DATA = os.path.join(DEFAULT_CURRENT_ROOT, "finaldataset", "similar_current")
DEFAULT_BASELINE_DATA = os.path.join(DEFAULT_BASELINE_ROOT, "finaldataset", "similar_baseline")
DEFAULT_THRESHOLDS = "range:0:101:5"


def _is_robocopy_ok(code: int) -> bool:
    return code is not None and code < 8


def _copy_tree_win(src: str, dst: str) -> None:
    src = os.path.abspath(src)
    dst = os.path.abspath(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if sys.platform == "win32":
        # /E 含子目录；/NFL /NDL 减少日志
        r = subprocess.run(
            ["robocopy", src, dst, "/E", "/COPY:DAT", "/R:1", "/W:1", "/NFL", "/NDL", "/NJH", "/NJS"],
            check=False,
        )
        if not _is_robocopy_ok(r.returncode):
            raise RuntimeError(f"robocopy 失败，退出码 {r.returncode}: {src} -> {dst}")
        return
    shutil.copytree(src, dst, dirs_exist_ok=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="策略 B：双副本 + 双仓全管道 + 阈值扫描")
    ap.add_argument("--source-similar", default=DEFAULT_SOURCE_SIMILAR, help="金标准 similar 源目录")
    ap.add_argument("--current-root", default=DEFAULT_CURRENT_ROOT, help="当前工程 SimCL 根")
    ap.add_argument("--baseline-root", default=DEFAULT_BASELINE_ROOT, help="原版工程 SimCL 根")
    ap.add_argument("--current-data", default=DEFAULT_CURRENT_DATA, help="当前版专用数据副本目录")
    ap.add_argument("--baseline-data", default=DEFAULT_BASELINE_DATA, help="原版专用数据副本目录")
    ap.add_argument("--thresholds", default=DEFAULT_THRESHOLDS, help="SIMCL_THRESHOLDS")
    ap.add_argument("--skip-copy", action="store_true", help="跳过复制（副本已就绪）")
    ap.add_argument("--only-threshold", action="store_true", help="只跑阈值扫描，不跑 main 管道")
    ap.add_argument("--dry-run", action="store_true", help="只打印将执行的命令")
    ap.add_argument(
        "--skip-merge",
        action="store_true",
        help="不合并 result_current.csv 与 result_baseline.csv（默认结束后自动合并）",
    )
    ap.add_argument(
        "--skip-plots",
        action="store_true",
        help="合并后不生成折线图（默认生成阈值 50～90 准确率/F1 图，需 matplotlib）",
    )
    ap.add_argument(
        "--merge-out-dir",
        default="",
        help="合并后的 long/wide CSV 与折线图输出目录（默认：当前数据副本目录 similar_current）",
    )
    ap.add_argument(
        "--plot-t-min",
        type=int,
        default=50,
        help="折线图横轴最小阈值（含，默认 50）",
    )
    ap.add_argument(
        "--plot-t-max",
        type=int,
        default=90,
        help="折线图横轴最大阈值（含，默认 90）",
    )
    args = ap.parse_args()

    src = os.path.abspath(args.source_similar)
    cur_data = os.path.abspath(args.current_data)
    base_data = os.path.abspath(args.baseline_data)
    cur_root = os.path.abspath(args.current_root)
    base_root = os.path.abspath(args.baseline_root)

    if not os.path.isdir(src):
        raise SystemExit(f"源数据集不存在: {src}")
    if not os.path.isdir(base_root):
        raise SystemExit(f"原版工程不存在: {base_root}（请解压/放置原版 SimCL）")

    steps: list[tuple[str, object]] = []

    if not args.skip_copy and not args.only_threshold:
        steps.append(("复制 -> similar_current", lambda: _copy_tree_win(src, cur_data)))
        steps.append(("复制 -> similar_baseline", lambda: _copy_tree_win(src, base_data)))

    if not args.only_threshold:
        env_cur = os.environ.copy()
        env_cur["SIMCL_PIPELINE_ROOT"] = cur_data
        env_cur["SIMCL_DATA_ROOT"] = cur_data
        env_cur.setdefault("SIMCL_QUIET", "1")
        steps.append(
            (
                "当前仓 main.py（全管道，跳过内置实验）",
                lambda: subprocess.run(
                    [sys.executable, "main.py", "--data", cur_data, "--skip-experiment"],
                    cwd=cur_root,
                    check=True,
                    env=env_cur,
                ),
            )
        )
        env_b = os.environ.copy()
        env_b["SIMCL_PIPELINE_ROOT"] = base_data
        env_b["SIMCL_DATA_ROOT"] = base_data
        env_b.setdefault("SIMCL_QUIET", "1")
        steps.append(
            (
                "原版仓 main.py（全管道，跳过内置实验）",
                lambda: subprocess.run(
                    [sys.executable, "main.py", "--data", base_data, "--skip-experiment"],
                    cwd=base_root,
                    check=True,
                    env=env_b,
                ),
            )
        )

    rc_cur = os.path.join(cur_data, "result_current.csv")
    rc_base = os.path.join(base_data, "result_baseline.csv")
    steps.append(
        (
            "当前仓 阈值扫描",
            lambda: subprocess.run(
                [
                    sys.executable,
                    "cross_version_threshold_study.py",
                    "--dataset",
                    cur_data,
                    "--result-csv",
                    rc_cur,
                    "--run-tag",
                    "current",
                    "--thresholds",
                    args.thresholds,
                ],
                cwd=cur_root,
                check=True,
            ),
        )
    )
    steps.append(
        (
            "原版仓 阈值扫描",
            lambda: subprocess.run(
                [
                    sys.executable,
                    "cross_version_threshold_study.py",
                    "--dataset",
                    base_data,
                    "--result-csv",
                    rc_base,
                    "--run-tag",
                    "baseline",
                    "--thresholds",
                    args.thresholds,
                ],
                cwd=base_root,
                check=True,
            ),
        )
    )

    print("=" * 70)
    print("策略 B 编排")
    print("  源:", src)
    print("  当前副本:", cur_data)
    print("  原版副本:", base_data)
    print("  结果 CSV:", rc_cur, "|", rc_base)
    merge_dir = os.path.abspath(args.merge_out_dir.strip()) if args.merge_out_dir.strip() else cur_data
    if not args.skip_merge:
        print("  合并输出目录:", merge_dir)
        if not args.skip_plots:
            print(
                "  合并后将生成折线图（matplotlib）：",
                f"阈值 {args.plot_t_min}～{args.plot_t_max}，纵轴准确率 / F1",
            )
    print("=" * 70)

    if args.dry_run:
        for title, _ in steps:
            print("[dry-run]", title)
        return

    t0 = time.time()
    for title, fn in steps:
        print("\n>>>", title, flush=True)
        fn()
    print(f"\n全部完成，耗时 {time.time() - t0:.1f} s")
    if not args.skip_merge:
        print("\n>>> 合并 result_current / result_baseline …", flush=True)
        from merge_strategy_B_results import write_merged_reports

        lp, wp = write_merged_reports(
            rc_cur,
            rc_base,
            merge_dir,
            generate_plots=not args.skip_plots,
            plot_t_min=args.plot_t_min,
            plot_t_max=args.plot_t_max,
        )
        print("  纵向合并:", lp)
        print("  横向对比:", wp)


if __name__ == "__main__":
    main()
