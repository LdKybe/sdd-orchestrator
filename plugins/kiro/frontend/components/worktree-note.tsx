import { useEffect, useState } from 'react'
import { GitBranch } from 'lucide-react'

import { useSpecScreensHost } from '../lib/host'

/**
 * 作業用フォルダの写しを開いているときに、本体ではなくそのブランチの作業中の写しだと分かるようにする知らせ。
 * スペックの画面と正の書類の画面が共用する。agent (`?agent=<id>` の id) が無ければ何も出さない。
 * ブランチの名前は表示のためだけに、画面を描いたあとで読む。読めなければ名前を省く
 */
export function WorktreeNote({ agent }: { agent?: string }) {
  const { fetchBranch } = useSpecScreensHost()
  const [read, setRead] = useState<{ agent: string; branch: string | null } | null>(null)
  useEffect(() => {
    if (!agent || !fetchBranch) return
    const controller = new AbortController()
    fetchBranch(agent, controller.signal).catch(() => null).then((branch) => {
      if (!controller.signal.aborted) setRead({ agent, branch })
    })
    return () => controller.abort()
  }, [agent, fetchBranch])
  if (!agent) return null
  const branch = read?.agent === agent ? read.branch : null
  return (
    <p className="flex min-w-0 items-center gap-1 text-sm text-muted-foreground">
      <GitBranch className="size-4 shrink-0" aria-hidden="true" />
      <span className="min-w-0 [overflow-wrap:anywhere]">
        {branch
          ? <>ブランチ <span className="font-mono text-foreground">{branch}</span> のコピーです</>
          : <>エージェントのワークツリーのコピーです</>}
      </span>
    </p>
  )
}
