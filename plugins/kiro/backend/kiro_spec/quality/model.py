"""品質の確かめの型と定数。Lean のモデル(QualityGate)と同じ形。

設定・はかった結果・判定の返事は、どれも素の dict(TypedDict)で、モデルの入口(Oracle.lean)と
結果の JSON が使う形と同じキーを持つ。
"""

import copy
from typing import Final, Literal, TypedDict, get_args

Scope = Literal["all", "diff", "none"]
Phase = Literal["task", "final"]
Kind = Literal["coverage", "mutation", "lint"]
Measure = Literal["coverage", "mutation", "function_size"]

Reason = Literal[
    "coverage_tool_missing",
    "mutation_tool_missing",
    "size_tool_missing",
    "coverage_unreadable",
    "mutation_unreadable",
    "size_unreadable",
    "coverage_below",
    "survivors",
    "function_too_large",
    "exclusion_without_reason",
]
# モデルの外の理由(設定のファイルに問題がある。runner が足す)
SETTINGS_INVALID: Final = "settings_invalid"

Change = Literal[
    "coverage.task",
    "coverage.final",
    "mutation.task",
    "mutation.final",
    "coverage.threshold",
    "function_size.complexity",
    "function_size.statements",
    "function_size.arguments",
    "function_size.nesting",
    "rules.exclusion_reason",
    "rules.lint_suppression",
    "rules.loosened_settings",
    "rules.function_size_tool",
]


class CoverageSettings(TypedDict):
    task: Scope
    final: Scope
    threshold: int  # 0〜100 の整数(百分率)


class MutationSettings(TypedDict):
    task: Scope
    final: Scope


class Limits(TypedDict):
    complexity: int
    statements: int
    arguments: int
    nesting: int


class Rules(TypedDict):
    exclusion_reason: bool
    lint_suppression: bool
    loosened_settings: bool
    function_size_tool: bool


class Settings(TypedDict):
    coverage: CoverageSettings
    mutation: MutationSettings
    function_size: Limits
    rules: Rules


class Fn(TypedDict):
    changed: bool  # その検証の対象の変更で変えた関数か
    over: int  # 上限を超えた指標の数


class Exclusion(TypedDict):
    kind: Kind
    is_new: bool
    has_reason: bool


class Facts(TypedDict):
    """1 つの対象について、道具ではかった結果。"""

    cov_tool: bool
    mut_tool: bool
    size_tool: bool
    cov_unreadable: bool
    mut_unreadable: bool
    size_unreadable: bool
    covered: int
    total: int
    survivors: int
    fns: list[Fn]
    exclusions: list[Exclusion]


class TargetVerdict(TypedDict):
    reasons: list[Reason]
    listed: list[Exclusion]  # 一覧に載せる除外コメント(渡された物のうち、新しく、数える物)


class Verdict(TypedDict):
    passed: bool
    targets: list[TargetVerdict]


class Tool(TypedDict):
    """対象の 1 つの計測の設定(道具の起動の仕方)。"""

    tool: str  # つなぎの名前(ADAPTERS)
    command: list[str]
    cwd: str  # リポジトリの最上位からの相対(既定は対象の root)
    env: dict[str, str]
    report: str | None  # 結果のファイル(cwd からの相対)
    probe: list[str] | None  # 入っているかを確かめる引数の並び
    timeout_seconds: int


class Target(TypedDict):
    name: str
    root: str
    include: list[str]
    exclude: list[str]
    coverage: Tool | None
    mutation: Tool | None
    function_size: Tool | None


class Unit(TypedDict):
    """範囲を決める単位(関数)。Lean のモデル MutationScope の `Fn` と同じ形。

    行の番号は、どれも変更のあとのファイルの物。
    """

    id: int
    start: int
    end: int
    indent: int  # 始まりの行の字下げの深さ
    reach: int  # 終わりの行のあとに、空の行か、indent より深い行が続く間の、最後の行(無ければ end)


class Cut(TypedDict):
    """行を消した所。モデルの `Cut` と同じ形。"""

    after: int  # 変更のあとのファイルで、消した所のすぐ前にある行(ファイルの頭なら 0)
    indent: int  # 消した行のうち、空でない初めの行の字下げの深さ(空の行だけなら 0)


# 書き換え 1 つの結果。None は走らなかった(モデルの `none`)
MutantResult = Literal["caught", "missed", "other"] | None


class ScopedMutant(TypedDict):
    """書き換え 1 つ。モデルの `Mutant` と同じ形。fn は書き換えが属する単位の番号。"""

    fn: int
    result: MutantResult


class RangeTally(TypedDict):
    """範囲の書き換えを数えた結果。モデルの `Tally`。unreadable のとき、数はどちらも 0。"""

    tally: Literal["unreadable", "measured"]
    survived: int
    killed: int


class Loaded(TypedDict):
    settings: Settings  # いま効いている設定
    targets: list[Target]
    problems: list[str]  # 利用者に見せる日本語の文


class Narrowing(TypedDict):
    """対象を狭めた変更。key は `targets.<対象の名前>.<何を>`。"""

    key: str
    old: object
    new: object


RELATIVE: Final = ".kiro/settings/quality.yaml"
SCOPES: Final[tuple[str, ...]] = get_args(Scope)
PHASES: Final[tuple[str, ...]] = get_args(Phase)
MEASURES: Final[tuple[Measure, ...]] = get_args(Measure)
REASONS: Final[tuple[str, ...]] = get_args(Reason)
CHANGES: Final[tuple[str, ...]] = get_args(Change)

_DEFAULTS: Final[Settings] = {
    "coverage": {"task": "none", "final": "all", "threshold": 90},
    "mutation": {"task": "none", "final": "diff"},
    "function_size": {"complexity": 10, "statements": 50, "arguments": 5, "nesting": 5},
    "rules": {
        "exclusion_reason": True,
        "lint_suppression": True,
        "loosened_settings": True,
        "function_size_tool": True,
    },
}
DEFAULT_TIMEOUT_SECONDS: Final = 3600

# 計測ごとの、つなぎの名前(設定の `tool` に書ける値)
ADAPTERS: Final[dict[Measure, tuple[str, ...]]] = {
    "coverage": ("coverage-json", "lcov"),
    "mutation": ("mutmut", "stryker"),
    "function_size": ("ruff", "oxlint"),
}
# 入っているかの確かめのコマンド(probe)を必ず書くつなぎ。command が試験の全体を走らせるので、
# `--version` を続けて確かめられない
PROBE_REQUIRED: Final[tuple[str, ...]] = ("coverage-json", "lcov")


def defaults() -> Settings:
    """設定に書かれていないときの値(呼ぶたびに新しい写し)。"""
    return copy.deepcopy(_DEFAULTS)
