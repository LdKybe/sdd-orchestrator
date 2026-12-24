import { agentQuery, type SpecWork } from '../api'

const PHASE_LABELS: Record<string, string> = {
  initialized: '初期化',
  'requirements-generated': '要件',
  'design-generated': '設計',
  'tasks-generated': 'タスク',
  'implementation-complete': '実装完了',
}

/** spec.json の phase を画面の言葉にする。知らない値はそのまま返す。null は「不明」 */
export function phaseLabel(phase: string | null): string {
  if (phase === null) return '不明'
  return Object.hasOwn(PHASE_LABELS, phase) ? PHASE_LABELS[phase] : phase
}

const route = (...parts: string[]) => '/' + parts.map(encodeURIComponent).join('/')

/** archived は「アーカイブ済み」の一覧 */
export const specsPath = (project: string, archived = false) => route('projects', project, 'specs') + (archived ? '?view=archived' : '')
/** agent (会話の id) を渡すと、その会話の作業用フォルダの写しを開くアドレスにする */
export const specPath = (project: string, spec: string, doc?: string, agent?: string) =>
  (doc === undefined ? route('projects', project, 'specs', spec) : route('projects', project, 'specs', spec, doc)) + agentQuery(agent)
/** 仕事が進んでいる方のスペックを開くときの agent。作業用フォルダにあれば進めている会話の id、本体なら undefined */
export const workAgent = (work: SpecWork | null) => (work?.worktree ? work.session : undefined)
/**
 * 開いている方 (agent。本体なら undefined) と違う作業用フォルダで仕事が進んでいれば、その会話の id。ここに書いても届かないので、
 * 操作の代わりに作業中のスペックへのリンクを出す
 */
export const workingElsewhere = (work: SpecWork | null, agent?: string) => {
  const working = workAgent(work)
  return working !== agent ? working : undefined
}
/** QA の一覧。spec を渡すと、そのスペックの回答の画面 */
export const qaPath = (project: string, spec?: string, agent?: string) =>
  route('projects', project, 'qa', ...(spec === undefined ? [] : [spec])) + agentQuery(agent)
export const steeringPath = (project: string, name: string) => route('projects', project, 'steering', name)
/**
 * 正の書類 (`.kiro/baseline/<機能>/`) のアドレス。feature を省くと一覧、doc を省くと機能の先頭の書類。
 * agent (会話の id) を渡すと、その会話の作業用フォルダの写しを開くアドレスにする
 */
export const baselinePath = (project: string, feature?: string, doc?: string, agent?: string) => {
  const parts = feature === undefined ? [] : doc === undefined ? [feature] : [feature, doc]
  return route('projects', project, 'baseline', ...parts) + agentQuery(agent)
}
