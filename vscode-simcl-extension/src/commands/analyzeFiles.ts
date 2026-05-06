import * as vscode from 'vscode';
import * as path from 'path';
import * as fs from 'fs';
import { randomUUID } from 'crypto';
import { EngineClient } from '../engine-client/engineClient';
import { DecorationManager } from '../highlight/decorationManager';
import { ResultsProvider } from '../views/resultsProvider';
import { DashboardPanel } from '../views/webviewPanel';
import { AnalyzeResult, AnalyzeOptions } from '../types';

const SUPPORTED_EXTS = new Set(['.java', '.py', '.cs']);

/** 取消令牌源（全局，保证同时只有一个任务） */
let _currentCts: vscode.CancellationTokenSource | null = null;
let _lastResult: AnalyzeResult | null = null;

// ─── 辅助：收集文件 ──────────────────────────────────────────────────────────

function _collectFiles(uris: vscode.Uri[], maxSizeKB: number): string[] {
  const result: string[] = [];
  for (const uri of uris) {
    _walkUri(uri.fsPath, maxSizeKB, result);
  }
  return [...new Set(result)];
}

function _walkUri(p: string, maxSizeKB: number, out: string[]): void {
  try {
    const stat = fs.statSync(p);
    if (stat.isDirectory()) {
      for (const child of fs.readdirSync(p)) {
        _walkUri(path.join(p, child), maxSizeKB, out);
      }
    } else if (stat.isFile()) {
      const ext = path.extname(p).toLowerCase();
      if (SUPPORTED_EXTS.has(ext) && stat.size <= maxSizeKB * 1024) {
        out.push(p);
      }
    }
  } catch (_) { /* 跳过无法访问的文件 */ }
}

// ─── 辅助：工作区根目录 ──────────────────────────────────────────────────────

function _workspaceRoot(): string {
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath ?? '';
}

// ─── 辅助：读取配置 ───────────────────────────────────────────────────────────

function _getOptions(): AnalyzeOptions & { maxFileSizeKB: number } {
  const cfg = vscode.workspace.getConfiguration('simcl');
  return {
    overallThreshold: cfg.get<number>('threshold.overall') ?? 0.5,
    fragmentThreshold: cfg.get<number>('threshold.fragment') ?? 0.6,
    maxFiles: cfg.get<number>('maxFiles') ?? 200,
    maxFileSizeKB: cfg.get<number>('maxFileSizeKB') ?? 512,
  };
}

// ─── 命令：分析选中文件 ───────────────────────────────────────────────────────

export async function cmdAnalyzeSelected(
  client: EngineClient,
  decMgr: DecorationManager,
  treeProvider: ResultsProvider,
  ctx: vscode.ExtensionContext,
  uris?: vscode.Uri[],
): Promise<void> {
  let targetUris: vscode.Uri[] = [];

  if (uris && uris.length > 0) {
    targetUris = uris;
  } else {
    // 如果没有从资源管理器传入，弹出文件选择框
    const picked = await vscode.window.showOpenDialog({
      canSelectMany: true,
      canSelectFiles: true,
      canSelectFolders: true,
      filters: {
        'Java / Python / C#': ['java', 'py', 'cs'],
        'All Files': ['*'],
      },
      title: '选择要分析的文件或目录（支持 Java、Python、C#）',
    });
    if (!picked || picked.length === 0) {
      return;
    }
    targetUris = picked;
  }

  const opts = _getOptions();
  const files = _collectFiles(targetUris, opts.maxFileSizeKB);

  if (files.length < 2) {
    vscode.window.showWarningMessage(
      'SimCL: 至少需要选择 2 个 Java/Python/C# 文件才能进行相似度分析。'
    );
    return;
  }

  if (files.length > opts.maxFiles) {
    const ok = await vscode.window.showWarningMessage(
      `SimCL: 检测到 ${files.length} 个文件，超过限制 ${opts.maxFiles}，将只分析前 ${opts.maxFiles} 个。继续？`,
      '继续',
      '取消',
    );
    if (ok !== '继续') {
      return;
    }
  }

  await _runAnalysis(files, opts, client, decMgr, treeProvider, ctx);
}

// ─── 命令：分析整个工作区 ─────────────────────────────────────────────────────

export async function cmdAnalyzeWorkspace(
  client: EngineClient,
  decMgr: DecorationManager,
  treeProvider: ResultsProvider,
  ctx: vscode.ExtensionContext,
): Promise<void> {
  const root = _workspaceRoot();
  if (!root) {
    vscode.window.showErrorMessage('SimCL: 未打开工作区。');
    return;
  }

  const opts = _getOptions();
  const files = _collectFiles([vscode.Uri.file(root)], opts.maxFileSizeKB);

  if (files.length < 2) {
    vscode.window.showWarningMessage(
      'SimCL: 工作区中未找到足够的 Java/Python/C# 文件（至少需要 2 个）。'
    );
    return;
  }

  await _runAnalysis(files, opts, client, decMgr, treeProvider, ctx);
}

// ─── 命令：取消分析 ───────────────────────────────────────────────────────────

export function cmdCancelAnalysis(): void {
  if (_currentCts) {
    _currentCts.cancel();
    _currentCts = null;
    vscode.window.showInformationMessage('SimCL: 分析已取消。');
  } else {
    vscode.window.showInformationMessage('SimCL: 当前没有正在运行的分析任务。');
  }
}

