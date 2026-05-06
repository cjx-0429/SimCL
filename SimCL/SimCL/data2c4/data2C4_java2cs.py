import copy
import os
import json

data_list = []
def walk_dir(path):
    task = 0
    data_path = os.path.join(path,'pair_test_java2cs.jsonl')
    if os.path.exists(data_path):
        os.remove(data_path)
    for root, dirs, files in os.walk(path):
        data_json = {}
        # print("root:",root)
        
        # print("Task:",task,len(task))
        # if len(task) == 0:
        #     continue
        temp_files = copy.deepcopy(files)
        for file in files:
            #每遍历完一个文件，就将他移除
            temp_files = [x for x in temp_files if x != file]
            # print("len temp:",len(temp_files))
            # print("file:",os.path.join(root,file))
            if file.endswith(".cs"):
                task += 1
                if len(temp_files) == 0:
                    continue
                for temp_file in temp_files:
                    data_json = {}
                    data_json["Task"] = task
                    if temp_file.endswith(".cs") :
                        continue
                    if temp_file.endswith(".java") and file.replace(".java","").replace(".cs","").replace("_","").lower() == temp_file.replace(".java","").replace(".cs","").replace("_","").lower():
                        source1_path = os.path.join(root,file)
                        source2_path = os.path.join(root,temp_file)
                        # print("path1:",source1_path)
                        # print("path2:",source2_path)
                        data_json["path1"] = source1_path
                        data_json["ID1"] = file
                        data_json["Category1"] = "csharp"
                        with open(source1_path,'r') as s1:
                            source1 = s1.read()
                            # print("source1",sour)
                        data_json["Code1"] = source1
                        with open(source2_path,'r') as s2:
                            source2 = s2.read()
                        data_json["path2"] = source2_path
                        data_json["ID2"] = temp_file
                        data_json["Category2"] = "java"
                        data_json["Code2"] = source2
                        # print("datajson:",data_json)
                        data_list.append(data_json)
            if file.endswith(".java"):
                task += 1
                if len(temp_files) == 0:
                    continue
                for temp_file in temp_files:
                    data_json = {}
                    data_json["Task"] = task
                    if temp_file.endswith(".java"):
                        continue
                    if temp_file.endswith(".cs") and file.replace(".java","").replace(".cs","").replace("_","").lower() == temp_file.replace(".java","").replace(".cs","").replace("_","").lower():
                        source1_path = os.path.join(root,file)
                        source2_path = os.path.join(root,temp_file)
                        data_json['path1'] = source1_path
                        data_json["ID1"] = file
                        data_json["Category1"] = "java"
                        with open(source1_path,'r') as s1:
                            source1 = s1.read()
                        data_json["Code1"] = source1
                        with open(source2_path,'r') as s2:
                            source2 = s2.read()
                        data_json['path2'] = source2_path
                        data_json["ID2"] = temp_file
                        data_json["Category2"] = "csharp"
                        data_json["Code2"] = source2
                        # print("datajson:",data_json)
                        data_list.append(data_json)
        
    
    print("jffhsfhsfhsfs:",len(data_list),data_path)
    with open(data_path, "a") as json_file:
        for data in data_list:
            # print("data:",data)
            json.dump(data, json_file)
            json_file.write('\n')
    # with open(data_path, "r") as json_file:
    #     print(json_file.read())



if __name__ == "__main__":
    path = "/media/zhang/sysu/CodeSimilarity/SimCL/finaldataset/no_similar/"
    walk_dir(path)
    print("转换成功！！！")