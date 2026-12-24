import { FileText, MessageSquareText } from 'lucide-react'
import { Link, useLoaderData, useParams, type LoaderFunctionArgs } from 'react-router'

import { fetchQaRows, fetchSpec, type QaRow, type SpecDetail } from '../api'
import { NotFound } from '../components/not-found'
import { SpecBackButton } from '../components/spec-back-button'
import { WorkingSpecLink } from '../components/spec-problem'
import { SpecQa } from '../components/spec-qa'
import { WorktreeNote } from '../components/worktree-note'
import { catchNotFound, isNotFound, type NotFoundData } from '../lib/not-found'
import { qaPath, specPath, workAgent, workingElsewhere } from '../lib/specs'
import { formatUpdated } from '@/lib/format'
import { cn } from '@/lib/utils'

/** QA の一覧の読み出し。プロジェクトが無ければ (404)、画面の中で「見つかりません」を出す */
// loader はページと同じファイルが公開する。プラグインの宣言 (index.tsx) とページのテストが登録する
// oxlint-disable-next-line react/only-export-components
export const qaLoader = ({ params, request }: LoaderFunctionArgs): Promise<QaRow[] | NotFoundData> =>
  catchNotFound(() => fetchQaRows(params.project!, request.signal))

/** プロジェクトの QA の一覧: 受け取った順 (未回答のある物が先、更新の新しい順) に、名前・未回答の数・更新日時を並べる */
export function QaPage() {
  const data = useLoaderData() as QaRow[] | NotFoundData
  const { project } = useParams() as { project: string }
  if (isNotFound(data)) return <NotFound project={project} />
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 p-4 md:p-6">
        <h1 className="text-xl font-semibold tracking-tight">QA</h1>
        {data.length === 0 ? (
          <p className="rounded-xl border border-dashed px-4 py-8 text-center text-sm text-muted-foreground">QA はありません</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {data.map((row) => (
              <li key={row.name}>
                <Link to={qaPath(project, row.name, workAgent(row.work))}
                  className="flex min-w-0 flex-col gap-2 rounded-xl border bg-card p-4 transition-colors hover:bg-muted/60">
                  <span className="flex min-w-0 items-start gap-2 font-medium">
                    <MessageSquareText className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                    <span className="min-w-0 break-all">{row.name}</span>
                  </span>
                  <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                    <span className={cn('tabular-nums', row.unanswered > 0 && 'rounded-md bg-primary px-2 py-0.5 font-medium text-primary-foreground')}>
                      未回答 {row.unanswered} 件
                    </span>
                    <span className="tabular-nums">全 {row.total} 件</span>
                    <span>更新 <span className="tabular-nums">{formatUpdated(row.updated_at)}</span></span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

type QaSpecData = { spec: SpecDetail; agent?: string }

/** 回答の画面の読み出し。QA の記録は回答欄が自分で読むので、スペックの詳細だけを取る */
// oxlint-disable-next-line react/only-export-components
export const qaSpecLoader = ({ params, request }: LoaderFunctionArgs): Promise<QaSpecData | NotFoundData> => {
  const agent = new URL(request.url).searchParams.get('agent') || undefined
  return catchNotFound(async () => ({ spec: await fetchSpec(params.project!, params.spec!, request.signal, agent), agent }))
}

/**
 * スペック 1 つの QA の回答の画面。回答欄と送信は、スペックの画面の QA と同じ部品を使う。
 * 送信の帯は、このスクロールする枠の下に留まる (sticky)。枠と帯の間に overflow を持つ要素を入れない
 */
export function QaSpecPage() {
  const data = useLoaderData() as QaSpecData | NotFoundData
  const { project } = useParams() as { project: string }
  if (isNotFound(data)) return <NotFound project={project} />
  const { spec, agent } = data
  const working = workingElsewhere(spec.work, agent)
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-2 p-4 md:p-6">
        <header className="flex min-w-0 flex-col gap-2">
          <div className="flex min-w-0 items-start justify-between gap-2">
            <h1 className="min-w-0 break-all text-xl font-semibold tracking-tight">{spec.name} の QA</h1>
            <SpecBackButton />
          </div>
          <Link to={specPath(project, spec.name, undefined, agent)}
            className="flex items-center gap-1 self-start text-sm font-medium text-muted-foreground underline underline-offset-4 hover:text-foreground">
            <FileText className="size-4" aria-hidden="true" />スペックを開く
          </Link>
          <WorktreeNote agent={agent} />
        </header>
        {working === undefined
          ? <SpecQa project={project} spec={spec.name} agent={agent} pathOf={(at) => qaPath(project, spec.name, at)} />
          : <WorkingSpecLink to={qaPath(project, spec.name, working)} />}
      </div>
    </div>
  )
}
