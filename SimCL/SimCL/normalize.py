"""
normalize.py — 跨语言三层标准化模块（对应开题报告第一阶段）

流水线位置：源码文件 → 【本模块】 → uIR JSON → DOT(uCFG) → 相似度计算

三层含义：
  词法层  (Lexical)   : 统一换行、去行尾空白、驼峰→下划线、压缩空行
  语法层  (Syntactic) : Python AST 级语法糖展开（列表推导式等）
  语义层  (Semantic)  : uIR JSON category 三语言统一映射
"""

import re
import ast

# ═══════════════════════════════════════════════════════════════════════════
# 第一层：词法/表面标准化
# ═══════════════════════════════════════════════════════════════════════════

# Python / Java / C# 保留字（不做驼峰转换）
_KEYWORDS = frozenset({
    'if', 'else', 'elif', 'for', 'while', 'do', 'return', 'break',
    'continue', 'try', 'catch', 'finally', 'throw', 'throws', 'new',
    'class', 'def', 'import', 'from', 'in', 'is', 'not', 'and', 'or',
    'true', 'false', 'null', 'none', 'True', 'False', 'None',
    'void', 'int', 'long', 'float', 'double', 'bool', 'string', 'str',
    'public', 'private', 'protected', 'static', 'final', 'abstract',
    'override', 'virtual', 'var', 'let', 'const', 'this', 'self',
    'switch', 'case', 'default', 'goto', 'using', 'namespace', 'with',
    'lambda', 'yield', 'async', 'await', 'pass', 'del', 'raise',
    'print', 'len', 'range', 'type', 'list', 'dict', 'set', 'tuple',
})


def camel_to_snake(name: str) -> str:
    """将驼峰/帕斯卡命名转为下划线命名（保留字不转换）。"""
    if name in _KEYWORDS:
        return name
    s = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1_\2', name)
    s = re.sub(r'([a-z\d])([A-Z])', r'\1_\2', s)
    return s.lower()


def normalize_lexical_source(source: str) -> str:
    """词法层—源码级：统一换行符、去行尾空白、压缩多余空行。
    应在 ast.parse() / C# Roslyn 解析 **之前** 调用。
    """
    source = source.replace('\r\n', '\n').replace('\r', '\n')
    lines = [line.rstrip() for line in source.split('\n')]
    source = '\n'.join(lines)
    source = re.sub(r'\n{3,}', '\n\n', source)
    return source


def normalize_node_text(text: str) -> str:
    """词法层—节点文本级：驼峰→下划线（跳过保留字），去首尾空白。
    在将 Text 字段写入 uIR JSON 之前调用。
    """
    text = text.strip()
    # 只对纯字母数字的词做转换，不动运算符/括号/数字
    text = re.sub(
        r'\b([a-zA-Z][a-zA-Z0-9]*)\b',
        lambda m: camel_to_snake(m.group()),
        text,
    )
    return text


# ═══════════════════════════════════════════════════════════════════════════
# 第二层：语法标准化（Python AST 变换）
# ═══════════════════════════════════════════════════════════════════════════

class _SyntaxNormalizer(ast.NodeTransformer):
    """将 Python 特有语法糖展开为更通用的控制流结构。

    规则：
    1. 列表推导式 [expr for x in iter if cond] → 等价 for 循环（在函数/模块体内展开）
    2. SetComp / GeneratorExp 同理处理

    注意：展开发生在 visit_FunctionDef / visit_Module 内，仅替换语句级的推导式；
    用于表达式中间（如函数参数）的推导式保留原形（避免破坏语义）。
    """

    _counter = 0

    def _new_tmp(self) -> str:
        _SyntaxNormalizer._counter += 1
        return f'_norm_tmp_{_SyntaxNormalizer._counter}'

    # ──── 工具 ────

    def _expand_listcomp(self, node: ast.ListComp, tmp: str) -> list:
        """将 ListComp 展开为 [init_stmt, for_stmt]，收集结果到 tmp。"""
        lineno = getattr(node, 'lineno', 1)
        col    = getattr(node, 'col_offset', 0)

        init = ast.Assign(
            targets=[ast.Name(id=tmp, ctx=ast.Store())],
            value=ast.List(elts=[], ctx=ast.Load()),
            lineno=lineno, col_offset=col,
        )
        body_append = ast.Expr(
            value=ast.Call(
                func=ast.Attribute(
                    value=ast.Name(id=tmp, ctx=ast.Load()),
                    attr='append', ctx=ast.Load(),
                ),
                args=[node.elt], keywords=[],
            ),
            lineno=lineno, col_offset=col,
        )
        inner: ast.stmt = body_append
        for gen in reversed(node.generators):
            for cond in reversed(gen.ifs):
                inner = ast.If(
                    test=cond, body=[inner], orelse=[],
                    lineno=lineno, col_offset=col,
                )
            inner = ast.For(
                target=gen.target, iter=gen.iter,
                body=[inner], orelse=[],
                lineno=lineno, col_offset=col,
            )
        for n in [init, inner]:
            ast.fix_missing_locations(n)
        return [init, inner]

    def _expand_stmts_in_body(self, stmts: list) -> list:
        """遍历语句列表，将 Assign(target=Name, value=ListComp) 展开。"""
        new_stmts = []
        for stmt in stmts:
            # 仅对 `var = [... for ...]` 这类赋值安全展开
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
                and isinstance(stmt.value, ast.ListComp)
            ):
                tmp = stmt.targets[0].id   # 直接复用左侧变量名
                expanded = self._expand_listcomp(stmt.value, tmp)
                new_stmts.extend(expanded)
            else:
                new_stmts.append(stmt)
        return new_stmts

    # ──── 访问器 ────

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        self.generic_visit(node)
        node.body = self._expand_stmts_in_body(node.body)
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Module(self, node: ast.Module) -> ast.Module:
        self.generic_visit(node)
        node.body = self._expand_stmts_in_body(node.body)
        return node


