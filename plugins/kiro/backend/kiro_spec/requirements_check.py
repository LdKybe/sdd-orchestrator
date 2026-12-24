"""要件の文書の機械の検査(requirements-check)。

- `python -m kiro_spec.requirements_check [<スペックの名前> …]`: カレントディレクトリを
  プロジェクトとして、スペックの要件の文書(.kiro/specs/<名前>/requirements.md)を検査する。
- `python -m kiro_spec.requirements_check hook`: 標準入力に PostToolUse の JSON を受け、要件の
  文書への書き込みだけを検査する。誤りがあれば、標準エラーの一覧と終了コード 2 で書き手に伝える。

見るのは形だけ: 受け入れ条件の 1 つずつの末尾に出どころの印があること、「やらないこと」
(Boundary Context の Out of scope)があり空でないこと。印の番号の質問があるか、中身が合っているかは
見ない(それは要件を書くスキルの、別の AI の点検の仕事)。形の取り決めは、スペック
requirement-scope-guard の design.md の「印と検査の取り決め」。

対象は、同じフォルダの spec.json に `"requirement_sources": true` があるスペックだけ。この印の無い
スペック(この仕組みより前に作られた物)と、受け入れ条件がまだ 1 つも無い文書は、誤りにしない。

spec.json に `"baseline": true` があるスペック(spec-baseline の仕組みのスペック)では、正の書類への
印も見る: どの要件にも `_Baseline:` の印が 1 つあること、印と `## Baseline Removals` の行の形、
`R-<番号>` が指す正の要件がプロジェクトの `.kiro/baseline/<機能>/requirements.md` にあること。
形の取り決めは、スペック spec-baseline の design.md と プラグインの `rules/baseline.md`。

依存は標準ライブラリと qa_store の定数(スペックの置き場と名前の規則)だけ。FastAPI や SDK を
import しないので、フックから呼ばれても起動が軽い。文書も spec.json も書き換えない。
"""

import argparse
import json
import os
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from kiro_spec import files
from kiro_spec.baseline_doc import DocError, parse_entries, scan_marks
from kiro_spec.qa_store import SPEC_NAME, SPECS_DIR

REQUIREMENTS_FILE = "requirements.md"
SPEC_FILE = "spec.json"
TARGET_KEY = "requirement_sources"
BASELINE_KEY = "baseline"
BASELINE_DIR = ".kiro/baseline"

# 出どころの印: 条件の末尾の括弧(半角・全角)。中身は「brief」か Q-<数字>。
# brief の無いスペックでは「依頼」(英語の文書では request)と書く。
# 複数は「、」か「,」で区切る。括弧のあとに句点があってもよい。
_SOURCE = r"(?:brief|依頼|request|Q-[0-9]+)"
MARK = re.compile(rf"[(（]\s*{_SOURCE}(?:\s*[、,]\s*{_SOURCE})*\s*[)）]\s*[。.]?\s*$")

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_ITEM = re.compile(r"^\s{0,3}([0-9]+)[.)]\s+(.*)$")
_BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_OUT_OF_SCOPE = re.compile(r"^(\s*)[-*+]\s+\*\*Out of scope\*\*(.*)$", re.IGNORECASE)
_AFTER_COLON = re.compile(r"[:：]\s*\S")
_NUMBER = re.compile(r"[0-9]+")

NO_MARK = (
    "受け入れ条件 {id} に出どころの印がありません。"
    "末尾に (brief) か (Q-NN) を書いてください(brief の無いスペックでは (依頼))。"
)
NO_OUT_OF_SCOPE = "「やらないこと」(Boundary Context の Out of scope)がありません。"
EMPTY_OUT_OF_SCOPE = "「やらないこと」(Boundary Context の Out of scope)が空です。"


@dataclass
class Criterion:
    id: str
    text: str


@dataclass
class Result:
    """1 つのスペックの検査の結果。target が False なら対象外(誤りは無い)。"""

    name: str
    target: bool = False
    errors: list[str] = field(default_factory=list)

    @property
    def file(self) -> str:
        return f"{SPECS_DIR}/{self.name}/{REQUIREMENTS_FILE}"


# --- 検査の決まり -----------------------------------------------------------------------------


@dataclass
class _Section:
    """見出し 1 つと、次の見出しの前までの行。title は小文字にそろえてある。"""

    level: int
    title: str
    lines: list[str]


def _parts(text: str) -> list[list[_Section]]:
    """文書を見出しで区切り、`#` か `##` の見出しから次のそれの前までを、1 つのまとまりにする。

    最初の見出しより前の行は捨てる。文書が深い見出しで始まるときは、それもまとまりの先頭になる。
    """
    parts: list[list[_Section]] = []
    for line in text.splitlines():
        heading = _HEADING.match(line)
        if heading:
            section = _Section(len(heading.group(1)), heading.group(2).lower(), [])
            if section.level <= 2 or not parts:
                parts.append([])
            parts[-1].append(section)
        elif parts:
            parts[-1][-1].lines.append(line)
    return parts


