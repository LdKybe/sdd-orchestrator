import { HttpError } from '@/lib/api'

/** 画面の読み込みが、無い物 (スペック・書類・ステアリング・プロジェクト) を受けたときに返す印 */
export type NotFoundData = { notFound: true }

export const isNotFound = (data: unknown): data is NotFoundData =>
  typeof data === 'object' && data !== null && (data as NotFoundData).notFound === true

/**
 * 画面の読み込みの 404 を投げずに受け止め、印にする。404 でない失敗はそのまま投げる。
 * 404 を投げると、プラグインの門の「このプラグインは無効です」の表示に届くため (設計の Pages)
 */
export async function catchNotFound<T>(load: () => Promise<T>): Promise<T | NotFoundData> {
  try {
    return await load()
  } catch (error) {
    if (error instanceof HttpError && error.status === 404) return { notFound: true }
    throw error
  }
}
