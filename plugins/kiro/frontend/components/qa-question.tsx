import { useEffect, useId, useRef, type ReactNode, type Ref } from 'react'
import { Ban, Check, ChevronDown, TriangleAlert } from 'lucide-react'

import { Prose } from '@/components/markdown'
import { StatusBadge, UnsavedMark } from './qa-marks'
import { OtherRow, type OtherRowHandle } from './qa-other-row'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import type { QaChoice, QaQuestion } from '../api'
import { choiceMark, choiceMarkClass, choiceRowClass, conclusionLine, markdownList, sameSelection, toggle } from '../lib/qa'
import { sameAnswer, type UnsavedKind } from '../lib/qa-answers'
import { cn } from '@/lib/utils'

// 質問 1 つの表示。見出しと状況の印のあと、質問のファイルの項目を、読むべき欄を先に、答える所を最後に描く:
// 背景 → 質問 → 影響 → 推奨 → 結論 (あれば) → 経緯 (あれば) → 選択肢と「その他」の行。
// その下に保存の表示と食い違いの選択 (取り下げなら、回答を求めていないことの表示) を置く。
// 自由入力は選択肢の並びの最後の「その他」の行 (OtherRow) の中に置く。
// 選択肢が 1 つも無い質問 (届かないはずだが、空で届いたとき) は、保存の表示の上に自由入力だけを置く。
// 見出しは開け閉めのボタンにし、閉じているときは見出しと状況の印、結論の一文、保存できていない入力の印だけを見せる。
// 本体 (背景から保存の表示まで) は画面から外さずに隠すので、閉じていても入力と自動の保存はそのまま続く。
// 回答の状態は持たず、回答欄の状態 (Edit) と、入力・保存・取り込みの関数を受け取る。状態の管理は使う側が持つ

/** 欄の見た目の違い。質問の文は強め、推奨は枠で囲む */
type Field = 'background' | 'question' | 'why' | 'recommendation' | 'conclusion' | 'history'

/**
 * 質問のファイルの文章の項目 1 つを、小さく薄い字の欄の名前 (見出し) と、その下の文章で描く。
 * 質問の文は太く一段大きく、推奨は薄い色の枠で囲み、どの欄を読んでいるかが見て分かるようにする (4.3)。
 * 項目ごとに分けて描くので、1 つの項目の書き崩れ (閉じていないコードブロックなど) がほかの項目に及ばない。
 * 文章が空 (空白だけ) なら見出しごと描かない
 */
function Section({ label, field, children }: { label: string; field: Field; children: string }) {
  if (!children.trim()) return null
  return <section className="mt-3">
    <h4 className="text-xs font-medium text-muted-foreground">{label}</h4>
    <div data-field={field} className={cn(field === 'recommendation' && 'mt-1 rounded-md bg-muted/50 px-3 py-0.5')}>
      <Prose className={cn('mt-1 mb-0', field === 'question' && 'text-base! font-semibold')}>{children}</Prose>
    </div>
  </section>
}

export type SaveState = 'idle' | 'saving' | 'saved' | 'failed' | 'conflict'
/** 1 回の保存の結果。送信の前の保存で、送ってよいかを決めるために使う */
export type SaveOutcome = { kind: 'saved'; rev: string } | { kind: 'conflict' | 'failed' }
/**
 * 回答欄の中身 (自由入力と選択の組)。selected は選んだ記号の並び。
 * 選択肢が 1 つも無い質問では null にし、保存では選択を「変えない」として送る
 */
export type Answer = { text: string; selected: string[] | null }
/** 質問ごとの回答欄の状態。saved と rev は「最後に読んだ、または保存できた」ファイルの側の回答と版 */
export type Edit = {
  draft: Answer
  saved: Answer
  rev: string
  save: SaveState
  error?: string
  /** 食い違いのときのファイルの側の質問 */
  current?: QaQuestion
  /** 保存中の要求で送った回答。離れるときに、それより後に書き足した分があるかを見るために使う */
  inFlight?: Answer
  /** 保存を終えた時点の時計。これより前に始めた取り直しの結果で上書きしないために使う */
  savedAt: number
}

const INPUT_PAUSE_MS = 800
/** 選択肢の無い質問に 1 つだけ置く選択肢の記号 */
const RECOMMENDED = '推奨どおり'

