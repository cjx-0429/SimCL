import * as vscode from 'vscode';
import { EngineClient } from './engine-client/engineClient';
import { DecorationManager } from './highlight/decorationManager';
import { ResultsProvider } from './views/resultsProvider';
import {
  cmdAnalyzeSelected,
  cmdAnalyzeWorkspace,
  cmdCancelAnalysis,
  cmdClearHighlights,
  cmdExportReport,
  cmdShowDashboard,
  cmdRevealFragment,
} from './commands/analyzeFiles';

export function activate(context: vscode.ExtensionContext): void {
  // ─── 输出通道 ───────────────────────────────────────────────────────────
  const outputChannel = vscode.window.createOutputChannel('SimCL');
  context.subscriptions.push(outputChannel);

  // ─── 核心服务实例 ────────────────────────────────────────────────────────
  const client = new EngineClient(outputChannel);
  const decMgr = new DecorationManager(context);
  const treeProvider = new ResultsProvider();

  // 引擎意外退出时给出提示
  client.on('engineDied', () => {
    vscode.window.showWarningMessage(
      'SimCL: 分析引擎进程意外退出，下次分析时将自动重启。'
    );
  });

  // ─── TreeView ───────────────────────────────────────────────────────────
  const treeView = vscode.window.createTreeView('simclResults', {
    treeDataProvider: treeProvider,
    showCollapseAll: true,
  });
  context.subscriptions.push(treeView);

  // ─── Hover Provider ─────────────────────────────────────────────────────
  context.subscriptions.push(decMgr.registerHoverProvider());

  // ─── 命令注册 ────────────────────────────────────────────────────────────
  context.subscriptions.push(
    vscode.commands.registerCommand(
      'simcl.analyzeSelected',
      (uri?: vscode.Uri, uris?: vscode.Uri[]) => {
        // 资源管理器多选时 VS Code 传入 (firstUri, allUris)
        const targets = uris && uris.length > 0 ? uris : uri ? [uri] : [];
        return cmdAnalyzeSelected(client, decMgr, treeProvider, context, targets);
      }
    ),

    vscode.commands.registerCommand(
      'simcl.analyzeWorkspace',
      () => cmdAnalyzeWorkspace(client, decMgr, treeProvider, context)
    ),

    vscode.commands.registerCommand(
      'simcl.cancelAnalysis',
      () => cmdCancelAnalysis()
    ),

    vscode.commands.registerCommand(
      'simcl.clearHighlights',
      () => cmdClearHighlights(decMgr, treeProvider)
    ),

    vscode.commands.registerCommand(
      'simcl.exportReport',
      () => cmdExportReport(context)
    ),

    vscode.commands.registerCommand(
      'simcl.showDashboard',
      () => cmdShowDashboard(context)
    ),

    vscode.commands.registerCommand(
      'simcl.revealFragment',
      (leftArg?: { file: string; line: number }, rightArg?: { file: string; line: number }) =>
        cmdRevealFragment(leftArg, rightArg)
    ),
  );

  outputChannel.appendLine('SimCL 插件已激活。');
}

export async function deactivate(): Promise<void> {
  // 插件卸载时输出日志（引擎停止由 engineClient 的 exit 事件处理）
}
