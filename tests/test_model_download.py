import hashlib
import io

import pytest

from puppetpresent import preview

GOOD = b"pretend model bytes"


@pytest.fixture
def fake_model(monkeypatch, tmp_path):
    """Point the model paths at tmp_path and serve GOOD instead of hitting the network."""
    monkeypatch.setattr(preview, "MODEL_SHA256", hashlib.sha256(GOOD).hexdigest())
    monkeypatch.setattr(preview, "BUNDLED_MODEL", tmp_path / "bundle" / "m.task")
    monkeypatch.setattr(preview, "CACHED_MODEL", tmp_path / "cache" / "m.task")
    served = {"body": GOOD, "calls": 0}

    def urlopen(url, timeout):
        assert timeout, "download must have a timeout"
        served["calls"] += 1
        return io.BytesIO(served["body"])

    monkeypatch.setattr(preview.urllib.request, "urlopen", urlopen)
    return served


def test_downloads_into_cache_when_missing(fake_model):
    assert preview.ensure_model() == GOOD
    assert preview.CACHED_MODEL.read_bytes() == GOOD
    assert fake_model["calls"] == 1


def test_bad_checksum_leaves_no_files(fake_model):
    fake_model["body"] = b"tampered"
    with pytest.raises(RuntimeError, match="checksum"):
        preview.ensure_model()
    assert list(preview.CACHED_MODEL.parent.iterdir()) == []


def test_prefers_bundled_model_without_downloading(fake_model):
    preview.BUNDLED_MODEL.parent.mkdir()
    preview.BUNDLED_MODEL.write_bytes(GOOD)
    assert preview.ensure_model() == GOOD
    assert fake_model["calls"] == 0


def test_replaces_stale_cached_model(fake_model):
    preview.CACHED_MODEL.parent.mkdir()
    preview.CACHED_MODEL.write_bytes(b"older model version")
    assert preview.ensure_model() == GOOD
    assert fake_model["calls"] == 1