export type QuestionCardProps = {
  question: QaQuestion
  /** 回答欄の状態。触れていない質問は、読んだ内容から作った状態を渡す */
  edit: Edit
  /** ターンが動いている間などは true。回答欄とボタンを止める */
  disabled: boolean
  /** 自由入力を書き換えた */
  onDraft: (id: string, text: string) => void
  /**
   * 選択を変えた。選び直したあとの選択 (記号の並び、選択肢の順) を渡す。
   * 「1 つだけ」で「その他」に書き始めたときにも、空の並びで呼ぶ
   */
  onSelect: (id: string, selected: string[]) => void
  onSave: (id: string, answer: Answer, baseRev: string) => Promise<SaveOutcome>
  /** 食い違いで「ファイルの内容にする」を選んだ */
  onAdopt: (id: string, current: QaQuestion) => void
  /** 本体を見せるか */
  open: boolean
  /** 保存できていない入力の種類。閉じているときに見出しに出す */
  unsaved: UnsavedKind | null
  /** 見出しを押した。作業中 (disabled) でも呼ぶ */
  onToggle: (id: string) => void
  /** 見出しのボタン。一覧から移ったときに操作位置を置く先 */
  headingRef?: Ref<HTMLButtonElement>
}

type AnswerFieldProps = Omit<QuestionCardProps, 'question' | 'onSelect' | 'open' | 'unsaved' | 'onToggle' | 'headingRef'> & {
  id: string
  /** 書きかけが保存済みと違う */
  dirty: boolean
  /** 保存してよい (止めておらず、保存中・失敗・食い違いでもなく、書きかけが保存済みと違う) */
  ready: boolean
  /** 欄を離れたときの保存。「その他」の行と同じものを使う */
  onBlur: () => void
  /** 自由入力の欄をここに出す (選択肢の行が 1 つも無い質問)。ほかでは「その他」の行が出す */
  withField: boolean
  /** 選択肢の行と「その他」の行を出している (食い違いの説明の文面を合わせる) */
  withOther: boolean
}

/**
 * 保存までの待ち、保存の表示、食い違いの選択。選択肢の行が無い質問では自由入力の欄もここに出す
 * (ふだんは「その他」の行の中にあり、ここには出さない)
 */
function AnswerField({ id, edit, disabled, dirty, ready, withField, withOther, onDraft, onBlur, onSave, onAdopt }: AnswerFieldProps) {
  const fieldId = useId()
  const stateId = useId()
  const { draft, saved, rev, save } = edit
  // 選択が保存済みと違えば待たずに保存し、自由入力だけが違えば入力が止まるのを待つ
  const picked = draft.selected !== null && !sameSelection(draft.selected, saved.selected ?? [])
  const delay = picked ? 0 : INPUT_PAUSE_MS

  // 止めている間は待ち、止まったら (disabled が戻ったら) 改めて数え直す。保存中に変わった分は、終わって idle に戻ってから保存する
  useEffect(() => {
    if (!ready) return
    const timer = setTimeout(() => onSave(id, draft, rev), delay)
    return () => clearTimeout(timer)
  }, [ready, id, draft, rev, delay, onSave])

  return <div className="mt-2 space-y-1.5">
    {withField && <>
      <label htmlFor={fieldId} className="text-xs font-medium text-muted-foreground">{`${id} の回答`}</label>
      <Textarea id={fieldId} value={draft.text} disabled={disabled} aria-describedby={stateId}
        onChange={event => onDraft(id, event.target.value)} onBlur={onBlur} />
    </>}
    <div id={stateId} role="status" className="text-xs text-muted-foreground">
      {save === 'saving' && '保存しています…'}
      {save === 'conflict' && <span className="flex items-center gap-1 font-medium text-foreground">
        <TriangleAlert className="size-3.5 shrink-0" aria-hidden="true" />ファイルの内容と競合しています
      </span>}
      {save === 'saved' && !dirty && <span className="flex items-center gap-1">
        <Check className="size-3.5" aria-hidden="true" />保存しました
      </span>}
      {save === 'failed' && <div className="space-y-1 text-destructive">
        <p className="flex items-center gap-1 font-medium">
          <TriangleAlert className="size-3.5 shrink-0" aria-hidden="true" />保存できませんでした
        </p>
        {edit.error && <p className="whitespace-pre-wrap">{edit.error}</p>}
        <Button type="button" variant="outline" size="sm" disabled={disabled} onClick={() => onSave(id, draft, rev)}>
          もう一度保存
        </Button>
      </div>}
    </div>
    {save === 'conflict' && edit.current && <ConflictChoice current={edit.current} disabled={disabled} withOther={withOther}
      onOverwrite={current => onSave(id, draft, current.rev)} onAdopt={current => onAdopt(id, current)} />}
  </div>
}

