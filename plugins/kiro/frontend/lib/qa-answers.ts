import { useCallback, useEffect, useRef, useState } from 'react'

import type { Answer, Edit, SaveOutcome } from '../components/qa-question'
import type { QaAnswer, QaEntry, QaQuestion, QaRecord } from '../api'
import { answeredMessage, qaCounts, sameSelection, type QaCounts, type QaSource } from './qa'

/*
 * QA の記録 1 つぶんの状態 (読み込み・編集・保存・離れるときの保存・送信)。
 * スペックの画面と QA に答える画面で同じものを使う。
 * 表示 (本文と足元) は components/qa-answers.tsx。フックを部品のファイルから出すと
 * fast refresh が部品だけのファイルとして扱えなくなるので、状態はこちらに分けている。
 */

type QaLoaded = { kind: 'loading' } | { kind: 'loaded'; document: QaRecord } | { kind: 'failed' }

/** 回答を受け付ける質問か。読めない質問 (broken) と取り下げた質問には回答欄を出さず、保存もしない */
const answerable = (entry: QaEntry): entry is QaQuestion => entry.kind === 'question' && entry.status !== '取り下げ'

/**
 * ファイルの側の回答 (自由入力と選択の組)。選択は選択肢の順の記号の並び。
 * 選択肢の無い質問は選択を扱わないので null にする
 */
const answerOf = (question: QaQuestion): Answer => {
  // 選択肢を持たない形の応答 (選択を足す前の見本など) も、選択肢の無い質問として受ける
  const choices = question.choices ?? []
  return { text: question.answer, selected: choices.length > 0 ? choices.filter(choice => choice.selected).map(choice => choice.id) : null }
}
/** 回答欄に触れていない質問の状態。読んだ内容をそのまま回答欄に出す */
export const freshEdit = (question: QaQuestion): Edit => {
  const answer = answerOf(question)
  return { draft: answer, saved: answer, rev: question.rev, save: 'idle', savedAt: 0 }
}
/** 自由入力と選択の両方が同じか。選択の並びの順は問わない */
export const sameAnswer = (a: Answer, b: Answer) => a.text === b.text
  && (a.selected === null || b.selected === null ? a.selected === b.selected : sameSelection(a.selected, b.selected))
const isDirty = (edit: Edit) => !sameAnswer(edit.draft, edit.saved)
/** 保存できていない入力の種類。waiting は、保存中と、保存を待っている書きかけを合わせた物 */
export type UnsavedKind = 'waiting' | 'failed' | 'conflict'
/**
 * 回答欄の状態から、保存できていない入力の種類を求める。edit が無い (回答欄に触れていない) 質問は null。
 * 保存の失敗と食い違いは、書きかけが保存済みと同じでもその種類にする (利用者に選んでもらうことが残っている)
 */
export function unsavedKind(edit: Edit | undefined): UnsavedKind | null {
  if (!edit) return null
  if (edit.save === 'failed') return 'failed'
  if (edit.save === 'conflict') return 'conflict'
  if (edit.save === 'saving' || isDirty(edit)) return 'waiting'
  return null
}
/** 取り直した内容で置き換えてはいけない (利用者の入力や、選んでもらうことが残っている)。判定は unsavedKind の 1 か所に置く */
const isPending = (edit: Edit) => unsavedKind(edit) !== null
/** 開いている間の読み直しの間隔 (ミリ秒)。前の読み直しが終わってから数える */
const POLL_MS = 2000

/** 書きかけが回答になっている (自由入力に文字があるか、選択が 1 つ以上ある) */
const hasContent = (answer: Answer) => answer.text.trim() !== '' || (answer.selected?.length ?? 0) > 0

/** 保存の要求の回答。選択肢の無い質問では、選択を「変えない」(null) として送る */
const toQaAnswer = (answer: Answer): QaAnswer => ({ answer: answer.text, selected: answer.selected })

