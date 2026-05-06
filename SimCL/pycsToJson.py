import ast
import json
import os
import time
from nis import match
import clr
import sys
from JsonToDot import json_to_dot
import JsonToDot_nounify
import dotToGraph

sys.path.append("/home/zhang/桌面/CS/bin/Debug/netstandard2.0/")

clr.AddReference("GetCSharp")

from GetCSharp.Main import Program


# from javalang import parse


class ASTbuilder(ast.NodeVisitor):
    def __init__(self, separate=False):
        super().__init__()
        self.succ_loop_block_stack = []
        self.curr_loop_guard_stack = []
        self.current_block = None
        self.separate_node_blocks = separate

    def build_from_file(self, filepath):
        with open(filepath, 'r') as src_file:
            src = src_file.read()
            return self.build_from_src(src)

    def build_from_src(self, src):
        tree = ast.parse(src, mode='exec')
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
    with open(json_path, "w") as file:
        json_data = json.dumps(result)
        file.write(json_data)


def pycs_to_json(dir_path):
    error_path = os.path.join(dir_path, "errorPath.txt")
    count = 0
    with open(error_path, "w") as f:
        for root, dirs, files in os.walk(dir_path):
            for file in files:
                time1 = time.time()
                file_path = os.path.join(root, file)
                print("hhhhh", file_path)
                try:
                    count += 1
                    if file.endswith(".py"):
                        tree = ASTbuilder().build_from_file(file_path)
                        # print(ast.dump(tree, indent=4))
                        generate_root(tree, file_path)
                    if file.endswith(".cs"):
                        print(333332)
                        tree = Program.GetRoot(file_path)
                        print(2222)
                        generate_root(tree, file_path)
                        print(11)
                    time2 = time.time()
                except Exception as e:
                    # print("file_path:", file_path)
                    f.write(file_path + "\n")
                    # print(e)
                
            # if count % 100 == 0:
            #     print("当前数量：", count)
            # print(count)
if __name__ == "__main__":
    # process_csharp()
    # dir_path = "/media/zhang/sysu/test/1/"
    dir_path = "/home/zhang/桌面/SimCL/Test/"
    start_time_1 = time.time()

    pycs_to_json(dir_path)  # 将python代码和c#转换成json表示

    start_time_2 = time.time()
    json_to_dot(dir_path)  # 将所有json文件转换成dot文件（包括java的json）
    # JsonToDot_nounify.json_to_dot(dir_path)
    start_time_3 = time.time()
    # dotToGraph.dot_to_graph(dir_path)  # 将所有的dot转换成png文件

    # end_time = time.time()
    print("timeeeeee:", start_time_3 - start_time_1)