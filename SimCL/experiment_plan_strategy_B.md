# SimCL 跨版本对比实验方案（策略 B：端到端 + 双数据集副本）

## 1. 实验目的

在**完全相同的初始数据集**上，分别使用**当前工程**与**原版工程**各自跑通**整条管道**（源码 → uIR → uCFG → 跨语言相似度与阈值扫描），观察两套实现下的指标差异。策略 B 通过**物理隔离两份目录**，避免后一次运行覆盖前一次生成的 JSON/DOT，保证「每套代码 + 各自产物」一一对应。

---

## 2. 前置条件

| 项 | 说明 |
|----|------|
| 当前工程 | 例：`D:\simCL\SimCL` |
| 原版工程 | 例：`C:\Users\86136\Downloads\SimCL\SimCL`（解压后内层 SimCL 根目录） |
| 初始数据 | 一份完整 `finaldataset\similar`（仅作**拷贝源**，实验过程中不要直接在其上交替跑两版管道） |
| 运行环境 | 两仓分别验证：JDK、`JAVA_HOME`、Maven、`dotnet`（C#）、Python 与依赖（含 `pythonnet`、NetworkX、pygraphviz 等）一致或已记录在案 |

---

## 3. 目录与命名约定

在磁盘上准备**两个互不影响的副本**（路径可按机器调整）：

| 角色 | 建议路径 | 用途 |
|------|----------|------|
| 副本 A（当前版） | `D:\simCL\SimCL\finaldataset\similar_current` | 仅由**当前工程**的 `main.py` 全量写入/更新 |
| 副本 B（原版） | `C:\Users\86136\Downloads\SimCL\SimCL\finaldataset\similar_baseline` | 仅由**原版工程**的 `main.py`（或等价入口）全量写入/更新 |

**初始化步骤（一次性）：**

1. 将你认为「金标准」的 `similar` 文件夹**整目录复制**到 `similar_current` 与 `similar_baseline`（或使用 `robocopy` / 资源管理器复制），保证两份**初始树一致**。
2. 之后**禁止**在同一路径上交替跑两版管道；所有「当前版」指向 `similar_current`，所有「原版」指向 `similar_baseline`。

---

## 4. 实验流程总览

```
[相同初始内容]
     │
     ├─► similar_current  ──► 当前仓 main.py（全量）──► DOT/JSON ──► finalExperiment + 多阈值 ──► result_current.csv
     │
     └─► similar_baseline ──► 原版仓 main.py（全量）──► DOT/JSON ──► finalExperiment + 多阈值 ──► result_baseline.csv
```

---

## 4.5 自动化编排（推荐）

当前工程根目录提供 **`run_strategy_B_experiment.py`**：默认从 `finaldataset\similar` 用 **robocopy** 复制到 `similar_current`（当前仓下）与 `similar_baseline`（原版仓 `Downloads\SimCL\SimCL` 下），再依次执行：

1. 当前仓 `main.py --data <similar_current> --skip-experiment`  
2. 原版仓 `main.py --data <similar_baseline> --skip-experiment`  
3. 两边 `cross_version_threshold_study.py`（多阈值，输出 `result_current.csv` / `result_baseline.csv`）

```powershell
cd D:\simCL\SimCL
py -3 run_strategy_B_experiment.py --dry-run
py -3 run_strategy_B_experiment.py
```

- **`--only-threshold`**：副本与 DOT 已就绪时，只跑阈值扫描。  
- **`--skip-copy`**：已手动复制好两个副本时跳过 robocopy。  
- **`--baseline-root`**：原版路径非默认时传入。

---

## 5. 阶段一：当前工程 — 全量管道（副本 A）

在**当前仓库根目录**（含 `main.py`）执行：

```powershell
cd D:\simCL\SimCL
$env:SIMCL_PIPELINE_ROOT = "D:\simCL\SimCL\finaldataset\similar_current"
$env:SIMCL_DATA_ROOT    = "D:\simCL\SimCL\finaldataset\similar_current"
py -3 main.py
```

说明：

- `SIMCL_PIPELINE_ROOT`：`pycsToJson` 等扫描根目录（与 `main.py` 约定一致）。
- `SIMCL_DATA_ROOT`：`SimilarityDetection` 读数据根目录。
- 若原版 `main.py` 不支持 `SIMCL_PIPELINE_ROOT`，可在当前仓以本仓为准；**原版阶段请使用原版文档或为其设置等价变量**（例如仅 `SIMCL_DATA_ROOT` + 修改代码中写死路径）。

记录：开始/结束时间、控制台错误条数、`fileError.txt` / `errorPath.txt` 规模（如有）。

---

## 6. 阶段二：原版工程 — 全量管道（副本 B）

