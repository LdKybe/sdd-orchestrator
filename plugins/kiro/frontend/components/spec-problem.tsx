import { Link, useRevalidator } from 'react-router'

import { Button } from '@/components/ui/button'
import type { SpecProblem } from '../lib/spec-action'

/** 仕事が別のフォルダで進んでいるスペックへのリンク */
export function WorkingSpecLink({ to }: { to: string }) {
  return (
    <p className="text-sm">
      このスペックは、別のフォルダで作業中です。{' '}
      <Link to={to} className="font-medium underline underline-offset-4 hover:text-foreground">作業中のスペックを開く</Link>
    </p>
  )
}

/** スペックに書き込めなかった理由と、次にできること */
export function SpecProblemNote({ problem, onReload }: { problem: SpecProblem | null; onReload: () => void }) {
  const { revalidate } = useRevalidator()
  if (!problem) return null
  if (problem.kind === 'moved') return <div role="alert"><WorkingSpecLink to={problem.to} /></div>
  return (
    <div role="alert" className="flex min-w-0 flex-wrap items-center gap-2 text-sm text-destructive">
      <p className="min-w-0 [overflow-wrap:anywhere]">{problem.text}</p>
      {problem.kind === 'stale' && (
        <Button type="button" size="sm" variant="outline" onClick={() => { void revalidate().then(onReload) }}>再読み込み</Button>
      )}
    </div>
  )
}
