import * as vscode from 'vscode';
import * as cp from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import { EventEmitter } from 'events';
import {
  AnalyzeRequest, AnalyzeResult, ProgressEvent,
  ErrorEvent, EngineMessage, AnalyzeOptions,
} from '../types';

/** 引擎进程的生命周期状态 */
type EngineState = 'idle' | 'starting' | 'ready' | 'busy' | 'dead';

export class EngineClient extends EventEmitter {
  private _proc: cp.ChildProcess | null = null;
  private _state: EngineState = 'idle';
  private _lineBuffer = '';
  private _outputChannel: vscode.OutputChannel;

  constructor(outputChannel: vscode.OutputChannel) {
    super();
    this._outputChannel = outputChannel;
  }

  // ─── 生命周期 ──────────────────────────────────────────────────────────────

  async start(): Promise<void> {
    if (this._state === 'ready') {
      return;
    }
    this._state = 'starting';

    const cfg = vscode.workspace.getConfiguration('simcl');
    const pythonPath: string = cfg.get<string>('pythonPath') || 'python';
    const enginePath: string =
      cfg.get<string>('enginePath') ||
      path.join(__dirname, '..', '..', '..', 'simcl-engine', 'engine_server.py');

    if (!fs.existsSync(enginePath)) {
      this._state = 'dead';
      throw new Error(`引擎脚本不存在: ${enginePath}`);
    }

    this._outputChannel.appendLine(`[SimCL Engine] 启动: ${pythonPath} "${enginePath}"`);

    this._proc = cp.spawn(pythonPath, [enginePath], {
      stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env },
    });

    this._proc.stdout!.setEncoding('utf-8');
    this._proc.stdout!.on('data', (chunk: string) => this._handleChunk(chunk));

    this._proc.stderr!.setEncoding('utf-8');
    this._proc.stderr!.on('data', (d: string) => {
      this._outputChannel.appendLine(`[Engine ERR] ${d.trim()}`);
    });

    this._proc.on('exit', (code) => {
      this._outputChannel.appendLine(`[SimCL Engine] 进程退出，code=${code}`);
      this._state = 'dead';
      this._proc = null;
      this.emit('engineDied');
    });

    await this._waitReady(10_000);
  }

  private _waitReady(timeoutMs: number): Promise<void> {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        reject(new Error('引擎启动超时（10s）'));
      }, timeoutMs);

      const handler = (msg: EngineMessage) => {
        if (msg.type === 'ready') {
          clearTimeout(timer);
          this._state = 'ready';
          this._outputChannel.appendLine(
            `[SimCL Engine] 就绪 v${(msg as any).engineVersion}`
          );
          this.off('message', handler);
          resolve();
        }
      };
      this.on('message', handler);
    });
  }

  /** 优雅停止引擎进程 */
  async stop(): Promise<void> {
    if (!this._proc) {
      return;
    }
    try {
      this._sendRaw({ type: 'shutdown' });
    } catch (_) { /* ignore */ }
    await new Promise<void>((resolve) => setTimeout(resolve, 500));
    if (this._proc) {
      this._proc.kill();
      this._proc = null;
    }
    this._state = 'idle';
  }

  // ─── 分析任务 ──────────────────────────────────────────────────────────────

  /**
   * 发起分析请求，返回最终结果。
   * 进度事件通过 token.report 回调；
   * 取消通过 token.onCancellationRequested 触发。
   */
  async analyze(
    requestId: string,
    files: string[],
    options: AnalyzeOptions,
    workspaceRoot: string,
    progress: vscode.Progress<{ message?: string; increment?: number }>,
    token: vscode.CancellationToken,
  ): Promise<AnalyzeResult> {
    if (this._state !== 'ready') {
      await this.start();
    }
    if (this._state !== 'ready') {
      throw new Error('引擎未就绪');
    }

    this._state = 'busy';
    let prevPct = 0;

    return new Promise<AnalyzeResult>((resolve, reject) => {
      const cleanup = () => {
        this.off('message', onMsg);
        this._state = 'ready';
      };

      const cancelDisp = token.onCancellationRequested(() => {
        cleanup();
        this._sendRaw({ type: 'shutdown' });
        this._proc = null;
        this._state = 'idle';
        reject(new Error('已取消'));
      });

      const onMsg = (msg: EngineMessage) => {
        if (msg.type === 'progress') {
          const pe = msg as ProgressEvent;
          if (pe.requestId !== requestId) {
            return;
          }
          const inc = pe.percent - prevPct;
          prevPct = pe.percent;
          progress.report({ message: pe.message, increment: inc > 0 ? inc : 0 });
        } else if (msg.type === 'result') {
          const res = msg as AnalyzeResult;
          if (res.requestId !== requestId) {
            return;
          }
          cleanup();
          cancelDisp.dispose();
          resolve(res);
        } else if (msg.type === 'error') {
          const err = msg as ErrorEvent;
          if (err.requestId !== requestId) {
            return;
          }
          cleanup();
          cancelDisp.dispose();
          reject(new Error(err.message + (err.detail ? `\n${err.detail}` : '')));
        }
      };

      this.on('message', onMsg);

      const req: AnalyzeRequest = {
        type: 'analyze',
        requestId,
        workspaceRoot,
        files,
        options,
      };
      this._sendRaw(req);
    });
  }

  // ─── 内部通信 ──────────────────────────────────────────────────────────────

  private _sendRaw(obj: object): void {
    if (!this._proc?.stdin?.writable) {
      throw new Error('引擎进程输入流不可用');
    }
    this._proc.stdin.write(JSON.stringify(obj) + '\n', 'utf-8');
  }

  private _handleChunk(chunk: string): void {
    this._lineBuffer += chunk;
    const lines = this._lineBuffer.split('\n');
    this._lineBuffer = lines.pop() ?? '';

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) {
        continue;
      }
      try {
        const msg: EngineMessage = JSON.parse(trimmed);
        this._outputChannel.appendLine(`[Engine →] ${trimmed.slice(0, 200)}`);
        this.emit('message', msg);
      } catch (_) {
        this._outputChannel.appendLine(`[Engine ???] ${trimmed}`);
      }
    }
  }

  get state(): EngineState {
    return this._state;
  }
}
