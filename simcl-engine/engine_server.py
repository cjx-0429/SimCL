"""
SimCL 引擎服务器 —— stdio JSON-RPC 适配层

通信协议：
  - 启动后持续从 stdin 读取 JSON 请求（每行一个 JSON 对象）。
  - 分析过程中向 stdout 写入 progress 事件（每行一个 JSON）。
  - 分析完成后写入 result 事件。
  - 错误时写入 error 事件。
  - 插件可通过发送 {"type":"ping"} 检查引擎是否存活。
  - 收到 {"type":"shutdown"} 时优雅退出。
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any

ENGINE_VERSION = "0.1.0"
PROTOCOL_VERSION = "1.0.0"

# ─── 引擎根路径 ─────────────────────────────────────────────────────────────
_HERE = Path(__file__).parent
_SIMCL_ROOT = _HERE.parent / "SimCL"


def _emit(obj: dict) -> None:
    """向 stdout 输出一行 JSON，立即 flush。"""
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _emit_progress(request_id: str, stage: str, message: str, percent: int) -> None:
    _emit({
        "type": "progress",
        "requestId": request_id,
        "stage": stage,
        "message": message,
        "percent": percent,
    })


def _emit_error(request_id: str, message: str, detail: str = "") -> None:
    _emit({
        "type": "error",
        "requestId": request_id,
        "message": message,
        "detail": detail,
    })


# ─── 语言检测 ────────────────────────────────────────────────────────────────

_LANG_MAP = {".java": "java", ".py": "python", ".cs": "csharp"}


def _detect_lang(path: str) -> str:
    return _LANG_MAP.get(Path(path).suffix.lower(), "unknown")


# ─── 特征提取（Token 级，轻量独立实现）────────────────────────────────────────

import re


_STRIP_COMMENTS_RE = re.compile(
    r'//[^\n]*|/\*.*?\*/|#[^\n]*',
    re.DOTALL,
)
_IDENTIFIER_RE = re.compile(r'[A-Za-z_]\w*')


def _tokenize(source: str) -> list[str]:
    """移除注释后提取 token（标识符 + 符号）序列，用于相似度计算。"""
    cleaned = _STRIP_COMMENTS_RE.sub(" ", source)
    return _IDENTIFIER_RE.findall(cleaned)


def _token_similarity(toks_a: list[str], toks_b: list[str]) -> float:
    """Jaccard-like token 相似度（二元 bag-of-words）。"""
    if not toks_a or not toks_b:
        return 0.0
    set_a, set_b = set(toks_a), set(toks_b)
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union else 0.0


# ─── SimGK 结构相似度（调用现有 finalExperiment.py）─────────────────────────

def _try_load_final_experiment():
    """尝试导入现有的 finalExperiment 模块；失败时返回 None。"""
    fe_path = _SIMCL_ROOT / "SimilarityDetection" / "finalExperiment.py"
    if not fe_path.exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location("finalExperiment", fe_path)
        mod = importlib.util.module_from_spec(spec)
        # 切换工作目录保证相对路径正确
        old_cwd = os.getcwd()
        os.chdir(_SIMCL_ROOT)
        spec.loader.exec_module(mod)
        os.chdir(old_cwd)
        return mod
    except Exception:
        return None


def _structural_similarity_via_dot(dot_a: str, dot_b: str) -> float:
    """读取两个 DOT 文件并用 finalExperiment.caculate_similarity 计算结构相似度。"""
    fe = _try_load_final_experiment()
    if fe is None:
        return 0.0
    try:
        graph_a = fe.read_dot_file_with_attributes(dot_a)
        graph_b = fe.read_dot_file_with_attributes(dot_b)
        if graph_a == 0 or graph_b == 0:
            return 0.0
        my_graph_a = fe.MyGraph(fe.get_graph_node_list(graph_a), "a", "java", dot_a, 1, 0)
        my_graph_b = fe.MyGraph(fe.get_graph_node_list(graph_b), "b", "python", dot_b, 1, 0)
        score = fe.caculate_similarity(
            [my_graph_a.Graph, my_graph_b.Graph], dot_a, dot_b
        )
        return round(float(score) / 100.0, 4)
    except Exception:
        return 0.0


# ─── 片段对齐（滑动窗口块匹配）────────────────────────────────────────────────

def _fragment_align(
    lines_a: list[str],
    lines_b: list[str],
    threshold: float,
    window: int = 8,
    step: int = 4,
) -> list[dict]:
    """
    在两个文件的行序列之间进行滑动窗口局部对齐，
    返回超过阈值的片段对列表。
    """
    fragments: list[dict] = []
    seen: set[tuple[int, int]] = set()

    def block_tokens(lines: list[str], start: int, end: int) -> list[str]:
        return _tokenize("\n".join(lines[start:end]))

    len_a, len_b = len(lines_a), len(lines_b)

    for i in range(0, max(1, len_a - window + 1), step):
        end_i = min(i + window, len_a)
        toks_a = block_tokens(lines_a, i, end_i)
        if not toks_a:
            continue
        for j in range(0, max(1, len_b - window + 1), step):
            end_j = min(j + window, len_b)
            toks_b = block_tokens(lines_b, j, end_j)
            if not toks_b:
                continue
            score = _token_similarity(toks_a, toks_b)
            if score >= threshold:
                key = (i // step, j // step)
                if key not in seen:
                    seen.add(key)
                    fragments.append({
                        "leftRange": {
                            "startLine": i, "startCol": 0,
                            "endLine": end_i - 1, "endCol": 0,
                        },
                        "rightRange": {
                            "startLine": j, "startCol": 0,
                            "endLine": end_j - 1, "endCol": 0,
                        },
                        "score": round(score, 4),
                        "reason": "token-similarity",
                    })
    return fragments


# ─── 主分析逻辑 ───────────────────────────────────────────────────────────────

def _read_file_safe(path: str) -> tuple[str, list[str]]:
    for enc in ("utf-8", "gb18030", "latin-1"):
        try:
            with open(path, "r", encoding=enc, errors="replace") as f:
                source = f.read()
            return source, source.splitlines()
        except Exception:
            continue
    return "", []


def _file_hash(path: str) -> str:
    try:
        with open(path, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()
    except Exception:
        return ""


def _analyze(request: dict) -> None:
    request_id = request.get("requestId", "unknown")
    files: list[str] = request.get("files", [])
    options: dict = request.get("options", {})
    overall_threshold = float(options.get("overallThreshold", 0.5))
    fragment_threshold = float(options.get("fragmentThreshold", 0.6))
    max_files = int(options.get("maxFiles", 200))

    if not files:
        _emit_error(request_id, "未提供文件列表")
        return

    files = files[:max_files]
    t_start = time.time()

    # ── 阶段1：扫描与过滤 ───────────────────────────────────────────────────
    _emit_progress(request_id, "scan", f"扫描 {len(files)} 个文件...", 5)
    valid_files: list[str] = []
    for f in files:
        p = Path(f)
        if p.exists() and p.is_file() and _detect_lang(f) != "unknown":
            valid_files.append(str(p.resolve()))

    if len(valid_files) < 2:
        _emit_error(request_id, "有效的 Java/Python/C# 文件数量不足（至少需要 2 个）")
        return

    _emit_progress(request_id, "scan", f"有效文件 {len(valid_files)} 个，开始解析...", 15)

    # ── 阶段2：读取特征 ─────────────────────────────────────────────────────
    _emit_progress(request_id, "parse", "提取 token 特征...", 25)
    file_data: dict[str, dict] = {}
    for fp in valid_files:
        source, lines = _read_file_safe(fp)
        file_data[fp] = {
            "source": source,
            "lines": lines,
            "tokens": _tokenize(source),
            "lang": _detect_lang(fp),
            "hash": _file_hash(fp),
        }

    # ── 阶段3：计算文件对相似度 ─────────────────────────────────────────────
    _emit_progress(request_id, "compute", "计算文件对相似度...", 40)
    pairs: list[dict] = []
    file_list = valid_files
    total_pairs = len(file_list) * (len(file_list) - 1) // 2
    processed = 0

    for i in range(len(file_list)):
        for j in range(i + 1, len(file_list)):
            fa, fb = file_list[i], file_list[j]
            da, db = file_data[fa], file_data[fb]

            # 跨语言优先，但同语言也保留
            token_score = _token_similarity(da["tokens"], db["tokens"])
            pair_score = token_score
            structural_score = 0.0

            processed += 1
            if processed % max(1, total_pairs // 5) == 0:
                pct = 40 + int(40 * processed / max(1, total_pairs))
                _emit_progress(
                    request_id, "compute",
                    f"已计算 {processed}/{total_pairs} 对...", pct
                )

            if pair_score < overall_threshold:
                continue

            pairs.append({
                "leftFile": fa,
                "rightFile": fb,
                "pairScore": round(pair_score, 4),
                "structuralScore": round(structural_score, 4),
                "fragments": [],
            })

    # ── 阶段4：片段对齐（仅对高分对） ─────────────────────────────────────
    _emit_progress(request_id, "align", f"对 {len(pairs)} 个高分文件对进行片段对齐...", 80)
    for pair in pairs:
        lines_a = file_data[pair["leftFile"]]["lines"]
        lines_b = file_data[pair["rightFile"]]["lines"]
        pair["fragments"] = _fragment_align(lines_a, lines_b, fragment_threshold)

    # ── 汇总 ────────────────────────────────────────────────────────────────
    _emit_progress(request_id, "done", "分析完成，整理结果...", 95)
    pairs_sorted = sorted(pairs, key=lambda p: p["pairScore"], reverse=True)
    overall = (
        sum(p["pairScore"] for p in pairs_sorted) / len(pairs_sorted)
        if pairs_sorted else 0.0
    )

    elapsed_ms = int((time.time() - t_start) * 1000)
    _emit({
        "type": "result",
        "requestId": request_id,
        "protocolVersion": PROTOCOL_VERSION,
        "engineVersion": ENGINE_VERSION,
        "summary": {
            "overallSimilarity": round(overall, 4),
            "structuralScore": 0.0,
            "suspiciousPairs": len(pairs_sorted),
            "totalPairs": total_pairs,
            "analyzedFiles": len(valid_files),
            "elapsedMs": elapsed_ms,
        },
        "pairs": pairs_sorted,
    })


# ─── 主循环 ───────────────────────────────────────────────────────────────────

def main() -> None:
    # 将 stderr 重定向到日志文件，保持 stdout 干净
    log_dir = _HERE / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = open(log_dir / "engine.log", "a", encoding="utf-8")
    sys.stderr = log_file

    # 存活信号
    _emit({"type": "ready", "engineVersion": ENGINE_VERSION,
           "protocolVersion": PROTOCOL_VERSION})

    for raw_line in sys.stdin:
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        try:
            msg = json.loads(raw_line)
        except json.JSONDecodeError as e:
            _emit({"type": "error", "requestId": "?", "message": f"JSON 解析失败: {e}"})
            continue

        msg_type = msg.get("type", "analyze")

        if msg_type == "ping":
            _emit({"type": "pong"})
        elif msg_type == "shutdown":
            _emit({"type": "bye"})
            break
        elif msg_type in ("analyze", ""):
            try:
                _analyze(msg)
            except Exception as e:
                _emit_error(
                    msg.get("requestId", "?"),
                    f"引擎内部错误: {e}",
                    traceback.format_exc(),
                )
        else:
            _emit({"type": "error", "requestId": msg.get("requestId", "?"),
                   "message": f"未知消息类型: {msg_type}"})


if __name__ == "__main__":
    main()
