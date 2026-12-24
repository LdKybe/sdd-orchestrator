"""道具とのつなぎ。つなぎの名前(設定の `tool`)から部品を引く。"""

from kiro_spec.quality.adapters.base import CoverageAdapter, MutationAdapter, SizeAdapter
from kiro_spec.quality.adapters.coverage_json import CoverageJson
from kiro_spec.quality.adapters.lcov import Lcov
from kiro_spec.quality.adapters.mutmut import Mutmut
from kiro_spec.quality.adapters.oxlint import Oxlint
from kiro_spec.quality.adapters.ruff import Ruff
from kiro_spec.quality.adapters.stryker import Stryker

COVERAGE: dict[str, CoverageAdapter] = {"coverage-json": CoverageJson(), "lcov": Lcov()}
MUTATION: dict[str, MutationAdapter] = {"mutmut": Mutmut(), "stryker": Stryker()}
SIZE: dict[str, SizeAdapter] = {"ruff": Ruff(), "oxlint": Oxlint()}