def _parts_titled(text: str, title: str) -> list[list[_Section]]:
    """題が title で始まる `##` の見出しのまとまり。"""
    return [part for part in _parts(text) if part[0].level == 2 and part[0].title.startswith(title)]


def criteria_of(text: str) -> list[Criterion]:
    """`## Requirements` の中の、見出し Acceptance Criteria の下の番号付きの項目。

    続きの行は、次の項目・空行・見出しの前までを同じ条件として扱う。
    """
    found: list[Criterion] = []
    requirement = 0
    for section in (s for part in _parts_titled(text, "requirements") for s in part):
        if section.title == "acceptance criteria":
            found.extend(_criteria_in(section.lines, requirement))
        elif section.level == 3:
            number = _NUMBER.search(section.title)
            requirement = int(number.group()) if number else requirement + 1
    return found


def _criteria_in(lines: list[str], requirement: int) -> list[Criterion]:
    """要件 requirement の、見出し Acceptance Criteria の下の行にある条件。"""
    found: list[Criterion] = []
    current: Criterion | None = None
    for line in lines:
        item = _ITEM.match(line)
        if item:
            current = Criterion(id=f"{requirement}.{int(item.group(1))}", text=item.group(2))
            found.append(current)
        elif not line.strip():
            current = None
        elif current is not None:
            current.text += "\n" + line
    return found


def _has_out_of_scope(text: str) -> bool | None:
    """Boundary Context の Out of scope に中身があるか。項目が無ければ None。"""
    for part in _parts_titled(text, "boundary context"):
        lines = part[0].lines
        for index, line in enumerate(lines):
            found = _OUT_OF_SCOPE.match(line)
            if found:
                return bool(_AFTER_COLON.search(found.group(2))) or _has_nested(
                    lines[index + 1 :], len(found.group(1))
                )
    return None


def _has_nested(lines: list[str], indent: int) -> bool:
    """続く行の、indent より深い所に、空でない項目か文があるか。"""
    for line in lines:
        if not line.strip():
            continue
        if len(line) - len(line.lstrip()) <= indent:
            return False
        bullet = _BULLET.match(line)
        if not bullet or bullet.group(2):
            return True
    return False


def check_text(text: str) -> list[str]:
    """要件の文書の誤りの文面。受け入れ条件が 1 つも無い文書(初期化の直後)は誤りにしない。"""
    criteria = criteria_of(text)
    if not criteria:
        return []
    errors = [NO_MARK.format(id=c.id) for c in criteria if not MARK.search(c.text)]
    has_out_of_scope = _has_out_of_scope(text)
    if has_out_of_scope is None:
        errors.append(NO_OUT_OF_SCOPE)
    elif not has_out_of_scope:
        errors.append(EMPTY_OUT_OF_SCOPE)
    return errors


def check_baseline_marks(project: Path, text: str) -> list[str]:
    """正の書類への印の誤りの文面(spec-baseline)。"""
    scan = scan_marks(text, None)
    errors = list(scan.errors)
    targets = [(r.mark[0], r.mark[1], r.line) for r in scan.requirements if r.mark and r.mark[1]]
    targets += [(rm.feature, rm.id, rm.line) for rm in scan.removals]
    current: dict[str, tuple[set[int] | None, str | None]] = {}
    for feature, number, line in targets:
        if feature not in current:
            path = project / BASELINE_DIR / feature / REQUIREMENTS_FILE
            try:
                ids = {e.id for e in parse_entries(files.read_text(path), str(path))}
                current[feature] = (ids, None)
            except FileNotFoundError:
                # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
                current[feature] = (None, f"{BASELINE_DIR}/{feature}/ に正の書類がありません")
            except (OSError, DocError) as error:
                # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
                current[feature] = (None, f"正の書類が読めません({error})")
        ids, problem = current[feature]
        if ids is None:
            errors.append(f"{line} 行: {feature} R-{number} を指していますが、{problem}。")
        elif number not in ids:
            errors.append(
                f"{line} 行: {feature} R-{number} は正の要件"
                f"({BASELINE_DIR}/{feature}/{REQUIREMENTS_FILE})にありません。"
            )
    return errors


def check_spec(project: Path, name: str) -> Result:
    """プロジェクトの 1 つのスペックを検査する。対象外・読めないときは target が False。"""
    result = Result(name=name)
    if not re.fullmatch(SPEC_NAME, name):
        return result
    folder = project / SPECS_DIR / name
    try:
        if not files.resolve(folder).is_relative_to(files.resolve(project)):
            return result
        spec = json.loads(files.read_text(folder / SPEC_FILE))
        if not isinstance(spec, dict):
            return result
        sources = spec.get(TARGET_KEY) is True
        baseline = spec.get(BASELINE_KEY) is True
        if not (sources or baseline):
            return result
        text = files.read_text(folder / REQUIREMENTS_FILE)
    except (OSError, ValueError):
        return result
    result.target = True
    result.errors = (check_text(text) if sources else []) + (
        check_baseline_marks(project, text) if baseline else []
    )
    return result