type View = {
  /** どの相手のどのファイルの状態か (QaSource の key)。変わったら読み直す */
  key: string
  loaded: QaLoaded
  /**
   * 画面に入れた最後の読み込みを始めた時点の時計。これより前に始めた読み込みの応答は、あとから返っても使わない。
   * 取り直し (effect) どうしは abort で古い応答を捨てるが、送信の中の読み込みとの前後はこれで決める
   * (5.5 で直した不具合: 送信の読み込みのあとに、それより前に始めた取り直しの古い「未回答・空」が返り、保存した入力を消した)
   */
  readAt: number
  /** 回答欄に触れた質問だけを持つ。無い質問は、読んだ内容をそのまま回答欄に出す */
  edits: Record<string, Edit>
  /** 送信できなかったときの知らせ (送れなかった理由や、保存できなかった質問) */
  sendNote?: string
  /** 送信の手順の途中。ファイルが変わったら新しいファイルの画面には持ち込まない */
  sending: boolean
}

/**
 * 版 a が版 b より古いか。版はサーバーが質問のファイルごとに数える番号の文字列 (backend の qa.py の version)。
 * 番号として読めない版 (見本の値など) は前後を決められないので、古いとはみなさない
 */
export function olderRev(a: string, b: string): boolean {
  const number = /^\d+$/
  return number.test(a) && number.test(b) && Number(a) < Number(b)
}

function replaceQuestion(loaded: QaLoaded, question: QaQuestion): QaLoaded {
  if (loaded.kind !== 'loaded') return loaded
  const questions = loaded.document.questions.map(item => item.id === question.id ? question : item)
  return { kind: 'loaded', document: { ...loaded.document, questions } }
}

/**
 * 食い違いのまま残す編集の「ファイルの側の質問」(current) を、取り直した内容に合わせる。
 * 食い違いの表示はいまのファイルの内容を見せ、「ファイルの内容にする」と「自分の入力で上書き」はその版を使う
 * (直した不具合: 食い違いのときの古い質問を持ち続け、「ファイルの内容にする」で確定を回答済に戻していた。
 * 戻した状況は次の取り直しで新しい変化に見え、質問が勝手に閉じた)。
 * 読めない質問 (broken) と、食い違いの時点より古い応答では書き換えない
 */
function refreshConflict(edit: Edit, entry: QaEntry): Edit {
  if (edit.save !== 'conflict' || entry.kind !== 'question' || !edit.current) return edit
  return olderRev(entry.rev, edit.current.rev) ? edit : { ...edit, current: entry }
}

/**
 * 取り直した内容を取り込む。保存していない入力や、選んでもらうことが残っている質問は置き換えない。
 * ただし取り下げになった質問と、無くなった質問の書きかけは捨てる。もう回答を受け付けず (回答欄も出ない)、
 * 残すと送信の前の保存が毎回失敗して送れなくなるため。取り下げの経緯はエージェントが本文に書く。
 * 読めなくなった質問 (broken) の書きかけは同じ規則で残す (回答欄は出ず、送信の前の保存もしないが、読めるように直れば戻る)。
 * keepSaved は、保存したままの版の質問の「保存しました」も残す (2 秒ごとの読み直し。ほかの質問が変わっただけで表示が消えないように)
 */
function mergeFetched(view: View, document: QaRecord, startedAt: number, keepSaved = false): View {
  // あとから始めた読み込みがもう画面に入っている。古い応答は、保存の結果や新しい内容を古い内容に戻すので使わない
  // (savedAt の比べは、その質問の編集が残っているときしか効かない。送信の読み込みが保存済みの編集を片付けたあとでも守るため)
  if (startedAt < view.readAt) return view
  const previous = view.loaded.kind === 'loaded' ? view.loaded.document.questions : []
  const edits: Record<string, Edit> = {}
  const questions = document.questions.map((question) => {
    const edit = view.edits[question.id]
    if (!edit || (question.kind === 'question' && question.status === '取り下げ')) return question
    // 取り直しを始めたあとに保存を終えた質問は、こちらの方が新しい
    if (edit.savedAt > startedAt) {
      edits[question.id] = edit
      return previous.find(item => item.id === question.id) ?? question
    }
    // 入力中の文字は残し、版は読んだときのものを保つ (ファイルの側が変わっていれば保存で食い違いになる)
    if (isPending(edit)) edits[question.id] = refreshConflict(edit, question)
    else if (keepSaved && edit.save === 'saved' && question.kind === 'question' && question.rev === edit.rev) edits[question.id] = edit
    return question
  })
  return { ...view, loaded: { kind: 'loaded', document: { ...document, questions } }, edits, readAt: startedAt }
}

