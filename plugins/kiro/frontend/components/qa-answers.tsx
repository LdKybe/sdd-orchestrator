import { useCallback, useEffect, useId, useMemo, useRef, useState, type ReactNode, type Ref } from 'react'
import { ChevronDown, LoaderCircle, SendHorizontal, TriangleAlert } from 'lucide-react'

import { Prose } from '@/components/markdown'
import { QaList } from './qa-list'
import { BrokenMark, QaCountsLine } from './qa-marks'
import { QuestionCard } from './qa-question'
import { Button } from '@/components/ui/button'
import type { QaBroken, QaInterview, QaProblem } from '../api'
import { markdownList, problemText } from '../lib/qa'
import { freshEdit, unsavedKind, type QaAnswersState, type UnsavedKind } from '../lib/qa-answers'
import { useQaOpen } from '../lib/qa-open'
import { cn } from '@/lib/utils'

/*
 * QA の記録 (面談のフォルダ) 1 つぶんの本文と足元の表示。状態は lib/qa-answers.ts の useQaAnswers が持つ。
 * スペックの画面と QA に答える画面で同じものを使う。
 * 枠 (見出しやスクロールの区画、足元を留める位置) は、置き場所の側が持つ。
 */

function Notice({ children }: { children: string }) {
  return <p role="status" className="rounded-md border border-dashed px-3 py-2 text-sm text-muted-foreground">{children}</p>
}

/** 検査の誤りの一覧。1 つずつ「ファイル: 項目: 内容」の行にする */
function ProblemList({ problems }: { problems: QaProblem[] }) {
  return <ul className="list-disc space-y-0.5 pl-5 text-sm [overflow-wrap:anywhere]">
    {problems.map((problem, index) => <li key={index}>{problemText(problem)}</li>)}
  </ul>
}

/**
 * 面談のファイルの節 1 つを、見出しと本文で描く。中身が空なら見出しごと描かない。
 * 見出しは「面談について」(h2) の下に入るので h3 (### の見出し) にし、文字は「面談について」より大きくしない
 */
function InterviewPart({ heading, children }: { heading: string; children: string }) {
  if (!children.trim()) return null
  return <Prose className="prose-h3:text-base">{`### ${heading}\n\n${children}`}</Prose>
}

/** 面談のファイルの項目を、見出しと本文の組にする。旧い QA ファイルの冒頭と同じ並び */
function interviewParts(interview: QaInterview): [heading: string, text: string][] {
  return [
    ['目的', interview.purpose],
    ['回答方法', interview.how_to_answer],
    ['調べて分かったこと', markdownList(interview.findings)],
    ['前提として進めること', markdownList(interview.assumptions)],
  ]
}

/** 面談のファイルの項目 (目的・答え方・調べて分かったこと・前提)。旧い QA ファイルの冒頭と同じ並び */
function InterviewView({ interview }: { interview: QaInterview }) {
  return <>
    {interviewParts(interview).map(([heading, text]) => <InterviewPart key={heading} heading={heading}>{text}</InterviewPart>)}
  </>
}

/**
 * 「面談について」: 面談の説明を、見出しのボタンで開け閉めする枠に入れる。最初は閉じている (開閉は useQaOpen が覚える)。
 * 中身は外さずに hidden で隠すだけにし、並びと内容は InterviewView のまま。
 * 4 つの項目がどれも空 (見出しごと描かない) なら、枠ごと描かない
 */
function InterviewAbout({ interview, open, onToggle }: { interview: QaInterview; open: boolean; onToggle: () => void }) {
  const bodyId = useId()
  if (!interviewParts(interview).some(([, text]) => text.trim())) return null
  return <div className="min-w-0">
    <h2 className="font-semibold">
      <button type="button" aria-expanded={open} aria-controls={bodyId} onClick={onToggle}
        className="-mx-1 flex min-h-11 min-w-0 items-center gap-1.5 rounded-md px-1 text-left hover:bg-muted/60">
        <ChevronDown aria-hidden="true"
          className={cn('size-4 shrink-0 text-muted-foreground transition-transform', !open && '-rotate-90')} />
        <span className="min-w-0">インタビューについて</span>
      </button>
    </h2>
    {/* 開いたときの項目どうしの間は、置き場所の区画 (space-y-3) と同じにする */}
    <div id={bodyId} hidden={!open} className="mt-1 space-y-3">
      <InterviewView interview={interview} />
    </div>
  </div>
}

