import {
  fetchProjectQa, saveProjectQaAnswer,
  type QaAnswer, type QaEntry, type QaProblem, type QaQuestion, type QaRecord, type QaSaveResult,
} from '../api'
import { isSettled } from './qa-open'

export type QaCounts = { unanswered: number; answered: number; confirmed: number; withdrawn: number }

/**
 * QA の記録の読み書きの相手。
 * key は状態を分ける鍵 (読み書きの宛先ごと)。変わったら、別の面談の書きかけは持ち込まない。
 * path は表示と送信メッセージに使う `.kiro/specs/<name>/qa` の形の面談のフォルダ。
 */
export type QaSource = {
  key: string
  path: string
  read(signal?: AbortSignal): Promise<QaRecord>
  save(questionId: string, answer: QaAnswer, baseRev: string, keepalive?: boolean): Promise<QaSaveResult>
}

// 鍵は部品の並びを JSON にして作る。区切りの文字が名前に入っても、別の相手と同じ鍵にならない。
const sourceKey = (...parts: string[]) => JSON.stringify(parts)

/**
 * スペックの画面。パスは backend がスペックの名前から組み立てるので、ここでは表示用にだけ同じ形を作る。
 * agent (会話の id) を渡すと、その会話の作業用フォルダの記録を読み書きする (本体の記録とは別のものとして扱う)
 */
export function projectQaSource(project: string, spec: string, agent?: string): QaSource {
  return {
    key: agent ? sourceKey('project', project, spec, agent) : sourceKey('project', project, spec),
    path: `.kiro/specs/${spec}/qa`,
    read: (signal) => fetchProjectQa(project, spec, signal, agent),
    save: (questionId, answer, baseRev, keepalive) =>
      saveProjectQaAnswer(project, spec, questionId, answer, baseRev, keepalive, agent),
  }
}

/**
 * 選択肢を押したときの選び直し。選んでいれば外す。single は [id] に置き換える。multi は足す。
 * 並びは order (質問の選択肢の記号の順) に合わせる。order を渡さなければ、今の並びの後ろに足す。
 * もとの並びは書き換えず、新しい並びを返す
 */
export function toggle(
  selected: readonly string[], id: string, select: 'single' | 'multi', order: readonly string[] = [...selected, id],
): string[] {
  if (selected.includes(id)) return selected.filter((item) => item !== id)
  if (select === 'single') return [id]
  const next = new Set([...selected, id])
  return [...order.filter((item) => next.has(item)), ...[...next].filter((item) => !order.includes(item))]
}

/** 選択肢の行の印の形。「1 つだけ」と選択肢の無い質問 (select が null) は丸、「複数可」は四角 */
export type ChoiceMark = 'round' | 'square'

export function choiceMark(select: 'single' | 'multi' | null): ChoiceMark {
  return select === 'multi' ? 'square' : 'round'
}

/**
 * 選択肢の行 (と「その他」の行) の <label> のクラス。行ごとの枠は付けず、囲む側の 1 つの枠と行の間の線で区切る。
 * 押せる行の高さ (44px) を取り、長い内容は折り返す。選んだ行は背景で見分ける。
 * 部品のファイルから部品以外を出すと lint の警告が増えるので、ここに置く
 */
export const choiceRowClass =
  'flex min-h-11 min-w-0 cursor-pointer items-start gap-2.5 px-2.5 py-2 hover:bg-muted/50 has-checked:bg-muted ' +
  'has-disabled:cursor-not-allowed has-disabled:opacity-60'

/**
 * 選択肢の行の印 (<input type="checkbox">) のクラス。もう一度押すと外せるよう、丸でも checkbox のまま見た目だけを変える。
 * 丸は既定の見た目を消して描き、選ぶと太い縁の中に点が残る (ラジオボタンの形)。四角はブラウザのチェックボックスに色を付ける
 */
export function choiceMarkClass(select: 'single' | 'multi' | null): string {
  const base = 'mt-1 size-4 shrink-0 cursor-pointer disabled:cursor-not-allowed'
  return choiceMark(select) === 'round'
    ? `${base} appearance-none rounded-full border border-muted-foreground bg-background ` +
      'checked:border-[5px] checked:border-primary ' +
      'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring'
    : `${base} accent-primary`
}

/** 選択 (記号の並び) が同じか。並びの順は問わない (選んだ順で送っても、ファイルからは選択肢の順で返る) */
export function sameSelection(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((id) => b.includes(id))
}

/**
 * 文章の並び (面談の調べて分かったこと・前提、質問の経緯) を Markdown の箇条書きにする。
 * 項目の中の改行は、同じ項目の続きになるよう字下げする
 */
export function markdownList(items: readonly string[]): string {
  return items.map((item) => `- ${item.trim().replace(/\n/g, '\n  ')}`).join('\n')
}

/** 検査の誤り 1 つを「ファイル: 項目: 内容」の 1 行にする。ファイル全体の誤り (項目が無い) は項目を省く */
export function problemText(problem: QaProblem): string {
  return [problem.file, problem.field, problem.message].filter(Boolean).join(': ')
}

/** 読めない質問 (broken) は状況を持たないので、どれにも数えない */
export function qaCounts(questions: readonly QaEntry[]): QaCounts {
  const counts: QaCounts = { unanswered: 0, answered: 0, confirmed: 0, withdrawn: 0 }
  for (const entry of questions) {
    if (entry.kind !== 'question') continue
    const { status } = entry
    if (status === '未回答') counts.unanswered += 1
    // 変更した回答も、エージェントがまだ受け取っていない回答なので「回答済」に数える
    else if (status === '回答済' || status === '回答済(変更)') counts.answered += 1
    else if (status === '確定') counts.confirmed += 1
    else counts.withdrawn += 1
  }
  return counts
}

/**
 * 一覧と閉じた見出しに出す結論の一文。null は「出さない」、'' は「決着したのに書かれていない」。
 * 答えが要る質問は出さない。決着した質問 (確定・取り下げ) は、前後の空白を除いた文をそのまま (省略せずに) 返す
 */
export function conclusionLine(question: QaQuestion): string | null {
  if (!isSettled(question.status)) return null
  return question.conclusion.trim()
}

/**
 * 画面からエージェントへの合図。文面は QA の規則 (プラグインの rules/qa-record.md) が 1 行目の言い回しで受け取るので、
 * 変えるときは規則も合わせて直す。path は QA の記録のフォルダ (`.kiro/specs/<name>/qa`)。新しい回答と変更した回答を分けて、変更に依る質問の見直しを促す。
 */
export function answeredMessage(path: string, questions: readonly QaEntry[]): string | null {
  const ids = (status: QaQuestion['status']) =>
    questions.filter((q) => q.kind === 'question' && q.status === status).map((q) => q.id)
  const answered = ids('回答済')
  const changed = ids('回答済(変更)')
  if (!answered.length && !changed.length) return null
  const lines = [`QA ファイルに回答しました: ${path}`]
  if (answered.length) lines.push(`- 回答: ${answered.join(', ')}`)
  if (changed.length) lines.push(`- 回答を変更: ${changed.join(', ')}`)
  return lines.join('\n')
}
