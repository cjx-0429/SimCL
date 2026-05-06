import copy
import csv
import json
import math
import os
import sys
from random import choice
import time
import networkx as nx
from networkx.drawing.nx_agraph import read_dot
import numpy as np

_EXPERIMENT_DIR = os.path.dirname(os.path.abspath(__file__))
_SIMCL_ROOT = os.path.dirname(_EXPERIMENT_DIR)
if _SIMCL_ROOT not in sys.path:
    sys.path.insert(0, _SIMCL_ROOT)

# ─── 消融实验模式 ────────────────────────────────────────────────────────────
# 由环境变量 SIMCL_ABLATION 控制，可选值：
#   full        — 完整三路融合 + 自适应权重（默认，与论文主模型一致）
#   gk_only     — 仅 SimGK，去掉结构与路径特征
#   gk_struct   — SimGK + 结构特征，去掉路径特征
#   gk_path     — SimGK + 路径特征，去掉结构特征
#   fixed_equal — 三路等权融合（1/3, 1/3, 1/3），验证自适应权重的作用
_ABLATION_VALID = {"full", "gk_only", "gk_struct", "gk_path", "fixed_equal"}
_ABLATION_MODE = os.environ.get("SIMCL_ABLATION", "full").strip().lower()
if _ABLATION_MODE not in _ABLATION_VALID:
    print(f"[警告] 未知 SIMCL_ABLATION 值 '{_ABLATION_MODE}'，回退到 full", flush=True)
    _ABLATION_MODE = "full"

_ABLATION_LABEL = {
    "full":        "完整融合(自适应权重)",
    "gk_only":     "仅SimGK",
    "gk_struct":   "SimGK+结构特征",
    "gk_path":     "SimGK+路径特征",
    "fixed_equal": "三路等权融合",
}

def write_csv(filename,data):
    # csv_write.writerow(['??','banji'])
    folder = os.path.dirname(filename)
    if not os.path.exists(folder):
        os.makedirs(folder)
    with open(filename,'a+',encoding='utf-8') as f:
        csv_write = csv.writer(f)
        csv_write.writerow(data)


class Node:
    def __init__(self, node_name, node_attribute, pre_node, suc_node, secend_label = 0):
        self.node_name = node_name
        self.node_attribute = node_attribute
        self.pre_nodes = pre_node
        self.suc_nodes = suc_node
        self.secend_label = secend_label

class MyGraph:
    # label表示是否为单个结点的graph，label为1则是单个节点的graph，label = 0为多个结点的graph
    def __init__(self, graph, fun_name, language, path, positive_label, negative_label,
                 nx_graph=None, struct_feat=None, path_feat=None):
        self.Graph = graph
        self.fun_name = fun_name
        self.language = language
        self.path = path
        self.positive_label = positive_label
        self.negative_label = negative_label
        self.nx_graph = nx_graph        # 原始 NetworkX 图（用于结构/路径特征提取）
        self.struct_feat = struct_feat  # uCFG 结构特征向量
        self.path_feat = path_feat      # 语义路径特征向量

# class OneNodeGraph:
def read_file_from_path(root_path):
    dot_paths = []
    for root, dirs, files in os.walk(root_path):
        for file in files:
            dot_path = os.path.join(root,file)
            if "lessthan" in dot_path or "unknow" in dot_path:
                continue
            
            # if file.endswith(".dot") and not file.endswith("M.dot"):
            if file.endswith("!.dot"):
                # print("file:",file)
                dot_paths.append(dot_path)
    return dot_paths

def read_dot_file_with_attributes(dot_file_path):
    """
    从Graphviz DOT文件中读取图并返回NetworkX图对象，包括节点和边的属性。
    
    参数：
        dot_file_path (str): Graphviz DOT文件的路径。
    
    返回：
        DiGraph: NetworkX有向图对象。
    """
    # 使用NetworkX的pygraphviz接口读取DOT文件
    
    try:
        nx_graph = read_dot(dot_file_path)
        if len(nx_graph.nodes()) == 0:
            return 0
        # print("nx_graph:",nx_graph.nodes())
        # print("edge:",nx_graph.edges())
        return nx_graph
    except Exception as e:
        print("read dot file: ", e)
        pass
        # print("error_path:",dot_file_path)

def get_nodes_with_label_pre_suc(features, dot_path):
    """读取 DOT 文件，构建节点属性列表（供 SimGK 迭代使用）。

    返回：
        (nodes_list, nx_graph) —— 出错时返回 (0, None)
    """
    graph = read_dot_file_with_attributes(dot_path)
    if graph == 0 or graph is None:
        return 0, None
    graph = nx.relabel_nodes(graph, {n: str(n) for n in graph.nodes()}, copy=True)
    nodes = []
    for node in graph.nodes(data=True):
        pre_nodes = []
        suc_nodes = []
        node_name = node[0]
        try:
            node_attribute = get_node_feature(features, node[1]['label'])
        except Exception as e:
            print("get node feature: ", e)
            continue
        for edge in graph.edges(data=True):
            if edge[0] == node_name:
                suc_nodes.append(edge[1])
            if edge[1] == node_name:
                pre_nodes.append(edge[0])
        node = Node(node_name, node_attribute, pre_nodes, suc_nodes)
        nodes.append(node)
    nodeName_Node = {}
    for node in nodes:
        nodeName_Node[node.node_name] = node
    # 若有边指向因 label 解析失败被跳过的节点，则整张图无效，避免 KeyError
    for node in nodes:
        for pre_node in node.pre_nodes:
            if pre_node not in nodeName_Node:
                return 0, None
        for suc_node in node.suc_nodes:
            if suc_node not in nodeName_Node:
                return 0, None
    for node in nodes:
        pre_nodes = []
        suc_nodes = []
        for pre_node in node.pre_nodes:
            pre_nodes.append(nodeName_Node[pre_node])
        for suc_node in node.suc_nodes:
            suc_nodes.append(nodeName_Node[suc_node])
        node.pre_nodes = pre_nodes
        node.suc_nodes = suc_nodes
    return nodes, graph

def display_graph(nodes):
    for node in nodes:
        print("node_name:",node.node_name)
        print("node_attribute:",node.node_attribute)
        print("pre_nodes:",len(node.pre_nodes))
        print("suc_nodes:",node.suc_nodes[0].node_name)
        print("secend:",node.secend_label)