/**
 * 2 秒ごとの読み直しの内容を取り込む。表示中と同じ内容なら、読んだ時点だけを進めて表示を変えない
 * (「保存しました」が次の読み直しで消えないように)。食い違いを選んでもらっている質問があるときは、同じ内容でも取り込む
 * (食い違いの知らせが、読んだ内容より古い版で遅れて届いていることがある)
 */
function mergePolled(view: View, document: QaRecord, startedAt: number): View {
  if (startedAt < view.readAt) return view
  const conflicted = Object.values(view.edits).some(edit => edit.save === 'conflict')
  if (!conflicted && view.loaded.kind === 'loaded' && JSON.stringify(view.loaded.document) === JSON.stringify(document)) {
    return { ...view, readAt: startedAt }
  }
  return mergeFetched(view, document, startedAt, true)
}

const emptyView = (source: QaSource): View => ({
  key: source.key, loaded: { kind: 'loading' }, edits: {}, sending: false, readAt: 0,
})

const NO_COUNTS: QaCounts = { unanswered: 0, answered: 0, confirmed: 0, withdrawn: 0 }

/**
 * 画面を離れるときの保存。結果を画面に返す先は無いので、うまくいかなかった質問の番号だけを記録に残す。
 * 読めた内容で回答を受け付けない質問 (読めない質問・取り下げ・無くなった質問) の書きかけは送らない
 * (送信の前の保存と同じ。サーバーが断るだけなので。読めない質問の書きかけは画面に隠して残っている)
 */
function saveOnLeave(source: QaSource, edits: Record<string, Edit>, loaded: QaLoaded) {
  const open = loaded.kind === 'loaded'
    ? new Set(loaded.document.questions.filter(answerable).map(question => question.id))
    : undefined
  for (const [id, edit] of Object.entries(edits)) {
    // まだ読めていない (読めなかった) ときは確かめようがないので、今までどおり送る
    if (open && !open.has(id)) continue
    // 食い違いは選んでもらうまで書かない。保存中は、その要求のあとに書き足した分があるときだけ送る
    if (edit.save === 'conflict') continue
    if (edit.save === 'saving' ? edit.inFlight && sameAnswer(edit.draft, edit.inFlight) : !isDirty(edit)) continue
    source.save(id, toQaAnswer(edit.draft), edit.rev, true).then((result) => {
      if (result.kind !== 'saved') console.warn(`QA の ${id} の回答を、離れるときに保存できませんでした (${result.kind})`)
    }, (error: unknown) => {
      // keepalive は本文 64 KiB までなので、長い回答はここで失敗しうる。回答の中身は記録に出さない
      console.warn(`QA の ${id} の回答を、離れるときに保存できませんでした:`,
        error instanceof Error ? error.message : error)
    })
  }
}

function editOf(v: View, id: string): Edit | undefined {
  if (v.edits[id]) return v.edits[id]
  const entry = v.loaded.kind === 'loaded' ? v.loaded.document.questions.find(item => item.id === id) : undefined
  return entry?.kind === 'question' ? freshEdit(entry) : undefined
}
function updateEdit(v: View, id: string, change: (edit: Edit) => Edit): View {
  const edit = editOf(v, id)
  return edit ? { ...v, edits: { ...v.edits, [id]: change(edit) } } : v
}

