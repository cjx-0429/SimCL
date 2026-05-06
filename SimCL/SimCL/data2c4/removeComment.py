import os
import re
def remove_csharp_comments(file_path):
    with open(file_path, "r", encoding="utf-8", errors="ignore") as file:
        content = file.read()
    
    # 去掉//形式的注释
    content = re.sub(r'\/\/.*', '', content)
    
    # 去掉/* */形式的注释
    content = re.sub(r'\/\*.*?\*\/', '', content, flags=re.DOTALL)
    
    with open(file_path, "w") as file:
        file.write(content)

def remove_python_comments(file_path):
    with open(file_path, "r", encoding="utf-8", errors="ignore") as file:
        content = file.read()
    
    # 去掉#形式的注释
    content = re.sub(r'#.*', '', content)
    
    with open(file_path, "w") as file:
        # print("hhhhhhhhhhhhh")
        file.write(content)

def remove_java_comments(file_path):
    with open(file_path, "r", encoding="utf-8", errors="ignore") as file:
        content = file.read()
    
    # 去掉//形式的注释
    content = re.sub(r'\/\/.*', '', content)
    
    # 去掉/* */形式的注释
    content = re.sub(r'\/\*.*?\*\/', '', content, flags=re.DOTALL)
    
    with open(file_path, "w") as file:
        file.write(content)

def remove_comments(dir_path):
    for root, dirs, files in os.walk(dir_path):
        for file in files:
            file_path = os.path.join(root, file)
            if file_path.endswith(".java"):
                remove_java_comments(file_path)
            elif file_path.endswith(".py"):
                remove_python_comments(file_path)
            elif file_path.endswith(".cs"):
                remove_csharp_comments(file_path)

if __name__ == "__main__":
    dir_path = "/media/zhang/sysu/CodeSimilarity/Dataset/test/data2c4/"
    remove_comments(dir_path)