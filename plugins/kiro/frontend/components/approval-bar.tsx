import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { approveSpec, MAX_REVISION_CHARS, requestSpecRevision, type SpecDetail, type SpecRevision } from '../api'
import { useNotifier } from '../lib/notify'
import { useSpecAction } from '../lib/spec-action'
import { specPath, workingElsewhere } from '../lib/specs'
import { NoticeLine } from './notice-line'
import { SpecProblemNote, WorkingSpecLink } from './spec-problem'

/** 承認と修正の依頼を出す書類 */
export const REQUIREMENTS = 'requirements.md'

type ApprovalProps = {
  project: string
  spec: SpecDetail
  /** 作業用フォルダの写しを開いているときの、会話の id */
  agent?: string
  /** 開いている書類 */
  current?: string
}

/** 要件のほかの書類を開いているときに、承認待ちか修正の依頼の途中であることと、要件へのリンクを出す */
export function ApprovalPending({ project, spec, agent, current }: ApprovalProps) {
  if (current === REQUIREMENTS || !(spec.waits.approval || spec.revision)) return null
  return (
    <p className="flex min-w-0 flex-wrap gap-x-2 rounded-lg border bg-muted/40 px-3 py-2 text-sm">
      <span>{spec.waits.approval ? '要件の承認を待っています' : '要件の修正を依頼しました'}</span>
      <Link to={specPath(project, spec.name, REQUIREMENTS, agent)} className="font-medium underline underline-offset-4">要件を開く</Link>
    </p>
  )
}

/**
 * 要件の書類の下に留める帯: 承認と修正の依頼、書いたあとの通知の結果。待ちが無くなっても、この画面で操作した結果は残す。
 * 書類を切り替えても書きかけを保つよう、画面は書類によらず同じ場所に置き、スペックごとの key を付ける
 */
export function ApprovalBar(props: ApprovalProps & { onChange: (spec: SpecDetail) => void }) {
  const [acted, setActed] = useState(false)
  const { spec, onChange } = props
  if (spec.archived_at || !(acted || spec.waits.approval || spec.revision)) return null
  return <ApprovalControls {...props} onChange={(next) => { setActed(true); onChange(next) }} />
}

function ApprovalControls({ project, spec, agent, current, onChange }: ApprovalProps & { onChange: (spec: SpecDetail) => void }) {
  const action = useSpecAction({ project, spec: spec.name, agent, doc: REQUIREMENTS, onChange })
  const notifier = useNotifier(project, spec.name, agent)
  const [draft, setDraft] = useState<string | null>(null)
  const folder = `.kiro/specs/${spec.name}`

  async function approve() {
    const next = await action.run(() => approveSpec(project, spec.name, spec.requirements_rev, agent))
    if (next) await notifier.notify(
      `画面で、${folder}/requirements.md の要件を承認しました。承認は ${folder}/spec.json に記録しました。続きを進めてください。`)
  }

  async function revise(text: string) {
    const next = await action.run(() => requestSpecRevision(project, spec.name, spec.requirements_rev, text, agent))
    if (!next) return
    setDraft(null)
    const file = next.revision?.file ?? `${folder}/revisions`
    await notifier.notify(
      `画面で、${folder}/requirements.md の要件の修正を依頼しました。修正点は ${file} に書いてあります。`
      + '要件を直し、レビューが済んだら、最後にこのファイルの status を「対処済」にし、handled_at に時刻、response にどう直したかを、Write か Edit で書いてください。')
  }

  if (current !== REQUIREMENTS) return null
  // 仕事が別の作業用フォルダで進んでいるなら、ここに書いても届かないので、操作の代わりにリンクを出す
  const working = workingElsewhere(spec.work, agent)
  if (spec.waits.approval && working !== undefined) {
    return <Bar><WorkingSpecLink to={specPath(project, spec.name, REQUIREMENTS, working)} /></Bar>
  }
  return (
    <Bar>
      {spec.revision && <OpenRevision revision={spec.revision} />}
      {!spec.revision && !spec.waits.approval && spec.approvals?.requirements && <p className="text-sm font-medium">要件を承認しました</p>}
      {spec.waits.approval && (draft === null ? (
        <div className="flex flex-wrap items-center gap-2">
          <p className="min-w-0 grow text-sm">要件の承認を待っています</p>
          <Button type="button" size="sm" variant="outline" disabled={action.busy} onClick={() => setDraft('')}>修正を依頼</Button>
          <Button type="button" size="sm" disabled={action.busy} onClick={() => void approve()}>承認する</Button>
        </div>
      ) : (
        <form className="flex flex-col gap-2" onSubmit={(event) => { event.preventDefault(); void revise(draft) }}>
          <Textarea aria-label="要件の修正点" placeholder="直してほしい点を書いてください" className="max-h-[30dvh]"
            maxLength={MAX_REVISION_CHARS} value={draft} onChange={(event) => setDraft(event.target.value)} />
          <div className="flex flex-wrap justify-end gap-2">
            <Button type="button" size="sm" variant="ghost" disabled={action.busy} onClick={() => setDraft(null)}>キャンセル</Button>
            <Button type="submit" size="sm" disabled={action.busy || draft.trim() === ''}>依頼を送る</Button>
          </div>
        </form>
      ))}
      <SpecProblemNote problem={action.problem} onReload={action.clear} />
      {!spec.waits.approval && <NoticeLine notifier={notifier} />}
    </Bar>
  )
}

function Bar({ children }: { children: ReactNode }) {
  return (
    <div role="group" aria-label="要件の承認"
      className="sticky bottom-0 z-10 flex min-w-0 flex-col gap-2 border-t bg-background px-3 py-3">
      {children}
    </div>
  )
}

/** 対処の済んでいない修正の依頼。読めないファイルは、名前を出して直せるようにする */
function OpenRevision({ revision: { file, text } }: { revision: SpecRevision }) {
  if (text === null) {
    return <p className="text-sm text-destructive [overflow-wrap:anywhere]">修正の依頼を読み込めません: {file}</p>
  }
  return (
    <>
      <p className="text-sm font-medium">修正を依頼しました</p>
      <p className="max-h-[30dvh] overflow-y-auto text-sm whitespace-pre-wrap text-muted-foreground [overflow-wrap:anywhere]">{text}</p>
    </>
  )
}