/** 面談のファイルの誤り。読めないとき (interview が null) も、質問は通常どおり下に描く */
function InterviewProblems({ problems, readable }: { problems: QaProblem[]; readable: boolean }) {
  const titleId = useId()
  return <section aria-labelledby={titleId} className="space-y-1 rounded-md border border-dashed px-3 py-2">
    <p id={titleId} className="flex items-center gap-1.5 text-sm font-medium">
      <TriangleAlert className="size-4 shrink-0" aria-hidden="true" />
      {readable ? 'インタビューのファイルについての通知' : 'インタビューのファイルを読み込めませんでした'}
    </p>
    <div className="text-muted-foreground"><ProblemList problems={problems} /></div>
  </section>
}

/**
 * 読めない質問のファイル。その番号の場所に、誤りの一覧とファイルの中身をそのまま (等幅、横にスクロール) 描く。
 * 回答欄は出さない (直すのはファイルを書いたエージェント)。
 * 一覧から移って来られるよう、見出しは操作位置を置ける (Tab の順には入れない) ようにし、枠の上端に位置合わせの余白を持つ
 */
function BrokenCard({ entry, headingRef }: { entry: QaBroken; headingRef?: Ref<HTMLHeadingElement> }) {
  const titleId = useId()
  return <article aria-labelledby={titleId} className="min-w-0 scroll-mt-3 rounded-lg border border-dashed p-3">
    <div className="flex flex-wrap items-center gap-2">
      <h3 ref={headingRef} id={titleId} tabIndex={-1} className="min-w-0 font-semibold [overflow-wrap:anywhere]">{entry.id}</h3>
      <BrokenMark />
    </div>
    <p className="mt-2 text-sm text-muted-foreground">
      {`${entry.file} が決まった形になっていないため、回答欄を表示していません。`}
    </p>
    <div className="mt-1.5"><ProblemList problems={entry.problems} /></div>
    <pre className="mt-2 max-h-96 overflow-x-auto overflow-y-auto rounded-md bg-muted p-2 font-mono text-xs whitespace-pre">{entry.text}</pre>
  </article>
}

/** 一覧から移る先。同じ行を続けて押しても毎回移るよう、押すたびに増える通し番号 (seq) と組にする */
type JumpTarget = { id: string; seq: number }
/** 保存できていない入力が 1 つも無いときの表 (描画のたびに新しい表を作らない) */
const noUnsaved: ReadonlyMap<string, UnsavedKind> = new Map()

/**
 * 本文: 一覧、面談の誤り、「面談について」 (閉じて置く面談の項目)、質問のカード (番号順。読めない質問はその場所に誤りと中身)。
 * 読み込み中と読み込みの失敗では、その知らせだけを出す。エージェントの作業中も、回答欄はいつもどおり使える。
 * どの質問が開いているかは useQaOpen が決め、ここではその結果を質問に配るだけにする。
 * 並べる区画 (余白やスクロール) は置き場所の側が持つので、要素を並べて返すだけにする
 */
