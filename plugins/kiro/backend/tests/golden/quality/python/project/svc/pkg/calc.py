"""品質の確かめの見本の対象(道具の出力の見本は、これを実際にはかった物)。"""


def clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def label(n):
    if n >= 10:
        return "big"
    return "small"


def untested(a, b):
    return a + b


def countdown(n):
    while n > 0:
        n -= 1
    return n


def doubled(a):
    return a * 2  # pragma: no mutate: 見本。除外した箇所


def startup(a):  # pragma: no cover - 見本。起動のときだけ通る
    return a - 1


def wide(a, b, c, d, e, f):
    return a + b + c + d + e + f


class Walker:
    def walk(self, rows):
        def visit(row):
            total = 0
            for cell in row:
                if cell:
                    for part in cell:
                        if part:
                            total += 1
            return total

        return [visit(row) for row in rows]


def branchy(n):
    if n == 1:
        return "a"
    if n == 2:
        return "b"
    if n == 3:
        return "c"
    if n == 4:
        return "d"
    return "e"


def long(n):
    a = n + 1
    b = a + 1
    c = b + 1
    d = c + 1
    e = d + 1
    f = e + 1
    return f
