"""
合并策略 B 两份阈值扫描结果：`result_current.csv` + `result_baseline.csv`。

生成：
  - ``result_strategy_B_merged_long.csv``：纵向合并全部行，按 pair_label、threshold、run_tag 排序；
  - ``result_strategy_B_merged_wide.csv``：同一 (pair_label, threshold) 下 current / baseline 指标并排，便于算差值；
  - ``result_strategy_B_lineplot_50-90.png``（默认）：横轴阈值 50～90，纵轴准确率与 F1 的折线图（需 matplotlib）。

可单独运行::

    py -3 merge_strategy_B_results.py \\
        --current D:\\simCL\\SimCL\\finaldataset\\similar_current\\result_current.csv \\
        --baseline C:\\Users\\...\\similar_baseline\\result_baseline.csv \\
        --out-dir D:\\simCL\\SimCL\\finaldataset\\similar_current
"""

from __future__ import annotations

import argparse
import csv
import os
from typing import Iterable

MIN_COLS = 13

HEADER_LONG = [
    "features",
    "acc",
    "precision",
    "recall",
    "F1",
    "TP",
    "TN",
    "FP",
    "FN",
    "threshold",
    "method",
    "pair_label",
    "run_tag",
]

HEADER_WIDE = [
    "pair_label",
    "threshold",
    "acc_current",
    "acc_baseline",
    "acc_delta",
    "precision_current",
    "precision_baseline",
    "precision_delta",
    "recall_current",
    "recall_baseline",
    "recall_delta",
    "F1_current",
    "F1_baseline",
    "F1_delta",
    "TP_current",
    "TP_baseline",
    "TN_current",
    "TN_baseline",
    "FP_current",
    "FP_baseline",
    "FN_current",
    "FN_baseline",
    "method",
    "features",
]


def _read_csv_rows(path: str) -> list[list[str]]:
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        return [row for row in csv.reader(f) if row and any(c.strip() for c in row)]


def _valid_row(row: list[str]) -> bool:
    return len(row) >= MIN_COLS


def _pair_thresh(row: list[str]) -> tuple[str, int]:
    pair = row[11].strip()
    try:
        th = int(float(row[9]))
    except (TypeError, ValueError):
        th = -1
    return pair, th


def _sort_key_long(row: list[str]) -> tuple:
    if not _valid_row(row):
        return ("\uffff", 10**9, "\uffff")
    pair, th = _pair_thresh(row)
    return (pair, th, row[12].strip())


def merge_long_rows(
    rows_current: Iterable[list[str]],
    rows_baseline: Iterable[list[str]],
) -> list[list[str]]:
    cur = [r for r in rows_current if _valid_row(r)]
    base = [r for r in rows_baseline if _valid_row(r)]
    out = cur + base
    out.sort(key=_sort_key_long)
    return [HEADER_LONG] + out


def _metrics(row: list[str]) -> tuple[float, float, float, float, int, int, int, int] | None:
    if not _valid_row(row):
        return None
    try:
        return (
            float(row[1]),
            float(row[2]),
            float(row[3]),
            float(row[4]),
            int(float(row[5])),
            int(float(row[6])),
            int(float(row[7])),
            int(float(row[8])),
        )
    except (TypeError, ValueError):
        return None


def _index_by_pair_threshold(rows: Iterable[list[str]]) -> dict[tuple[str, int], list[str]]:
    d: dict[tuple[str, int], list[str]] = {}
    for r in rows:
        if not _valid_row(r):
            continue
        k = _pair_thresh(r)
        d[k] = r
    return d