type UseQaAnswersOptions = {
  source: QaSource
  /** エージェントが作業している。回答欄と送信は止めず、true から false に変わったとき (作業の終わり) に読み直す合図にだけ使う */
  working: boolean
  /** メッセージを送る。送れたら true */
  onSend: (text: string) => Promise<boolean>
  /** 送信を押せない、置き場所ごとの理由 (送り先が無い、など)。あれば足元に表示する */
  sendDisabledReason?: string
}

/** 本文と足元の表示に渡す、QA の記録 1 つぶんの状態と操作 */
export type QaAnswersState = {
  /** どの面談の状態か (QaSource の key)。画面の側で面談ごとの状態を切り替える鍵に使う */
  interview: string
  loaded: QaLoaded
  /** 回答欄に触れた質問だけを持つ。無い質問は、読んだ内容から回答欄の状態を作る */
  edits: Record<string, Edit>
  /** 読めた質問の数。読めなかったときは 0。読めない質問 (broken) は数えない */
  counts: QaCounts
  canSend: boolean
  sending: boolean
  sendNote?: string
  sendDisabledReason?: string
  send: () => Promise<void>
  onDraft: (id: string, text: string) => void
  onSelect: (id: string, selected: string[]) => void
  onSave: (id: string, answer: Answer, baseRev: string) => Promise<SaveOutcome>
  onAdopt: (id: string, current: QaQuestion) => void
}