def normalize_syntax_python(tree: ast.AST) -> ast.AST:
    """语法层：对 Python AST 展开语法糖。
    应在 ast.parse() 之后、pycsToJson 的 CFG 构建 **之前** 调用。
    """
    tree = _SyntaxNormalizer().visit(tree)
    ast.fix_missing_locations(tree)
    return tree


# ═══════════════════════════════════════════════════════════════════════════
# 第三层：语义标准化（uIR JSON category 统一映射）
# ═══════════════════════════════════════════════════════════════════════════

# Java 在 JavaToJson 中已生成 JSON；C# / Python 由 pycsToJson 生成。
# 将三语言各自的 category 字符串映射到统一的语义类别名，
# 与开题中"9 类语义单元"对应（变量声明、赋值、条件、循环、调用、跳转、返回等）。
CATEGORY_UNIFIED: dict[str, str] = {
    # ── Python (ast 模块 node.__class__.__name__) ──
    'Assign':               'Assignment',
    'AugAssign':            'Assignment',
    'AnnAssign':            'Assignment',
    'Return':               'Return',
    'If':                   'Condition',
    'For':                  'Loop',
    'While':                'Loop',
    'FunctionDef':          'FuncDef',
    'AsyncFunctionDef':     'FuncDef',
    'Expr':                 'Expression',
    'Break':                'Jump',
    'Continue':             'Jump',
    'Raise':                'Jump',
    'Try':                  'Exception',
    'With':                 'Context',
    'Import':               'Import',
    'ImportFrom':           'Import',
    'ClassDef':             'ClassDef',
    'Delete':               'Assignment',
    'Global':               'Declaration',
    'Nonlocal':             'Declaration',
    # ── C# (Roslyn SyntaxKind / 自定义 category) ──
    'LocalDeclarationStatement':    'Assignment',
    'ExpressionStatement':          'Expression',
    'ReturnStatement':              'Return',
    'IfStatement':                  'Condition',
    'ForStatement':                 'Loop',
    'ForEachStatement':             'Loop',
    'WhileStatement':               'Loop',
    'DoStatement':                  'Loop',
    'BreakStatement':               'Jump',
    'ContinueStatement':            'Jump',
    'ThrowStatement':               'Jump',
    'GotoStatement':                'Jump',
    'TryStatement':                 'Exception',
    'UsingStatement':               'Context',
    'MethodDeclaration':            'FuncDef',
    'InvocationExpression':         'FuncCall',
    'ObjectCreationExpression':     'FuncCall',
    'VariableDeclaration':          'Assignment',
    'SwitchStatement':              'Condition',
    # ── Java (JavaToJson / JDT 输出 category) ──
    # JavaToJson 输出的 category 字符串通常与 ASTNode type 名称类似：
    'VariableDeclarationStatement': 'Assignment',
    'Assignment':                   'Assignment',
    'ReturnStatement':              'Return',
    'IfStatement':                  'Condition',
    'ForStatement':                 'Loop',
    'EnhancedForStatement':         'Loop',
    'WhileStatement':               'Loop',
    'DoStatement':                  'Loop',
    'BreakStatement':               'Jump',
    'ContinueStatement':            'Jump',
    'ThrowStatement':               'Jump',
    'TryStatement':                 'Exception',
    'MethodInvocation':             'FuncCall',
    'MethodDeclaration':            'FuncDef',
    'SwitchStatement':              'Condition',
}

# 哪些统一 category 在 CFG 构图中视为"分支/循环"节点（不可合并）
STRUCTURAL_CATEGORIES = frozenset({'Condition', 'Loop', 'Exception', 'FuncDef'})


def normalize_uir_node(node: dict) -> dict:
    """语义层：递归规范化 uIR JSON 节点。
    · Category → 统一语义类别名
    · Text     → 词法层规范化（驼峰→下划线）
    在 generate_root() 写入 JSON 文件 **之前** 调用。
    """
    cat = node.get('Category', '')
    node['Category'] = CATEGORY_UNIFIED.get(cat, cat)

    text = node.get('Text', '')
    node['Text'] = normalize_node_text(text)

    for child in node.get('recursion', []):
        if isinstance(child, dict):
            normalize_uir_node(child)
    return node


def normalize_all_uir_json_files(root_dir: str) -> tuple:
    """遍历 root_dir 下 uIR JSON（*_J! / *_P! / *_CS!），原地语义规范化。返回 (成功数, 失败数)。"""
    import json as _json
    import os as _os

    ok = err = 0
    suffixes = ("_J!.json", "_P!.json", "_CS!.json")
    for r, _, files in _os.walk(root_dir):
        for f in files:
            if not f.endswith(".json"):
                continue
            if not f.endswith(suffixes):
                continue
            path = _os.path.join(r, f)
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fp:
                    raw = fp.read().strip()
                if not raw:
                    err += 1
                    continue
                data = _json.loads(raw)
                if not isinstance(data, dict):
                    err += 1
                    continue
                normalize_uir_node(data)
                with open(path, "w", encoding="utf-8", newline="\n") as fp:
                    fp.write(_json.dumps(data, ensure_ascii=False))
                ok += 1
            except Exception:
                err += 1
    return ok, err
