/**
 * kiro の API の型と呼び出し。サーバーの kiro の API(app/plugins/kiro/backend の routes.py・conversation.py)は
 * /api/plugins/kiro の下にある。誤りの扱いは本体の共通の呼び出し (request・getJson) と同じ。
 */
import { getJson, HttpError, request } from '@/lib/api'

const path = (...parts: string[]) => '/api/plugins/kiro/' + parts.map(encodeURIComponent).join('/')

/**
 * 会話の QA の記録。会話に関わるスペックのうち、会話の作業フォルダに QA の記録がある物。
 * path と folder は `.kiro/specs/<name>/qa` の形の面談のフォルダ。revision は、記録のファイルの更新時刻の最大 (ナノ秒)。
 */
export type ConversationQa = { path: string; folder: string; revision: number }

/** 実装の進め方の 1 項目。value はいま効いている値、source はその出どころ (設定のファイル / 既定) */
export type ImplFlowItem = { value: string; source: 'file' | 'default' }
/** 実装の進め方 (.kiro/settings/impl-flow.yaml) */
export type ImplFlow = {
  /** だれが実装するか (本体か実装役) */
  implementer: ImplFlowItem
  review: ImplFlowItem
  problems: { key: 'implementer' | 'review' | 'file'; reason: string }[]
}
export const fetchImplFlow = (project: string, signal?: AbortSignal) =>
  getJson<ImplFlow>(path('projects', project, 'impl-flow'), signal)
export const saveImplFlow = (project: string, implementer: string, review: string) =>
  request<ImplFlow>('PUT', path('projects', project, 'impl-flow'), { implementer, review })

/** Lean を使うか (.kiro/settings/lean.yaml) */
export type LeanSetting = {
  enabled: { value: boolean; source: 'file' | 'default' }
  problems: { key: 'enabled' | 'file'; reason: string }[]
}
export const fetchLeanSetting = (project: string, signal?: AbortSignal) =>
  getJson<LeanSetting>(path('projects', project, 'lean-setting'), signal)
export const saveLeanSetting = (project: string, enabled: boolean) =>
  request<LeanSetting>('PUT', path('projects', project, 'lean-setting'), { enabled })

// --- 面談の QA の記録 (.kiro/specs/<name>/qa/) ---
// 形は backend の kiro_spec.qa (QaQuestionOut など) と routes.py (QaRecord) にそろえる。

export type QaStatus = '未回答' | '回答済' | '回答済(変更)' | '確定' | '取り下げ'
/** id は "A"〜"Z" か "推奨どおり"。text は選択肢の内容 (Markdown)。selected は回答で選ばれているか */
export type QaChoice = { id: string; text: string; recommended: boolean; selected: boolean }
export type QaHistoryEntry = { date: string; note: string }
/**
 * 質問のファイル 1 つ。文章の項目は Markdown。answer は自由入力。select は選び方 (選択肢が無ければ null)。
 * rev は版の番号の文字列。書き込みの食い違いを見つけるための印で、保存のときに base_rev としてそのまま返す。
 */
export type QaQuestion = {
  kind: 'question'
  id: string
  title: string
  status: QaStatus
  select: 'single' | 'multi' | null
  background: string
  question: string
  why: string
  choices: QaChoice[]
  recommendation: string
  answer: string
  conclusion: string
  history: QaHistoryEntry[]
  rev: string
}
export type QaProblem = { file: string; field: string; message: string; severity: 'error' | 'notice' }
/** 読めない質問のファイル。誤りの一覧とファイルの中身を見せ、回答欄は出さない */
export type QaBroken = { kind: 'broken'; id: string; file: string; problems: QaProblem[]; text: string }
export type QaEntry = QaQuestion | QaBroken
export type QaInterview = { purpose: string; how_to_answer: string; findings: string[]; assumptions: string[] }
/**
 * 面談の記録。path は面談のフォルダの相対パス (`.kiro/specs/<名前>/qa`)。
 * interview は面談のファイルが無い・誤りがあれば null (誤りは interview_problems)。questions は番号の順で、読めない質問もその場所に入る
 */