def format_errors(result: Result) -> list[str]:
    return [f"{result.file}: {error}" for error in result.errors]


# --- コマンド ---------------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="requirements-check",
        description=(
            f"スペックの要件の文書({SPECS_DIR}/<名前>/{REQUIREMENTS_FILE})を検査します。"
            "受け入れ条件の末尾の出どころの印と、「やらないこと」(Boundary Context の Out of scope)"
            "があるかを見ます。カレントディレクトリをプロジェクトの場所として扱います。"
        ),
        epilog=(
            f"終了コード: 0 = 誤りなし(対象外を含む)、1 = 誤りがある。対象は、{SPEC_FILE} に "
            f'"{TARGET_KEY}": true があるスペックです。`requirements-check hook` は Claude Code の '
            "PostToolUse フックから呼ぶ入口です(標準入力にフックの JSON を受けます)。"
        ),
    )
    parser.add_argument(
        "names",
        nargs="*",
        metavar="スペックの名前",
        help="検査するスペックの名前。省くと、要件の文書のあるすべてのスペック",
    )
    return parser


def _all_specs(project: Path) -> list[str]:
    try:
        names = sorted(p.name for p in files.list_dir(project / SPECS_DIR))
    except OSError:
        return []
    return [n for n in names if files.is_file(project / SPECS_DIR / n / REQUIREMENTS_FILE)]


def command(argv: Sequence[str]) -> int:
    options = _parser().parse_args(argv)
    project = files.cwd()
    names: list[str] = list(dict.fromkeys(options.names)) or _all_specs(project)
    if not names:
        print(f"要件の文書のあるスペックがありません({SPECS_DIR}/<名前>/{REQUIREMENTS_FILE})。")
        return 0
    results = [check_spec(project, name) for name in names]
    for result in results:
        if not result.target:
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            reason = f"{SPEC_FILE} に {TARGET_KEY} の印が無いか、文書が読めません"
            print(f"{result.name}: 対象外です({reason})。")
        elif result.errors:
            print(f"{result.name}: 要件の文書に誤りがあります。")
            for line in format_errors(result):
                print(line)
        else:
            print(f"{result.name}: 誤りはありません。")
    return 1 if any(result.errors for result in results) else 0


# --- フックの入口 -----------------------------------------------------------------------------

HOOK_TARGET = re.compile(
    rf"{re.escape(SPECS_DIR)}/({SPEC_NAME})/{re.escape(REQUIREMENTS_FILE)}", re.ASCII
)

ERRORS_HEADER = (
    "要件の文書に誤りがあります。利用者に承認を求める前に、次の誤りを直してください"
    "(書いた内容は保存されています)。"
)


@dataclass
class HookResult:
    code: int = 0
    stderr: str = ""


def hook() -> int:
    """PostToolUse の入口。何があっても書き手の作業を止めない。

    入力が読めない、予期しない例外が出たときは、何も出さずに 0 で終わる。
    """
    try:
        result = run_hook(sys.stdin.read(), os.environ)
    except Exception:
        return 0
    sys.stderr.write(result.stderr)
    return result.code


def run_hook(text: str, environ: Mapping[str, str]) -> HookResult:
    """フックの入力の文字列から、出す物と終了コードを決める(何も書かない)。"""
    try:
        data = json.loads(text)
    except ValueError:
        return HookResult()
    if not isinstance(data, dict):
        return HookResult()
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return HookResult()
    file_path = tool_input.get("file_path")
    if not isinstance(file_path, str) or not file_path:
        return HookResult()
    cwd = data.get("cwd")
    project = Path(
        environ.get("CLAUDE_PROJECT_DIR")
        or (cwd if isinstance(cwd, str) and cwd else None)
        or files.cwd()
    )
    relative = _relative_to(Path(file_path), project)
    if relative is None:
        return HookResult()
    target = HOOK_TARGET.fullmatch(relative)
    if target is None:  # 要件の文書でない書き込み
        return HookResult()
    result = check_spec(project, target.group(1))
    if not result.errors:  # 対象外か、誤り無し
        return HookResult()
    lines = [ERRORS_HEADER, *format_errors(result)]
    return HookResult(code=2, stderr="\n".join(lines) + "\n")


def _relative_to(path: Path, project: Path) -> str | None:
    """書いたファイルの、プロジェクトからの相対パス(`/` 区切り)。プロジェクトの外なら None。

    まず字面で比べ、合わなければシンボリックリンクを解いて比べる。相対パスはプロジェクトからの
    相対として扱う。
    """
    if not path.is_absolute():
        path = project / path
    candidates = [
        (Path(os.path.normpath(path)), Path(os.path.normpath(project))),
        (files.real_path(path.parent) / path.name, files.real_path(project)),
    ]
    for candidate, root in candidates:
        try:
            return candidate.relative_to(root).as_posix()
        except ValueError:
            continue
    return None


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["hook"]:
        return hook()
    return command(args)


if __name__ == "__main__":
    sys.exit(main())
