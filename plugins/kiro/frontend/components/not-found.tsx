import { Link } from 'react-router'

import { specsPath } from '../lib/specs'

/** 無い物を開いたときの表示。本体の画面にあったときと同じ文言とリンク */
export function NotFound({ project }: { project: string }) {
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-4xl flex-col items-center gap-3 p-4 py-12 text-center md:p-6">
        <p className="text-sm text-muted-foreground">見つかりません</p>
        <Link to={specsPath(project)} className="text-sm font-medium underline underline-offset-4 hover:text-foreground">
          スペック一覧に戻る
        </Link>
      </div>
    </div>
  )
}
