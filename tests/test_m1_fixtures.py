"""Replay the M1 go/no-go takes and check the claims in docs/m1-go-no-go.md still hold."""

import json
from pathlib import Path

import pytest

from puppetpresent.gestures import pose_metrics

FIXTURES = Path(__file__).parent / "fixtures" / "m1"
TAKES = sorted(FIXTURES.glob("*.jsonl"))
PUPPET_TAKES = [p for p in TAKES if p.stem != "relaxed-1m"]
REACTION_MS = 1000  # first second of each phase is the person reacting to the prompt


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def mouths_after_reaction(rows: list[dict], phase: str) -> list[float]:
    rows = [r for r in rows if r["phase"] == phase]
    start = rows[0]["t_ms"]
    return [
        pose_metrics([tuple(p) for p in r["world"]])["mouth"]
        for r in rows
        if r["t_ms"] - start >= REACTION_MS
    ]


def test_all_eight_takes_present():
    assert len(TAKES) == 8


@pytest.mark.parametrize("path", TAKES, ids=lambda p: p.stem)
def test_hand_found_in_every_frame_with_the_right_label(path):
    rows = load(path)
    expected = "Left" if path.stem == "other-hand-1m" else "Right"
    assert [r["hand"] for r in rows] == [expected] * len(rows)


@pytest.mark.parametrize("path", PUPPET_TAKES, ids=lambda p: p.stem)
def test_mouth_closed_and_open_are_separable(path):
    rows = load(path)
    closed, opened = mouths_after_reaction(rows, "closed"), mouths_after_reaction(rows, "open")
    assert closed and opened
    assert max(closed) < 0.5
    assert min(opened) > 0.9