export type QaRecord = {
  path: string
  interview: QaInterview | null
  interview_problems: QaProblem[]
  questions: QaEntry[]
}
/** 保存する回答。selected は選んだ記号の並び。null なら今の選択を変えない (版 1 や、選択を送らない画面) */
export type QaAnswer = { answer: string; selected: string[] | null }
/** 食い違い (409 conflict) は保存の失敗ではなく、画面が次の手を選ぶための答えなので、例外にせず値で返す */
export type QaSaveResult =
  | { kind: 'saved'; question: QaQuestion }
  | { kind: 'conflict'; current: QaQuestion }

type ValidationIssue = { type?: unknown; msg?: unknown; ctx?: { max_length?: unknown } }

/** detail は文字列 (サーバーの理由) か、pydantic の検証エラーの配列 (回答が長すぎるときなど) */
function qaErrorMessage(detail: unknown, status: number) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail.map((issue: ValidationIssue) =>
      issue?.type === 'string_too_long' && typeof issue.ctx?.max_length === 'number'
        ? `回答が長すぎます(${issue.ctx.max_length} 文字まで)`
        : typeof issue?.msg === 'string' ? issue.msg : '')
      .filter(Boolean)
    if (messages.length) return messages.join('\n')
  }
  return `失敗しました (${status})`
}

/**
 * スペックの画面から読む。パスは送らず、backend がスペックの名前から `.kiro/specs/<spec>/qa` を組み立てる。
 * agent (会話の id) を渡すと、その会話の作業用フォルダの記録を読む (保存も同じ)
 */
export const fetchProjectQa = (project: string, spec: string, signal?: AbortSignal, agent?: string) =>
  getJson<QaRecord>(path('projects', project, 'specs', spec, 'qa') + agentQuery(agent), signal)

/** keepalive は画面を離れるときの保存用。ページが閉じても送信を続けさせる */
export const saveProjectQaAnswer = (
  project: string, spec: string, questionId: string, answer: QaAnswer, baseRev: string, keepalive = false, agent?: string,
) => putQaAnswer(
  path('projects', project, 'specs', spec, 'qa', 'answers', questionId) + agentQuery(agent),
  { ...answer, base_rev: baseRev }, keepalive,
)

/** QA のあるスペック 1 つの行。unanswered は未回答の質問の数、total は質問の全部の数、updated_at は QA の更新の時刻 (unix 秒) */
export type QaRow = { name: string; unanswered: number; total: number; updated_at: number; work: SpecWork | null }
/** プロジェクトの QA の一覧。未回答のある物を先に、更新の新しい順。アーカイブ済みのスペックは入らない */
export const fetchQaRows = (project: string, signal?: AbortSignal) =>
  getJson<{ specs: QaRow[] }>(path('projects', project, 'qa'), signal).then((body) => body.specs)

/** 開いたあとにスペックの作業のフォルダが変わり、ここには書けない */
export class MovedError extends Error {}

/** 食い違い (409 conflict。current を持つ) は保存の失敗ではないので値にする。ほかの失敗は理由を読める形の例外にする */
async function putQaAnswer(url: string, payload: Record<string, unknown>, keepalive: boolean): Promise<QaSaveResult> {
  const res = await fetch(url, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    keepalive,
  })
  const data: unknown = await res.json().catch(() => undefined)
  const body = typeof data === 'object' && data !== null ? (data as { detail?: unknown; current?: QaQuestion }) : {}
  if (res.ok) return { kind: 'saved', question: data as QaQuestion }
  if (res.status === 409 && body.detail === 'conflict' && body.current) return { kind: 'conflict', current: body.current }
  if (res.status === 409 && body.detail === 'moved') throw new MovedError('作業のフォルダが変わったため、回答を記録できませんでした。')
  throw new Error(qaErrorMessage(body.detail, res.status))
}

// --- スペックと steering (.kiro/specs/<spec>/、.kiro/steering/) の読み出し ---
// 失敗はどれも 404 になる。見つからないかは HttpError の status で見分ける。

