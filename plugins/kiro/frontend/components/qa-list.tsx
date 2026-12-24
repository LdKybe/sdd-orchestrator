import { BrokenMark, QaCountsLine, StatusBadge, UnsavedMark } from './qa-marks'
import type { QaEntry, QaQuestion } from '../api'
import { conclusionLine, type QaCounts } from '../lib/qa'
import type { UnsavedKind } from '../lib/qa-answers'

export type QaListProps = {
  entries: readonly QaEntry[]
  counts: QaCounts
  /** 質問の番号 → 保存できていない入力の種類。無い番号は印を出さない */
  unsaved: ReadonlyMap<string, UnsavedKind>
  onJump: (id: string) => void
}

// 行は幅いっぱいのボタン。中身は縦に積み、狭い幅でも横にはみ出さない。押せる大きさとして高さは最低 44px
const rowClass = 'flex min-h-11 w-full min-w-0 flex-col gap-1 rounded-md border px-3 py-2 text-left text-sm '
  + 'hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring'

/**
 * 質問の一覧。上に数の行、下にすべての質問を番号順に 1 問 1 行で並べ、行を押すとその質問へ移る合図 (onJump) を出す。
 * 作業中でも移れるように、行は押せないようにしない。質問が 1 つも無ければ何も出さない
 */
export function QaList({ entries, counts, unsaved, onJump }: QaListProps) {
  if (entries.length === 0) return null
  // 数の行は送信の帯が読み上げるので、ここでは aria-live を付けない (同じ変化を 2 回読み上げさせない)
  return <nav aria-label="質問の一覧" className="min-w-0 space-y-2">
    <p className="text-xs text-muted-foreground"><QaCountsLine counts={counts} /></p>
    <ol className="min-w-0 space-y-1.5">
      {entries.map(entry => <li key={entry.id} className="min-w-0">
        <button type="button" className={rowClass} onClick={() => onJump(entry.id)}>
          {entry.kind === 'broken'
            ? <span className="flex flex-wrap items-center gap-2">
              <span className="font-semibold">{entry.id}</span>
              <BrokenMark />
            </span>
            : <QuestionRow question={entry} unsaved={unsaved.get(entry.id)} />}
        </button>
      </li>)}
    </ol>
  </nav>
}

/** 読める質問の行の中身。1 段目に番号・状況・保存できていない入力の印・件名、2 段目に結論の一文 (決着した質問だけ) */
function QuestionRow({ question, unsaved }: { question: QaQuestion; unsaved: UnsavedKind | undefined }) {
  const conclusion = conclusionLine(question)
  return <>
    <span className="flex min-w-0 flex-wrap items-center gap-2">
      <span className="font-semibold">{question.id}</span>
      <StatusBadge status={question.status} />
      {unsaved && <UnsavedMark kind={unsaved} />}
      <span className="min-w-0 font-medium [overflow-wrap:anywhere]">{question.title}</span>
    </span>
    {conclusion === ''
      ? <span className="text-xs text-muted-foreground">結論の一文がありません</span>
      : conclusion !== null && <span className="min-w-0 whitespace-pre-wrap [overflow-wrap:anywhere]">{conclusion}</span>}
  </>
}
