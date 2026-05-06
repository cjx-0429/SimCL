# VS Code 插件集成方案（SimCL）

## 1. 目标与范围

### 1.1 业务目标
- 在 VS Code 中选择 Java、Python、C# 的单个或多个源码文件进行跨语言相似度分析。
- 输出多维度结果指标（如总相似度、结构相似度、语义相似度、可疑片段数等）。
- 在编辑器中高亮显示与其他语言文件相似的代码片段，并支持双向定位。

### 1.2 非目标（首版不做）
- 不做云端多租户账号体系。
- 不做在线协同评审。
- 不做超大规模分布式计算（单机批处理优先）。

---

## 2. 推荐方案与结论

采用 **“VS Code 插件壳 + 本地分析引擎（Sidecar）”** 架构。

### 2.1 方案定义
- **插件壳（TypeScript）**：负责命令入口、文件选择、任务进度、结果展示、高亮标注、跳转联动。
- **本地分析引擎（Python/Java，建议 Python）**：负责多语言解析、特征抽取、相似度计算、片段映射。
- **通信层（优先 stdio JSON-RPC）**：插件启动子进程并发送任务，接收进度与最终结果。

### 2.2 选择理由
- 跨语言分析计算量较大，独立进程更稳定，不阻塞 VS Code UI。
- 算法升级与插件 UI 解耦，后续维护成本更低。
- 易于扩展为 Cursor/JetBrains/CLI 的统一核心能力。

---

## 3. 总体架构

###+ 3.1 架构分层
- `vscode-simcl-extension/`
  - 命令与菜单：启动分析、取消分析、清空高亮、导出报告
  - 视图层：结果 TreeView + 详情 Webview
  - 编辑器集成：Decoration 高亮、CodeLens、Hover
  - 任务管理：进度、取消、错误提示、缓存命中
- `simcl-engine/`
  - 文件收集与预处理
  - 语言前端（Java/Python/C# 解析）
  - 特征计算（词法/结构/语义）
  - 相似度融合与片段对齐
  - JSON 结果输出
- `protocol/`
  - 请求/响应定义
  - 结果版本号与兼容策略

### 3.2 运行流程
1. 用户在资源管理器选择文件（或目录批量收集）。
2. 插件构造任务请求，启动或复用本地引擎进程。
3. 引擎返回阶段进度（扫描、解析、计算、对齐）。
4. 引擎返回最终结果 JSON。
5. 插件渲染结果指标，并在文件中高亮相似片段。
6. 用户点击任意片段，双向跳转到对应文件位置。

---

## 4. 插件功能设计（VS Code）

### 4.1 命令入口（Commands）
- `SimCL: Analyze Selected Files`
- `SimCL: Analyze Workspace (Filtered)`
- `SimCL: Cancel Current Analysis`
- `SimCL: Clear Highlights`
- `SimCL: Export Report (JSON/Markdown)`

### 4.2 用户交互
- 支持从 Explorer 多选文件触发。
- 支持输入过滤条件（扩展名、最大文件数、最大单文件大小）。
- 任务执行时显示进度条（`withProgress`）并可取消（`CancellationToken`）。

### 4.3 结果展示
- **TreeView**：按“文件对 -> 片段对”分层。
- **Webview**：显示总体指标、TopN 可疑文件对、分布图（后续可加）。
- **编辑器高亮**：
  - 当前文件中高亮所有已匹配片段。
  - Hover 展示对应文件路径、行区间、分数、匹配原因。
  - 点击 TreeView 节点执行双向定位。

### 4.4 配置项（settings.json）
- `simcl.enginePath`：本地引擎路径
- `simcl.maxFiles`：单次最大文件数
- `simcl.maxFileSizeKB`：单文件大小限制
- `simcl.threshold.overall`：总相似度阈值
- `simcl.threshold.fragment`：片段相似度阈值
- `simcl.cache.enabled`：是否开启缓存

---

## 5. 引擎设计（Sidecar）

### 5.1 技术建议
- 语言：Python（生态成熟，适合快速迭代算法）
- 解析库建议：
  - Java：`javalang` 或 tree-sitter-java
  - Python：`ast` / tree-sitter-python
  - C#：tree-sitter-c-sharp 或 Roslyn 外部桥接