export function QaBody({ state }: { state: QaAnswersState }) {
  const { loaded, edits } = state
  const record = loaded.kind === 'loaded' ? loaded.document : null
  // 質問ごとの保存できていない入力の種類。一覧と見出しの印、開閉の決まりに使う
  const unsaved = useMemo(() => {
    if (!record) return noUnsaved
    const kinds = new Map<string, UnsavedKind>()
    for (const entry of record.questions) {
      if (entry.kind !== 'question') continue
      const kind = unsavedKind(edits[entry.id])
      if (kind) kinds.set(entry.id, kind)
    }
    return kinds.size > 0 ? kinds : noUnsaved
  }, [record, edits])
  const unsavedIds = useMemo(() => new Set(unsaved.keys()), [unsaved])
  const open = useQaOpen(state.interview, record, unsavedIds)
  const { open: openQuestion } = open
  // 番号 → 質問の見出しの要素 (QuestionCard では見出しのボタン、読めない質問では見出しそのもの)
  const headings = useRef(new Map<string, HTMLElement>())
  const headingRef = useCallback((id: string) => (element: HTMLElement | null) => {
    if (!element) return
    headings.current.set(id, element)
    return () => {
      if (headings.current.get(id) === element) headings.current.delete(id)
    }
  }, [])
  const [jump, setJump] = useState<JumpTarget | null>(null)
  // 一覧の行を押した: 閉じていれば開き (開いていれば開いたまま)、移る先を覚える。ほかの質問の開閉と入力には触れない
  const onJump = useCallback((id: string) => {
    openQuestion(id)
    setJump((last) => ({ id, seq: (last?.seq ?? 0) + 1 }))
  }, [openQuestion])
  // 開いた後の描画が済んでから、質問の枠の上端へ位置を合わせ、見出しに操作位置を移す (余計なスクロールは起こさない)。
  // 移る先の質問がもう無ければ何もしない
  useEffect(() => {
    if (!jump) return
    const heading = headings.current.get(jump.id)
    if (!heading) return
    const frame = heading.closest('article') ?? heading
    frame.scrollIntoView({ block: 'start' })
    heading.focus({ preventScroll: true })
  }, [jump])
  return <>
    {loaded.kind === 'loading' && <p className="text-sm text-muted-foreground">読み込んでいます…</p>}
    {loaded.kind === 'failed' && <Notice>QA の記録を読み込めませんでした</Notice>}
    {record && <>
      {/* 質問はサーバーが番号順に並べて返す。一覧も本文も、その順のまま出す */}
      <QaList entries={record.questions} counts={state.counts} unsaved={unsaved} onJump={onJump} />
      {record.interview_problems.length > 0
        && <InterviewProblems problems={record.interview_problems} readable={record.interview !== null} />}
      {/* 面談のファイルを読めない (interview が null) ときは「面談について」を出さない。一覧と質問は出す */}
      {record.interview && <InterviewAbout interview={record.interview} open={open.aboutOpen} onToggle={open.toggleAbout} />}
      {/* 質問のカード (h3) が「面談について」(h2) の下の見出しにならないよう、質問の前に見出しを置く。
          見た目には出さず (カードの並びで分かる)、見出しでの移動だけに使う */}
      {record.questions.length > 0 && <h2 className="sr-only">質問</h2>}
      {record.questions.map(entry => entry.kind === 'broken'
        // 読めない質問は開閉の操作を持たず、いつも中身を見せる
        ? <BrokenCard key={entry.id} entry={entry} headingRef={headingRef(entry.id)} />
        : <QuestionCard key={entry.id} question={entry}
          edit={edits[entry.id] ?? freshEdit(entry)} disabled={false}
          onDraft={state.onDraft} onSelect={state.onSelect} onSave={state.onSave} onAdopt={state.onAdopt}
          open={open.isOpen(entry.id)} unsaved={unsaved.get(entry.id) ?? null} onToggle={open.toggle}
          headingRef={headingRef(entry.id)} />)}
    </>}
  </>
}

/**
 * 足元: 質問の数と送信ボタン、送信の知らせ。children は置き場所ごとの表示 (送り先など)。
 * ボタンの名前は、会話欄の「送信」と取り違えないよう「回答を送信」にする
 */
export function QaSendBar({ state, children }: { state: QaAnswersState; children?: ReactNode }) {
  return <div role="group" aria-label="回答の送信" className="shrink-0 space-y-1.5 border-t bg-background px-3 py-2">
    {children}
    {/* 幅が足りないときはボタンを次の行に送り、数は「・」の区切りでだけ折り返す (「取り下 / げ」のように語の途中で切らない) */}
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
      <p aria-live="polite" className="min-w-0 grow text-xs text-muted-foreground">
        <QaCountsLine counts={state.counts} />
      </p>
      <Button type="button" size="sm" className="ml-auto" disabled={!state.canSend} onClick={() => void state.send()}>
        {state.sending
          ? <><LoaderCircle className="animate-spin" aria-hidden="true" />送信中…</>
          : <><SendHorizontal aria-hidden="true" />回答を送信</>}
      </Button>
    </div>
    {state.sendDisabledReason && <p className="text-xs text-muted-foreground">{state.sendDisabledReason}</p>}
    {state.sendNote && <p role="status" className="flex items-start gap-1 text-xs text-destructive">
      <TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />{state.sendNote}
    </p>}
  </div>
}