export type SpecApprovals = { requirements: boolean; design: boolean; tasks: boolean }
/** none = tasks.md が無い / unknown = あるが数えられない / counted = 数えた。counted 以外では done と total は 0 */
export type SpecTasks = { state: 'none' | 'unknown' | 'counted'; done: number; total: number }
/** 変更の規模 (プラグインの rules/change-size.md) */
export type ChangeSize = 'small' | 'standard' | 'large'
/**
 * 作業中の行の、進めている会話: 会話の id、会話の題、会話の作業用フォルダから読んだか。
 * worktree が偽の行 (作業用フォルダの無い・片づいた会話) は本体から読んでいるので、開くときに会話の id を付けない
 */
export type SpecWork = { session: string; title: string; worktree: boolean }
/** 利用者の操作を待っている物。questions は回答を待つ質問の番号 */
export type SpecWaits = { approval: boolean; questions: string[] }
/** phase と approvals は、spec.json が無い・読めないとき null。updated_at は unix 秒。
 * change_size は、spec.json に無い・知らない値・読めないとき null */
export type SpecSummary = {
  name: string; phase: string | null; approvals: SpecApprovals | null; tasks: SpecTasks; updated_at: number
  change_size: ChangeSize | null
  /** 作業中の行 (進めている会話が終了していないスペック) だけが持つ、進めている会話。本体の行と詳細では null */
  work: SpecWork | null
  waits: SpecWaits
  /** アーカイブした時刻 (ISO 8601)。アーカイブしていなければ null */
  archived_at: string | null
}
/** 対処の済んでいない、要件の修正の依頼。file はプロジェクトからの相対の道筋、text は利用者の文 (ファイルが読めなければ null) */
export type SpecRevision = { id: string; file: string; text: string | null }
/** documents は読める書類のファイル名 (requirements.md など)。表示する順に並ぶ。
 * baseline_reflected は、このスペックを反映した正の書類の機能の名前 (名前の順。無ければ空)。
 * requirements_rev は要件の本文の版で、承認と修正の依頼に添えて送る。work は、仕事が進んでいる方のスペックの場所 (本体なら null) */
export type SpecDetail = SpecSummary & {
  documents: string[]; baseline_reflected: string[]; requirements_rev: string; revision: SpecRevision | null
}
export type SpecDocument = { name: string; text: string }
export type SteeringFile = { name: string; updated_at: number }

/** スペックの読み出しの会話の指定。付けると、その会話の作業用フォルダから読む */
export const agentQuery = (agent?: string) => (agent ? `?agent=${encodeURIComponent(agent)}` : '')
export const fetchSpecs = (project: string, signal?: AbortSignal, agent?: string) =>
  getJson<{ specs: SpecSummary[] }>(path('projects', project, 'specs') + agentQuery(agent), signal).then((body) => body.specs)
export const fetchSpec = (project: string, spec: string, signal?: AbortSignal, agent?: string) =>
  getJson<SpecDetail>(path('projects', project, 'specs', spec) + agentQuery(agent), signal)
export const fetchSpecDocument = (project: string, spec: string, name: string, signal?: AbortSignal, agent?: string) =>
  getJson<SpecDocument>(path('projects', project, 'specs', spec, 'documents', name) + agentQuery(agent), signal)

/** 画面からの書き込み。断られた理由 (409 の changed など) を見分けられるよう、失敗は status と detail を持つ HttpError にする */
async function change(method: string, url: string, body: unknown): Promise<SpecDetail> {
  const res = await fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const data: unknown = await res.json().catch(() => null)
  if (!res.ok) throw new HttpError(url, res.status, (data as { detail?: unknown } | null)?.detail)
  return data as SpecDetail
}
/** 要件の承認。rev は読んだ本文の版で、今の本文と違えば 409 (changed) */
export const approveSpec = (project: string, spec: string, rev: string, agent?: string) =>
  change('PUT', path('projects', project, 'specs', spec, 'approval') + agentQuery(agent), { requirements_rev: rev })
