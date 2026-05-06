import ast
import json
import os
import subprocess
import sys
import time

import clr

from normalize import (
    normalize_lexical_source,   # 第一层：词法/表面标准化（源码级）
    normalize_syntax_python,    # 第二层：语法标准化（Python AST 展开语法糖）
    normalize_uir_node,         # 第三层：语义标准化（uIR JSON category 统一）
)

_SIMCL_ROOT = os.path.dirname(os.path.abspath(__file__))
_CS_PROJ = os.path.join(_SIMCL_ROOT, "CSharpToAST", "Test.csproj")
_GCSHARP_DLL = os.path.join(
    _SIMCL_ROOT,
    "CSharpToAST",
    "bin",
    "Debug",
    "netstandard2.0",
    "GetCSharp.dll",
)
_GCSHARP_DIR = os.path.dirname(_GCSHARP_DLL)
_SIMCL_QUIET = os.environ.get("SIMCL_QUIET", "").strip().lower() in ("1", "true", "yes")

# 缺任意一项都会导致 CLR 报「未能加载 Microsoft.CodeAnalysis」并在异常文末附加 Fusion 日志提示。
_REQUIRED_MANAGED = (
    "Microsoft.CodeAnalysis.dll",
    "Microsoft.CodeAnalysis.CSharp.dll",
    "System.Collections.Immutable.dll",
    "System.Reflection.Metadata.dll",
)


def _csharp_output_ready() -> bool:
    if not os.path.isfile(_GCSHARP_DLL):
        return False
    return all(os.path.isfile(os.path.join(_GCSHARP_DIR, n)) for n in _REQUIRED_MANAGED)


def _ensure_csharp_toolchain() -> None:
    if _csharp_output_ready():
        return
    if not os.path.isfile(_CS_PROJ):
        raise FileNotFoundError(
            "未找到 CSharpToAST/Test.csproj，无法编译 GetCSharp。\n" f"期望: {_CS_PROJ}"
        )
    if not _SIMCL_QUIET:
        print(
            "[pycsToJson] C# 工具链输出不完整，正在 dotnet build …",
            flush=True,
        )
    subprocess.run(
        ["dotnet", "build", _CS_PROJ, "-c", "Debug", "-v", "q"],
        cwd=_SIMCL_ROOT,
        check=True,
    )
    if not _csharp_output_ready():
        raise FileNotFoundError(
            "构建后仍缺少 Roslyn 依赖 DLL。请在本机执行:\n"
            f"  dotnet build \"{_CS_PROJ}\" -c Debug\n"
            f"并确认目录存在: {_GCSHARP_DIR}"
        )


_ensure_csharp_toolchain()


def _log(*args, **kwargs):
    if not _SIMCL_QUIET:
        print(*args, **kwargs, flush=True)


def _strip_clr_loader_noise(msg: str) -> str:
    """去掉 .NET 加载失败时附加的 Fusion 程序集绑定日志说明（易误判为独立错误）。"""
    for marker in (
        "\n\n警告: 程序集绑定日志记录被关闭。",
        "\n\nWRN: Assembly binding logging is turned OFF",
        "\n\nNote: There is some performance penalty associated with assembly bind failure logging.",
    ):
        i = msg.find(marker)
        if i != -1:
            msg = msg[:i]
    return msg.strip()
def _preload_managed_deps(dll_dir: str) -> None:
    """预加载输出目录内托管 DLL；先加载 BCL/Roslyn 基础依赖再加载其余，避免按字母序误先加载 CSharp。"""
    skip = {"GetCSharp.dll"}
    names = {n for n in os.listdir(dll_dir) if n.endswith(".dll") and n not in skip}
    preferred = (
        "System.Runtime.CompilerServices.Unsafe.dll",
        "System.Numerics.Vectors.dll",
        "System.Buffers.dll",
        "System.Memory.dll",
        "System.Threading.Tasks.Extensions.dll",
        "Microsoft.Bcl.AsyncInterfaces.dll",
        "System.Collections.Immutable.dll",
        "System.Reflection.Metadata.dll",
        "System.IO.Pipelines.dll",
        "System.Text.Encoding.CodePages.dll",
        "System.Threading.Channels.dll",
        "Microsoft.CodeAnalysis.dll",
        "Microsoft.CodeAnalysis.CSharp.dll",
        "Microsoft.CodeAnalysis.VisualBasic.dll",
        "Microsoft.CodeAnalysis.Workspaces.dll",
        "Microsoft.CodeAnalysis.CSharp.Workspaces.dll",
        "Microsoft.CodeAnalysis.VisualBasic.Workspaces.dll",
        "System.Composition.AttributedModel.dll",
        "System.Composition.Runtime.dll",
        "System.Composition.TypedParts.dll",
        "System.Composition.Hosting.dll",
        "System.Composition.Convention.dll",
        "Humanizer.dll",
        "ICSharpCode.Decompiler.dll",
    )
    ordered = [n for n in preferred if n in names]
    ordered.extend(sorted(names - set(ordered)))
    for name in ordered:
        path = os.path.join(dll_dir, name)
        try:
            clr.AddReference(path)
        except Exception:
            pass