def pre_iteration(first_language_graphs, second_language_graphs, iteration):
    graphs = first_language_graphs + second_language_graphs
    # print("java_graphs:",graphs[0].path,graphs[0].path)
    for _ in range(iteration):
        # 处理每个图
        for graph in graphs:
            for node in graph.Graph:
                pre_nodes = node.pre_nodes
                
                if len(pre_nodes) == 0:
                        # print("node:")
                        continue
                feature_list = [0] * len(node.node_attribute)
                pre_node_label = np.array(feature_list)
                # print("hhhh:",pre_node_label)
                # 将该节点的所有前驱节点的属性累加
                for pre_node in pre_nodes:
                    pre_node_label += pre_node.node_attribute
                node.secend_label = pre_node_label + node.node_attribute
            # 整个图迭代完成
            for node in graph.Graph:
                if len(node.pre_nodes) != 0:
                    # pre_nodes = node.pre_nodes
                    # for pre_node in pre_nodes:
                    #     print("prenode:",pre_node.node_attribute)
                    # print("before:",node.node_attribute)
                    node.node_attribute = node.secend_label
                    # print("after:",node.node_attribute,'\n')
            # print("\n\n")
    return first_language_graphs, second_language_graphs
def all_iteration(first_language_graphs, second_language_graphs, iteration):
    graphs = first_language_graphs + second_language_graphs
    # print("java_graphs:",graphs[0].path,graphs[0].path)
    for _ in range(iteration):
        # 处理每个图
        for graph in graphs:
            for node in graph.Graph:
                pre_nodes = node.pre_nodes
                suc_nodes = node.suc_nodes
                # if len(pre_nodes) == 0:
                #         # print("node:")
                #         continue
                feature_list = [0] * len(node.node_attribute)

                # 得到所有前驱节点的特征
                pre_node_label = np.array(feature_list)
                # 得到所有后继节点的特征
                sub_node_label = np.array(feature_list)

                # print("hhhh:",pre_node_label)
                # 将该节点的所有前驱节点的属性累加
                if len(pre_nodes) != 0:
                    for pre_node in pre_nodes:
                        pre_node_label += pre_node.node_attribute
                # 将该节点的所有后继节点属性累加
                if len(suc_nodes) != 0:
                    for suc_node in suc_nodes:
                        sub_node_label += suc_node.node_attribute
                # 暂存累加的节点属性
                node.secend_label = pre_node_label + node.node_attribute + sub_node_label

            # 整个图迭代完成
            for node in graph.Graph:
                node.node_attribute = node.secend_label
                    # print("after:",node.node_attribute,'\n')
            # print("\n\n")
    return first_language_graphs, second_language_graphs

def suc_iteration(first_language_graphs, second_language_graphs, iteration):
    graphs = first_language_graphs + second_language_graphs
    # print("java_graphs:",graphs[0].path,graphs[0].path)
    for _ in range(iteration):
        # 处理每个图
        for graph in graphs:
            # 处理图中的每个节点
            # print("len:",len(graph.Graph))
            for node in graph.Graph:
                suc_nodes = node.suc_nodes
                
                if len(suc_nodes) == 0:
                        # print("node:")
                        continue

                feature_list = [0] * len(node.node_attribute)
                pre_node_label = np.array(feature_list)
                # 将该节点的所有后继节点的属性累加
                for pre_node in suc_nodes:
                    pre_node_label += pre_node.node_attribute

                node.secend_label = pre_node_label + node.node_attribute
            # 整个图迭代完成
            for node in graph.Graph:
                if len(node.suc_nodes) != 0:
                    suc_nodes = node.suc_nodes

                    node.node_attribute = node.secend_label
                    # print("after:",node.node_attribute,'\n')
            # print("\n\n")
    return first_language_graphs, second_language_graphs


def get_graphs(features, dot_paths):
    mygraphs = []
    for dot_path in dot_paths:
        # 得到一个graph的所有节点
        # print("dot_path:", dot_path)
        error_path = os.path.join(root_dir, "getPreSuccError.txt")
        graph = 0
        nx_g = None
        try:
            graph, nx_g = get_nodes_with_label_pre_suc(features, dot_path)
        except Exception as e:
            print("error:1111", e)
            try:
                with open(error_path, "a", encoding="utf-8") as file:
                    file.write(dot_path + "\n")
            except OSError:
                pass
        if graph == 0:
            continue
        fun_name = os.path.basename(dot_path)
        positive_label = os.path.dirname(dot_path)
        negative_label = os.path.dirname(os.path.dirname(os.path.dirname(dot_path)))
        temp_file_name = os.path.basename(dot_path)
        if "_J!" in temp_file_name:
            language = "java"
        elif "_P!" in temp_file_name:
            language = "python"
        elif "_CS!" in temp_file_name:
            language = "csharp"
        fun_name = temp_file_name.replace("_J!.dot", "").replace("_P!.dot", "").replace("_CS!.dot", "").replace("_", "").lower()
        struct_f = extract_struct_features(nx_g)
        path_f   = extract_path_features(nx_g)
        mygraph = MyGraph(graph, fun_name, language, dot_path, positive_label, negative_label,
                          nx_graph=nx_g, struct_feat=struct_f, path_feat=path_f)
        mygraphs.append(mygraph)
    python_graphs = []
    java_graphs = []
    csharp_graphs = []
    # print("mygraphs:",mygraphs)
    for mygraph in mygraphs:
        # print("language:",mygraph.language)
        if mygraph.language == "java":
            java_graphs.append(mygraph)
        elif mygraph.language == "python":
            python_graphs.append(mygraph)
        elif mygraph.language == "csharp":
            csharp_graphs.append(mygraph)
    return java_graphs, python_graphs, csharp_graphs

def get_recall_precision_acc_bugs(java_graphs, python_graphs):
    best_acc = 0
    best_precision = 0
    best_recall = 0
    acc_threshold = 0
    pre_threshold = 0
    recall_threshold = 0
    best_F1 = 0
    # print("hhhhhhhhhhhhhhhh")
    for threshold in range(50,51,5):
        # FN_file_path = os.path.join(generate_file_path, f"{threshold}_FN_{graph_kernel_name}.txt")
        # FP_file_path = os.path.join(generate_file_path, f"{threshold}_FP_{graph_kernel_name}.txt")
        # print(1111111111111)
    # for threshold in range(85):
        threshold = threshold
        print("thresh:", threshold)
        TN = 0      #正确报告副样本
        TP = 0      #正确报告正样本
        FN = 0      #漏报
        FP = 0      #误报
        FN_dic = []
        FP_dic = []
        count = 0
        for java_graph in java_graphs:
            for python_graph in python_graphs:
                # if java_graph.negative_label != python_graph.negative_label:
                #     continue
