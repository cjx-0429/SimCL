import json
import os
import time
import traceback

node_list = []
class Node:
    def __init__(self, id, text, successors, category, lineno) -> None:
        self.id = id
        self.text = text
        self.successors = successors
        self.category = category
        self.lineno = lineno
        self.predecessors = []

def get_node(element):
    global node_list
    # print("element:",element)
    id = element["Id"]
    succNodes = element['SuccNodeId']
    text = element['Text']
    category = element["Category"]
    lineno = element["Lineno"]
    node = Node(id, text, succNodes, category, lineno)
    node_list.append(node)

def read_json(json_path):
    lines = []
    with open(json_path, "r") as file:
        for line in file:
            # print("json path:", json_path)
            data = json.loads(line)

            # print('line:',data)
            get_node(data)
            
            lines.append(data)
    return lines

def process_node(node):
    if len(node['recursion']) != 0:
        for sub_node in node['recursion']:
            if len(sub_node) != 0:
                get_node(sub_node)
                process_node(sub_node)

def get_node_pres():
    global node_list
    successors_dict = {}
    for node in node_list:
        successors_dict[node.id] = node.successors
    # 构建字典用来存储每个节点的前驱节点对象
    predecessor_objects = {}

    # 将后继节点转换为节点对象并保存到对应节点的successors属性中
    for node in node_list:
        successor_ids = successors_dict.get(node.id, [])
        node.successors = [next_node for next_node in node_list if next_node.id in successor_ids]

    # 将每个节点添加到其后继节点的前驱节点列表中
    for node in node_list:
        for successor in node.successors:
            successor.predecessors.append(node)

    # # 打印每个节点的前驱节点和后继节点
    # for node in node_list:
    #     predecessor_ids = [predecessor.id for predecessor in node.predecessors]
    #     successor_ids = [successor.id for successor in node.successors]
    #     print(f"节点 {node.id} 的前驱节点是 {predecessor_ids}, 后继节点是 {successor_ids}")
    #     if len(predecessor_ids) != 0 and len(successor_ids) != 0:
    #         print(f"节点 {node.id} 的前驱节点text是 {node.predecessors[0].text}, 后继节点是 {node.successors[0].text}")


def is_special_node(category):
    if "If" not in category and "While" not in category and "For" not in category and "Foreach" not in category:
        return False
    else:
        return True
def merge_nodes():
    remove_nodes = []
    global node_list
    node_list = list(set(node_list))
    for node in node_list:
        predecessors = node.predecessors
        successors = node.successors
        if "def " in node.text:
            remove_nodes.append(node)
            # print("node:::",node.successors,node.text)
            
            node.successors[0].predecessors.remove(node) 
            continue
        if "ROOT!" in node.text:
            remove_nodes.append(node)
            continue
        
        # # 前驱为0或者前驱为1,后继为1,并且后继的前驱也只能有一个
        # # if (len(predecessors) == 0 or len(predecessors) == 1) and len(successors) == 1 and len(successors[0].predecessors) == 1 and not is_special_node(successors[0].category) and not is_special_node(node.category):
        # if len(successors) == 1 and len(successors[0].predecessors) == 1 and not is_special_node(successors[0].category) and not is_special_node(node.category):
        #     # 删掉第一个def节点
        #
        #     node.successors[0].text = node.text + "\n" + node.successors[0].text
        #     # print("node:",node.text)
        #     if len(predecessors) == 0:
        #         node.successors[0].predecessors.remove(node)
        #     else:
        #         for i in range(len(predecessors)):
        #             node.predecessors[i].successors.append(node.successors[0]) #该节点的后继节点成了该节点前驱节点的后继
        #             node.predecessors[i].successors.remove(node)
        #         node.successors[0].predecessors.remove(node)  # 该节点不再是后继节点的前驱
        #         node.successors[0].predecessors = node.successors[0].predecessors + node.predecessors   # 将该节点的前驱成为了后继节点的前驱
        #     node.successors = list(set(node.successors))
        #     remove_nodes.append(node)
    node_list = [x for x in node_list if x not in remove_nodes]   

def write_dot(dot_path):
    global node_list
    with open(dot_path, "w") as file:
        file.write("digraph CFG{")
        for node in node_list:
            # print("node text:", node.text, "\nnode id:", node.id)
            node.successors = list(set(node.successors))
            successors_ids = [success_node.id for success_node in node.successors]
            id = node.id
            text = node.text.replace('"','\\"')
            # return_node_id = node.returnNode
            file.write("{} [label=\"{}\"]\n".format(id, text))
            if len(successors_ids) != 0:
                for succ_node_id in successors_ids:
                    # succ_id = succ_node
                    file.write("{} -> {};\n".format(id, succ_node_id))
            # if return_node_id != -1:
            #     file.write("{} -> {};\n".format(id, return_node_id))
        file.write("}")

def json_to_dot(dir_path):
    global node_list
    file_error_path = os.path.join(dir_path, "fileError.txt")
    # if os.path.exists(file_error_path):
    #     os.remove(file_error_path)
    for root, dirs, files in os.walk(dir_path):
        for file in files:
            if file.endswith(".json"):
                node_list = []
                json_path = os.path.join(root, file)
                dot_path = json_path.replace(".json", ".dot")
                try:
                    lines = read_json(json_path)
                    for line in lines:
                        # print("line:",line)
                        process_node(line)

                    get_node_pres()
                    new_nodes = []
                    for node in node_list:
                        for succ in node.successors:

                            if "For" in succ.category and ";" in succ.text:
                                text_list = succ.text.split(";")

                                if node.lineno < succ.lineno:
                                    if "=" not in text_list[0]:
                                        continue
                                    new_node_text = text_list[0].replace("for", "").replace("(", "")
                                    # succ.text = "if(" + text_list[1] + ")"
                                    new_node_id = hash(new_node_text + str(succ.lineno))
                                else:
                                    new_node_text = text_list[2].replace(")", "")
                                    new_node_id = hash(new_node_text + str(succ.lineno))
                                new_node_category = "Statement"
                                new_node_successors = [succ]
                                new_node_predecessors = []
                                new_node = Node(new_node_id, new_node_text, new_node_successors, new_node_category, -1)
                                node.successors.remove(succ)
                                node.successors.append(new_node)

                                new_node.predecessors.append(node)
                                succ.predecessors.append(new_node)
                                new_nodes.append(new_node)

                    node_list = node_list + new_nodes
                    for node in node_list:
                        if node.category == -1:
                            continue
                        if "For" in node.category and ";" in node.text:
                            text_list = node.text.split(";")
                            node.text = "if(" + text_list[1] + ")"

                    merge_nodes()
                except Exception as e:
                    with open(file_error_path, "a") as f:
                        f.write(json_path)
                        f.write("\n")
                    print(e)
                    traceback.print_exc()
                    print("error path:", json_path)


                write_dot(dot_path)

if __name__ == "__main__":
    
    dir_path = "/media/zhang/sysu/CodeSimilarity/Dataset/test/no_deleteourdata(nounify)/Translation/custemdataset/pattern-search/Boyer-Moore/2/t/"
    json_to_dot(dir_path)
# json_path = "/media/zhang/sysu/CodeSimilarity/First_dataset/test/Exprience/no_delete(ourdata)/Translation/Algorithms/affinecipher/AffineCipher/main.json"
# dot_path = "/media/zhang/sysu/CodeSimilarity/First_dataset/test/Exprience/no_delete(ourdata)/Translation/Algorithms/affinecipher/AffineCipher/decryptCipher!!!.dot"


