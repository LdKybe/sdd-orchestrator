// 品質の確かめの見本の対象(kiro-quality の試験が使う。道具の出力の見本は、これを実際にはかった物)。

export function clamp(value: number, low: number, high: number): number {
  if (value < low) {
    return low
  }
  if (value > high) {
    return high
  }
  return value
}

export function label(n: number): string {
  if (n >= 10) {
    return 'big'
  }
  return 'small'
}

export function untested(a: number, b: number): number {
  return a + b
}

export function countdown(n: number): number {
  while (n > 0) {
    n -= 1
  }
  return n
}

export function doubled(a: number): number {
  // Stryker disable next-line all: 見本。除外した箇所
  return a * 2
}

/* v8 ignore next 3 -- 見本。起動のときだけ通る */
export function startup(a: number): number {
  return a - 1
}

export function wide(a: number, b: number, c: number, d: number, e: number, f: number): number {
  return a + b + c + d + e + f
}

export class Walker {
  walk(rows: number[][][]): number[] {
    const visit = (row: number[][]): number => {
      let total = 0
      for (const cell of row) {
        if (cell.length > 0) {
          for (const part of cell) {
            if (part) {
              total += 1
            }
          }
        }
      }
      return total
    }
    return rows.map((row) => visit(row))
  }
}

export function branchy(n: number): string {
  if (n === 1) return 'a'
  if (n === 2) return 'b'
  if (n === 3) return 'c'
  if (n === 4) return 'd'
  return 'e'
}

export function long(n: number): number {
  const a = n + 1
  const b = a + 1
  const c = b + 1
  const d = c + 1
  const e = d + 1
  const f = e + 1
  return f
}