/** 入力を残したまま、ファイルの側の回答 (選択と自由入力) を並べて見せ、どちらを残すかを選ばせる */
function ConflictChoice({ current, disabled, withOther, onOverwrite, onAdopt }: {
  current: QaQuestion
  disabled: boolean
  /** 自由入力が「その他」の行にある (選択肢のある質問) */
  withOther: boolean
  onOverwrite: (current: QaQuestion) => void
  onAdopt: (current: QaQuestion) => void
}) {
  const titleId = useId()
  // 選択肢が 1 つも無い質問では、選択の行を出さない
  const choices = current.choices ?? []
  const fileSelected = choices.length > 0 ? choices.filter(choice => choice.selected).map(choice => choice.id) : null
  return <div role="group" aria-labelledby={titleId} className="space-y-2 rounded-md border border-dashed p-2 text-sm">
    <p id={titleId} className="font-medium">どちらを残しますか</p>
    <p className="text-xs text-muted-foreground">
      {withOther
        ? '上の選択と「その他」があなたの入力、下がいまのファイルの選択と回答です。'
        : fileSelected
          ? '上の選択と回答欄があなたの入力、下がいまのファイルの選択と回答です。'
          : '上の回答欄があなたの入力、下がいまのファイルの回答です。'}
    </p>
    <div className="space-y-1 rounded-md bg-muted/50 p-2">
      {fileSelected && <p className="[overflow-wrap:anywhere]">{`選択: ${fileSelected.length ? fileSelected.join(', ') : 'なし'}`}</p>}
      {current.answer
        ? <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{current.answer}</p>
        : <p className="text-muted-foreground">(回答は空です)</p>}
    </div>
    <div className="flex flex-wrap gap-2">
      <Button type="button" size="sm" disabled={disabled} onClick={() => onOverwrite(current)}>自分の入力で上書き</Button>
      <Button type="button" variant="outline" size="sm" disabled={disabled} onClick={() => onAdopt(current)}>
        ファイルの内容にする
      </Button>
    </div>
  </div>
}

/**
 * 選択肢のまとまり。各選択肢は label で包んだ本物のチェックボックスにし、文字の部分を押しても、キーボードでも切り替わる。
 * 1 つだけの質問でも見た目はチェックボックスにし、もう一度押すと外せる。選び直しの規則は使う側 (onChoose) が持つ。
 * 選択肢が 1 つ (選択肢の無い質問の「推奨どおり」) のときは、選び方を書かない。
 * 「その他」の行 (other) は、選択肢の行と同じ枠の最後に置く
 */
function ChoiceGroup({ choices, select, selected, disabled, onChoose, other }: {
  choices: QaChoice[]
  select: 'single' | 'multi' | null
  /** チェックの付いた表示にする記号 */
  selected: string[]
  disabled: boolean
  /** 選択肢を押した */
  onChoose: (choiceId: string) => void
  other: ReactNode
}) {
  const how = choices.length > 1 && select ? (select === 'single' ? '1 つだけ選べます' : '複数選べます') : null
  // 選択肢の前に区切りの線を入れ、ここから答える所だと分かるようにする (4.3)
  return <fieldset className="mt-3 min-w-0 border-t pt-3">
    <legend className="mb-1 text-xs font-medium text-muted-foreground">{how ? `選択肢(${how})` : '選択肢'}</legend>
    {/* 行は 1 つの枠にまとめ、行の間を細い線で区切る。縦に並べ、長い内容は折り返し、横にスクロールさせない。
        印は「1 つだけ」(と選択肢の無い質問) では丸、「複数可」では四角 */}
    <div className="divide-y overflow-hidden rounded-md border">
      {choices.map(choice => <label key={choice.id} className={choiceRowClass}>
        <input type="checkbox" className={choiceMarkClass(select)} data-mark={choiceMark(select)}
          checked={selected.includes(choice.id)}
          disabled={disabled} onChange={() => onChoose(choice.id)} />
        <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-semibold">{choice.id}</span>
            {/* 推奨は色だけに頼らず、文字で示す。読み上げで記号とつながらないよう、間に空白を置く。
                「推奨どおり」はそれ自体が推奨を指すので、印を重ねない */}
            {choice.recommended && choice.id !== RECOMMENDED && <>{' '}<Badge variant="secondary">推奨</Badge></>}
          </span>
          {choice.text && <Prose className="my-0">{choice.text}</Prose>}
        </span>
      </label>)}
      {other}
    </div>
  </fieldset>
}