_preload_managed_deps(_GCSHARP_DIR)
clr.AddReference(_GCSHARP_DLL)
from GetCSharp.Main import Program


def _get_csharp_root(cs_path: str):
    """切换工作目录到 GetCSharp 输出目录，以便 CLR 加载同目录下的 Microsoft.CodeAnalysis 等依赖。"""
    cs_path = os.path.abspath(cs_path)
    prev = os.getcwd()
    try:
        os.chdir(_GCSHARP_DIR)
        return Program.GetRoot(cs_path)
    finally:
        os.chdir(prev)


from JsonToDot import json_to_dot
import JsonToDot_nounify
import dotToGraph


# from javalang import parse


class ASTbuilder(ast.NodeVisitor):
    def __init__(self, separate=False):
        super().__init__()
        self.succ_loop_block_stack = []
        self.curr_loop_guard_stack = []
        self.current_block = None
        self.separate_node_blocks = separate

    def build_from_file(self, filepath):
        with open(filepath, "r", encoding="utf-8", errors="replace") as src_file:
            src = src_file.read()
        # 第一层：词法标准化（统一换行、去行尾空白）
        src = normalize_lexical_source(src)
        return self.build_from_src(src)

    def build_from_src(self, src):
        tree = ast.parse(src, mode='exec')
        # 第二层：语法标准化（展开列表推导式等 Python 语法糖）
        tree = normalize_syntax_python(tree)
        return tree


class Node:
    def __init__(self, statement, id, text, category, lineno):
        self.lineno = lineno
        self.statement = statement
        self.id = id
        self.text = text
        self.category = category
        self.succStatements = []
        self.nextStatement = -1
        self.nearestCirculationStatement = -1
        self.nearestIfNextStatement = -1
        self.subStatement = -1


def isContinue(statement):
    if language == "python":
        return True if type(statement).__name__ == "Continue" else False
    elif language == "csharp":
        return True if "Continue" in statement.category else False


def isExit(statement):
    # print("$" * 30)
    if language == "python":
        return True if "exit(" in get_text(statement) else False
    elif language == "csharp":
        return True if "exit(" in get_text(statement) else False


language = ""


def isBreak(statement):
    if language == "python":
        return True if type(statement).__name__ == "Break" else False

    elif language == "csharp":
        return True if "Break" in statement.category else False


def get_text(statement):
    if language == "python":
        return ast.unparse(statement).split("\n")[0].replace(":", "")
    elif language == "csharp":
        return statement.text


def get_category(statement):
    if language == "python":
        return type(statement).__name__
    elif language == "csharp":
        return statement.category


