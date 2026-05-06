"""
跨版本阈值对比 — 辅助在同一数据集上扫阈值并写入独立 CSV。

默认数据目录与实验方案中的路径一致，可通过参数修改。

典型用法（仅相似度阶段，前提是 D:\\simCL\\SimCL\\finaldataset\\similar 下已有 *!.dot）::

    py -3 cross_version_threshold_study.py \\
        --dataset \"D:\\\\simCL\\\\SimCL\\\\finaldataset\\\\similar\" \\
        --result-csv \"D:\\\\simCL\\\\SimCL\\\\finaldataset\\\\similar\\\\result_current.csv\" \\
        --run-tag current \\
        --thresholds \"range:0:101:5\"

对照组（Downloads 下的原版）：把本仓库对 finalExperiment.py 的改动同步到原版后，或仅复制
SimilarityDetection/finalExperiment.py 中与 SIMCL_* 环境变量相关的段落，再执行::

    py -3 cross_version_threshold_study.py \\
        --dataset \"D:\\\\simCL\\\\SimCL\\\\finaldataset\\\\similar\" \\
        --result-csv \"D:\\\\simCL\\\\SimCL\\\\finaldataset\\\\similar\\\\result_baseline.csv\" \\
        --run-tag baseline \\
        --thresholds \"range:0:101:5\"

再用 Excel / Python 按 pair_label（java-csharp / python-csharp / java-python）与 threshold 合并对比。

全量流程（Java + Py/C# + DOT + 实验）在设置相同环境变量后也可直接跑 main.py；
本脚本不负责区分「管道由哪套代码生成」——若要比端到端，请对两个仓库各跑一遍 main.py 并使用
独立数据集副本，避免后一次覆盖前一次的 JSON/DOT。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys


def main() -> None:
    ap = argparse.ArgumentParser(description="跨版本阈值扫描：调用 SimilarityDetection/finalExperiment.py")
    ap.add_argument(
        "--dataset",
        default=r"D:\simCL\SimCL\finaldataset\similar",
        help="与两套工程共用的数据集根目录（含 traslation 等）",
    )
    ap.add_argument(
        "--result-csv",
        required=True,
        help="指标输出路径（勿与另一版本共用同一文件，便于对比）",
    )
    ap.add_argument(
        "--run-tag",
        default="run",
        help="写入 CSV 最后一列，用于标记版本（如 current / baseline）",
    )
    ap.add_argument(
        "--thresholds",
        default="range:0:101:5",
        help="SIMCL_THRESHOLDS：逗号分隔整数，或 range:start:stop:step（stop 同 range 为开区间）",
    )
    args = ap.parse_args()

    dataset = os.path.abspath(args.dataset)
    if not os.path.isdir(dataset):
        raise SystemExit(f"数据集不存在: {dataset}")

    sim_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SimilarityDetection")
    env = os.environ.copy()
    env["SIMCL_DATA_ROOT"] = dataset
    env["SIMCL_THRESHOLDS"] = args.thresholds
    env["SIMCL_RESULT_CSV"] = os.path.abspath(args.result_csv)
    env["SIMCL_RUN_TAG"] = args.run_tag

    print("SIMCL_DATA_ROOT =", env["SIMCL_DATA_ROOT"])
    print("SIMCL_RESULT_CSV =", env["SIMCL_RESULT_CSV"])
    print("SIMCL_RUN_TAG =", env["SIMCL_RUN_TAG"])
    print("SIMCL_THRESHOLDS =", env["SIMCL_THRESHOLDS"])
    subprocess.run(
        [sys.executable, "finalExperiment.py"],
        cwd=sim_dir,
        check=True,
        env=env,
    )
    print(
        "完成。若使用 run_strategy_B_experiment.py，将自动合并 current/baseline CSV；"
        "或手动: py -3 merge_strategy_B_results.py --current <result_current.csv> --baseline <result_baseline.csv>"
    )


if __name__ == "__main__":
    main()
