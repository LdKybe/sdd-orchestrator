import { useState, type FormEvent } from 'react'

import { Button } from '@/components/ui/button'
import { saveImplFlow, type ImplFlow } from '../api'

type Choice = { value: string; title: string; note?: string }

// 値の綴りは .kiro/settings/impl-flow.yaml と実装のスキル (/kiro:impl) に合わせる。最初の物が既定
const IMPLEMENTERS: Choice[] = [
  { value: 'main', title: '会話のエージェントが自分で実装する', note: '前のタスクで分かったことを次に使えます。' },
  {
    value: 'subagent',
    title: 'タスクごとに別のエージェントに任せる',
    note: '会話は短く保てますが、毎回スペックとコードを改めて読み込む分、時間とトークンがかかります。',
  },
]
const REVIEWS: Choice[] = [
  { value: 'major', title: '大きなタスク（1、2 など）が終わるごと', note: '小さな変更では、実装のあとに変更の全体を 1 回レビューします。' },
  { value: 'task', title: '小さなタスク（1.1、1.2 など）が終わるごと', note: '誤りに早く気づけますが、レビューの回数が増えます。小さな変更では、実装のあとに変更の全体を 1 回レビューします。' },
  { value: 'none', title: '途中ではレビューしない', note: '最後の全体の検証だけ行います。' },
]

/**
 * プロジェクトの設定の画面の「実装の進め方」の欄。設定のファイルを書くだけで、コミットはしない。
 */
export function ImplFlowSettings({ project, initial }: { project: string; initial: ImplFlow }) {
  const [flow, setFlow] = useState(initial)
  const [implementer, setImplementer] = useState(initial.implementer.value)
  const [review, setReview] = useState(initial.review.value)
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')

  function choose(set: (value: string) => void, value: string) {
    set(value)
    setSaved(false)
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setSaved(false)
    try {
      const next = await saveImplFlow(project, implementer, review)
      setFlow(next)
      setImplementer(next.implementer.value)
      setReview(next.review.value)
      setSaved(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-4 rounded-xl border bg-card p-4">
      <div className="flex flex-col gap-1">
        <h2 className="font-medium">実装の進め方</h2>
        <p className="text-sm text-muted-foreground">
          スペックの実装（/kiro:impl）を、エージェントがどう進めるかを決めます。呼ぶときに指定すると、その回だけ変更できます。
        </p>
      </div>
      {flow.problems.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm text-destructive">
          {flow.problems.map((problem) => <li key={problem.key + problem.reason}>{problem.reason}</li>)}
        </ul>
      )}
      <Choices legend="だれが実装するか" name="implementer" choices={IMPLEMENTERS} value={implementer}
        onChange={(value) => choose(setImplementer, value)} />
      <Choices legend="いつレビューするか" name="review" choices={REVIEWS} value={review}
        onChange={(value) => choose(setReview, value)} />
      <p className="text-xs text-muted-foreground">レビューは、実装したエージェントとは別のエージェントが行います。</p>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={busy}>保存</Button>
        {saved && <span role="status" className="text-sm text-muted-foreground">保存しました</span>}
      </div>
    </form>
  )
}

function Choices({ legend, name, choices, value, onChange }: {
  legend: string
  name: string
  choices: Choice[]
  value: string
  onChange: (value: string) => void
}) {
  return (
    <fieldset className="flex min-w-0 flex-col gap-2">
      <legend className="mb-1 text-sm font-medium">{legend}</legend>
      {choices.map((choice, index) => (
        <label key={choice.value} className="flex items-start gap-2 text-sm">
          <input type="radio" name={name} value={choice.value} checked={value === choice.value}
            onChange={() => onChange(choice.value)} className="mt-1 size-4 shrink-0 accent-primary" />
          <span className="min-w-0 [overflow-wrap:anywhere]">
            {choice.title}{index === 0 && '（既定）'}
            {choice.note && <span className="block text-xs text-muted-foreground">{choice.note}</span>}
          </span>
        </label>
      ))}
    </fieldset>
  )
}