export function useQaAnswers({ source, working, onSend, sendDisabledReason }: UseQaAnswersOptions): QaAnswersState {
  const { key } = source
  const [view, setView] = useState<View>(() => emptyView(source))
  // 宛先が変わったら読み直す。前の書きかけは持ち込まない (前の宛先へは、離れるときの保存で送る)
  if (view.key !== key) setView(emptyView(source))
  const { loaded } = view

  // 読み書きの相手は、描画のたびに作り直されてもよい (同じ key なら同じファイル)。
  // 読み書きは key ごとに最初に受け取った相手に固定する。保存や送信の途中でファイルが変わっても、
  // 始めたときのファイルへ書く (新しいファイルに前のファイルの回答を書かない)
  const [keyed, setKeyed] = useState(source)
  if (keyed.key !== key) setKeyed(source)
  // 離れるときの保存と送信は、外れたときや押した時点の状態を読むので、状態を ref に写しておく。
  // ファイルが変わったときも、片付けの時点ではまだ前のファイルの状態が入っている (effect の片付けは新しい effect より先に走る)
  const latest = useRef({ edits: view.edits, loaded: view.loaded })
  useEffect(() => { latest.current = { edits: view.edits, loaded: view.loaded } })

  // 作業の終わり (working が true から false) で取り直すための数。描画中に前の値と比べて増やす
  // (effect の中で state を変えると描画が 1 回余分に走るため)
  const [prevWorking, setPrevWorking] = useState(working)
  const [worksEnded, setWorksEnded] = useState(0)
  if (prevWorking !== working) {
    setPrevWorking(working)
    if (prevWorking && !working) setWorksEnded(worksEnded + 1)
  }
  // 取り直しの開始と保存の終わりの前後を比べるための時計
  const clock = useRef(0)

  useEffect(() => {
    // 取り直しの間は前の内容を出したままにし、古い要求の結果では上書きしない
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    let reading = true
    // 読み終わってから 2 秒待って次を読む。タブが隠れている間は休み、見えるようになったら onVisible が読む
    const rest = () => {
      reading = false
      if (!controller.signal.aborted && document.visibilityState === 'visible') timer = setTimeout(poll, POLL_MS)
    }
    // エージェントが作業の途中で足した質問を出すための読み直し。読めなかったら、表示中の内容を残して次の回を待つ
    const poll = () => {
      reading = true
      const startedAt = ++clock.current
      keyed.read(controller.signal).then((record) => {
        if (!controller.signal.aborted) setView(v => v.key === key ? mergePolled(v, record, startedAt) : v)
      }, () => {}).then(rest)
    }
    const onVisible = () => {
      clearTimeout(timer)
      if (!reading && document.visibilityState === 'visible') poll()
    }
    document.addEventListener('visibilitychange', onVisible)

    const startedAt = ++clock.current
    keyed.read(controller.signal).then(
      (record) => {
        if (!controller.signal.aborted) setView(v => v.key === key ? mergeFetched(v, record, startedAt) : v)
      },
      // 読めないときは、読めなかったことだけを出す。あとから始めた読み込みがもう入っていれば、古い読み込みの失敗で表示を消さない
      () => {
        if (!controller.signal.aborted) {
          setView(v => v.key === key && startedAt >= v.readAt ? { ...v, loaded: { kind: 'failed' }, readAt: startedAt } : v)
        }
      },
    ).then(rest)
    return () => {
      controller.abort()
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [key, keyed, worksEnded])

  // 書きかけを変える。保存中は終わってから、食い違いは選んでから次へ進む。それ以外は書き直したら改めて保存を待つ
  // (選択の変更はすぐ、自由入力は入力が止まってから。待ち方は回答欄が決める)
  const change = useCallback((id: string, draft: (previous: Answer) => Answer) => {
    setView(v => updateEdit(v, id, edit => ({
      ...edit, draft: draft(edit.draft),
      save: edit.save === 'saving' || edit.save === 'conflict' ? edit.save : 'idle',
    })))
  }, [])
  const onDraft = useCallback((id: string, text: string) => change(id, draft => ({ ...draft, text })), [change])
  const onSelect = useCallback((id: string, selected: string[]) => change(id, draft => ({ ...draft, selected })), [change])

  // 質問ごとの最後の保存の結果。送信の前に、保存中の質問はその終わりを待つ
  const inFlight = useRef(new Map<string, Promise<SaveOutcome>>())

  const onSave = useCallback((id: string, answer: Answer, baseRev: string): Promise<SaveOutcome> => {
    // 結果が返る前にファイルが変わっていたら、新しいファイルの画面には使わない
    const apply = (change: (v: View) => View) => setView(v => v.key === key ? change(v) : v)
    apply(v => updateEdit(v, id, edit => ({ ...edit, save: 'saving', error: undefined, inFlight: answer })))
    // 回答欄に「保存できませんでした」と「もう一度保存」を出し、入力は残す。message はその下に添える理由
    const failed = (message?: string): SaveOutcome => {
      apply(v => updateEdit(v, id, edit => ({ ...edit, save: 'failed', error: message, inFlight: undefined })))
      return { kind: 'failed' }
    }
    const outcome = keyed.save(id, toQaAnswer(answer), baseRev).then((result): SaveOutcome => {
      // 保存中に書き足された分は draft に残っているので、それと比べて次の保存を決める
      const done = (question: QaQuestion): SaveOutcome => {
        const savedAt = ++clock.current
        apply(v => updateEdit({ ...v, loaded: replaceQuestion(v.loaded, question) }, id, edit => ({
          draft: edit.draft, saved: answer, rev: question.rev, savedAt,
          save: sameAnswer(edit.draft, answer) ? 'saved' : 'idle',
        })))
        return { kind: 'saved', rev: question.rev }
      }
      if (result.kind === 'saved') return done(result.question)
      // 離れるときの保存など、同じ回答がすでに書かれていたなら食い違いではない
      if (sameAnswer(answerOf(result.current), answer)) return done(result.current)
      apply(v => updateEdit(v, id, edit => ({ ...edit, save: 'conflict', current: result.current, inFlight: undefined })))
      return { kind: 'conflict' }
    }, (error: unknown): SaveOutcome => failed(error instanceof Error ? error.message : String(error)))
    // 終わったあとも、次の保存で置き換わるまで残す。描画が追いつく前に送信を押されても、直前の失敗を見落とさない
    inFlight.current.set(`${key}\n${id}`, outcome)
    return outcome
  }, [key, keyed])

  const onAdopt = useCallback((id: string, current: QaQuestion) => {
    const savedAt = ++clock.current
    setView((v) => {
      // 画面に入っている質問の方が新しければ、そちらにそろえる。古い版で置き換えると、状況 (確定など) を戻してしまう
      const shown = v.loaded.kind === 'loaded' ? v.loaded.document.questions.find(item => item.id === id) : undefined
      const newest = shown?.kind === 'question' && olderRev(current.rev, shown.rev) ? shown : current
      return updateEdit({ ...v, loaded: replaceQuestion(v.loaded, newest) }, id, () => ({ ...freshEdit(newest), savedAt }))
    })
  }, [])

  useEffect(() => {
    const flush = () => saveOnLeave(keyed, latest.current.edits, latest.current.loaded)
    window.addEventListener('pagehide', flush)
    return () => {
      window.removeEventListener('pagehide', flush)
      flush()
    }
  }, [key, keyed])

  const { sending } = view

  // 数は読めた内容から出す。読めなかったときは 0 にする
  const questions = loaded.kind === 'loaded' ? loaded.document.questions : []
  const counts = loaded.kind === 'loaded' ? qaCounts(questions) : NO_COUNTS

  // 書きかけの回答も送る前に保存するので、回答済に数えて押せるようにする (自由入力が空で選択も無い書きかけは回答にならないので数えない)
  const draftAnswered = questions.some((entry) => {
    const edit = view.edits[entry.id]
    return answerable(entry) && edit !== undefined && isDirty(edit) && hasContent(edit.draft)
  })
  const canSend = (counts.answered > 0 || draftAnswered) && !sending && !sendDisabledReason

  async function send() {
    const sendKey = key
    const apply = (change: Partial<View>) => setView(v => v.key === sendKey ? { ...v, ...change } : v)
    const note = (sendNote?: string) => apply({ sendNote })
    apply({ sending: true, sendNote: undefined })
    try {
      // 1. 保存していない入力をすべて保存する。保存中のものは終わりを待ち、そのあとに書き足した分も保存する。
      // 取り下げや無くなった質問の書きかけは、取り直しで捨てているはずだが、残っていても保存しようとしない。
      // 読めない質問 (broken) の書きかけも保存しない
      const { edits, loaded: current } = latest.current
      const open = new Set(current.kind === 'loaded'
        ? current.document.questions.filter(answerable).map(question => question.id)
        : [])
      const targets = Object.entries(edits).filter(([id]) => open.has(id))
      const results = await Promise.all(targets.map(async ([id, edit]) => {
        // 食い違いは、どちらを残すかを利用者に選んでもらうまで送らない
        if (edit.save === 'conflict') return { id, ok: false }
        let rev = edit.rev
        if (edit.save === 'saving') {
          const pending = await inFlight.current.get(`${sendKey}\n${id}`)
          if (pending && pending.kind !== 'saved') return { id, ok: false }
          if (pending) rev = pending.rev
          if (edit.inFlight && sameAnswer(edit.draft, edit.inFlight)) return { id, ok: true }
        } else if (!isDirty(edit)) return { id, ok: true }
        return { id, ok: (await onSave(id, edit.draft, rev)).kind === 'saved' }
      }))
      const failed = results.filter(result => !result.ok).map(result => result.id)
      // 2. 失敗や食い違いがあれば送らない。質問ごとの表示 (保存できませんでした・食い違い) はそのまま残る
      if (failed.length) return note(`保存できなかった質問があります: ${failed.join(', ')}`)
      // 3. 取り直して、いまの状況 (保存で変わった状況を含む) で文面を作る
      const startedAt = ++clock.current
      let document: QaRecord
      try {
        document = await keyed.read()
      } catch {
        return note('QA の記録を再読み込みできなかったため、送れませんでした')
      }
      setView(v => v.key === sendKey ? mergeFetched(v, document, startedAt) : v)
      const text = answeredMessage(keyed.path, document.questions)
      if (!text) return note('送る回答がありません')
      // 4. 送る
      if (!await onSend(text).catch(() => false)) note('送れませんでした')
    } finally {
      apply({ sending: false })
    }
  }

  return {
    interview: view.key, loaded, edits: view.edits, counts, canSend, sending, sendNote: view.sendNote, sendDisabledReason,
    send, onDraft, onSelect, onSave, onAdopt,
  }
}