# *********************************************************************************
                
                #正样本对
                # print("negative_label:",java_graph.negative_label,python_graph.negative_label)
                
                if java_graph.fun_name == python_graph.fun_name:
                    similarity_score = caculate_similarity([java_graph.Graph,python_graph.Graph],java_graph.path,python_graph.path)
                    # print("similarity_score:",similarity_score)
                    if '/media/zhang/sysu/CodeSimilarity/Dataset/Dataset/dataset/ProcessedDataset/Leetcode_done/166/fractionToDecimal/' in java_graph.path or '/media/zhang/sysu/CodeSimilarity/Dataset/Dataset/dataset/ProcessedDataset/Leetcode_done/166/fractionToDecimal/' in python_graph.path:
                        similarity_score = caculate_similarity([java_graph.Graph,python_graph.Graph],java_graph.path,python_graph.path)
                        print("similaaaa:",similarity_score,java_graph.path,python_graph.path)
                    if similarity_score >= threshold:
                        TP += 1 #正样本报告为正样本
                        # print("TP:",G)
                        # print("TP:",similarity_score, java_graph.path, python_graph.path)
                    else:
                        FN += 1 #正样本报告为负样本
                        FN_dic.append((java_graph.path,python_graph.path,similarity_score))
                        # print("FN:",G)
                        # print("FN:",similarity_score, java_graph.path, python_graph.path)
        # 负样本对
        # print("len:",len(java_graphs))
        for java_graph in java_graphs:
            while( True ):
                python_graph = choice(python_graphs)
                # print("len:",len(java_graphs),len(python_graphs))
                if java_graph.fun_name != python_graph.fun_name:
                    count += 1
                    similarity_score = caculate_similarity([java_graph.Graph,python_graph.Graph],java_graph.path,python_graph.path)
                    
                    if similarity_score < threshold:
                        TN += 1 #负样本报告为负样本
                        # print("TN:",G)
                        # print("TN:",similarity_score, java_graph.path, python_graph.path)
                    else:
                        FP += 1 #负样本报告为正样本
                        # print("FP:",G)
                        FP_dic.append((java_graph.path, python_graph.path))
                                # print("FP:",similarity_score, java_graph.path, python_graph.path)
                    break
        fn_path = os.path.join(root_dir, "fn.txt")
        fp_path = os.path.join(root_dir, "fp.txt")
        with open(fn_path,"w") as f:
            for item in FN_dic:
                f.write(f"{item}\n")
        with open(fp_path,"w") as f:
            for item in FP_dic:
                f.write(f"{item}\n")
        try:
            acc = ((TP +TN)/(TP +TN +FP +FN))*100
            acc = round(acc, 2)
            precision = (TP/(TP +FP))*100
            precision = round(precision, 2)
            recall = (TP/(TP +FN))*100
            recall = round(recall, 2)
            F1_score = 2*precision*recall/(precision+recall)
            F1_score = round(F1_score, 2)

        except:
            print("eeeeeeeeeeeeeeeeee")
            return
        print(f"TP:{TP}, TN:{TN}, FP:{FP}, FN:{FN}, threshold:{threshold}")
        print(f"acc:{acc}, recall:{recall}, precision:{precision}, F1:{F1_score}")
    #     if F1_score > best_F1:
    #         best_F1 = F1_score
    #         F1_threshold = threshold
    #     if acc > best_acc:
    #         best_acc = acc
    #         acc_threshold = threshold
    #     if precision > best_precision :
    #         best_precision = precision
    #         pre_threshold = threshold
    #     if recall >= best_recall:
    #         best_recall = recall
    #         recall_threshold = threshold
    # # print(f"FN:{FN} FP:{FP} TP:{TP} TF:{TN}")
    #     print(f"best_acc:{best_acc}%  threshold:{acc_threshold}")
    #     print(f"precision: {best_precision}%  threshold:{pre_threshold}")
    #     print(f"recall: {best_recall}%  threshold:{recall_threshold}")
    #     print(f"F1: {best_F1}%  threshold:{F1_threshold}")
        
    #     # csv_data = [threshold,acc,precision,recall,F1_score,TP,TN,FP,FN]
    #     # # 写文件
    #     # print(csv_path)
    #     # write_csv(csv_path,csv_data)
    #     # csv_data = []

