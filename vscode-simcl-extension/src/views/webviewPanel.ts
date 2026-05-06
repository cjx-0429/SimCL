import * as vscode from 'vscode';
import * as path from 'path';
import { AnalyzeResult } from '../types';

export class DashboardPanel {
  private static _instance: DashboardPanel | undefined;
  private readonly _panel: vscode.WebviewPanel;
  private _result: AnalyzeResult | null = null;

  private constructor(
    private readonly _ctx: vscode.ExtensionContext,
    private _workspaceRoot: string
  ) {
    this._panel = vscode.window.createWebviewPanel(
      'simclDashboard',
      'SimCL 相似度报告',
      vscode.ViewColumn.Beside,
      {
        enableScripts: true,
        retainContextWhenHidden: true,
        localResourceRoots: [
          vscode.Uri.file(path.join(_ctx.extensionPath, 'resources')),
        ],
      }
    );
    this._panel.onDidDispose(() => {
      DashboardPanel._instance = undefined;
    });

    this._panel.webview.onDidReceiveMessage((msg) => {
      if (msg.command === 'revealFile') {
        vscode.workspace
          .openTextDocument(msg.file)
          .then((doc) => vscode.window.showTextDocument(doc, {
            selection: new vscode.Range(
              new vscode.Position(msg.line, 0),
              new vscode.Position(msg.line, 0)
            ),
          }));
      } else if (msg.command === 'exportJson') {
        this._exportJson();
      } else if (msg.command === 'exportMarkdown') {
        this._exportMarkdown();
      }
    });
  }

  static createOrShow(
    ctx: vscode.ExtensionContext,
    workspaceRoot: string
  ): DashboardPanel {
    if (DashboardPanel._instance) {
      DashboardPanel._instance._panel.reveal(vscode.ViewColumn.Beside);
      return DashboardPanel._instance;
    }
    const inst = new DashboardPanel(ctx, workspaceRoot);
    DashboardPanel._instance = inst;
    return inst;
  }

  setResult(result: AnalyzeResult): void {
    this._result = result;
    this._panel.webview.html = this._buildHtml(result);
  }

  // ─── 导出 ────────────────────────────────────────────────────────────────

  private async _exportJson(): Promise<void> {
    if (!this._result) {
      return;
    }
    const uri = await vscode.window.showSaveDialog({
      defaultUri: vscode.Uri.file(
        path.join(this._workspaceRoot, 'simcl-report.json')
      ),
      filters: { JSON: ['json'] },
    });
    if (!uri) {
      return;
    }
    const buf = Buffer.from(
      JSON.stringify(this._result, null, 2),
      'utf-8'
    );
    await vscode.workspace.fs.writeFile(uri, buf);
    vscode.window.showInformationMessage(`SimCL: 已导出 JSON → ${uri.fsPath}`);
  }

  private async _exportMarkdown(): Promise<void> {
    if (!this._result) {
      return;
    }
    const uri = await vscode.window.showSaveDialog({
      defaultUri: vscode.Uri.file(
        path.join(this._workspaceRoot, 'simcl-report.md')
      ),
      filters: { Markdown: ['md'] },
    });
    if (!uri) {
      return;
    }
    const md = this._buildMarkdown(this._result);
    await vscode.workspace.fs.writeFile(uri, Buffer.from(md, 'utf-8'));
    vscode.window.showInformationMessage(`SimCL: 已导出 Markdown → ${uri.fsPath}`);
  }

  private _buildMarkdown(result: AnalyzeResult): string {
    const s = result.summary;
    const pct = Math.round(s.overallSimilarity * 100);
    const lines: string[] = [
      '# SimCL 相似度分析报告',
      '',
      `**生成时间**: ${new Date().toLocaleString()}  `,
      `**引擎版本**: ${result.engineVersion}  `,
      '',
      '## 摘要',
      '',
      `| 指标 | 数值 |`,
      `|------|------|`,
      `| 总体相似度 | ${pct}% |`,
      `| 可疑文件对 | ${s.suspiciousPairs} |`,
      `| 总文件对数 | ${s.totalPairs} |`,
      `| 分析文件数 | ${s.analyzedFiles} |`,
      `| 耗时 | ${s.elapsedMs}ms |`,
      '',
      '## 高相似度文件对',
      '',
    ];

    for (const pair of result.pairs) {
      const pairPct = Math.round(pair.pairScore * 100);
      const left = path.relative(this._workspaceRoot, pair.leftFile);
      const right = path.relative(this._workspaceRoot, pair.rightFile);
      lines.push(`### ${left} ↔ ${right} (${pairPct}%)`);
      lines.push('');
      if (pair.fragments.length) {
        lines.push('| 左文件行 | 右文件行 | 分数 | 原因 |');
        lines.push('|----------|----------|------|------|');
        for (const f of pair.fragments) {
          lines.push(
            `| ${f.leftRange.startLine + 1}~${f.leftRange.endLine + 1}` +
            ` | ${f.rightRange.startLine + 1}~${f.rightRange.endLine + 1}` +
            ` | ${Math.round(f.score * 100)}%` +
            ` | ${f.reason} |`
          );
        }
        lines.push('');
      }
    }
    return lines.join('\n');
  }

