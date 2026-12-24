import { useState } from 'react'
import { Link, useLoaderData, useParams, type LoaderFunctionArgs } from 'react-router'

import { ApprovalBar, ApprovalPending } from '../components/approval-bar'
import { ArchiveButton } from '../components/archive-button'
import { DocView } from '../components/doc-view'
import { SpecProgress } from '../components/spec-progress'
import { SpecQa } from '../components/spec-qa'
import { HttpError } from '@/lib/api'
import { fetchSpec, fetchSpecDocument, type SpecDetail, type SpecDocument } from '../api'
import { NotFound } from '../components/not-found'
import { catchNotFound, isNotFound, type NotFoundData } from '../lib/not-found'
import { SpecBackButton } from '../components/spec-back-button'
import { WorktreeNote } from '../components/worktree-note'
import { WorkingSpecLink } from '../components/spec-problem'
import { baselinePath, specPath, workingElsewhere } from '../lib/specs'

/** agent は `?agent=<id>` で開いたときの、読み先の会話の id (その作業用フォルダの写しを読む) */
type SpecData = { spec: SpecDetail; document: SpecDocument | null; agent?: string }

/** QA の記録を表す書類の名前 (backend の specs.QA_DOCUMENT)。選ぶと本文の代わりに回答欄を出す。本文の口 (documents/qa) は無い */
const QA_DOCUMENT = 'qa'
/** 書類の切り替えの列での QA の記録の呼び名 (アドレスの名前は qa のまま) */
const QA_LABEL = 'QA'

/**
 * YAML の書類 (QA の記録の一覧のファイル) は、Markdown として読まず、そのままの文字をコードの枠で見せる
 * (`#` のコメントが見出しにならないように)。本文の中のどのバッククォートの並びよりも長い囲いを使う
 */
