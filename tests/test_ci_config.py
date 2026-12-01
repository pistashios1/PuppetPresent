from pathlib import Path

from puppetpresent.preview import MODEL_SHA256

CI = Path(__file__).parents[1] / ".github" / "workflows" / "ci.yml"


def test_ci_model_cache_key_matches_pinned_model():
    # A stale key restores the old model and the new one never gets cached (keys are immutable).
    assert f"hand-landmarker-{MODEL_SHA256}" in CI.read_text(encoding="utf-8")