  // ─── HTML ────────────────────────────────────────────────────────────────

  private _buildHtml(result: AnalyzeResult): string {
    const s = result.summary;
    const pct = Math.round(s.overallSimilarity * 100);
    const pairsJson = JSON.stringify(
      result.pairs.map((p) => ({
        left: path.relative(this._workspaceRoot, p.leftFile),
        leftFull: p.leftFile,
        right: path.relative(this._workspaceRoot, p.rightFile),
        rightFull: p.rightFile,
        score: Math.round(p.pairScore * 100),
        fragments: p.fragments.length,
      }))
    );

    return /* html */`<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SimCL 报告</title>
<style>
  :root { --accent: #e06c75; --ok: #98c379; --warn: #e5c07b; --bg: var(--vscode-editor-background); --fg: var(--vscode-editor-foreground); --border: var(--vscode-panel-border); --card: var(--vscode-sideBar-background); }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: var(--vscode-font-family); font-size: var(--vscode-font-size); color: var(--fg); background: var(--bg); padding: 16px; }
  h1 { font-size: 1.4em; margin-bottom: 12px; }
  h2 { font-size: 1.1em; margin: 16px 0 8px; border-bottom: 1px solid var(--border); padding-bottom: 4px; }
  .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 12px; margin-bottom: 16px; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 6px; padding: 12px 16px; }
  .card .value { font-size: 2em; font-weight: bold; color: var(--accent); }
  .card .label { font-size: 0.82em; opacity: 0.7; margin-top: 4px; }
  .actions { display: flex; gap: 8px; margin-bottom: 16px; }
  button { background: var(--vscode-button-background); color: var(--vscode-button-foreground); border: none; border-radius: 4px; padding: 6px 14px; cursor: pointer; font-size: 0.9em; }
  button:hover { background: var(--vscode-button-hoverBackground); }
  table { width: 100%; border-collapse: collapse; font-size: 0.9em; }
  th { background: var(--card); text-align: left; padding: 8px 10px; border-bottom: 2px solid var(--border); }
  td { padding: 7px 10px; border-bottom: 1px solid var(--border); vertical-align: middle; }
  tr:hover td { background: var(--vscode-list-hoverBackground); }
  .score { font-weight: bold; }
  .score.high { color: var(--accent); }
  .score.mid { color: var(--warn); }
  .score.low { color: var(--ok); }
  .link { color: var(--vscode-textLink-foreground); cursor: pointer; text-decoration: underline; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 220px; display: inline-block; }
  .badge { display: inline-block; border-radius: 10px; padding: 1px 8px; font-size: 0.78em; background: var(--card); margin-left: 4px; }
</style>
</head>
<body>
<h1>SimCL 相似度报告</h1>

<div class="cards">
  <div class="card"><div class="value">${pct}%</div><div class="label">总体相似度</div></div>
  <div class="card"><div class="value">${s.suspiciousPairs}</div><div class="label">可疑文件对</div></div>
  <div class="card"><div class="value">${s.analyzedFiles}</div><div class="label">分析文件数</div></div>
  <div class="card"><div class="value">${s.elapsedMs > 1000 ? (s.elapsedMs / 1000).toFixed(1) + 's' : s.elapsedMs + 'ms'}</div><div class="label">耗时</div></div>
</div>

<div class="actions">
  <button onclick="exportJSON()">导出 JSON</button>
  <button onclick="exportMd()">导出 Markdown</button>
</div>

<h2>高相似度文件对</h2>
<table>
  <thead><tr><th>左文件</th><th>右文件</th><th>相似度</th><th>片段数</th></tr></thead>
  <tbody id="tbody"></tbody>
</table>

<script>
const vscode = acquireVsCodeApi();
const pairs = ${pairsJson};

const tbody = document.getElementById('tbody');
pairs.forEach(p => {
  const tr = document.createElement('tr');
  const cls = p.score >= 80 ? 'high' : p.score >= 60 ? 'mid' : 'low';
  tr.innerHTML = \`
    <td><span class="link" onclick="reveal('\${esc(p.leftFull)}',0)">\${esc(p.left)}</span></td>
    <td><span class="link" onclick="reveal('\${esc(p.rightFull)}',0)">\${esc(p.right)}</span></td>
    <td><span class="score \${cls}">\${p.score}%</span></td>
    <td>\${p.fragments} <span class="badge">片段</span></td>
  \`;
  tbody.appendChild(tr);
});

function esc(s) { return s.replace(/'/g,"\\\\\'").replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function reveal(file, line) { vscode.postMessage({ command: 'revealFile', file, line }); }
function exportJSON() { vscode.postMessage({ command: 'exportJson' }); }
function exportMd() { vscode.postMessage({ command: 'exportMarkdown' }); }
</script>
</body>
</html>`;
  }
}