function displayText(document: SpecDocument): string {
  if (!document.name.endsWith('.yaml')) return document.text
  const longest = Math.max(0, ...(document.text.match(/`+/g) ?? []).map((run) => run.length))
  const fence = '`'.repeat(Math.max(3, longest + 1))
  return `${fence}yaml\n${document.text.replace(/\n$/, '')}\n${fence}`
}

/**
 * スペックの書類の画面の読み出し。スペックの詳細を取り、`:doc` の書類 (無ければ書類の一覧の先頭) を読む。
 * 書類が 1 つも無ければ document は null。QA の記録 (qa) は本文を取りに行かず、名前だけを持つ (回答欄が自分で読む)。
 * 404 (スペックや書類が無い) は投げずに印にし、画面の中で「見つかりません」を出す。
 * 担当の会話は待たない。画面を描いたあとに「会話に戻る」(SpecBackButton) が担当の口 (/owner) へ取りに行く
 */
// loader はページと同じファイルが公開する。プラグインの宣言 (index.tsx) とページのテストが登録する
// oxlint-disable-next-line react/only-export-components
export const specLoader = (args: LoaderFunctionArgs): Promise<SpecData | NotFoundData> => catchNotFound(() => loadSpec(args))

async function loadSpec({ params, request }: LoaderFunctionArgs): Promise<SpecData> {
  const project = params.project!
  const agent = new URL(request.url).searchParams.get('agent') || undefined
  const spec = await fetchSpec(project, params.spec!, request.signal, agent)
  const name = params.doc ?? spec.documents[0]
  if (name === undefined) return { spec, document: null, agent }
  if (name === QA_DOCUMENT) {
    // QA の記録が無いスペックで qa を指したときは、ほかの書類と同じく 404 にする
    if (!spec.documents.includes(QA_DOCUMENT)) throw new HttpError(`${params.spec!}/documents/${name}`, 404)
    return { spec, document: { name, text: '' }, agent }
  }
  const document = await fetchSpecDocument(project, params.spec!, name, request.signal, agent)
  return { spec, document, agent }
}

/**
 * スペックの書類の画面: 進み具合、書類の切り替え、本文を出す。
 * 書類が QA の記録 (qa) のときだけ、本文の代わりに QA の枠 (回答欄と送信の帯) を置く。一覧のファイルと旧い qa.md は読むだけの書類。
 * 書き換える操作は、要件の承認と修正の依頼、アーカイブとその取り消し、QA への回答だけ。書いたあとは返った詳細を使い、本文は
 * 取り直さない (開いている間に本文を取り直す仕組みも置かない)。
 * QA の枠の送信の帯は、このスクロールする枠の下に留まる (sticky)。枠と帯の間に overflow を持つ要素を入れない
 */
export function SpecPage() {
  const data = useLoaderData() as SpecData | NotFoundData
  const { project } = useParams() as { project: string }
  // この画面で書いたあとの詳細。読み直したら (loader の返す物が替わったら) 使わない
  const [written, setWritten] = useState<{ over: unknown; spec: SpecDetail } | null>(null)
  if (isNotFound(data)) return <NotFound project={project} />
  const { document, agent } = data
  const spec = written?.over === data ? written.spec : data.spec
  // 要件の版は、表示している本文を読んだときの物を保つ。返った版に替えると、読んでいない要件を承認できてしまう
  const onChange = (next: SpecDetail) =>
    setWritten({ over: data, spec: { ...next, requirements_rev: data.spec.requirements_rev } })
  // スペックや写しが変わったら、書きかけと通知の結果を持ち込まない
  const key = JSON.stringify([project, spec.name, agent ?? ''])
  const working = workingElsewhere(spec.work, agent)
  const documents = spec.documents.map((name) => ({
    name, to: specPath(project, spec.name, name, agent), label: name === QA_DOCUMENT ? QA_LABEL : undefined,
  }))

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 p-4 md:p-6">
        <header className="flex min-w-0 flex-col gap-2">
          {/* 長い名前は折り返し、横にはみ出さない */}
          {/* 「会話に戻る」は本体の上部のバーにあったときと同じ条件と文言で、見出しの行に置く */}
          <div className="flex min-w-0 items-start justify-between gap-2">
            <h1 className="min-w-0 break-all text-xl font-semibold tracking-tight">{spec.name}</h1>
            <SpecBackButton />
          </div>
          <SpecProgress spec={spec} />
          {/* 反映した先の正の書類へのリンク (3.3、3.4)。写しを開いているときは同じ写しへ (3.5)。狭い幅では折り返す */}
          {spec.baseline_reflected.length > 0 && (
            <p className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-1 text-sm">
              <span className="text-muted-foreground">現行仕様:</span>
              {spec.baseline_reflected.map((feature) => (
                <Link key={feature} to={baselinePath(project, feature, undefined, agent)}
                  className="break-all font-medium underline underline-offset-4 hover:text-foreground">
                  {feature}
                </Link>
              ))}
            </p>
          )}
          {/* ワークツリーの会話から開いたときは、本体ではなくそのブランチの作業中の写しだと分かるようにする */}
          <WorktreeNote agent={agent} />
          <ArchiveButton key={key} project={project} spec={spec} agent={agent} doc={document?.name} onChange={onChange} />
          <ApprovalPending project={project} spec={spec} agent={agent} current={document?.name} />
        </header>
        {document?.name === QA_DOCUMENT ? (
          // 回答欄は QA の記録をプロジェクト単位の口で読むので、loader は本文を取りに行かない
          <DocView documents={documents} current={document.name}>
            {working === undefined
              ? <SpecQa project={project} spec={spec.name} agent={agent} pathOf={(at) => specPath(project, spec.name, QA_DOCUMENT, at)} />
              : <WorkingSpecLink to={specPath(project, spec.name, QA_DOCUMENT, working)} />}
          </DocView>
        ) : document ? (
          <DocView documents={documents} current={document.name} text={displayText(document)} />
        ) : (
          <p className="rounded-xl border border-dashed px-4 py-8 text-center text-sm text-muted-foreground">
            ドキュメントがありません
          </p>
        )}
        <ApprovalBar key={key} project={project} spec={spec} agent={agent} current={document?.name} onChange={onChange} />
      </div>
    </div>
  )
}