### 5.2 核心处理流水线
1. 读取文件并标准化（编码、换行、注释策略可配置）。
2. 生成多视角特征：
   - Token 特征
   - AST/结构特征
   - 语义向量特征（可选）
3. 计算文件级相似度矩阵。
4. 对高分文件对执行片段级局部对齐，输出 range 映射。
5. 融合多个指标，给出解释性字段（why）。

### 5.3 性能策略
- 并行计算（进程池/线程池）。
- 文件级缓存（内容 hash -> 特征）。
- 分阶段返回结果（先总分，再片段细节）。

---

## 6. 通信协议（建议）

### 6.1 请求示例
```json
{
  "requestId": "uuid",
  "workspaceRoot": "D:/simCL",
  "files": [
    "src/A.java",
    "src/B.py",
    "src/C.cs"
  ],
  "options": {
    "overallThreshold": 0.65,
    "fragmentThreshold": 0.7,
    "maxFiles": 200
  }
}
```

### 6.2 响应示例（核心字段）
```json
{
  "requestId": "uuid",
  "summary": {
    "overallSimilarity": 0.74,
    "structuralScore": 0.69,
    "semanticScore": 0.78,
    "suspiciousPairs": 12
  },
  "pairs": [
    {
      "leftFile": "src/A.java",
      "rightFile": "src/B.py",
      "pairScore": 0.81,
      "fragments": [
        {
          "leftRange": {"startLine": 20, "startCol": 1, "endLine": 36, "endCol": 2},
          "rightRange": {"startLine": 15, "startCol": 1, "endLine": 29, "endCol": 2},
          "score": 0.84,
          "reason": "control-flow + API usage pattern"
        }
      ]
    }
  ],
  "engineVersion": "0.1.0"
}
```

### 6.3 版本兼容
- 协议中增加 `protocolVersion`，插件端兼容 `N` 与 `N-1`。
- 不兼容时给出明确错误和升级建议。

---

## 7. 实施计划（4 周）

### 第 1 周：插件基础与最小闭环
- 搭建 VS Code 插件脚手架。
- 完成命令入口、文件选择、任务进度、引擎进程拉起。
- 先用 mock 引擎返回固定结果，验证 UI 链路。

### 第 2 周：引擎首版与结果接入
- 完成 Java/Python/C# 文件解析与文件级相似度计算。
- 接入真实结果到 TreeView/Webview。
- 实现基础高亮与跳转联动。

### 第 3 周：片段级映射与性能优化
- 完成局部对齐与片段映射输出。
- 加入缓存与并行计算。
- 增加取消任务、异常恢复、日志诊断。

### 第 4 周：工程化与发布准备
- 补充测试（单元/集成/体验）。
- 完成设置项文档与示例工程。
- 打包 `.vsix`，完成试用与问题修复。

---

## 8. 风险与规避

- **跨语言解析稳定性风险**：优先使用成熟解析库，异常文件降级为 Token 模式。
- **大任务耗时风险**：分阶段返回、可取消、缓存命中与并行化。
- **高亮误报风险**：保留阈值配置与“匹配原因”解释字段，支持快速调参。
- **环境依赖风险**：插件启动时进行引擎自检（版本、依赖、可执行性）。

---

## 9. 首版验收标准（MVP）

- 可在 VS Code 中选择 1~200 个 Java/Python/C# 文件发起分析。
- 在 2 万行规模样本上可稳定输出总体指标与文件对分数。
- 可在编辑器高亮片段并支持双向定位跳转。
- 任务可取消、失败可提示、结果可导出。

---

## 10. 目录建议（示例）

```text
simCL/
  vscode-simcl-extension/
    src/
      extension.ts
      commands/
      views/
      highlight/
      engine-client/
    package.json
  simcl-engine/
    simcl_engine/
    main.py
    requirements.txt
  protocol/
    protocol.schema.json
  docs/
    VSCode插件集成方案.md
```

---

## 11. 下一步建议

- 先按本方案完成插件最小闭环（命令 + mock 数据 + 高亮）。
- 随后替换为真实引擎计算，逐步引入片段映射与性能优化。
- 在第一个可用版本后，再决定是否扩展到 Cursor/JetBrains 共用引擎。