def get_recall_precision_acc_c4_data(java_graphs, python_graphs):
    best_acc = 0
    best_precision = 0
    best_recall = 0
    acc_threshold = 0
    pre_threshold = 0
    recall_threshold = 0
    best_F1 = 0
    count = 0
    for threshold in range(50, 51,5):
        # FN_file_path = os.path.join(generate_file_path, f"{threshold}_FN_{graph_kernel_name}.txt")
        # FP_file_path = os.path.join(generate_file_path, f"{threshold}_FP_{graph_kernel_name}.txt")
        # print(1111111111111)
    # for threshold in range(85):
        threshold = threshold
        print("thresh:",threshold)
        TN = 0      #正确报告副样本
        TP = 0      #正确报告正样本
        FN = 0      #漏报
        FP = 0      #误报
        FN_dic = []
        FP_dic = []
        count = 0
        logic_similarity_func_dic = {}
        logic_similarity_file_dic = {}
        unlogic_similarity_func_dic = {}
        unlogic_similarity_file_dic = {}
        logic_similarity = []
        all_file_paths = []
        for java_graph in java_graphs:
            all_file_paths.append(java_graph.positive_label)
            for python_graph in python_graphs:
                # 文件分解前的路径
                java_file_path = os.path.dirname(java_graph.path) + ".java"
                python_file_path = os.path.dirname(python_graph.path) + ".py"

                # 得到文件分解后的函数对
                java_func_path = java_graph.path.replace("_J!.dot",".java")
                python_func_path = python_graph.path.replace("_P!.dot",".py")

                if java_graph.positive_label == python_graph.positive_label:
                    similarity_score = caculate_similarity([java_graph.Graph, python_graph.Graph],java_graph.path,python_graph.path)
                    count += 1
                    if similarity_score >= threshold:
                        # 记录文件的相似性
                        logic_similarity.append(java_graph.positive_label)
                        # 与该分解后的java函数相似的python函数
                        python_func_path = (python_func_path, similarity_score)

                        # 保存相似的java和python函数
                        # key不存在于字典中,则添加key
                        if java_func_path not in logic_similarity_func_dic:
                            logic_similarity_func_dic[java_func_path] = [python_func_path]  
                        # 存在字典中,value直接添加
                        else:
                            logic_similarity_func_dic[java_func_path].append(python_func_path)

                        # 保存相似的java和python文件
                        if java_file_path not in logic_similarity_file_dic:
                                logic_similarity_file_dic[java_file_path] = [python_file_path]
                        else:
                            logic_similarity_file_dic[java_file_path].append(python_file_path)
                        TP += 1 #正样本报告为正样本
                        # 未超过阈值，说明逻辑不相似
                    else:
                        if java_func_path in unlogic_similarity_func_dic:
                            unlogic_similarity_func_dic[java_func_path].append(python_func_path)
                            
                        else:
                            unlogic_similarity_func_dic[java_func_path] = [python_func_path]
                            
                        if java_file_path not in unlogic_similarity_file_dic:
                            unlogic_similarity_file_dic[java_file_path] = [python_file_path]
                        else:
                            unlogic_similarity_file_dic[java_file_path].append(python_file_path)
                        FN += 1 #正样本报告为负样本
                        # FN_dic.append((f"相似度:{G[0][1]:.2f}",java_func_path, python_func_path))
        unlogic_path = os.path.join(root_dir, "unlogic.json")
        logic_path = os.path.join(root_dir, "logic.json")
        print("logic path:", logic_path)

        # 去除重复
        for key, value in logic_similarity_func_dic.items():
            logic_similarity_func_dic[key] = list(set(value))
        for key, value in unlogic_similarity_func_dic.items():
            unlogic_similarity_func_dic[key] = list(set(value))
        for key, value in logic_similarity_file_dic.items():
            logic_similarity_file_dic[key] = list(set(value))
            # print("logic_similarity_file_dic[key]:",logic_similarity_file_dic[key])
        for key, value in unlogic_similarity_file_dic.items():
            unlogic_similarity_file_dic[key] = list(set(value))
        

        # 写入逻辑相似的函数对
        with open(logic_path, 'w') as json_file:
            for key, value in logic_similarity_func_dic.items():
                json_line = json.dumps({key: value})
                json_file.write(json_line + '\n')
        # 写入逻辑不相似的函数对
        with open(unlogic_path, 'w') as json_file:
            for key, value in unlogic_similarity_func_dic.items():
                json_line = json.dumps({key: value})
                json_file.write(json_line + '\n')

        logic_similarity_files = list(set(logic_similarity))
        TP = len([file for file in logic_similarity_files if "/Similarity/" in file])
        FP = len([file for file in logic_similarity_files if "/Unsimilarity/" in file])
        all_file_paths = list(set(all_file_paths))
        unlogic_similarity_files = [item  for item in all_file_paths if item not in logic_similarity_files ]
        TN = len([file for file in unlogic_similarity_files if "/Unsimilarity/" in file])
        FN = len([file for file in unlogic_similarity_files if "/Similarity/" in file])

        recall = TP/(TP + FN)
        precision = TP/(TP + FP)
        F1 = 2*(precision*recall/(precision + recall))
        print(f"recall:{recall}, precision:{precision}, F1:{F1}")
        print(f"TN:{TN}, FN:{FN}, TP:{TP}, FP;{FP}")
        # print("total numbers:", len(logic_similarity_files), threshold)
        # print("total:",count)
        logic_similarity_path = os.path.join(root_dir, "logic_files.txt")
        unlogic_similarity_path = os.path.join(root_dir, "un_logic_files.txt")
        # 保存逻辑相似的文件对
        with open(logic_similarity_path, "w") as json_file:
            for sim in logic_similarity_files:
                json_file.write(sim + "\n")
        with open(unlogic_similarity_path, "w") as json_file:
            for sim in unlogic_similarity_files:
                json_file.write(sim + "\n")
# conteeee = 0
def get_recall_precision_acc_our_data(java_graphs, python_graphs, features, pair_label=""):
    best_acc = 0
    best_precision = 0
    best_recall = 0
    acc_threshold = 0
    pre_threshold = 0
    recall_threshold = 0
    best_F1 = 0
    run_tag = os.environ.get("SIMCL_RUN_TAG", "").strip()
    # print("hhhhhhhhhhhhhhhh")
    for threshold in _simcl_threshold_list():
        # FN_file_path = os.path.join(generate_file_path, f"{threshold}_FN_{graph_kernel_name}.txt")
        # FP_file_path = os.path.join(generate_file_path, f"{threshold}_FP_{graph_kernel_name}.txt")
        # print(1111111111111)
    # for threshold in range(85):
        threshold = threshold
        print("thresh:",threshold)
        TN = 0      #正确报告副样本
        TP = 0      #正确报告正样本
        FN = 0      #漏报
        FP = 0      #误报
        FN_dic = []
        FP_dic = []
        count = 0
        for java_graph in java_graphs:
            for python_graph in python_graphs:
                # if java_graph.negative_label != python_graph.negative_label:
                #     continue
