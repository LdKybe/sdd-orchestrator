"""1 回の起動の流れ。"""

from typing import Protocol

from kiro_spec.checks.inputs import Git, Probe
from kiro_spec.checks.process import Spawn
from kiro_spec.checks.turns import Clock, Turns


class Deps(Protocol):
    """外とのやり取り。テストは、偽物に替える。"""

    @property
    def git(self) -> Git: ...
    @property
    def probe(self) -> Probe: ...
    @property
    def spawn(self) -> Spawn: ...
    @property
    def turns(self) -> Turns: ...
    @property
    def clock(self) -> Clock: ...
