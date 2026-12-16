"""Release workflow: tag-triggered zip + release notes straight from CHANGELOG.md."""
from __future__ import annotations

import re
from pathlib import Path

from crkwraith import __version__

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"


def test_release_workflow_triggers_on_version_tags_and_can_publish() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert 'tags: ["v*.*.*"]' in text
    assert "contents: write" in text
    assert "gh release create" not in text, "the workflow must not create releases with GITHUB_TOKEN"
    assert "gh release view" in text and "gh release upload" in text and "--clobber" in text
    assert "Create it as ezurinho with the tag, then rerun this workflow." in text
    assert "only ezurinho may create it" in text
    assert 'if [ "$version" != "$tag" ]' in text, "a tag that disagrees with __init__.py must fail the job"


def test_release_zip_members_cover_the_runnable_app() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    block = text[text.index("members = ["):text.index("]", text.index("members = ["))]
    for member in ("crkwraith", "web", "presets", "run.py", "start.bat", "start-hidden.vbs", "requirements.txt"):
        assert f'"{member}"' in block, member
    assert "__pycache__" in text and ".pyc" in text, "the zip must not ship Python bytecode"
    assert "rel.parts" in text and 'item.suffix == ".pyc"' in text


def test_current_version_has_a_changelog_section() -> None:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(rf"^## {re.escape(__version__)}\b", text, re.M)
    assert match, f"CHANGELOG.md has no section for {__version__}"