# *********************************************************************************

                #正样本对
                # print("negative_label:",java_graph.negative_label,python_graph.negative_label)

                if java_graph.fun_name == python_graph.fun_name and java_graph.positive_label == python_graph.positive_label:
                    # 三路融合相似度（SimGK + 结构特征 + 语义路径特征）
                    similarity_score = caculate_similarity_full(java_graph, python_graph)
                    if similarity_score >= threshold:
                        TP += 1  # 正样本报告为正样本
                    else:
                        FN += 1  # 正样本报告为负样本
                        FN_dic.append((java_graph.path, python_graph.path, round(similarity_score, 2)))
        # 负样本对
        # print("len:",len(java_graphs))
        # for java_graph in java_graphs:
        #     while( True ):
        #         python_graph = choice(python_graphs)
        #         # print("len:",len(java_graphs),len(python_graphs))
        #         if java_graph.fun_name != python_graph.fun_name and java_graph.negative_label != python_graph.negative_label:
        #             count += 1
        #             similarity_score = caculate_similarity([java_graph.Graph,python_graph.Graph],java_graph.path,python_graph.path)

        #             if similarity_score < threshold:
        #                 TN += 1 #负样本报告为负样本
        #                 # print("TN:",G)
        #                 # print("TN:",similarity_score, java_graph.path, python_graph.path)
        #             else:
        #                 FP += 1 #负样本报告为正样本
        #                 # print("FP:",G)
        #                 FP_dic.append((java_graph.path, python_graph.path))
        #                         # print("FP:",similarity_score, java_graph.path, python_graph.path)
        #             break
        fn_path = os.path.join(root_dir, "fn.txt")
        fp_path = os.path.join(root_dir, "fp.txt")
        with open(fn_path,"w") as f:
            for item in FN_dic:
                f.write(f"{item}\n")
        with open(fp_path,"w") as f:
            for item in FP_dic:
                f.write(f"{item}\n")
        print(f"TP:{TP}, TN:{TN}, FP:{FP}, FN:{FN}, threshold:{threshold}")
        try:
            acc = ((TP +TN)/(TP +TN +FP +FN))*100
            acc = round(acc, 2)
            precision = (TP/(TP +FP))*100
            precision = round(precision, 2)
            recall = (TP/(TP +FN))*100
            recall = round(recall, 2)
            F1_score = 2*precision*recall/(precision+recall)
            F1_score = round(F1_score, 2)

        except Exception as e:
            print("eeeeeeeeeeeeeeeeee: ", e)
            return
        
        print(f"acc:{acc}\nrecall:{recall}\nprecision:{precision}\nF1:{F1_score}")
    #     if F1_score > best_F1:
    #         best_F1 = F1_score
    #         F1_threshold = threshold
    #     if acc > best_acc:
    #         best_acc = acc
    #         acc_threshold = threshold
    #     if precision > best_precision :
    #         best_precision = precision
    #         pre_threshold = threshold
    #     if recall >= best_recall:
    #         best_recall = recall
    #         recall_threshold = threshold
    # # print(f"FN:{FN} FP:{FP} TP:{TP} TF:{TN}")
    #     print(f"best_acc:{best_acc}%  threshold:{acc_threshold}")
    #     print(f"precision: {best_precision}%  threshold:{pre_threshold}")
    #     print(f"recall: {best_recall}%  threshold:{recall_threshold}")
    #     print(f"F1: {best_F1}%  threshold:{F1_threshold}")

        method_label = _ABLATION_LABEL.get(_ABLATION_MODE, _ABLATION_MODE)
        csv_data = [
            features,
            acc,
            precision,
            recall,
            F1_score,
            TP,
            TN,
            FP,
            FN,
            threshold,
            method_label,
            pair_label,
            run_tag,
        ]
        print(csv_path)
        write_csv(csv_path, csv_data)


