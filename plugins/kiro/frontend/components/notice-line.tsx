import { Button } from '@/components/ui/button'
import type { Notifier } from '../lib/notify'

const TEXTS = {
  sending: '会話に通知しています…',
  failed: '記録しました。会話には通知できませんでした。',
  nobody: '記録しました。通知する会話がありません。',
}

/** 書き込みのあとの知らせの結果 (進めている会話が無いときと、終了しているときは同じ文)。まだ知らせていなければ (会話の仕組みが無い環境も) 何も出さない */
export function NoticeLine({ notifier: { notice, retry } }: { notifier: Notifier }) {
  if (!notice) return null
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-2 text-sm text-muted-foreground">
      <p role="status" className="min-w-0 [overflow-wrap:anywhere]">
        {notice.kind === 'sent' ? `「${notice.name}」に通知しました。` : TEXTS[notice.kind]}
      </p>
      {notice.kind === 'failed' && <Button type="button" size="sm" variant="outline" onClick={retry}>もう一度通知する</Button>}
    </div>
  )
}
