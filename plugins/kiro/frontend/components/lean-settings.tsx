import { useState, type FormEvent } from 'react'

import { Button } from '@/components/ui/button'
import { saveLeanSetting, type LeanSetting } from '../api'

// 値は .kiro/settings/lean.yaml の enabled と、kiro のスキルの決まり (lean-model.md) に合わせる。最初の物が既定
const CHOICES: { value: boolean; title: string; note: string }[] = [
  {
    value: true,
    title: '使う',
    note: '計算や判定の決まりを追加するスペックで、決まりを Lean で書いて証明します。ツールが無いプロジェクトでは、最初に必要になったスペックがツールを入れます。',
  },
  {
    value: false,
    title: '使わない',
    note: 'どのスペックも Lean で証明しません。スペックを書く途中で、Lean を使うかを尋ねることもありません。',
  },
]

/**
 * プロジェクトの設定の画面の「Lean による証明」の欄。設定のファイルを書くだけで、コミットはしない。
 */
export function LeanSettings({ project, initial }: { project: string; initial: LeanSetting }) {
  const [setting, setSetting] = useState(initial)
  const [enabled, setEnabled] = useState(initial.enabled.value)
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')

  function choose(value: boolean) {
    setEnabled(value)
    setSaved(false)
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setSaved(false)
    try {
      const next = await saveLeanSetting(project, enabled)
      setSetting(next)
      setEnabled(next.enabled.value)
      setSaved(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-4 rounded-xl border bg-card p-4">
      <h2 className="font-medium">Lean による証明</h2>
      {setting.problems.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm text-destructive">
          {setting.problems.map((problem) => <li key={problem.key + problem.reason}>{problem.reason}</li>)}
        </ul>
      )}
      <fieldset className="flex min-w-0 flex-col gap-2">
        <legend className="sr-only">Lean による証明</legend>
        {CHOICES.map((choice, index) => (
          <label key={String(choice.value)} className="flex items-start gap-2 text-sm">
            <input type="radio" name="lean-enabled" value={String(choice.value)} checked={enabled === choice.value}
              onChange={() => choose(choice.value)} className="mt-1 size-4 shrink-0 accent-primary" />
            <span className="min-w-0 [overflow-wrap:anywhere]">
              {choice.title}{index === 0 && '（既定）'}
              <span className="block text-xs text-muted-foreground">{choice.note}</span>
            </span>
          </label>
        ))}
      </fieldset>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={busy}>保存</Button>
        {saved && <span role="status" className="text-sm text-muted-foreground">保存しました</span>}
      </div>
    </form>
  )
}