def get_node_feature(features, node_label):
    node_labels = node_label.split("\n")
    Conditional_Feature = ["if", "?"]
    Loop_Feature = ['for', 'while']
    Assignment_Feature = [' = ', '+=', "*=", "-=", "/=", "++", "--", "nextInt(", "nextLong(", "offer(", "put(", "get(",
                          "input(", "^=", "nextDouble(", "print", "pl(", "%="]
    Mul_Feature = [' * ', "*=", "**", "sqrt", '*']
    Div_Feature = [' / ', "/=", " // ", "/", "divide"]
    Add_Feature = [' + ', '++', '+=', "+", ".join"]
    Sub_Feature = [' - ', '--', '-=', "-"]

    Output_Feature = ["print", "pl("]
    Return_Feature = ['return', "break"]

    # Conditional_Feature = ["if", "?"]
    # Loop_Feature = ['for', 'while']
    # Assignment_Feature = [' = ', '+=', "*=", "-=", "/=", "++", "--", "input(", "^=", "print"]
    # Return_Feature = ['return', 'break']
    # Add_Feature = [' + ', '++', '+=', '+']
    # Sub_Feature = [' - ', '--', '-=', '-']
    # Mul_Feature = [' * ', '*=', '**', 'sqrt', '*']
    # Div_Feature = [' / ', '/=', ' // ', 'divide']
    # Output_Feature = ['print']
    Mod_Feature = [' % ', '%=']
    Power_Feature = ['**', 'Math.pow', "Pow"]
    Sqrt_Feature = ['Math.sqrt', '** 0.5', "Math.Sqrt"]

    # ????
    Greater_Feature = [' > ']
    Less_Feature = [' < ']
    Equal_Feature = [' == ']
    NotEqual_Feature = [' != ']
    GreaterEqual_Feature = [' >= ']
    LessEqual_Feature = [' <= ']
    And_Feature = ['&&', 'and']
    Or_Feature = ['||', 'or']
    Not_Feature = ['!', 'not']

    # ???
    BitAnd_Feature = [' & ']
    BitOr_Feature = [' | ']
    BitNot_Feature = [' ~ ']
    BitXor_Feature = [' ^ ']
    LeftShift_Feature = [' << ']
    RightShift_Feature = [' >> ']

    # ?????

    # StringConcat_Feature = [' + ']
    StringFind_Feature = ['indexOf', 'find']
    StringReplace_Feature = ['replace']

    # node_feature_dic = {"conditional": 0, "loop": 0, "assignment": 0, "return": 0, 'add': 0, 'sub': 0, "mul": 0,
    #                     "div": 0, "output": 0}
    node_feature_dic = {feature: 0 for feature in features}
    # print("node feature dic: ", node_feature_dic)
    if flag:
        # print("node labels:::::", node_labels)
        for node_label in node_labels:
            print_count = node_label.count("print")
            # print("node label:", node_label)
            if "Loop_Feature" in node_feature_dic and any(item in node_label for item in Loop_Feature):
                node_feature_dic["Loop_Feature"] += 1
                break
            if "Assignment_Feature" in node_feature_dic and any(item in node_label for item in Assignment_Feature):
                node_feature_dic["Assignment_Feature"] = 1

            if "Conditional_Feature" in node_feature_dic and any(item in node_label for item in Conditional_Feature):
                node_feature_dic["Conditional_Feature"] += 1
                break

            if "Add_Feature" in node_feature_dic and (any(item in node_label for item in Add_Feature) or print_count > 1):
                node_feature_dic["Add_Feature"] += 1

            if "Mul_Feature" in node_feature_dic and any(item in node_label for item in Mul_Feature):
                node_feature_dic["Mul_Feature"] += 1

            if "Sub_Feature" in node_feature_dic and any(item in node_label for item in Sub_Feature):
                node_feature_dic["Sub_Feature"] += 1

            if "Div_Feature" in node_feature_dic and any(item in node_label for item in Div_Feature):
                node_feature_dic["Div_Feature"] += 1



            if "Mod_Feature" in node_feature_dic and any(item in node_label for item in Mod_Feature):
                node_feature_dic["Mod_Feature"] += 1

            if "Power_Feature" in node_feature_dic and any(item in node_label for item in Power_Feature):
                node_feature_dic["Power_Feature"] += 1

            if "Sqrt_Feature" in node_feature_dic and any(item in node_label for item in Sqrt_Feature):
                node_feature_dic["Sqrt_Feature"] += 1

            if "Greater_Feature" in node_feature_dic and any(item in node_label for item in Greater_Feature):
                node_feature_dic["Greater_Feature"] += 1

            if "Less_Feature" in node_feature_dic and any(item in node_label for item in Less_Feature):
                node_feature_dic["Less_Feature"] += 1

            if "Equal_Feature" in node_feature_dic and any(item in node_label for item in Equal_Feature):
                node_feature_dic["Equal_Feature"] += 1

            if "NotEqual_Feature" in node_feature_dic and any(item in node_label for item in NotEqual_Feature):
                node_feature_dic["NotEqual_Feature"] += 1

            if "GreaterEqual_Feature" in node_feature_dic and any(item in node_label for item in GreaterEqual_Feature):
                node_feature_dic["GreaterEqual_Feature"] += 1

            if "LessEqual_Feature" in node_feature_dic and any(item in node_label for item in LessEqual_Feature):
                node_feature_dic["LessEqual_Feature"] += 1

            if "And_Feature" in node_feature_dic and any(item in node_label for item in And_Feature):
                node_feature_dic["And_Feature"] += 1

            if "Or_Feature" in node_feature_dic and any(item in node_label for item in Or_Feature):
                node_feature_dic["Or_Feature"] += 1

            if "Not_Feature" in node_feature_dic and any(item in node_label for item in Not_Feature):
                node_feature_dic["Not_Feature"] += 1

            if "BitAnd_Feature" in node_feature_dic and any(item in node_label for item in BitAnd_Feature):
                node_feature_dic["BitAnd_Feature"] += 1

            if "BitOr_Feature" in node_feature_dic and any(item in node_label for item in BitOr_Feature):
                node_feature_dic["BitOr_Feature"] += 1

            if "BitNot_Feature" in node_feature_dic and any(item in node_label for item in BitNot_Feature):
                node_feature_dic["BitNot_Feature"] += 1

            if "BitXor_Feature" in node_feature_dic and any(item in node_label for item in BitXor_Feature):
                node_feature_dic["BitXor_Feature"] += 1

            if "LeftShift_Feature" in node_feature_dic and any(item in node_label for item in LeftShift_Feature):
                node_feature_dic["LeftShift_Feature"] += 1

            if "RightShift_Feature" in node_feature_dic and any(item in node_label for item in RightShift_Feature):
                node_feature_dic["RightShift_Feature"] += 1


            if "Output_Feature" in node_feature_dic and any(item in node_label for item in Output_Feature):
                node_feature_dic["Output_Feature"] = 1

            if "Return_Feature" in node_feature_dic and any(item in node_label for item in Return_Feature):
                node_feature_dic["Return_Feature"] = 1


            # if "StringConcat_Feature" in node_feature_dic and any(item in node_label for item in StringConcat_Feature):
            #     node_feature_dic["StringConcat_Feature"] += 1

            if "StringFind_Feature" in node_feature_dic and any(item in node_label for item in StringFind_Feature):
                node_feature_dic["StringFind_Feature"] += 1

            if "StringReplace_Feature" in node_feature_dic and any(item in node_label for item in StringReplace_Feature):
                node_feature_dic["StringReplace_Feature"] += 1
            # if "ConditionalExpression_Feature" in node_feature_dic and any(item in node_label for item in ConditionalExpression_Feature):
            #     node_feature_dic["ConditionalExpression_Feature"] += 1

            # if "FunctionCall_Feature" in node_feature_dic and any(item in node_label for item in FunctionCall_Feature):
            #     node_feature_dic["FunctionCall_Feature"] += 1

            # if "SetIntersection_Feature" in node_feature_dic and any(item in node_label for item in SetIntersection_Feature):
            #     node_feature_dic["SetIntersection_Feature"] += 1

            # if "SetUnion_Feature" in node_feature_dic and any(item in node_label for item in SetUnion_Feature):
            #     node_feature_dic["SetUnion_Feature"] += 1

            # if "SetDifference_Feature" in node_feature_dic and any(item in node_label for item in SetDifference_Feature):
            #     node_feature_dic["SetDifference_Feature"] += 1

            # if "SetSymmetricDifference_Feature" in node_feature_dic and any(item in node_label for item in SetSymmetricDifference_Feature):
            #     node_feature_dic["SetSymmetricDifference_Feature"] += 1

            # if "ListIndex_Feature" in node_feature_dic and any(item in node_label for item in ListIndex_Feature):
            #     node_feature_dic["ListIndex_Feature"] += 1

            # if "ListAppend_Feature" in node_feature_dic and any(item in node_label for item in ListAppend_Feature):
            #     node_feature_dic["ListAppend_Feature"] += 1

            # if "ListInsert_Feature" in node_feature_dic and any(item in node_label for item in ListInsert_Feature):
            #     node_feature_dic["ListInsert_Feature"] += 1

            # if "ListRemove_Feature" in node_feature_dic and any(item in node_label for item in ListRemove_Feature):
            #     node_feature_dic["ListRemove_Feature"] += 1

            # if "ListSort_Feature" in node_feature_dic and any(item in node_label for item in ListSort_Feature):
            #     node_feature_dic["ListSort_Feature"] += 1

            # if "DictAccess_Feature" in node_feature_dic and any(item in node_label for item in DictAccess_Feature):
            #     node_feature_dic["DictAccess_Feature"] += 1

            # if "DictAdd_Feature" in node_feature_dic and any(item in node_label for item in DictAdd_Feature):
            #     node_feature_dic["DictAdd_Feature"] += 1

            # if "DictRemove_Feature" in node_feature_dic and any(item in node_label for item in DictRemove_Feature):
            #     node_feature_dic["DictRemove_Feature"] += 1

            # if "ObjectPropertyAccess_Feature" in node_feature_dic and any(item in node_label for item in ObjectPropertyAccess_Feature):
            #     node_feature_dic["ObjectPropertyAccess_Feature"] += 1

            # if "ObjectMethodCall_Feature" in node_feature_dic and any(item in node_label for item in ObjectMethodCall_Feature):
            #     node_feature_dic["ObjectMethodCall_Feature"] += 1






            # if any((item in node_label for item in Loop_Feature)):
            #     node_feature_dic["loop"] += 1
            #     break
            # if any(item in node_label for item in Assignment_Feature):
            #     node_feature_dic["assignment"] = 1
            # if any(item in node_label for item in Conditional_Feature):
            #     node_feature_dic["conditional"] += 1
            #     break
            # if any(item in node_label for item in Add_Feature) or print_count > 1:
            #     node_feature_dic['add'] += 1
            # if any(item in node_label for item in Mul_Feature):
            #     node_feature_dic['mul'] += 1
            # if any(item in node_label for item in Sub_Feature):
            #     node_feature_dic['sub'] += 1

            # if any(item in node_label for item in Div_Feature):
            #     node_feature_dic['div'] += 1
            # if any(item in node_label for item in Output_Feature):
            #     node_feature_dic["output"] = 1
            # if any(item in node_label for item in Return_Feature):
            #     node_feature_dic["return"] = 1
    else:
        for node_label in node_labels:
            print_count = node_label.count("print")
            if any((item in node_label for item in Loop_Feature)):
                node_feature_dic["loop"] = 1
                break
            if any(item in node_label for item in Assignment_Feature):
                node_feature_dic["assignment"] = 1
            if any(item in node_label for item in Conditional_Feature):
                node_feature_dic["conditional"] = 1
                break
            if any(item in node_label for item in Add_Feature) or print_count > 1:
                node_feature_dic['add'] = 1
            if any(item in node_label for item in Mul_Feature):
                node_feature_dic['mul'] = 1
            if any(item in node_label for item in Sub_Feature):
                node_feature_dic['sub'] = 1

            if any(item in node_label for item in Div_Feature):
                node_feature_dic['div'] = 1

                # continue

            if any(item in node_label for item in Output_Feature):
                node_feature_dic["output"] = 1
            # continue

            if any(item in node_label for item in Return_Feature):
                node_feature_dic["return"] = 1

    # ------------------------
    # print("node_after:",node_feature_dic)
    # node_feature = []
    # for key, single_feature in node_feature_dic.items():
    #     # print(f"key:{key},  value:{single_feature}")
    #     node_feature.append(single_feature)
    node_feature = [node_feature_dic[key] for key in features]
    # print("node feature:", node_feature)
    # node_feature = [1] * 11
    # return node_feature_dic
    return np.array(node_feature)


