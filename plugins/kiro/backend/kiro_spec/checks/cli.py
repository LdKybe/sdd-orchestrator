"""コマンド kiro-check の入口。"""

import sys
from collections.abc import Sequence

from kiro_spec import files
from kiro_spec.checks import parts
from kiro_spec.checks.rules import Unknown
from kiro_spec.checks.runner import Deps


def main(argv: Sequence[str] | None = None, deps: Deps | None = None) -> int:
    opened = parts.open_parts(files.cwd())
    if isinstance(opened, Unknown):
        print(f"kiro-check: {opened.detail}", file=sys.stderr)
    return 97


if __name__ == "__main__":
    sys.exit(main())