在**原版仓库**执行（路径替换为你的原版根目录）：

```powershell
cd C:\Users\86136\Downloads\SimCL\SimCL
$env:SIMCL_PIPELINE_ROOT = "C:\Users\86136\Downloads\SimCL\SimCL\finaldataset\similar_baseline"
$env:SIMCL_DATA_ROOT    = "C:\Users\86136\Downloads\SimCL\SimCL\finaldataset\similar_baseline"
py -3 main.py
```

若原版无 `main.py`，则按该仓既有顺序执行：JavaToJson → `pycsToJson` → `JsonToDot` → `finalExperiment`，且工作目录与数据根**始终**为 `similar_baseline`。

---

## 7. 阶段三：阈值扫描（分别对各自副本）

两仓应使用**同一阈值网格**，例如 `0–100` 步长 5（与相似度 0–100 量纲一致）。

### 7.1 当前工程（读副本 A）

```powershell
cd D:\simCL\SimCL
py -3 cross_version_threshold_study.py `
  --dataset "D:\simCL\SimCL\finaldataset\similar_current" `
  --result-csv "D:\simCL\SimCL\finaldataset\similar_current\result_current.csv" `
  --run-tag current `
  --thresholds "range:0:101:5"
```

### 7.2 原版工程（读副本 B）

若已同步本仓对 `finalExperiment.py` 的环境变量与 `cross_version_threshold_study.py`：

```powershell
cd C:\Users\86136\Downloads\SimCL\SimCL
py -3 cross_version_threshold_study.py `
  --dataset "C:\Users\86136\Downloads\SimCL\SimCL\finaldataset\similar_baseline" `
  --result-csv "C:\Users\86136\Downloads\SimCL\SimCL\finaldataset\similar_baseline\result_baseline.csv" `
  --run-tag baseline `
  --thresholds "range:0:101:5"
```

若原版未同步脚本，可手动设置 `SIMCL_DATA_ROOT`、`SIMCL_THRESHOLDS`、`SIMCL_RESULT_CSV`、`SIMCL_RUN_TAG` 后运行 `SimilarityDetection\finalExperiment.py`。

---

## 8. 产出与对比方式

| 文件 | 内容 |
|------|------|
| `similar_current\result_current.csv` | 当前版 + 副本 A 上各 `pair_label`、各阈值一行 |
| `similar_baseline\result_baseline.csv` | 原版 + 副本 B 上同上 |

CSV 中请关注列：**acc、precision、recall、F1、TP、FN、threshold、pair_label（java-csharp / python-csharp / java-python）、最后一列运行标签**。

**分析建议：**

- 按 `pair_label`、`threshold` 合并两表，绘制 precision–recall–F1–acc 随阈值变化曲线。
- **端到端含义**：差异来自「解析 / 规范化 / uCFG 构建 / 相似度与阈值」的叠加，需在报告中说明，而非单一模块。

---

## 9. 控制变量与报告必填项

为避免结论不可复现，建议在报告中固定并写明：

1. 两个副本的**初始拷贝时间**与**校验方式**（例如根目录文件数、总大小或校验和抽样）。
2. **Git 提交哈希**（当前仓 / 原版仓各一条）。
3. **JDK、Python、Maven、dotnet** 版本；`JAVA_HOME`；是否同一台机器顺序跑完两阶段。
4. **阈值字符串**（如 `range:0:101:5`）与 `finalExperiment.py` 中 `iteration_type`（默认 0）。
5. 两阶段管道各自的**失败统计**（无法生成 DOT 的 JSON 数量等），便于解释指标差距。

---

## 10. 检查清单（实验前）

- [ ] `similar_current` / `similar_baseline` 已从同一源复制且互不混用  
- [ ] 当前版只写 `similar_current`；原版只写 `similar_baseline`  
- [ ] 全量管道各跑完一遍后再做阈值扫描  
- [ ] 两版使用相同 `SIMCL_THRESHOLDS`（或相同逗号列表）  
- [ ] `result_current.csv` 与 `result_baseline.csv` 路径不重叠  

---

## 11. 风险说明

- 两份副本会**加倍占用磁盘**；若数据集极大，需预留空间。
- 若两版 `main.py` 或 Java/C# 工具链行为不一致，JSON/DOT **集合可能不同**，此时对比的是真实「版本差」，但需在报告中区分「数据有效子集不一致」带来的影响。
- 原版若缺少环境变量支持，需按第 7.2 节补丁或手工改阈值循环，否则无法与当前版在**同一阈值网格**对齐。

---

*文档版本：策略 B 端到端双副本：与仓库中 `cross_version_threshold_study.py` 及 `finalExperiment.py` 的环境变量约定配套使用。*
