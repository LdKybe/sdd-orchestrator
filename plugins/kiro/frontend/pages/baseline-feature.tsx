import { Link, useLoaderData, useParams, type LoaderFunctionArgs } from 'react-router'

import { HttpError } from '@/lib/api'
import { fetchBaselineDocument, fetchBaselineFeature, type BaselineDetail, type SpecDocument } from '../api'
import { DocView } from '../components/doc-view'
import { NotFound } from '../components/not-found'
import { WorktreeNote } from '../components/worktree-note'
import { catchNotFound, isNotFound, type NotFoundData } from '../lib/not-found'
import { baselinePath, specPath } from '../lib/specs'

/** agent は `?agent=<id>` で開いたときの、読み先の会話の id (その作業用フォルダの写しを読む) */
type BaselineFeatureData = { feature: BaselineDetail; document: SpecDocument; agent?: string }

/** 書類の切り替えの列での呼び名 (アドレスの名前は requirements.md・design.md のまま) */
const DOCUMENT_LABELS: Record<string, string> = { 'requirements.md': '要件', 'design.md': '設計' }

/**
 * 正の書類の機能の画面の読み出し。機能の詳細を取り、`:doc` の書類 (無ければ先頭の書類) を読む。
 * `:doc` が読める書類に無ければ本文を取りに行かず 404 にする。404 は投げずに印にし、画面の中で「見つかりません」を出す
 */
// loader はページと同じファイルが公開する。プラグインの宣言 (index.tsx) とページのテストが登録する
// oxlint-disable-next-line react/only-export-components
export const baselineFeatureLoader = (args: LoaderFunctionArgs): Promise<BaselineFeatureData | NotFoundData> =>
  catchNotFound(() => loadFeature(args))

async function loadFeature({ params, request }: LoaderFunctionArgs): Promise<BaselineFeatureData> {
  const project = params.project!
  const agent = new URL(request.url).searchParams.get('agent') || undefined
  const feature = await fetchBaselineFeature(project, params.feature!, request.signal, agent)
  const name = params.doc ?? feature.documents[0]
  if (name === undefined || !feature.documents.includes(name)) {
    throw new HttpError(`baseline/${params.feature!}/documents/${name}`, 404)
  }
  const document = await fetchBaselineDocument(project, feature.name, name, request.signal, agent)
  return { feature, document, agent }
}

/**
 * 正の書類の機能の画面: 見出し (機能の名前と題)、写しの知らせ、「要件」「設計」の切り替えと本文、
 * 本文のあとに「変えたスペック」。読むだけで、書き換える操作は置かない (4.1)。
 * `?agent=` で開いたときは、書類の切り替えとスペックのリンクに同じ `?agent=` を付ける (3.6)
 */
export function BaselineFeaturePage() {
  const data = useLoaderData() as BaselineFeatureData | NotFoundData
  const { project } = useParams() as { project: string }
  if (isNotFound(data)) return <NotFound project={project} />
  const { feature, document, agent } = data
  const documents = feature.documents.map((name) => ({
    name, to: baselinePath(project, feature.name, name, agent), label: DOCUMENT_LABELS[name],
  }))
  const specLink = (spec: string) => (
    <Link to={specPath(project, spec, undefined, agent)}
      className="break-all font-mono text-sm underline underline-offset-4 hover:text-foreground">
      {spec}
    </Link>
  )

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 p-4 md:p-6">
        <header className="flex min-w-0 flex-col gap-2">
          {/* 長い名前は折り返し、横にはみ出さない */}
          <h1 className="min-w-0 break-all text-xl font-semibold tracking-tight">{feature.name}</h1>
          {feature.title && <p className="min-w-0 text-sm text-muted-foreground [overflow-wrap:anywhere]">{feature.title}</p>}
          <WorktreeNote agent={agent} />
        </header>
        <DocView documents={documents} current={document.name} text={document.text} />
        {feature.changes.length > 0 && (
          <section aria-labelledby="baseline-changes" className="flex min-w-0 flex-col gap-2 border-t pt-4">
            <h2 id="baseline-changes" className="text-base font-semibold">変更したスペック</h2>
            <ul className="flex min-w-0 flex-col gap-2">
              {feature.changes.map((change) => (
                <li key={`${change.revision}:${change.spec}`} className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-1">
                  <span className="shrink-0 text-sm text-muted-foreground">{change.revision} 回目</span>
                  {specLink(change.spec)}
                  {change.seeded_from.length > 0 && (
                    <span className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-1">
                      <span className="text-xs text-muted-foreground">まとめた元</span>
                      {change.seeded_from.map((spec) => <span key={spec}>{specLink(spec)}</span>)}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </div>
  )
}
