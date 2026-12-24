"""サイドバーの項目の件数を、本体に渡す関数。

`backend/__init__.py` が `router` と並べて公開し、件数を受け取る仕組みのある本体が、名前で見つけて
イベントループの外のスレッドから呼ぶ。数え方は kiro_spec.screens の ScreenService が持つ。
"""

from app import project_dirs

from . import routes


def sidebar_counts(project: str) -> dict[str, int] | None:
    """プロジェクトの、サイドバーの項目ごとの件数。プロジェクトが無ければ None。

    呼ばれるたびに、今のファイルから数える。プロジェクトはあるのに数えられなければ、例外をそのまま
    出す(None や 0 を返すと、待っている物が無いように見えるため)。
    """
    try:
        project_dirs.directory(project)
    except LookupError:
        return None
    return {**routes.screen_service.counts(project)}