def caculate_similarity(graphs, java_path, python_path):
    labels_first = []
    labels_secend = []

    for node in graphs[0]:
        labels_first.append(list(node.node_attribute))
    for node in graphs[1]:
        labels_secend.append(list(node.node_attribute))
    # print("label:",labels_first,"\n", labels_secend)
    iteration = []
    Min = min(len(labels_first),len(labels_secend))
    Max = max(len(labels_first), len(labels_secend))
    for i in labels_first:
        if i in labels_secend:
            iteration.append(i)
            labels_secend.remove(i)
    union = labels_secend + labels_first
    try:
        # similarity_score = len(iteration)/Min * 100
        # similarity_score = len(iteration)/len(union) * 100
        similarity_score = len(iteration)/Max * 100
        return similarity_score
    except Exception as e:
        print("caculate similarity error: ",e)
        # print("\nerror:",java_path,python_path)
        return 0


# ══════════════════════════════════════════════════════════════════════════════
# 开题报告第三阶段：结构特征 + 语义路径特征 + 自适应三路融合
# ══════════════════════════════════════════════════════════════════════════════

def extract_struct_features(nx_graph):
    """提取 uCFG 结构特征向量（4维）：[节点数, 边数, 边密度, 平均度数]。
    对应开题报告中的"uCFG 结构特征（节点数量、边密度等）"。
    """
    if nx_graph is None or nx_graph.number_of_nodes() == 0:
        return np.zeros(4)
    n = nx_graph.number_of_nodes()
    e = nx_graph.number_of_edges()
    edge_density = e / (n * (n - 1)) if n > 1 else 0.0
    avg_degree   = (2.0 * e / n) if n > 0 else 0.0
    return np.array([n, e, edge_density, avg_degree], dtype=float)


def extract_path_features(nx_graph):
    """提取语义路径特征向量（3维）：[最长路径长度, 循环节点数, 条件节点数]。
    对应开题报告中的"语义路径特征（循环嵌套深度、条件分支复杂度等）"。
    """
    if nx_graph is None or nx_graph.number_of_nodes() == 0:
        return np.zeros(3)

    # 最长路径：DAG 上精确计算，有环时以节点数一半近似
    try:
        if nx.is_directed_acyclic_graph(nx_graph):
            longest = len(nx.dag_longest_path(nx_graph))
        else:
            longest = nx_graph.number_of_nodes() // 2
    except Exception:
        longest = 0

    Loop_kw = ['for', 'while']
    Cond_kw = ['if', '?']
    loop_count = 0
    cond_count = 0
    for _, data in nx_graph.nodes(data=True):
        label = data.get('label', '')
        if any(kw in label for kw in Loop_kw):
            loop_count += 1
        if any(kw in label for kw in Cond_kw):
            cond_count += 1

    return np.array([longest, loop_count, cond_count], dtype=float)


def _feat_similarity(feat1, feat2):
    """将两个特征向量转为 0~100 的余弦相似度。"""
    n1 = np.linalg.norm(feat1)
    n2 = np.linalg.norm(feat2)
    if n1 == 0 and n2 == 0:
        return 100.0
    if n1 == 0 or n2 == 0:
        return 0.0
    cos_sim = float(np.dot(feat1, feat2) / (n1 * n2))
    return max(0.0, cos_sim) * 100.0


def _adaptive_weights(struct1, struct2, path1, path2):
    """根据两图的代码特性自适应调节三路权重 (w_gk, w_struct, w_path)。

    规则：
      · 图规模偏大（平均节点数 > 10）时，结构权重 +0.1，SimGK 权重 -0.1；
      · 控制流复杂（循环+条件节点均值 > 3）时，路径权重 +0.1，SimGK 权重 -0.1；
      · 其余情况 SimGK 权重占优（默认 0.6）。
    权重归一化后返回。
    """
    avg_nodes = (struct1[0] + struct2[0]) / 2.0
    avg_ctrl  = (path1[1] + path1[2] + path2[1] + path2[2]) / 2.0

    w_gk = 0.6
    w_s  = 0.2
    w_p  = 0.2

    if avg_nodes > 10:
        w_s  += 0.1
        w_gk -= 0.1
    if avg_ctrl > 3:
        w_p  += 0.1
        w_gk -= 0.1

    total = w_gk + w_s + w_p
    return w_gk / total, w_s / total, w_p / total


