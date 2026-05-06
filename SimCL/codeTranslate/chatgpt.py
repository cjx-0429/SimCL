import ast
import os
import json
import time
from openai import OpenAI
import re


# -------------------------chatgpt config--------------------------------
client = OpenAI(
    base_url="https://api.xty.app/v1",
    api_key="sk-1I4LeeHCy41hCXky908739BdAbB94bF0A581464492518585"
)

g_count = 1
before_dict = {"model": "gpt-3.5-turbo", "tokensLength": 100}
g_temp_key = 'FCA60F8PCLOT1N5141'
# ------------------------------------------------------------------------


import threading  # 导入线程模块
import time       # 导入时间模块

# 自定义超时异常类
class TimeoutException(Exception):
    pass

# 计时器线程函数
def interrupt_main(event, timeout):
    time.sleep(timeout)  # 等待指定的超时时间
    event.set()          # 设置事件对象，通知主线程时间已到


def updateImage(time, tinydict, g_temp_key, question):
    return_str = ""
    tinydict_temp = json.loads(json.dumps(tinydict))
    input_str = question
    if input_str is None or input_str == "exit":
        sys.exit()
    # print("问问问：", input_str)

    if time == 1:
        tinydict2 = {"messages": [{"role": "user", "content": "nihao"}]}
        for feature in tinydict2["messages"]:
            feature["content"] = input_str
            tinydict.update(tinydict2)
    else:
        tinydict2 = {"role": "user", "content": "nihao"}
        tinydict2["content"] = input_str
        tinydict["messages"].append(tinydict2)
   # print(tinydict["messages"])
    time += 1
  #  openai.api_key = 'sk-B0ZmmR2vMUaKRhJ2E76aFe967d9e4bE5B0180f5444493d88'
    completion = client.chat.completions.create(
        model="gpt-3.5-turbo",
        messages=tinydict["messages"],
        max_tokens=2000,
        n=1,
        stop=None,
        temperature=0.5,
    )

    response_content = completion.choices[0].message.content
    return response_content, input_str, tinydict, time, g_temp_key

def get_summary_from_llama3(code_pair):
  java_code = code_pair["java"]
  other_code = code_pair["other"]
  languages_summary = {}
  client = OpenAI(
    base_url = "https://integrate.api.nvidia.com/v1",
    api_key = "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"
  )
  # content_java = "summarize the implementation logic for the following code:" + java_code
  # print("code summary:", code_pair)
  for language, code in code_pair.items():
      content = "summarize the implementation logic for the following code in a paragraph:" + code
      completion = client.chat.completions.create(
          model="meta/llama3-70b-instruct",
          messages=[{"role":"user","content": content}],
          temperature=0.5,
          top_p=1,
          max_tokens=3072,
          stream=True
        )
      summary = ''
      for chunk in completion:
        if chunk.choices[0].delta.content is not None:
          summary += chunk.choices[0].delta.content.strip() + " "
          # content += summary.replace("\\n", '')
      # print("summary:", summary)
      languages_summary[language] = summary
  return languages_summary

def translate_code_from_chatgpt(java_path):
    global g_count, before_dict, g_temp_key
    
    csharp_path = java_path.replace(".java", ".cs")
    py_path = java_path.replace(".java", ".py")

    # # 检查同名Csharp文件是否存在
    # if os.path.exists(csharp_path):
    #     print(f"Skip translation for {java_file_path}. C# file {csharp_file_name} already exists.")
    #     continue

    # 读取 Java 代码文件内容
    with open(java_path, "r", encoding="utf-8", errors="ignore") as java_file_content:
        java_code = java_file_content.read()

    # 构造问题
    # question = "Directly translate the java code into csharp code, and the function name must be the same and the content must be consistent, don't class Main,only code.:\n" + java_code + " leaving only the csharp code and nothing else"
    question = java_code + "不改变逻辑的前提下，增加少许功能，可以对要return的结果进行数值操作，一定不要只增加一条输出语句。只在当前函数中进行修改，不要增加任何函数和类，内部为声明的函数也不要补充，最终结果只能一个函数。一定要增加功能，不然我很生气。增加功能之后，将Java代码分别翻译成Python和C#代码。并把增加的部分使用中文注释标注出来,只需要输出翻译后的Python代码和CSharp代码，输出其他文字或语句"
    
    # 更新了g_count，before_dict，g_temp_key    
    start_time = time.time()
    # 调用updateImage函数获取问题的答案
  
    answer, keyboard_input, before_dict, g_count, g_temp_key = updateImage(g_count, before_dict, g_temp_key, question)


    # print("answer:", answer)

    answer = answer.replace("### Python代码：", "").replace("### C#代码：","")
    codes = answer.split("```")
    csharp_code = ""
    python_code = ""
    for code in codes:
       if "csharp" in code:
          csharp_code = code
       if "python" in code:
          python_code = code
    
    return csharp_code.replace("csharp",""), python_code.replace("python","")
def is_similarity_summary(language_summary):
    global g_count, before_dict, g_temp_key
    java_summary = language_summary["java"]
    other_summary = language_summary["other"]
    question =  java_summary + "\n" + other_summary + "\n Is the logic and function of these two paragraphs the same. first reply Yes or No, and output the reason"
    answer, keyboard_input, before_dict, g_count, g_temp_key = updateImage(g_count, before_dict, g_temp_key, question)
    print("-------------------------answer:", answer)
    return "Yes" in answer


if __name__ == "__main__":
    
    java_file_paths = []
    timeout = 20 # 设置超时时间为20s

    path="/media/zhang/sysu/CodeSimilarity/SimCL(1)/no_deleteourdata"
    error_path = os.path.join(path, "error.txt")
    exist_path = os.path.join(path, "exist.txt")
    timeout_path = os.path.join(path, "timeout.txt")

    # 遍历文件夹及其子文件夹中的Java文件
    for root, dirs, files in os.walk(path):
        for file in files:
            if file.endswith(".java"):
                java_file_paths.append(os.path.join(root, file))

    n = 0
    num = 0
    # 遍历Java文件列表
    for java_path in java_file_paths:
      python_path = java_path.replace(".java", ".py")
      csharp_path = java_path.replace(".java", ".cs")
      if os.path.exists(csharp_path):
          # print("1111111111111")
          num += 1
          continue
      n += 1
      if os.path.exists(csharp_path) or os.path.exists(python_path):
        with open(exist_path, mode='a', encoding="utf-8") as f:
                # 写入C#代码
                f.write(java_path + "\n")
                print("写入错误") 
      try:
        csharp_code, python_code = translate_code_from_chatgpt(java_path)
        with open(csharp_path, mode='w', encoding="utf-8") as f:
                # 写入C#代码
                f.write(csharp_code)

        with open(python_path, mode='w', encoding="utf-8") as f:
                # 写入C#代码
                f.write(python_code)

      except Exception as e:
        print(e)
        with open(error_path, mode='a', encoding="utf-8") as f:
                # 写入C#代码
                f.write(java_path + "\n")
                print("写入错误") 

      if n % 10 == 0:
            print("当前处理数量：", n)
    # #   if n == 10:
    #       break
    print("最终处理数量：", n)
    print("num: ",num)
     