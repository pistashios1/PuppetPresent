"""Release gate: the pushed tag must equal project.version, compared as PEP 440 versions.

pyproject.toml is the one source of truth; the tag only confirms it, so `pip show` and the
Release always agree. "v0.0.2-rc1" matches version "0.0.2rc1" (same version, different spelling).

    python scripts/release_version.py v0.0.2-rc1 >> $env:GITHUB_OUTPUT
prints version=0.0.2rc1 and prerelease=true, or exits with an error naming both values.
"""

import sys
from importlib.metadata import version

from packaging.version import InvalidVersion, Version


def check(tag: str, project_version: str) -> Version:
    try:
        tagged = Version(tag.removeprefix("v"))
    except InvalidVersion:
        raise ValueError(f"tag {tag!r} is not a version like v1.2.3 or v1.2.3-rc1") from None
    if tagged != Version(project_version):
        raise ValueError(
            f"tag {tag} doesn't match project.version {project_version} in pyproject.toml: "
            "bump the version, commit, then tag that commit"
        )
    return tagged


def main() -> int:
    try:
        v = check(sys.argv[1], version("puppetpresent"))
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"version={v}")
    print(f"prerelease={str(v.is_prerelease).lower()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
