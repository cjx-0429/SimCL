import * as vscode from 'vscode';
import * as path from 'path';
import { AnalyzeResult, FilePair, Fragment } from '../types';

// ─── TreeItem 类型 ────────────────────────────────────────────────────────────

class SummaryItem extends vscode.TreeItem {
  constructor(label: string, detail: string) {
    super(label, vscode.TreeItemCollapsibleState.None);
    this.description = detail;
    this.iconPath = new vscode.ThemeIcon('info');
    this.contextValue = 'summary';
  }
}

class PairItem extends vscode.TreeItem {
  constructor(
    public readonly pair: FilePair,
    workspaceRoot: string
  ) {
    const relLeft = path.relative(workspaceRoot, pair.leftFile);
    const relRight = path.relative(workspaceRoot, pair.rightFile);
    const pct = Math.round(pair.pairScore * 100);
    super(
      `${relLeft}  ↔  ${relRight}`,
      pair.fragments.length > 0
        ? vscode.TreeItemCollapsibleState.Collapsed
        : vscode.TreeItemCollapsibleState.None
    );
    this.description = `${pct}% 相似`;
    this.tooltip = `左: ${pair.leftFile}\n右: ${pair.rightFile}\n总分: ${pct}%`;
    this.iconPath = new vscode.ThemeIcon(
      pct >= 80 ? 'warning' : pct >= 60 ? 'info' : 'circle-outline'
    );
    this.contextValue = 'pair';
  }
}

class FragmentItem extends vscode.TreeItem {
  constructor(
    public readonly frag: Fragment,
    public readonly pairItem: PairItem
  ) {
    const pct = Math.round(frag.score * 100);
    const leftLine = frag.leftRange.startLine + 1;
    const rightLine = frag.rightRange.startLine + 1;
    super(
      `第 ${leftLine} 行 ↔ 第 ${rightLine} 行  (${pct}%)`,
      vscode.TreeItemCollapsibleState.None
    );
    this.description = frag.reason || '';
    this.tooltip = `左文件第 ${leftLine}~${frag.leftRange.endLine + 1} 行\n右文件第 ${rightLine}~${frag.rightRange.endLine + 1} 行\n原因: ${frag.reason}`;
    this.iconPath = new vscode.ThemeIcon('git-compare');
    this.contextValue = 'fragment';
    this.command = {
      command: 'simcl.revealFragment',
      title: '跳转至片段',
      arguments: [
        { file: pairItem.pair.leftFile, line: frag.leftRange.startLine },
        { file: pairItem.pair.rightFile, line: frag.rightRange.startLine },
      ],
    };
  }
}

type ResultTreeItem = SummaryItem | PairItem | FragmentItem;

// ─── TreeDataProvider ────────────────────────────────────────────────────────

export class ResultsProvider implements vscode.TreeDataProvider<ResultTreeItem> {
  private _result: AnalyzeResult | null = null;
  private _workspaceRoot = '';
  private _onDidChange = new vscode.EventEmitter<ResultTreeItem | undefined>();
  readonly onDidChangeTreeData = this._onDidChange.event;

  setResult(result: AnalyzeResult, workspaceRoot: string): void {
    this._result = result;
    this._workspaceRoot = workspaceRoot;
    this._onDidChange.fire(undefined);
  }

  clearResult(): void {
    this._result = null;
    this._onDidChange.fire(undefined);
  }

  getTreeItem(element: ResultTreeItem): vscode.TreeItem {
    return element;
  }

  getChildren(element?: ResultTreeItem): ResultTreeItem[] {
    if (!this._result) {
      return [
        new SummaryItem(
          '暂无分析结果',
          '请选择文件并运行 SimCL: Analyze Selected Files'
        ),
      ];
    }

    // 根节点：摘要 + 文件对列表
    if (!element) {
      const s = this._result.summary;
      const pct = Math.round(s.overallSimilarity * 100);
      const elapsed = s.elapsedMs > 1000
        ? `${(s.elapsedMs / 1000).toFixed(1)}s`
        : `${s.elapsedMs}ms`;

      const summaries: SummaryItem[] = [
        new SummaryItem('总体相似度', `${pct}%`),
        new SummaryItem('可疑文件对', `${s.suspiciousPairs} / ${s.totalPairs}`),
        new SummaryItem('分析文件数', `${s.analyzedFiles}`),
        new SummaryItem('耗时', elapsed),
      ];

      const pairs = this._result.pairs.map(
        (p) => new PairItem(p, this._workspaceRoot)
      );
      return [...summaries, ...pairs];
    }

    // 展开文件对节点
    if (element instanceof PairItem) {
      return element.pair.fragments.map((f) => new FragmentItem(f, element));
    }

    return [];
  }
}
