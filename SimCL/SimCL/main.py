r"""
SimCL 端到端演示入口：串联完整链路。

流程概览
--------
1. Java 源码 → uIR JSON（``*_J!.json``）— Maven 打包后运行 ``JavaMain``；
2. Python / C# 源码 → uIR JSON（``*_P!.json`` / ``*_CS!.json``）— ``pycsToJson.py``（含词法/语法/写出时语义规范化）；
3. 全量 uIR JSON 语义规范化 — ``normalize_all_uir_json_files``（``pycsToJson`` 主流程内已调用）；
4. uIR JSON → uCFG DOT — ``JsonToDot.json_to_dot``（``pycsToJson`` 主流程内已调用）；
5. DOT → SimGK + 结构/路径特征 → 跨语言相似度评估 — ``SimilarityDetection/finalExperiment.py``。

前置条件
--------
- JDK 17+，``JAVA_HOME`` 已设置（未设置时在 Windows 上会尝试 ``C:\\Program Files\\Java\\jdk-17``）；
- Maven：在 PATH 中，或设置 ``MAVEN_HOME`` / ``SIMCL_MVN``（``mvn.cmd`` 完整路径）；
- 已构建 ``CSharpToAST``（生成 ``GetCSharp.dll``）：在 ``SimCL/CSharpToAST`` 执行
  ``dotnet build Test.csproj -c Debug``；
- Python 依赖：与现有脚本一致（含 ``pythonnet``、``networkx``、``pygraphviz`` 等）。

用法示例
--------
  cd D:\\simCL\\SimCL
  py -3 main.py

  # 指定数据根目录（其下递归包含 .java / .py / .cs）
  py -3 main.py --data D:\\simCL\\SimCL\\finaldataset\\similar

  # 演示时只重跑后半段（JSON/DOT 已有）
  py -3 main.py --skip-java

环境变量（可选）
--------------
- ``SIMCL_PIPELINE_ROOT``：与 ``--data`` 相同，指定管道扫描根目录；
- ``SIMCL_DATA_ROOT``：``finalExperiment`` 使用的数据根（可与管道 ``--data`` 不同）；
- ``SIMCL_MVN``：Maven 可执行文件绝对路径（可选，解决 PATH 中找不到 mvn 时）；
- ``SIMCL_QUIET``：设为 ``1`` 时减少 ``pycsToJson`` 控制台输出（main 默认会设 ``1``）。
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time

SIMCL_ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA = os.path.join(SIMCL_ROOT, "finaldataset", "similar")
JAVA_HOME_FALLBACK = r"C:\Program Files\Java\jdk-17"
CS_PROJ = os.path.join(SIMCL_ROOT, "CSharpToAST", "Test.csproj")

# 从环境变量/网页粘贴进 JAVA_HOME 时常见的不可见字符，会导致 os.path.isdir 误判失败
_BAD_JAVA_HOME_CHARS = frozenset(
    "\ufeff\u200e\u200f\u202a\u202b\u202c\u2066\u2067\u2068\u2069"
)


def _java_exe_name() -> str:
    return "java.exe" if os.name == "nt" else "java"


def _sanitize_java_home(raw: str) -> str:
    s = raw.strip().strip('"').strip("'")
    s = "".join(c for c in s if c not in _BAD_JAVA_HOME_CHARS)
    s = s.strip()
    if not s:
        return ""
    return os.path.normpath(s)


def _is_jdk_home(path: str) -> bool:
    if not path or not os.path.isdir(path):
        return False
    java_bin = os.path.join(path, "bin", _java_exe_name())
    return os.path.isfile(java_bin)


def _resolve_java_home() -> str:
    """解析可用的 JDK 根目录：清理 JAVA_HOME → 常见路径 → PATH 中的 java。"""
    tried: list[str] = []
    for cand in (
        _sanitize_java_home(os.environ.get("JAVA_HOME", "")),
        _sanitize_java_home(JAVA_HOME_FALLBACK),
    ):
        if cand:
            tried.append(cand)
        if cand and _is_jdk_home(cand):
            return cand

    java_exe = shutil.which("java")
    if java_exe:
        java_exe = os.path.realpath(java_exe)
        bin_dir = os.path.dirname(java_exe)
        if os.path.basename(bin_dir).lower() == "bin":
            home = os.path.dirname(bin_dir)
            if _is_jdk_home(home):
                return home

    preview = " / ".join(tried) if tried else "(无)"
    raise RuntimeError(
        "未找到可用的 JDK（需要 bin 目录下有 java 可执行文件）。"
        "请检查 JAVA_HOME 是否写对、路径前是否混入了不可见字符，或已将 JDK 的 bin 加入 PATH。\n"
        f"已尝试: {preview}"
    )


def _resolve_mvn_executable() -> str:
    """定位 Maven 可执行文件。Windows 上常需 mvn.cmd 全路径或 MAVEN_HOME。"""
    override = (
        os.environ.get("SIMCL_MVN", "").strip()
        or os.environ.get("MVN_CMD", "").strip()
    )
    if override:
        p = os.path.abspath(os.path.expanduser(override))
        if os.path.isfile(p):
            return p
        raise FileNotFoundError(f"SIMCL_MVN / MVN_CMD 指向的文件不存在: {p}")

    for name in ("mvn", "mvn.cmd"):
        w = shutil.which(name)
        if w:
            return w

    mh = (
        os.environ.get("MAVEN_HOME", "").strip().strip('"')
        or os.environ.get("M2_HOME", "").strip().strip('"')
    )
    if mh:
        for suffix in ("mvn.cmd", "mvn.bat", "mvn"):
            p = os.path.join(mh, "bin", suffix)
            if os.path.isfile(p):
                return p

    raise RuntimeError(
        "未找到 Maven（mvn）。请在系统中安装 Apache Maven，并将其 bin 加入 PATH；"
        "或设置环境变量 MAVEN_HOME（或 M2_HOME）指向 Maven 安装目录；"
        "或设置 SIMCL_MVN 为 mvn.cmd 的完整路径。\n"
        "验证命令: 在 PowerShell 中执行  mvn -version"
    )


def _resolve_data_dir(arg: str | None) -> str:
    env = os.environ.get("SIMCL_PIPELINE_ROOT", "").strip()
    if arg:
        return os.path.abspath(arg)
    if env:
        return os.path.abspath(env)
    return os.path.abspath(DEFAULT_DATA)


def _javatool_need_mvn_package(java_tool_dir: str, jar_path: str) -> bool:
    """若 jar 不存在，或 JavaToJson 下任意 .java / pom.xml 比 jar 新，则需要重新 mvn package。"""
    if not os.path.isfile(jar_path):
        return True
    try:
        jar_mtime = os.path.getmtime(jar_path)
    except OSError:
        return True

    pom = os.path.join(java_tool_dir, "pom.xml")
    if os.path.isfile(pom):
        try:
            if os.path.getmtime(pom) > jar_mtime:
                return True
        except OSError:
            return True

    src_root = os.path.join(java_tool_dir, "src")
    if not os.path.isdir(src_root):
        return False

    for root, _dirs, files in os.walk(src_root):
        for f in files:
            if not f.endswith(".java"):
                continue
            p = os.path.join(root, f)
            try:
                if os.path.getmtime(p) > jar_mtime:
                    return True
            except OSError:
                return True
    return False


def _run_java_to_json(data_dir: str) -> None:
    jt = os.path.join(SIMCL_ROOT, "JavaToJson")
    jar = os.path.join(jt, "target", "JavaCFG-1.0-SNAPSHOT.jar")
    cp_file = os.path.join(jt, "target", "cp.txt")

    env = os.environ.copy()
    jh = _resolve_java_home()
    env["JAVA_HOME"] = jh
    env["Path"] = os.path.join(jh, "bin") + os.pathsep + env.get("Path", "")

    mvn = _resolve_mvn_executable()
    need_package = _javatool_need_mvn_package(jt, jar)
    if need_package:
        print("[1/3] JavaToJson：正在 mvn package …")
        subprocess.run(
            [mvn, "-q", "package", "-DskipTests"],
            cwd=jt,
            check=True,
            env=env,
        )
    if not os.path.isfile(cp_file) or os.path.getsize(cp_file) == 0:
        print("[1/3] JavaToJson：正在生成依赖 classpath …")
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
    data_arg = data_dir if data_dir.endswith(os.sep) else data_dir + os.sep

    java_exe = shutil.which("java", path=env.get("Path"))
    if not java_exe:
        java_exe = os.path.join(jh, "bin", _java_exe_name())
    if not os.path.isfile(java_exe):
        raise RuntimeError(f"找不到 java 可执行文件: {java_exe}")

    print("[1/3] JavaToJson：Java → *_J!.json …")
    t0 = time.time()
    r = subprocess.run(
        [java_exe, "-cp", classpath, "Main", data_arg],
        cwd=jt,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if r.stdout:
        print(r.stdout, end="" if r.stdout.endswith("\n") else "\n")
    if r.returncode != 0:
        err = (r.stderr or "").strip() or (r.stdout or "").strip() or "(无输出)"
        raise RuntimeError(
            f"JavaToJson 进程退出码 {r.returncode}。\n"
            f"数据目录参数: {data_arg}\n"
            f"Java 输出:\n{err}"
        )
    print(f"[1/3] 完成，耗时 {time.time() - t0:.1f} s\n")


def _ensure_csharp_dll() -> None:
    dll = os.path.join(
        SIMCL_ROOT,
        "CSharpToAST",
        "bin",
        "Debug",
        "netstandard2.0",
        "GetCSharp.dll",
    )
    out_dir = os.path.dirname(dll)
    required = (
        "Microsoft.CodeAnalysis.dll",
        "Microsoft.CodeAnalysis.CSharp.dll",
        "System.Collections.Immutable.dll",
        "System.Reflection.Metadata.dll",
    )

    def _ok() -> bool:
        return os.path.isfile(dll) and all(
            os.path.isfile(os.path.join(out_dir, n)) for n in required
        )

    if _ok():
        return
    print(
        "[2/3] C# 输出不完整（仅有 GetCSharp.dll 而无 Roslyn 等依赖时也会失败），正在 dotnet build …"
    )
    subprocess.run(
        ["dotnet", "build", CS_PROJ, "-c", "Debug", "-v", "q"],
        cwd=SIMCL_ROOT,
        check=True,
    )
    if not _ok():
        raise RuntimeError(
            f"构建后仍不完整，请检查: {out_dir}\n"
            "需存在 GetCSharp.dll 与同目录下的 Microsoft.CodeAnalysis*.dll 等。"
        )


def _run_pycs_json_to_dot(data_dir: str) -> None:
    _ensure_csharp_dll()
    print("[2/3] pycsToJson + JsonToDot：Py/C# → JSON → DOT …")
    t0 = time.time()
    env = os.environ.copy()
    env["SIMCL_QUIET"] = os.environ.get("SIMCL_QUIET", "1")
    env["SIMCL_PIPELINE_ROOT"] = data_dir
    subprocess.run(
        [sys.executable, os.path.join(SIMCL_ROOT, "pycsToJson.py")],
        cwd=SIMCL_ROOT,
        check=True,
        env=env,
    )
    print(f"[2/3] 完成，耗时 {time.time() - t0:.1f} s\n")


def _run_experiment(data_dir: str) -> None:
    sd = os.path.join(SIMCL_ROOT, "SimilarityDetection")
    print("[3/3] finalExperiment：DOT → 相似度评估（result.csv）…")
    t0 = time.time()
    env = os.environ.copy()
    env["SIMCL_DATA_ROOT"] = data_dir
    subprocess.run(
        [sys.executable, "finalExperiment.py"],
        cwd=sd,
        check=True,
        env=env,
    )
    print(f"[3/3] 完成，耗时 {time.time() - t0:.1f} s\n")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="SimCL 全链路：Java/Py/C# → uIR JSON → uCFG DOT → 跨语言克隆相似度实验",
    )
    ap.add_argument(
        "--data",
        metavar="DIR",
        default=None,
        help=f"数据根目录（默认: {DEFAULT_DATA} 或环境变量 SIMCL_PIPELINE_ROOT）",
    )
    ap.add_argument("--skip-java", action="store_true", help="跳过 Java → JSON")
    ap.add_argument("--skip-pycs", action="store_true", help="跳过 Py/C# → JSON → DOT")
    ap.add_argument("--skip-experiment", action="store_true", help="跳过 finalExperiment")
    args = ap.parse_args()

    data_dir = _resolve_data_dir(args.data)
    if not os.path.isdir(data_dir):
        raise SystemExit(f"数据目录不存在: {data_dir}")

    os.makedirs(os.path.join(SIMCL_ROOT, "logs"), exist_ok=True)

    print("=" * 60)
    print("SimCL 管道")
    print(f"数据目录: {data_dir}")
    print("=" * 60 + "\n")

    t_all = time.time()
    if not args.skip_java:
        _run_java_to_json(data_dir)
    else:
        print("[1/3] 已跳过 JavaToJson\n")

    if not args.skip_pycs:
        _run_pycs_json_to_dot(data_dir)
    else:
        print("[2/3] 已跳过 pycsToJson / JsonToDot\n")

    if not args.skip_experiment:
        _run_experiment(data_dir)
    else:
        print("[3/3] 已跳过 finalExperiment\n")

    print(f"全部结束，总耗时 {time.time() - t_all:.1f} s")
    print(f"评估结果见: {os.path.join(data_dir, 'result.csv')}")


if __name__ == "__main__":
    main()
