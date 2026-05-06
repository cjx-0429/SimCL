#!/bin/bash

# 定义 Python 文件路径
python_file="/home/zhang/桌面/SimCL/codeTranslate/chatgpt.py"

# 定义运行时长（以秒为单位）
run_duration=1000  # 运行的时间（10秒）
# 定义暂停时长（以秒为单位）
pause_duration=5  # 暂停的时间（5秒）

Time=0
# 检查 Python 文件是否存在
if [ ! -f "$python_file" ]; then
  echo "错误: Python 文件 $python_file 不存在！请检查路径。"
  exit 1
fi

# 开始循环执行
while true; do
  # 启动 Python 文件并将其运行在后台
  echo "启动 Python 文件: $python_file"
  python3 "$python_file" &
  # 获取程序的进程 ID (PID)
  program_pid=$!
  echo "程序运行中，PID: $program_pid"

  # 等待指定运行时长
  sleep $run_duration

  # 直接终止程序
  echo "终止程序，PID: $program_pid"
  kill -9 $program_pid

  # 等待指定暂停时长
  echo "程序已终止，等待 $pause_duration 秒后重新启动..."
  sleep $
  let Time=Time+1
  # 输出结果
  echo "当前轮数: $Time"
done
