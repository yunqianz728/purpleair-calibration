"""Checks for public-facing repository consistency."""

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAINTAINED_TEXT = [
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "docs" / "USAGE.md",
    ROOT / "docs" / "FAQ.md",
    ROOT / "app" / "README.md",
    ROOT / "app" / "README_HUGGINGFACE.md",
]

MARKDOWN_FILES = MAINTAINED_TEXT + [
    ROOT / "CHANGELOG.md",
    ROOT / "CODE_OF_CONDUCT.md",
    ROOT / "SECURITY.md",
    ROOT / "docs" / "README.md",
    ROOT / "legacy" / "README.md",
    ROOT / "data" / "README.md",
    ROOT / "paper" / "README.md",
]


def test_maintained_docs_exclude_superseded_claims():
    forbidden = (
        "yourusername",
        "original/purpleair",
        "Temporal-TempStrat",
        "0.38-0.53",
        "DOI will be available",
    )
    for path in MAINTAINED_TEXT:
        text = path.read_text(encoding="utf-8")
        for phrase in forbidden:
            assert phrase not in text, f"{phrase!r} remains in {path.relative_to(ROOT)}"


def test_public_links_and_version_are_consistent():
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    app = (ROOT / "app" / "app.py").read_text(encoding="utf-8")
    repository_url = "https://github.com/yunqianz728/purpleair-calibration"
    space_url = "https://huggingface.co/spaces/yunqianz/purpleair-calibration"
    # one version everywhere: CITATION.cff, the README badge, and the latest release in CHANGELOG.md
    version = re.search(r"^version: (\S+)$", citation, re.M).group(1)
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"badge/version-{version}-" in readme, f"README badge does not show {version}"
    assert re.search(r"^## \[(\d[^\]]*)\]", changelog, re.M).group(1) == version, "CHANGELOG's latest release differs"
    assert repository_url in citation and repository_url in readme and repository_url in app
    assert space_url in readme


def test_deployment_dependencies_are_reproducible():
    requirements = (ROOT / "app" / "requirements.txt").read_text(encoding="utf-8")
    assert 'xgboost-cpu==3.2.0; sys_platform == "linux"' in requirements
    assert 'xgboost==3.2.0; sys_platform != "linux"' in requirements


def test_relative_markdown_links_resolve():
    link_pattern = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    for path in MARKDOWN_FILES:
        for target in link_pattern.findall(path.read_text(encoding="utf-8")):
            target = target.split("#", 1)[0]
            if not target or target.startswith(("http://", "https://", "mailto:")):
                continue
            resolved = (path.parent / target).resolve()
            assert resolved.exists(), f"Broken link {target!r} in {path.relative_to(ROOT)}"


def test_documented_numbers_match_the_results():
    """The dataset size and the headline accuracy in the documentation are those in paper/results."""
    record = json.loads(
        (ROOT / "paper" / "results" / "models" / "Spatial-National__station_temp__National.json").read_text()
    )
    rows = f"{record['n_train'] + record['n_test']:,}"
    for name in ("README.md", "data/README.md", "paper/README.md", "CITATION.cff"):
        assert rows in (ROOT / name).read_text(encoding="utf-8"), f"{name} does not give {rows} rows"
    assert record["n_features"] == 26
    mae, r2 = f"{record['test']['MAE']:.2f}", f"{record['test']['R2']:.3f}"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    assert f"{mae}°C" in readme and r2 in readme
    assert mae in citation and r2 in citation


def test_data_readme_gives_a_checksum():
    text = (ROOT / "data" / "README.md").read_text(encoding="utf-8")
    assert re.search(r"\b[0-9a-f]{64}\b", text), "data/README.md gives no SHA-256 for the dataset"
    # where the dataset has been exported locally, its checksum file must agree with the README
    local = ROOT / "data" / "training_data_with_classification.csv.gz.sha256"
    if local.exists():
        assert local.read_text().split()[0] in text, "data/README.md gives a different SHA-256"
