r"""
全量重建 finaldataset/similar：
  Java → *_J!.json →（与 Py/C# 一并语义规范化）→ JsonToDot → *.dot → finalExperiment

用法：
  cd D:\simCL\SimCL
  set JAVA_HOME=...
  py -3 run_full_similar_pipeline.py

可选参数：
  --skip-java / --skip-pycs / --skip-experiment
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

SIMCL_ROOT = os.path.dirname(os.path.abspath(__file__))
if SIMCL_ROOT not in sys.path:
    sys.path.insert(0, SIMCL_ROOT)
from main import _resolve_mvn_executable

_ov = os.environ.get("SIMCL_PIPELINE_ROOT", "").strip().rstrip("/\\")
DATA_DIR = (
    os.path.abspath(_ov)
    if _ov
    else os.path.join(SIMCL_ROOT, "finaldataset", "similar")
)
JAVA_HOME_FALLBACK = r"C:\Program Files\Java\jdk-17"


def _java_to_json() -> None:
    jt = os.path.join(SIMCL_ROOT, "JavaToJson")
    jar = os.path.join(jt, "target", "JavaCFG-1.0-SNAPSHOT.jar")
    cp_file = os.path.join(jt, "target", "cp.txt")

    env = os.environ.copy()
    jh = env.get("JAVA_HOME", "").strip() or JAVA_HOME_FALLBACK
    if not os.path.isdir(jh):
        raise RuntimeError(f"未找到 JDK，请设置 JAVA_HOME。尝试过: {jh}")
    env["JAVA_HOME"] = jh
    env["Path"] = os.path.join(jh, "bin") + os.pathsep + env.get("Path", "")

    mvn = _resolve_mvn_executable()

    if not os.path.isfile(jar):
        print("[pipeline] mvn package …")
        subprocess.run(
            [mvn, "-q", "package", "-DskipTests"],
            cwd=jt,
            check=True,
            env=env,
        )
    if not os.path.isfile(cp_file):
        print("[pipeline] mvn dependency:build-classpath …")
        subprocess.run(
            [
                mvn,
                "-q",
                "dependency:build-classpath",
                "-Dmdep.outputFile=target/cp.txt",
                "-DincludeScope=compile",
            ],
            cwd=jt,
            check=True,
            env=env,
        )
    # clean 后 jar 存在但 cp.txt 缺失时上一分支已处理；此处再防一次空文件
    if os.path.isfile(cp_file) and os.path.getsize(cp_file) == 0:
        subprocess.run(
            [
                mvn,
                "-q",
                "dependency:build-classpath",
                "-Dmdep.outputFile=target/cp.txt",
                "-DincludeScope=compile",
            ],
            cwd=jt,
            check=True,
            env=env,
        )

    dep = open(cp_file, encoding="utf-8").read().strip()
    classpath = jar + os.pathsep + dep
    _d = DATA_DIR if DATA_DIR.endswith(os.sep) else DATA_DIR + os.sep
    data_arg = _d

    print("[pipeline] JavaToJson →", data_arg)
    t0 = time.time()
    subprocess.run(
        ["java", "-cp", classpath, "Main", data_arg],
        cwd=jt,
        check=True,
        env=env,
    )
    print(f"[pipeline] JavaToJson 完成，耗时 {time.time() - t0:.1f} s")


def _pycs_json_to_dot() -> None:
    print("[pipeline] pycsToJson.py（SIMCL_QUIET=1，减少控制台输出）…")
    t0 = time.time()
    env = os.environ.copy()
    env["SIMCL_QUIET"] = "1"
    env["SIMCL_PIPELINE_ROOT"] = DATA_DIR
    subprocess.run(
        [sys.executable, os.path.join(SIMCL_ROOT, "pycsToJson.py")],
        cwd=SIMCL_ROOT,
        check=True,
        env=env,
    )
    print(f"[pipeline] pycsToJson 段完成，耗时 {time.time() - t0:.1f} s")


def _experiment() -> None:
    sd = os.path.join(SIMCL_ROOT, "SimilarityDetection")
    print("[pipeline] finalExperiment.py …")
    t0 = time.time()
    env = os.environ.copy()
    env["SIMCL_DATA_ROOT"] = DATA_DIR
    subprocess.run(
        [sys.executable, "finalExperiment.py"],
        cwd=sd,
        check=True,
        env=env,
    )
    print(f"[pipeline] 实验完成，耗时 {time.time() - t0:.1f} s")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-java", action="store_true")
    ap.add_argument("--skip-pycs", action="store_true")
    ap.add_argument("--skip-experiment", action="store_true")
    args = ap.parse_args()

    if not os.path.isdir(DATA_DIR):
        raise SystemExit(f"数据目录不存在: {DATA_DIR}")

    os.makedirs(os.path.join(SIMCL_ROOT, "logs"), exist_ok=True)

    t_all = time.time()
    if not args.skip_java:
        _java_to_json()
    if not args.skip_pycs:
        _pycs_json_to_dot()
    if not args.skip_experiment:
        _experiment()
    print(f"[pipeline] 全部结束，总耗时 {time.time() - t_all:.1f} s")


if __name__ == "__main__":
    main()
