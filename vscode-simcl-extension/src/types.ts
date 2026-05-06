/** SimCL 插件内部共享类型定义 */

export interface FragmentRange {
  startLine: number;
  startCol: number;
  endLine: number;
  endCol: number;
}

export interface Fragment {
  leftRange: FragmentRange;
  rightRange: FragmentRange;
  score: number;
  reason: string;
}

export interface FilePair {
  leftFile: string;
  rightFile: string;
  pairScore: number;
  structuralScore: number;
  fragments: Fragment[];
}

export interface AnalysisSummary {
  overallSimilarity: number;
  structuralScore: number;
  suspiciousPairs: number;
  totalPairs: number;
  analyzedFiles: number;
  elapsedMs: number;
}

export interface AnalyzeResult {
  type: 'result';
  requestId: string;
  protocolVersion: string;
  engineVersion: string;
  summary: AnalysisSummary;
  pairs: FilePair[];
}

export interface ProgressEvent {
  type: 'progress';
  requestId: string;
  stage: 'scan' | 'parse' | 'compute' | 'align' | 'done';
  message: string;
  percent: number;
}

export interface ErrorEvent {
  type: 'error';
  requestId: string;
  message: string;
  detail?: string;
}

export interface ReadyEvent {
  type: 'ready';
  engineVersion: string;
  protocolVersion: string;
}

export type EngineMessage = AnalyzeResult | ProgressEvent | ErrorEvent | ReadyEvent
  | { type: 'pong' } | { type: 'bye' };

export interface AnalyzeOptions {
  overallThreshold: number;
  fragmentThreshold: number;
  maxFiles: number;
}

export interface AnalyzeRequest {
  type?: 'analyze';
  requestId: string;
  workspaceRoot?: string;
  files: string[];
  options: AnalyzeOptions;
}