export function QuestionCard({
  question, edit, disabled, onDraft, onSelect, onSave, onAdopt, open, unsaved, onToggle, headingRef,
}: QuestionCardProps) {
  const titleId = useId()
  const bodyId = useId()
  const id = question.id
  const title = `${id} ${question.title}`
  const withdrawn = question.status === '取り下げ'
  const choices = question.choices ?? []
  const select = question.select ?? null
  // 選択肢の行と「その他」の行を出す (選択肢が 1 つ以上ある質問。選択肢の無い質問も「推奨どおり」を 1 つ持つ)
  const withOther = !withdrawn && choices.length > 0
  // 「1 つだけ」と選択肢の無い質問 (「推奨どおり」だけ) は、「その他」とほかの選択肢のどちらか一方にする
  const single = select !== 'multi'
  const other = useRef<OtherRowHandle>(null)

  // 欄を離れたときの保存の判定。下の自由入力と「その他」の行の両方から使う
  const { draft, saved, rev, save } = edit
  const dirty = !sameAnswer(draft, saved)
  const ready = !disabled && save === 'idle' && dirty
  const saveOnBlur = () => { if (ready) onSave(id, draft, rev) }

  // 回答欄の書きかけの選択。選択を扱わない状態 (読んだ時点で選択肢が無かった) なら、ファイルの選択を出す
  const selected = draft.selected ?? choices.filter(choice => choice.selected).map(choice => choice.id)
  const order = choices.map(choice => choice.id)

  const choose = (choiceId: string) => {
    const next = toggle(selected, choiceId, select ?? 'single', order)
    onSelect(id, next)
    // 「1 つだけ」でほかの選択肢を選んだら、「その他」を外す (選んでいないときは何もしない)
    if (single && next.length > 0) other.current?.clear()
  }
  // 「1 つだけ」で「その他」に書き始めた。onDraft と同じ出来事なので、選択なしと文章の組で 1 回だけ保存される
  const picked = () => { if (single && selected.length > 0) onSelect(id, []) }

  // 閉じた見出しに出す結論の一文 (一覧と同じ決まり。null は出さない、'' は決着したのに書かれていない)
  const conclusion = open ? null : conclusionLine(question)

  // 一覧から移ってきたときに見出しが枠の上端に貼り付かないよう、上に少し余白を取って位置を合わせる
  return <article aria-labelledby={titleId} className="min-w-0 scroll-mt-3 rounded-lg border p-3">
    <div className="flex flex-wrap items-center gap-2">
      {/* 見出しの中にボタンを置き、見出しでの移動と開け閉めの両方を使えるようにする。作業中でも止めない */}
      <h3 id={titleId} className="min-w-0 font-semibold [overflow-wrap:anywhere]">
        <button ref={headingRef} type="button" aria-expanded={open} aria-controls={bodyId} onClick={() => onToggle(id)}
          className="-mx-1 flex min-h-11 min-w-0 items-center gap-1.5 rounded-md px-1 text-left hover:bg-muted/60">
          <ChevronDown aria-hidden="true"
            className={cn('size-4 shrink-0 text-muted-foreground transition-transform', !open && '-rotate-90')} />
          <span className="min-w-0">{title}</span>
        </button>
      </h3>
      <StatusBadge status={question.status} />
      {!open && unsaved && <UnsavedMark kind={unsaved} />}
    </div>
    {conclusion === ''
      ? <p className="mt-1 text-xs text-muted-foreground">結論の一文がありません</p>
      : conclusion !== null && <p className="mt-1 text-sm whitespace-pre-wrap [overflow-wrap:anywhere]">{conclusion}</p>}
    {/* 本体。閉じているときも外さずに隠すだけにし、中の並びと動き (自動の保存、「その他」の行の状態) を変えない */}
    <div id={bodyId} hidden={!open}>
      <Section label="背景" field="background">{question.background}</Section>
      <Section label="質問" field="question">{question.question}</Section>
      <Section label="影響" field="why">{question.why}</Section>
      <Section label="推奨" field="recommendation">{question.recommendation}</Section>
      <Section label="結論" field="conclusion">{question.conclusion}</Section>
      <Section label="経緯" field="history">{markdownList(question.history.map(entry => `${entry.date}: ${entry.note}`))}</Section>
      {/* 選択肢と「その他」の行は、読むべき欄をすべて読んだあとに置く (4.1、4.2) */}
      {withOther && <ChoiceGroup choices={choices} select={select} selected={selected}
        disabled={disabled} onChoose={choose}
        other={<OtherRow ref={other} id={id} text={draft.text} select={single ? 'single' : 'multi'} disabled={disabled}
          onDraft={onDraft} onBlur={saveOnBlur} onPicked={picked} />} />}
      {withdrawn
        // 取り下げた質問には答えを求めない。理由は経緯に書かれている
        ? <p className="mt-2 flex items-center gap-1.5 text-sm text-muted-foreground">
          <Ban className="size-4 shrink-0" aria-hidden="true" />回答を求めていません(取り下げ)
        </p>
        // 保存までの待ちと保存の表示、食い違いの選択は、経緯の下に置く。選択肢が無ければ自由入力の欄もここに出す
        : <AnswerField id={id} edit={edit} disabled={disabled} dirty={dirty} ready={ready} withField={!withOther}
          withOther={withOther} onDraft={onDraft} onBlur={saveOnBlur} onSave={onSave} onAdopt={onAdopt} />}
    </div>
  </article>
}