def generate_node(i, root, flag=""):
    # statements = root.statement.body
    # if flag == "else":
    #     statements = root.statement.orelse
    #     print(get_text(statements[i]))

    #     print(get_text(statements[i].orelse[0]))
    #     print("eeelse")

    if not hasattr(root.statement, "body") or (hasattr(root.statement, "body") and len(root.statement.body) == 0):
        # if not hasattr(root.statement, "body"):
        pass
    else:
        statements = []
        if flag == "else":
            for statement in root.statement.orelse:
                if isinstance(statement, ast.Import):
                    continue
                statements.append(statement)
        else:
            for statement in root.statement.body:
                if isinstance(statement, ast.Import):
                    continue
                statements.append(statement)

    length = len(statements)

    lineno = statements[i].lineno

    text = get_text(statements[i])  # 得到该行的内容
    id = hash(str(lineno) + text)  # 得到当前行的id
    category = get_category(statements[i])  # 得到该行的类型

    node = Node(statements[i], id, text, category, lineno)  # 创建该行的对象
    # print("nodeee:", node.text)
    # print("nnnndeo:", node.text)
    # 得到同一层的上条语句和下一条语句
    if length == 1:
        node.nextStatement = -1
    else:
        if i < length - 1:
            node.nextStatement = statements[i + 1]
        else:
            node.nextStatement = -1

    # 节点为循环语句时，循环结束后返回最近的一个循环语句
    if "For" in node.category or "While" in node.category:
        # root.nearestCirculationStatement = -1
        node.nearestCirculationStatement = node.statement
    else:
        node.nearestCirculationStatement = root.nearestCirculationStatement
    # 节点为if时，修改if中最近的下一个节点，及if结尾的汇聚点
    if "If" in node.category:
        if node.nextStatement != -1:  # 说明有下一条语句
            node.nearestIfNextStatement = node.nextStatement
            # root.nearestIfNextStatement = -1
        else:
            node.nearestIfNextStatement = root.nearestIfNextStatement
    else:
        node.nearestIfNextStatement = root.nearestIfNextStatement
        # if node.nearestIfNextStatement != -1:
        #     print("normal statement:", node.text)
        #     print(get_text(node.nearestIfNextStatement))
        # root.nearestIfNextStatement = -1
    # if i == length - 1:
    #     node.succStatements.append(node.nearestCirculationStatement)
    #     node.succStatements.append(node.nearestIfNextStatement)
    is_last_if = 0
    # 如果有body，则其第一条为其后继
    # if hasattr(node.statement, "body"):
    if hasattr(node.statement, "body") and len(node.statement.body) != 0:
        sub_statements = node.statement.body
        if isContinue(sub_statements[0]) or isBreak(sub_statements[0]):
            node.succStatements.append(node.nearestCirculationStatement)
        elif isExit(sub_statements[0]):
            node.succStatements.append(-1)
        else:
            node.succStatements.append(sub_statements[0])

        # # 判断是否为最后一个if
        # for sub_statement in sub_statements:
        #     if get_category(sub_statement) == "If": # 如果是最后一个if,则为0
        #         is_last_if = -1

    # 无body
    else:
        # 有后继，则后继为其下一条语句节点
        if node.nextStatement != -1:
            if isBreak(node.nextStatement) or isContinue(node.nextStatement):
                node.succStatements.append(node.nearestCirculationStatement)
            elif isExit(node.nextStatement):
                node.succStatements.append(-1)
            else:
                node.succStatements.append(node.nextStatement)

        # 无后继，则后继为最近If的下一条语句
        else:
            # if node.nearestIfNextStatement != -1:
            #     print("node:", node.text, get_text(node.nearestIfNextStatement))
            if node.nearestIfNextStatement != -1:
                node.succStatements.append(node.nearestIfNextStatement)
            else:
                node.succStatements.append(node.nearestCirculationStatement)
            # node.succStatements.append(node.nearestCirculationStatement)
    is_last_else = 0
    # 如果有orelse
    if hasattr(node.statement, "orelse"):
        # print("hhhhhh:", node.category)
        if "While" in node.category or "For" in node.category:
            if node.nextStatement != -1:
                node.succStatements.append(node.nextStatement)
            else:
                node.succStatements.append(-1)
        if "If" in node.category:
            sub_statements = node.statement.orelse
            # for sub_statement in sub_statements:
            #     if get_category(sub_statement) == "If":
            #         is_last_else = -1
            if len(sub_statements) == 0:

                if node.nearestIfNextStatement != -1:
                    node.succStatements.append(node.nearestIfNextStatement)
                else:
                    node.succStatements.append(node.nearestCirculationStatement)
                # node.succStatements.append(node.nearestCirculationStatement)
                # node.succStatements.append(node.nearestIfNextStatement)
            else:
                if isContinue(sub_statements[0]) or isBreak(sub_statements[0]):
                    node.succStatements.append(node.nearestCirculationStatement)
                elif isExit(sub_statements[0]):
                    node.succStatements.append(-1)
                else:
                    node.succStatements.append(sub_statements[0])
    # if is_last_if + is_last_else == 0:
    #     node.isLastIf = True
    # else:
    #     node.isLastIf = False

    if "Return" in node.category:
        node.succStatements = [-1]
    # 如果是最后一个，
    # if i == length - 1 and node.isLastIf and not hasattr(node.statement, "body"):
    #     node.succStatements.append(node.nearestCirculationStatement)
    #     node.succStatements.append(node.nearestIfNextStatement)

    return node


