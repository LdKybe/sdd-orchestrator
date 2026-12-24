// 画面の試験が、終わりの合図(画面の表示、呼び出し)を待つときの上限。
import { vi } from 'vitest'

/**
 * 待ち時間の上限(ミリ秒)。壊れた画面のときに試験を止めるためだけの値で、正しい画面は、負荷が高くても
 * ここまで待たない。試験 1 つの上限(30 秒)より短いので、何を待っていたかが分かるエラーになる。
 */
export const WAIT_LIMIT = 20_000

/** check が通るまで待つ。`vi.waitFor` は、上限を付け忘れないよう、直に呼ばずにこれを使う。 */
export const waitForPass = <T>(check: () => T | Promise<T>): Promise<T> => vi.waitFor(check, WAIT_LIMIT)