// ─── 命令：清除高亮 ───────────────────────────────────────────────────────────

export function cmdClearHighlights(
  decMgr: DecorationManager,
  treeProvider: ResultsProvider,
): void {
  decMgr.clearAll();
  treeProvider.clearResult();
  _lastResult = null;
  vscode.window.showInformationMessage('SimCL: 已清除所有高亮。');
}

// ─── 命令：导出报告 ───────────────────────────────────────────────────────────

export async function cmdExportReport(ctx: vscode.ExtensionContext): Promise<void> {
  if (!_lastResult) {
    vscode.window.showWarningMessage('SimCL: 暂无可导出的分析结果，请先运行分析。');
    return;
  }
  const root = _workspaceRoot();
  const panel = DashboardPanel.createOrShow(ctx, root);
  panel.setResult(_lastResult);
}

// ─── 命令：显示 Dashboard ─────────────────────────────────────────────────────

export function cmdShowDashboard(
  ctx: vscode.ExtensionContext,
): void {
  if (!_lastResult) {
    vscode.window.showWarningMessage('SimCL: 暂无分析结果，请先运行分析。');
    return;
  }
  const root = _workspaceRoot();
  const panel = DashboardPanel.createOrShow(ctx, root);
  panel.setResult(_lastResult);
}

// ─── 命令：跳转至片段 ────────────────────────────────────────────────────────

export async function cmdRevealFragment(
  leftArg?: { file: string; line: number },
  rightArg?: { file: string; line: number },
): Promise<void> {
  if (!leftArg) {
    return;
  }
  const doc = await vscode.workspace.openTextDocument(leftArg.file);
  await vscode.window.showTextDocument(doc, {
    selection: new vscode.Range(
      new vscode.Position(leftArg.line, 0),
      new vscode.Position(leftArg.line, 0)
    ),
    viewColumn: vscode.ViewColumn.Active,
  });

  // 如果提供右侧文件，在分屏中同步打开
  if (rightArg) {
    const docR = await vscode.workspace.openTextDocument(rightArg.file);
    await vscode.window.showTextDocument(docR, {
      selection: new vscode.Range(
        new vscode.Position(rightArg.line, 0),
        new vscode.Position(rightArg.line, 0)
      ),
      viewColumn: vscode.ViewColumn.Beside,
      preserveFocus: true,
    });
  }
}

// ─── 核心执行 ─────────────────────────────────────────────────────────────────

async function _runAnalysis(
  files: string[],
  opts: ReturnType<typeof _getOptions>,
  client: EngineClient,
  decMgr: DecorationManager,
  treeProvider: ResultsProvider,
  ctx: vscode.ExtensionContext,
): Promise<void> {
  // 若有正在运行的任务则先取消
  if (_currentCts) {
    _currentCts.cancel();
  }
  _currentCts = new vscode.CancellationTokenSource();
  const token = _currentCts.token;

  const requestId = randomUUID();
  const workspaceRoot = _workspaceRoot();

  // 清理旧高亮
  decMgr.clearAll();
  treeProvider.clearResult();

  let result: AnalyzeResult | undefined;
  try {
    result = await vscode.window.withProgress(
      {
        location: vscode.ProgressLocation.Notification,
        title: `SimCL 分析 ${files.length} 个文件`,
        cancellable: true,
      },
      async (progress, progressToken) => {
        // 合并外部取消令牌
        progressToken.onCancellationRequested(() => _currentCts?.cancel());

        try {
          await client.start();
        } catch (e: any) {
          throw new Error(`引擎启动失败: ${e.message}`);
        }

        return client.analyze(
          requestId,
          files,
          opts,
          workspaceRoot,
          progress,
          token,
        );
      }
    );
  } catch (e: any) {
    if (e.message !== '已取消') {
      vscode.window.showErrorMessage(`SimCL 分析失败: ${e.message}`);
    }
    return;
  } finally {
    _currentCts = null;
  }

  if (!result) {
    return;
  }

  _lastResult = result;

  // 更新 TreeView
  treeProvider.setResult(result, workspaceRoot);

  // 应用高亮
  decMgr.applyResult(result);

  // 打开所有相关文件（最多 4 个）
  const involvedFiles = new Set<string>();
  for (const pair of result.pairs.slice(0, 4)) {
    involvedFiles.add(pair.leftFile);
    involvedFiles.add(pair.rightFile);
  }
  for (const fp of involvedFiles) {
    try {
      const doc = await vscode.workspace.openTextDocument(fp);
      await vscode.window.showTextDocument(doc, { preserveFocus: true, preview: false });
    } catch (_) { /* 文件可能已关闭或不可访问 */ }
  }

  const s = result.summary;
  const pct = Math.round(s.overallSimilarity * 100);
  const elapsed = s.elapsedMs > 1000
    ? `${(s.elapsedMs / 1000).toFixed(1)}s`
    : `${s.elapsedMs}ms`;

  const action = await vscode.window.showInformationMessage(
    `SimCL: 分析完成。总体相似度 ${pct}%，可疑文件对 ${s.suspiciousPairs}，耗时 ${elapsed}。`,
    '查看报告',
    '关闭',
  );

  if (action === '查看报告') {
    const panel = DashboardPanel.createOrShow(ctx, workspaceRoot);
    panel.setResult(result);
  }
}
