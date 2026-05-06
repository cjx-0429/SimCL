import os
import time
import graphviz


def graph(dot_path):
    output_image = dot_path.replace(".dot", "")
    # 使用 Graphviz 将 .dot 文件转换为 .png 图片
    graph = graphviz.Source.from_file(dot_path, format='png')
    graph.render(output_image, format='png', cleanup=True)
def dot_to_graph(dir_path):
    num = 0
    error_path = os.path.join(dir_path, "errorDotToGraph.txt")
    for root, dirs, files in os.walk(dir_path):
        for file in files:
            if file.endswith(".dot"):
                dot_path = os.path.join(root, file)
                try:
                    graph(dot_path)
                    num += 1
                except:
                    with open(error_path, "a") as f:
                        f.write(dot_path)
                if num % 100 == 0:
                    print("当前处理数量:", num)
if __name__ == "__main__":
    start_time = time.time()
    dir_path = "/media/zhang/sysu/CodeSimilarity/Dataset/test/no_deleteourdata/"
    dot_to_graph(dir_path)
    end_time = time.time()
    print("time:", end_time - start_time)