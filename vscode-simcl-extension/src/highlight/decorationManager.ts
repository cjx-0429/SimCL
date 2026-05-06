import * as vscode from 'vscode';
import * as path from 'path';
import { FilePair, Fragment, AnalyzeResult } from '../types';

/** 单个高亮标注的元数据（用于 hover tooltip） */
interface FragmentMeta {
  peerFile: string;
  peerStartLine: number;
  peerEndLine: number;
  score: number;
  reason: string;
}

/** 高亮装饰器类型 */
const _highDecoration = vscode.window.createTextEditorDecorationType({
  backgroundColor: new vscode.ThemeColor('simcl.highSimilarity'),
  overviewRulerColor: new vscode.ThemeColor('simcl.highSimilarity'),
  overviewRulerLane: vscode.OverviewRulerLane.Right,
  border: '1px solid',
  borderColor: new vscode.ThemeColor('simcl.highSimilarity'),
  light: {
    backgroundColor: 'rgba(255, 100, 80, 0.25)',
    borderColor: 'rgba(200, 60, 40, 0.6)',
  },
  dark: {
    backgroundColor: 'rgba(255, 100, 80, 0.20)',
    borderColor: 'rgba(255, 140, 120, 0.6)',
  },
});

const _midDecoration = vscode.window.createTextEditorDecorationType({
  backgroundColor: new vscode.ThemeColor('simcl.midSimilarity'),
  overviewRulerLane: vscode.OverviewRulerLane.Right,
  light: {
    backgroundColor: 'rgba(255, 200, 50, 0.25)',
    borderColor: 'rgba(200, 150, 20, 0.5)',
  },
  dark: {
    backgroundColor: 'rgba(255, 200, 50, 0.18)',
    borderColor: 'rgba(255, 210, 80, 0.5)',
  },
});

export class DecorationManager {
  /** filePath -> fragments metadata */
  private _metaMap = new Map<string, FragmentMeta[]>();

  constructor(private readonly _ctx: vscode.ExtensionContext) {
    vscode.window.onDidChangeActiveTextEditor(
      (editor) => editor && this._applyToEditor(editor),
      null,
      this._ctx.subscriptions
    );
  }

  /**
   * 将分析结果应用为高亮。
   * 每个文件中高亮它参与的所有片段。
   */
  applyResult(result: AnalyzeResult): void {
    this._metaMap.clear();

    for (const pair of result.pairs) {
      for (const frag of pair.fragments) {
        // left file 视角
        this._addMeta(pair.leftFile, {
          peerFile: pair.rightFile,
          peerStartLine: frag.rightRange.startLine,
          peerEndLine: frag.rightRange.endLine,
          score: frag.score,
          reason: frag.reason,
        }, frag.leftRange.startLine, frag.leftRange.endLine);

        // right file 视角
        this._addMeta(pair.rightFile, {
          peerFile: pair.leftFile,
          peerStartLine: frag.leftRange.startLine,
          peerEndLine: frag.leftRange.endLine,
          score: frag.score,
          reason: frag.reason,
        }, frag.rightRange.startLine, frag.rightRange.endLine);
      }
    }

    // 刷新所有已打开的编辑器
    for (const editor of vscode.window.visibleTextEditors) {
      this._applyToEditor(editor);
    }
  }

  /** 清除所有高亮 */
  clearAll(): void {
    this._metaMap.clear();
    for (const editor of vscode.window.visibleTextEditors) {
      editor.setDecorations(_highDecoration, []);
      editor.setDecorations(_midDecoration, []);
    }
  }

  /** 查询某文件的所有片段元数据（供 hover provider 使用） */
  getMetaForFile(filePath: string): FragmentMeta[] {
    return this._metaMap.get(this._normalize(filePath)) ?? [];
  }

  /** 注册 hover 提示 */
  registerHoverProvider(): vscode.Disposable {
    return vscode.languages.registerHoverProvider(
      [
        { scheme: 'file', language: 'java' },
        { scheme: 'file', language: 'python' },
        { scheme: 'file', language: 'csharp' },
      ],
      {
        provideHover: (doc, position) => {
          const metas = this.getMetaForFile(doc.uri.fsPath);
          const line = position.line;
          const hits = metas.filter(
            (m) => line >= (m as any)._startLine && line <= (m as any)._endLine
          );
          if (!hits.length) {
            return undefined;
          }
          const md = new vscode.MarkdownString();
          md.isTrusted = true;
          md.appendMarkdown(`**SimCL 相似片段**\n\n`);
          for (const h of hits) {
            const rel = path.relative(
              vscode.workspace.workspaceFolders?.[0]?.uri.fsPath ?? '',
              h.peerFile
            );
            const pct = Math.round(h.score * 100);
            const cmdUri = vscode.Uri.parse(
              `command:simcl.revealFragment?${encodeURIComponent(
                JSON.stringify({ file: h.peerFile, line: h.peerStartLine })
              )}`
            );
            md.appendMarkdown(
              `- 相似度 **${pct}%** ↔ [\`${rel}\` 第 ${h.peerStartLine + 1}~${h.peerEndLine + 1} 行](${cmdUri})\n`
            );
            if (h.reason) {
              md.appendMarkdown(`  _原因: ${h.reason}_\n`);
            }
          }
          return new vscode.Hover(md);
        },
      }
    );
  }

  // ─── 内部方法 ──────────────────────────────────────────────────────────────

  private _addMeta(
    filePath: string,
    meta: FragmentMeta,
    startLine: number,
    endLine: number
  ): void {
    const key = this._normalize(filePath);
    if (!this._metaMap.has(key)) {
      this._metaMap.set(key, []);
    }
    const entry = { ...meta, _startLine: startLine, _endLine: endLine } as any;
    this._metaMap.get(key)!.push(entry);
  }

  private _applyToEditor(editor: vscode.TextEditor): void {
    const key = this._normalize(editor.document.uri.fsPath);
    const metas: any[] = this._metaMap.get(key) ?? [];

    const highRanges: vscode.DecorationOptions[] = [];
    const midRanges: vscode.DecorationOptions[] = [];

    for (const meta of metas) {
      const startLine = Math.max(0, meta._startLine);
      const endLine = Math.min(editor.document.lineCount - 1, meta._endLine);
      const range = new vscode.Range(
        new vscode.Position(startLine, 0),
        new vscode.Position(endLine, Number.MAX_SAFE_INTEGER)
      );
      const opt: vscode.DecorationOptions = { range };
      if (meta.score >= 0.8) {
        highRanges.push(opt);
      } else {
        midRanges.push(opt);
      }
    }

    editor.setDecorations(_highDecoration, highRanges);
    editor.setDecorations(_midDecoration, midRanges);
  }

  private _normalize(p: string): string {
    return p.replace(/\\/g, '/').toLowerCase();
  }
}
