# mbari_aidata, Apache-2.0 license
# Filename: tests/test_version_by_number.py
# Description: Tests resolving Tator versions by name or number for loading and downloading
from types import SimpleNamespace

import pytest

from mbari_aidata.generators.coco_voc import download
from mbari_aidata.plugins.loaders.tator.common import get_version_id

PROJECT = SimpleNamespace(id=12)
VERSIONS = [
    SimpleNamespace(id=40, name="Baseline", number=0),
    SimpleNamespace(id=41, name="ver0", number=1),
    SimpleNamespace(id=42, name="1", number=2),
]


class _Api:
    def __init__(self, versions=VERSIONS):
        self._versions = versions
        self.created = []
        self.queried_versions = None

    def get_version_list(self, project):
        assert project == PROJECT.id
        return self._versions

    def create_version(self, project, version_spec):
        self.created.append(version_spec["name"])
        return SimpleNamespace(id=99)

    def get_localization_count(self, project, version, **kwargs):
        self.queried_versions = version
        return 0


def _download(api, version_list, output_path):
    return download(
        api=api,
        project_id=PROJECT.id,
        group=None,
        depth=None,
        section=None,
        version_list=version_list,
        verified=False,
        unverified=False,
        generator=None,
        output_path=output_path,
        labels_list=[],
        concepts_list=[],
        skip_image_download=True,
    )


@pytest.mark.parametrize("version, expected_id", [("Baseline", 40), ("0", 40), ("2", 42)])
def test_get_version_id_accepts_name_or_number(version, expected_id):
    """Test that a version is found by its name or its number, without creating a new one."""
    api = _Api()
    assert get_version_id(api, PROJECT, version) == expected_id
    assert api.created == []


def test_get_version_id_prefers_name_over_number():
    """Test that a version named "1" is chosen over version number 1."""
    assert get_version_id(_Api(), PROJECT, "1") == 42


def test_get_version_id_creates_unknown_version():
    """Test that a version matching neither a name nor a number is still created."""
    api = _Api()
    assert get_version_id(api, PROJECT, "ver1") == 99
    assert api.created == ["ver1"]


def test_get_version_id_rejects_ambiguous_number():
    """Test that a number shared by several versions is rejected."""
    api = _Api([SimpleNamespace(id=1, name="a", number=3), SimpleNamespace(id=2, name="b", number=3)])
    with pytest.raises(ValueError, match="multiple versions with name or number 3"):
        get_version_id(api, PROJECT, "3")


@pytest.mark.parametrize(
    "version_list, expected_ids",
    [(["0"], [40]), (["Baseline", "2"], [40, 42]), (["ver0", "0"], [40, 41])],
)
def test_download_accepts_names_and_numbers(tmp_path, version_list, expected_ids):
    """Test that a download queries the versions given by name, by number or by a mix of both."""
    api = _Api()
    _download(api, version_list, tmp_path)
    assert api.queried_versions == expected_ids


@pytest.mark.parametrize("version_list", [["7"], ["0", "7"], ["Baseline", "0"]])
def test_download_rejects_unknown_or_repeated_versions(tmp_path, version_list):
    """Test that a download stops when a number is unknown or repeats a version already given by name."""
    api = _Api()
    assert not _download(api, version_list, tmp_path)
    assert api.queried_versions is None
