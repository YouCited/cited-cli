"""Writing what a command fetched to a path the person gave (``--save``)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import typer


@contextmanager
def saving_to(target: str | Path) -> Iterator[None]:
    """A path that can't be written is a mistake in the option, not a crash."""
    try:
        yield
    except OSError as e:
        raise typer.BadParameter(
            f"Can't write to {e.filename or target}: {e.strerror or e}", param_hint="--save"
        ) from e


def check_target(target: str | None) -> None:
    """Refuse a file path that can't work before the report is fetched."""
    if not target:
        return
    path = Path(target)
    if path.is_dir():
        raise typer.BadParameter(
            f"{target} is a folder: give a file name in it", param_hint="--save"
        )
    if not path.parent.is_dir():
        raise typer.BadParameter(f"There is no folder {path.parent}", param_hint="--save")