def merge_wide_rows(
    rows_current: Iterable[list[str]],
    rows_baseline: Iterable[list[str]],
) -> list[list[str]]:
    ic = _index_by_pair_threshold(rows_current)
    ib = _index_by_pair_threshold(rows_baseline)
    keys = sorted(set(ic) | set(ib), key=lambda x: (x[0], x[1]))
    out: list[list[str]] = [HEADER_WIDE]
    for k in keys:
        rc = ic.get(k)
        rb = ib.get(k)
        mc = _metrics(rc) if rc else None
        mb = _metrics(rb) if rb else None

        def fval(v: float | None) -> str:
            return "" if v is None else str(v)

        def ival(v: int | None) -> str:
            return "" if v is None else str(v)

        def delta(a: float | None, b: float | None) -> str:
            if a is None or b is None:
                return ""
            return str(round(a - b, 4))

        row_out: list[str] = [k[0], str(k[1])]
        if mc and mb:
            row_out += [
                fval(mc[0]),
                fval(mb[0]),
                delta(mc[0], mb[0]),
                fval(mc[1]),
                fval(mb[1]),
                delta(mc[1], mb[1]),
                fval(mc[2]),
                fval(mb[2]),
                delta(mc[2], mb[2]),
                fval(mc[3]),
                fval(mb[3]),
                delta(mc[3], mb[3]),
                ival(mc[4]),
                ival(mb[4]),
                ival(mc[5]),
                ival(mb[5]),
                ival(mc[6]),
                ival(mb[6]),
                ival(mc[7]),
                ival(mb[7]),
            ]
        elif mc:
            row_out += [
                fval(mc[0]),
                "",
                "",
                fval(mc[1]),
                "",
                "",
                fval(mc[2]),
                "",
                "",
                fval(mc[3]),
                "",
                "",
                ival(mc[4]),
                "",
                ival(mc[5]),
                "",
                ival(mc[6]),
                "",
                ival(mc[7]),
                "",
            ]
        else:
            row_out += [
                "",
                fval(mb[0]) if mb else "",
                "",
                "",
                fval(mb[1]) if mb else "",
                "",
                "",
                fval(mb[2]) if mb else "",
                "",
                "",
                fval(mb[3]) if mb else "",
                "",
                "",
                "",
                ival(mb[4]) if mb else "",
                "",
                ival(mb[5]) if mb else "",
                "",
                ival(mb[6]) if mb else "",
                "",
                ival(mb[7]) if mb else "",
            ]

        method = (rc or rb or [""] * 13)[10]
        features = (rc or rb or [""] * 13)[0]
        row_out += [method, features]
        out.append(row_out)
    return out


def write_merged_reports(
    current_csv: str,
    baseline_csv: str,
    out_dir: str,
    *,
    generate_plots: bool = True,
    plot_t_min: int = 50,
    plot_t_max: int = 90,
) -> tuple[str, str]:
    """写入 long / wide 两个合并文件；可选生成折线图。返回 (long_path, wide_path)。"""
    current_csv = os.path.abspath(current_csv)
    baseline_csv = os.path.abspath(baseline_csv)
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)

    if not os.path.isfile(current_csv):
        raise FileNotFoundError(f"缺少当前版结果: {current_csv}")
    if not os.path.isfile(baseline_csv):
        raise FileNotFoundError(f"缺少原版结果: {baseline_csv}")

    rc = _read_csv_rows(current_csv)
    rb = _read_csv_rows(baseline_csv)
    long_rows = merge_long_rows(rc, rb)
    wide_rows = merge_wide_rows(rc, rb)

    long_path = os.path.join(out_dir, "result_strategy_B_merged_long.csv")
    wide_path = os.path.join(out_dir, "result_strategy_B_merged_wide.csv")

    with open(long_path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(long_rows)
    with open(wide_path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(wide_rows)

    if generate_plots:
        try:
            from plot_strategy_B_linecharts import write_threshold_lineplots

            plot_path = write_threshold_lineplots(
                wide_path,
                out_dir,
                threshold_min=plot_t_min,
                threshold_max=plot_t_max,
            )
            print("折线图:", plot_path)
        except ImportError:
            print("未安装 matplotlib，跳过折线图。请执行: pip install matplotlib")
        except Exception as e:
            print("折线图生成失败:", e)

    return long_path, wide_path


def main() -> None:
    ap = argparse.ArgumentParser(description="合并 result_current.csv 与 result_baseline.csv")
    ap.add_argument("--current", required=True, help="当前工程的 result_current.csv")
    ap.add_argument("--baseline", required=True, help="原版的 result_baseline.csv")
    ap.add_argument(
        "--out-dir",
        default="",
        help="输出目录（默认：与 --current 同目录）",
    )
    ap.add_argument(
        "--no-plots",
        action="store_true",
        help="不生成折线图（默认在合并后生成阈值 50～90 的准确率/F1 图）",
    )
    ap.add_argument("--plot-t-min", type=int, default=50, help="折线图横轴最小阈值（含）")
    ap.add_argument("--plot-t-max", type=int, default=90, help="折线图横轴最大阈值（含）")
    args = ap.parse_args()
    out_dir = args.out_dir.strip() or os.path.dirname(os.path.abspath(args.current))
    lp, wp = write_merged_reports(
        args.current,
        args.baseline,
        out_dir,
        generate_plots=not args.no_plots,
        plot_t_min=args.plot_t_min,
        plot_t_max=args.plot_t_max,
    )
    print("已写入:")
    print(" ", lp)
    print(" ", wp)


if __name__ == "__main__":
    main()
