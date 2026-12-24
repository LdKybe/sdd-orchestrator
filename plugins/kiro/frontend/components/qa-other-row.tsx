import { useId, useImperativeHandle, useRef, type Ref } from 'react'

import { Textarea } from '@/components/ui/textarea'
import { choiceMark, choiceMarkClass } from '../lib/qa'

// 選択肢の並びの最後に置く「その他」の行。自由入力をこの行の中に置く。
// 画面の幅によらず同じ形にする: 先頭に選んだかどうかの印、続けて「その他」の文字、その下にいつも見える入力欄 (5.1)。
// 選んだ状態は保存する値を増やさず、自由入力が空でないかで決める。書き始めると選んだ状態、すべて消すと外れる。
// 印と「その他」の文字を押すと、入力欄にフォーカスする。
// 「1 つだけ」と「複数可」の違い (ほかの選択を外すか) は使う側が持ち、ここでは選び方を印の形にしか使わない

export type OtherRowProps = {
  /** 質問の番号 */
  id: string
  /** 自由入力 (edit.draft.text) */
  text: string
  /** 印の形。'single' は丸、'multi' は四角 */
  select: 'single' | 'multi'
  disabled: boolean
  onDraft: (id: string, text: string) => void
  /** 欄を離れたときの保存 */
  onBlur: () => void
  /** 自由入力が「空 → 空でない」になった。onDraft と同じ出来事の中で呼ぶ */
  onPicked: () => void
  ref?: Ref<OtherRowHandle>
}

/** 外から「その他」を外す (「1 つだけ」でほかの選択肢を選んだとき) ための口 */
export type OtherRowHandle = { clear: () => void }

// 空白だけの文章は空として扱う (保存の側の hasContent と同じ)
const filled = (text: string) => text.trim() !== ''

export function OtherRow({ id, text, select, disabled, onDraft, onBlur, onPicked, ref }: OtherRowProps) {
  const fieldId = useId()
  const field = useRef<HTMLTextAreaElement>(null)
  const on = filled(text)

  useImperativeHandle(ref, () => ({
    // 外すと、書いてあった内容を回答に含めない (自由入力を空にする)
    clear: () => { if (on) onDraft(id, '') },
  }))

  const change = (next: string) => {
    onDraft(id, next)
    if (!filled(text) && filled(next)) onPicked()
  }

  return <div data-testid="qa-other-row" data-state={on ? 'on' : 'off'}
    className="min-w-0 space-y-1.5 px-2.5 py-2 has-checked:bg-muted">
    <div className="flex min-w-0 items-start gap-2.5">
      {/* 印は選んだかどうかを見せるだけ。押しても外れず、入力欄にフォーカスする */}
      <input type="checkbox" aria-label="その他" className={choiceMarkClass(select)} data-mark={choiceMark(select)}
        checked={on} disabled={disabled} onChange={() => field.current?.focus()} />
      <label htmlFor={fieldId} className="min-w-0 flex-1 cursor-text font-semibold">その他</label>
    </div>
    {/* 印の幅と間 (size-4 + gap-2.5) だけ下げ、入力欄を「その他」の文字にそろえる */}
    <div className="pl-6.5">
      <Textarea ref={field} id={fieldId} rows={1} value={text} disabled={disabled} placeholder="選択肢に無い回答を入力"
        aria-label={`${id} の回答`} className="min-h-9"
        onChange={event => change(event.target.value)} onBlur={onBlur} />
    </div>
  </div>
}