def precess_node(root):
    # print("root:", root.text)
    maps = []
    map = {}
    # id = root.statement.lineno  # 得到当前行的id
    # text = get_text(root.statement)  # 得到该行的内容
    # category = get_category(root.statement)  # 得到该行的类型
    if not hasattr(root.statement, "body") or (hasattr(root.statement, "body") and len(root.statement.body) == 0):
        pass
    else:
        statements = []
        for statement in root.statement.body:
            if isinstance(statement, ast.Import):
                continue
            statements.append(statement)
        # # 处理函数最高一层的statement
        # sub_statements = []
        # # 说明为单独的函数
        # if len(statements) == 1 and get_category(statements[0]) == "FunctionDef":
        #     for sub_statement in statements[0].body:
        #         if get_category(sub_statement) == "FunctionDef":
        #             print(get_text(sub_statement))
        #             continue
        #         sub_statements.append(sub_statement)
        #     statements = sub_statements  # 将def中嵌套的def删除
        length = len(statements)
        for i in range(length):
            if isBreak(statements[i]) or isContinue(statements[i]) or isExit(statements[i]):
                # print("break:", statements[i])
                break
            # 获取一个完整信息的node
            node = generate_node(i, root)
            precessed_node = precess_node(node)
            maps.append(precessed_node)

        if hasattr(root.statement, "orelse") and len(root.statement.orelse) != 0:
            # if hasattr(root.statement, "orelse"):
            else_statements = root.statement.orelse
            length = len(else_statements)
            for i in range(length):
                # print("22222:", get_text(else_statements[i]))
                if isBreak(else_statements[i]) or isContinue(else_statements[i]) or isExit(else_statements[i]):
                    break
                node = generate_node(i, root, "else")
                precessed_node = precess_node(node)
                maps.append(precessed_node)

    map["Id"] = root.id
    map["Text"] = root.text
    map["Category"] = root.category
    map["Lineno"] = root.lineno
    succStatements = root.succStatements
    # for sta in root.succStatements:
    #     if sta == -1:
    #         continue
    #     a = get_text(sta)
    #     b = get_category(sta)

    if succStatements is None:
        map["SuccNodeId"] = []
    else:
        # map["SuccNodeId"] = list(set([succNode.lineno for succNode in succStatements if succNode != -1]))
        map["SuccNodeId"] = list(set([hash(str(succNode.lineno) + get_text(succNode)) for succNode in succStatements if succNode != -1]))
    map["recursion"] = maps

    return map


def generate_root(tree, file_path):
    global language
    node = Node(tree, -1, "ROOT!", -1, -1)
    if ".cs" in file_path:
        language = "csharp"
        json_path = file_path.replace(".cs", "_CS!.json")
    elif ".py" in file_path:
        language = "python"
        json_path = file_path.replace(".py", "_P!.json")
    result = precess_node(node)
    # 第三层：语义标准化（uIR JSON category 统一映射 + 节点文本词法化）
    normalize_uir_node(result)
    with open(json_path, "w", encoding="utf-8") as file:
        json_data = json.dumps(result)
        file.write(json_data)


def pycs_to_json(dir_path):
    os.makedirs(dir_path, exist_ok=True)
    error_path = os.path.join(dir_path, "errorPath.txt")
    pycs_done = 0
    _prog_last = 0
    with open(error_path, "w", encoding="utf-8") as f:
        for root, dirs, files in os.walk(dir_path):
            for file in files:
                file_path = os.path.abspath(os.path.join(root, file))
                _log("hhhhh", file_path)
                try:
                    if file.endswith(".py"):
                        tree = ASTbuilder().build_from_file(file_path)
                        generate_root(tree, file_path)
                        pycs_done += 1
                    elif file.endswith(".cs"):
                        _log(333332)
                        tree = _get_csharp_root(file_path)
                        _log(2222)
                        generate_root(tree, file_path)
                        _log(11)
                        pycs_done += 1
                    if _SIMCL_QUIET and pycs_done >= _prog_last + 500:
                        _prog_last = (pycs_done // 500) * 500
                        print(f"[pycsToJson] 已处理 {pycs_done} 个 Python/C# 源文件 …", flush=True)
                except Exception as e:
                    f.write(file_path + "\n")
                    detail = _strip_clr_loader_noise(f"{type(e).__name__}: {e}")
                    print(f"[pycsToJson 失败] {file_path}\n  {detail}", file=sys.stderr)
                
            # if count % 100 == 0:
            #     print("当前数量：", count)
            # print(count)
if __name__ == "__main__":
    # 默认全量数据 similar；可用环境变量 SIMCL_PIPELINE_ROOT 覆盖
    _ov = os.environ.get("SIMCL_PIPELINE_ROOT", "").strip().rstrip("/\\")
    dir_path = os.path.abspath(_ov) if _ov else os.path.join(_SIMCL_ROOT, "finaldataset", "similar")
    start_time_1 = time.time()

    pycs_to_json(dir_path)  # Python/C# → uIR JSON（含词法/语法/写出时语义规范化）

    from normalize import normalize_all_uir_json_files

    _ok, _bad = normalize_all_uir_json_files(dir_path)
    print(f"[normalize_all_uir_json_files] ok={_ok} errors_or_skip={_bad}")

    start_time_2 = time.time()
    json_to_dot(dir_path)  # 将所有 json（含 Java）转为 DOT
    # JsonToDot_nounify.json_to_dot(dir_path)
    start_time_3 = time.time()
    # dotToGraph.dot_to_graph(dir_path)  # 将所有的dot转换成png文件

    # end_time = time.time()
    print("timeeeeee:", start_time_3 - start_time_1)