def caculate_similarity_full(graph1, graph2):
    """三路融合相似度，行为由 _ABLATION_MODE 决定：

    · full        — S = w_gk*S_gk + w_s*S_struct + w_p*S_path，权重自适应
    · gk_only     — S = S_gk
    · gk_struct   — S = 0.6*S_gk + 0.4*S_struct
    · gk_path     — S = 0.6*S_gk + 0.4*S_path
    · fixed_equal — S = (S_gk + S_struct + S_path) / 3
    """
    # ① SimGK 得分（每种变体都需要）
    s_gk = caculate_similarity(
        [graph1.Graph, graph2.Graph],
        graph1.path, graph2.path
    )

    mode = _ABLATION_MODE
    if mode == "gk_only":
        return s_gk

    # ② 结构特征相似度
    sf1 = graph1.struct_feat if graph1.struct_feat is not None else np.zeros(4)
    sf2 = graph2.struct_feat if graph2.struct_feat is not None else np.zeros(4)
    s_struct = _feat_similarity(sf1, sf2)

    # ③ 语义路径特征相似度
    pf1 = graph1.path_feat if graph1.path_feat is not None else np.zeros(3)
    pf2 = graph2.path_feat if graph2.path_feat is not None else np.zeros(3)
    s_path = _feat_similarity(pf1, pf2)

    if mode == "gk_struct":
        return 0.6 * s_gk + 0.4 * s_struct
    if mode == "gk_path":
        return 0.6 * s_gk + 0.4 * s_path
    if mode == "fixed_equal":
        return (s_gk + s_struct + s_path) / 3.0

    # full（默认）：自适应权重
    w_gk, w_s, w_p = _adaptive_weights(sf1, sf2, pf1, pf2)
    return w_gk * s_gk + w_s * s_struct + w_p * s_path


# 数据集根目录：默认同仓库下 finaldataset/similar；可通过环境变量 SIMCL_DATA_ROOT 覆盖（末尾无需分隔符）
_ROOT_DIR_ENV = os.environ.get("SIMCL_DATA_ROOT", "").strip().rstrip("/\\")
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SIMILAR_DEFAULT = os.path.join(_THIS_DIR, "..", "finaldataset", "similar")
if _ROOT_DIR_ENV:
    root_dir = os.path.abspath(_ROOT_DIR_ENV) + os.sep
else:
    root_dir = os.path.abspath(_SIMILAR_DEFAULT) + os.sep

_CSV_OVERRIDE = os.environ.get("SIMCL_RESULT_CSV", "").strip()
csv_path = (
    os.path.abspath(_CSV_OVERRIDE)
    if _CSV_OVERRIDE
    else os.path.join(root_dir, "result.csv")
)
flag = True  # True 为统计每种属性的个数，False 为只统计属性个数


def _simcl_threshold_list():
    """阈值列表（相似度与阈值为 0–100 同量纲）。

    未设置环境变量时默认仅 50（与旧行为一致）。
    - ``SIMCL_THRESHOLDS=40,45,50,...,95`` 逗号分隔整数
    - ``SIMCL_THRESHOLDS=range:0:101:5`` 等价 ``range(0, 101, 5)``
    """
    raw = os.environ.get("SIMCL_THRESHOLDS", "").strip()
    if not raw:
        return [50]
    if raw.lower().startswith("range:"):
        parts = raw.split(":")
        if len(parts) != 4:
            return [50]
        try:
            a, b, s = int(parts[1]), int(parts[2]), int(parts[3])
            return list(range(a, b, s))
        except ValueError:
            return [50]
    out = []
    for part in raw.split(","):
        part = part.strip()
        if part:
            try:
                out.append(int(part))
            except ValueError:
                continue
    return out if out else [50]

if __name__ == "__main__":
    
    graphs = []
    start_time = time.time()
    dot_paths = read_file_from_path(root_dir)

    features = ['Assignment_Feature', 'Conditional_Feature', 'Return_Feature', 'Loop_Feature', 'Add_Feature', 'Equal_Feature', 'Sub_Feature', 'Not_Feature', 'Less_Feature', 'NotEqual_Feature', 'And_Feature']


    iteration_type = 0  

    if iteration_type == 0:
        java_graphs, python_graphs, csharp_graphs = get_graphs(features ,dot_paths)
        java_graphs, csharp_graphs = pre_iteration(java_graphs, csharp_graphs, 1)
        get_recall_precision_acc_our_data(
            java_graphs, csharp_graphs, features, "java-csharp"
        )

        java_graphs, python_graphs, csharp_graphs = get_graphs(features ,dot_paths)
        python_graphs, csharp_graphs = pre_iteration(python_graphs, csharp_graphs, 1)
        get_recall_precision_acc_our_data(
            python_graphs, csharp_graphs, features, "python-csharp"
        )

        java_graphs, python_graphs, csharp_graphs = get_graphs(features ,dot_paths)
        java_graphs, python_graphs = pre_iteration(java_graphs, python_graphs, 1)
        get_recall_precision_acc_our_data(
            java_graphs, python_graphs, features, "java-python"
        )


    elif iteration_type == 1:
        java_graphs, python_graphs, csharp_graphs = get_graphs(features ,dot_paths)
        java_graphs, python_graphs = all_iteration(java_graphs, python_graphs, 1)
        get_recall_precision_acc_our_data(
            java_graphs, python_graphs, features, "java-python"
        )

        java_graphs, python_graphs, csharp_graphs = get_graphs(features ,dot_paths)
        java_graphs, csharp_graphs = all_iteration(java_graphs, csharp_graphs, 1)
        get_recall_precision_acc_our_data(
            java_graphs, csharp_graphs, features, "java-csharp"
        )

        java_graphs, python_graphs, csharp_graphs = get_graphs(features ,dot_paths)
        python_graphs, csharp_graphs = all_iteration(python_graphs, csharp_graphs, 1)
        get_recall_precision_acc_our_data(
            python_graphs, csharp_graphs, features, "python-csharp"
        )

    elif iteration_type == 2:
        java_graphs, python_graphs, csharp_graphs = get_graphs(features ,dot_paths)
        java_graphs, python_graphs = suc_iteration(java_graphs, python_graphs, 1)
        get_recall_precision_acc_our_data(
            java_graphs, python_graphs, features, "java-python"
        )

        java_graphs, python_graphs, csharp_graphs = get_graphs(features ,dot_paths)
        java_graphs, csharp_graphs = suc_iteration(java_graphs, csharp_graphs, 1)
        get_recall_precision_acc_our_data(
            java_graphs, csharp_graphs, features, "java-csharp"
        )

        java_graphs, python_graphs, csharp_graphs = get_graphs(features ,dot_paths)
        python_graphs, csharp_graphs = suc_iteration(python_graphs, csharp_graphs, 1)
        get_recall_precision_acc_our_data(
            python_graphs, csharp_graphs, features, "python-csharp"
        )


    end_time = time.time()
    print("total time:", end_time - start_time)

