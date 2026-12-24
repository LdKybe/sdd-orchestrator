import { Ban, Circle, CircleCheck, CircleDot, Clock, FileWarning, PencilLine, Split, TriangleAlert, type LucideIcon } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import type { QaStatus } from '../api'
import type { QaCounts } from '../lib/qa'
import type { UnsavedKind } from '../lib/qa-answers'

/*
 * QA の画面で、一覧と質問の両方 (および送信の帯) が使う小さな印と数の行。
 * どれも色だけに頼らず、文字と形 (アイコン) で見分けられるようにする
 */

// 状況は色だけに頼らず、文字・形 (アイコン)・枠の付け方を変えて見分けられるようにする
const STATUS_STYLE: Record<QaStatus, { key: string; icon: LucideIcon; className: string }> = {
  未回答: { key: 'unanswered', icon: Circle, className: 'border-dashed border-foreground/40 bg-transparent text-foreground' },
  回答済: { key: 'answered', icon: CircleDot, className: 'bg-secondary text-secondary-foreground' },
  '回答済(変更)': { key: 'changed', icon: PencilLine, className: 'border-foreground/30 bg-secondary text-secondary-foreground italic' },
  確定: { key: 'confirmed', icon: CircleCheck, className: 'bg-primary text-primary-foreground' },
  取り下げ: { key: 'withdrawn', icon: Ban, className: 'bg-muted text-muted-foreground line-through' },
}

/** 質問の状況の印。質問の見出しと一覧で同じ言葉と同じ印を使う */
export function StatusBadge({ status }: { status: QaStatus }) {
  const { key, icon: Icon, className } = STATUS_STYLE[status]
  return <Badge variant="outline" className={className}>
    <Icon aria-hidden="true" />
    <span data-status={key}>{status}</span>
  </Badge>
}

// 保存できていない入力の種類ごとの言葉と形。3 種類とも違う形にする
const UNSAVED_STYLE: Record<UnsavedKind, { label: string; icon: LucideIcon; className: string }> = {
  waiting: { label: '保存待ち', icon: Clock, className: 'border-dashed border-foreground/40 text-foreground' },
  failed: { label: '保存できませんでした', icon: TriangleAlert, className: 'border-destructive/50 text-destructive' },
  conflict: { label: '競合', icon: Split, className: 'border-destructive/50 text-destructive' },
}

/** 保存できていない入力があることの印 (保存待ち・保存できませんでした・食い違い) */
export function UnsavedMark({ kind }: { kind: UnsavedKind }) {
  const { label, icon: Icon, className } = UNSAVED_STYLE[kind]
  return <Badge variant="outline" className={className}>
    <Icon aria-hidden="true" />
    <span data-unsaved={kind}>{label}</span>
  </Badge>
}

/** 読めない質問のファイルの印。読めない質問の表示と一覧で同じ印を使う */
export function BrokenMark() {
  return <Badge variant="outline" className="border-destructive/50 text-destructive">
    <FileWarning aria-hidden="true" /><span>読み込めません</span>
  </Badge>
}

/**
 * 質問の数の行 (「未回答 n・回答済 n・確定 n・取り下げ n」)。「・」の区切りでだけ折り返す (「取り下 / げ」のように語の途中で切らない)。
 * 中身の文字だけを返し、包む要素と読み上げへの知らせ方 (aria-live) は使う側が持つ
 */
export function QaCountsLine({ counts }: { counts: QaCounts }) {
  const { unanswered, answered, confirmed, withdrawn } = counts
  return <>
    {([['未回答', unanswered], ['回答済', answered], ['確定', confirmed], ['取り下げ', withdrawn]] as const)
      .map(([label, count], index) => <span key={label}>
        {index > 0 && '・'}<span className="whitespace-nowrap">{`${label} ${count}`}</span>
      </span>)}
  </>
}
