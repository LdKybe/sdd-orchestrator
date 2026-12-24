"""textstat: テキストのファイルの行数・単語数・文字数を数えるコマンド。

使い方: uv run --no-project python textstat.py FILE
"""

import argparse
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="textstat",
        description="テキストのファイルの行数・単語数・文字数を数える",
    )
    parser.add_argument("file", help="数えるファイル(UTF-8)")
    args = parser.parse_args(argv)

    with open(args.file, encoding="utf-8", newline="") as f:
        text = f.read()

    lines = len(text.splitlines())
    words = len(text.split())
    chars = len(text)

    print(f"lines: {lines}")
    print(f"words: {words}")
    print(f"chars: {chars}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
