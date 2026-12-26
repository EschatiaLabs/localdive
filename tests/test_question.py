import os
from pathlib import Path

import pytest

from localdive.safety import question


def test_the_mark_stays_while_any_question_of_the_process_is_open() -> None:
    mark = question.folder() / f"question-{os.getpid()}"

    assert question.opened()
    assert question.opened()
    question.closed()
    assert mark.exists()
    question.closed()

    assert not mark.exists()
    # The own mark never counts: this process refuses through its own counter.
    question.opened()
    try:
        assert not question.open_elsewhere()
    finally:
        question.closed()


def test_a_mark_nobody_holds_is_left_by_a_process_that_ended() -> None:
    question.folder().mkdir(parents=True)
    (question.folder() / "question-999999").write_bytes(b"")

    assert not question.open_elsewhere()


def test_a_folder_that_cannot_be_written_reports_that_the_marker_was_not_acquired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("")
    monkeypatch.setattr(question, "folder", lambda: blocked / "localdive")

    assert not question.opened()

    assert not question.open_elsewhere()
