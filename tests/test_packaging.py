import importlib.util
from importlib.metadata import entry_points
from pathlib import Path

import pytest

from puppetpresent import preview

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location(
    "release_version", ROOT / "scripts" / "release_version.py"
)
release_version = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_version)


def test_console_command_runs_the_preview():
    (ep,) = entry_points(group="console_scripts", name="puppetpresent")
    assert ep.load() is preview.main


@pytest.mark.parametrize(
    ("tag", "project", "pre"),
    [("v0.1.0", "0.1.0", False), ("v0.0.2-rc1", "0.0.2rc1", True), ("v1.0", "1.0.0", False)],
)
def test_release_tag_matching_the_project_version_passes(tag, project, pre):
    assert release_version.check(tag, project).is_prerelease is pre


@pytest.mark.parametrize("tag", ["v0.1.1", "v0.1.0-rc1", "vlatest"])
def test_release_tag_not_matching_the_project_version_fails(tag):
    with pytest.raises(ValueError):
        release_version.check(tag, "0.1.0")


def test_both_workflows_build_with_the_shared_script():
    for name in ("ci.yml", "release.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert "./scripts/build-exe.ps1" in text