/** 修正の依頼の長さの上限 (backend の screens.MAX_REVISION_CHARS) */
export const MAX_REVISION_CHARS = 20_000
export const requestSpecRevision = (project: string, spec: string, rev: string, text: string, agent?: string) =>
  change('POST', path('projects', project, 'specs', spec, 'revisions') + agentQuery(agent), { requirements_rev: rev, text })
export const archiveSpec = (project: string, spec: string, archived: boolean, agent?: string) =>
  change('PUT', path('projects', project, 'specs', spec, 'archive') + agentQuery(agent), { archived })

/**
 * スペックを進めている会話。agent は会話の id、name は会話の題、ended は終了したか (終了した会話は開けるが、送れない)、
 * orchestrating は統括の印のある会話か
 */
export type SpecOwner = { agent: string; name: string; ended: boolean; orchestrating: boolean }
/** スペックを進めている会話。居なければ null。agent を渡すと、スペックがあるかをその会話の作業用フォルダで確かめる */
export const fetchSpecOwner = (project: string, spec: string, signal?: AbortSignal, agent?: string) =>
  getJson<{ owner: SpecOwner | null }>(path('projects', project, 'specs', spec, 'owner') + agentQuery(agent), signal)
    .then((body) => body.owner)
// --- 正の書類 (.kiro/baseline/<機能>/) の読み出し。形は backend の kiro_spec.baseline_docs にそろえる ---

/** title は design.md の 1 行目の題 (無い・読めないとき null)。updated_at は unix 秒 */
export type BaselineFeature = { name: string; title: string | null; updated_at: number }
/** 正の書類を変えた回。spec は反映したスペック、seeded_from はその回のまとめの元にしたスペック */
export type BaselineChange = { revision: number; spec: string; seeded_from: string[] }
/** documents は読める書類 (requirements.md、design.md の順)。changes は新しい回から順 */
export type BaselineDetail = BaselineFeature & { documents: string[]; changes: BaselineChange[] }

export const fetchBaselineFeatures = (project: string, signal?: AbortSignal, agent?: string) =>
  getJson<{ features: BaselineFeature[] }>(path('projects', project, 'baseline') + agentQuery(agent), signal)
    .then((body) => body.features)
export const fetchBaselineFeature = (project: string, feature: string, signal?: AbortSignal, agent?: string) =>
  getJson<BaselineDetail>(path('projects', project, 'baseline', feature) + agentQuery(agent), signal)
export const fetchBaselineDocument = (
  project: string, feature: string, name: string, signal?: AbortSignal, agent?: string,
) => getJson<SpecDocument>(path('projects', project, 'baseline', feature, 'documents', name) + agentQuery(agent), signal)

export const fetchSteering = (project: string, signal?: AbortSignal) =>
  getJson<{ files: SteeringFile[] }>(path('projects', project, 'steering'), signal).then((body) => body.files)
export const fetchSteeringFile = (project: string, name: string, signal?: AbortSignal) =>
  getJson<SpecDocument>(path('projects', project, 'steering', name), signal)


/**
 * QA のボタンで開ける QA の記録。name はスペックの名前、own はその会話がスペックを進めているか、
 * agent は QA に答える画面を開くときに ?agent= に付ける会話の id (プロジェクトのフォルダの記録なら null)
 */
export type QaCandidate = ConversationQa & { name: string; unanswered: number; own: boolean; agent: string | null }
/**
 * 会話の QA の記録・関わるスペック・QA の未回答の数 (サーバーの conversation.py)。会話の画面が出来事の番号の変わるたびに取り直す。
 * qas は QA のボタンで開く候補の順 (未回答のある物、会話が進めている物、更新の新しい物) に並べた物で、qa と unanswered はその先頭。
 * orchestrating は統括の印のある会話か、worktree_agent は会話の作業用フォルダのスペックを開くときの指定 (無ければ null)
 */
export type ConversationKiro = {
  qa: ConversationQa | null; qas: QaCandidate[]; specs: string[]; unanswered: number | null
  orchestrating: boolean; worktree_agent: string | null
}
export const fetchConversationKiro = (sessionId: string, signal?: AbortSignal) =>
  getJson<ConversationKiro>(path('sessions', sessionId, 'summary'), signal)
