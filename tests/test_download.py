# mbari_aidata, Apache-2.0 license
# Filename: tests/test_download.py
# Description: Tests for the download dataset command

import os
from pathlib import Path

import dotenv
import pytest
from click.testing import CliRunner

from mbari_aidata.__main__ import cli
from mbari_aidata.logger import CustomLogger

CustomLogger(output_path=Path.cwd() / "logs", output_prefix=__name__)

config_path = Path(__file__).parent / "config"

HAS_DATABASE = False


def setup():
    dotenv.load_dotenv()
    if "TATOR_TOKEN" in os.environ:
        global HAS_DATABASE
        HAS_DATABASE = True
    os.environ["ENVIRONMENT"] = "TESTING"


setup()


def test_download_dataset_dry_run_flag_in_help():
    """Test that --dry-run appears in the download dataset help output."""
    runner = CliRunner()
    result = runner.invoke(cli, ["download", "dataset", "--help"])
    assert result.exit_code == 0
    assert "--dry-run" in result.output


@pytest.mark.skipif(not HAS_DATABASE, reason="This test is excluded because it requires a database")
def test_download_dataset_dry_run():
    """Test that download dataset --dry-run queries records but does not write any files."""
    setup()
    import tempfile
    runner = CliRunner()
    config_yaml = config_path / "config_i2map.yml"
    with tempfile.TemporaryDirectory() as tmpdir:
        base_path = Path(tmpdir)
        result = runner.invoke(
            cli,
            [
                "download",
                "dataset",
                "--dry-run",
                "--config",
                config_yaml.as_posix(),
                "--token",
                os.environ["TATOR_TOKEN"],
                "--base-path",
                base_path.as_posix(),
            ],
        )
        print(result.output)
        assert result.exit_code == 0
        # Dry run should not create images/labels directories
        assert not (base_path / "images").exists()
        assert not (base_path / "labels").exists()
# Description: Tests for dataset download CLI options

from types import SimpleNamespace
import sys

from click.testing import CliRunner

from mbari_aidata.commands.download import download


def _setup_download_mocks(monkeypatch, version_names):
    captured = {}

    def fake_download(*args, **kwargs):
        captured.update(kwargs)
        return True

    fake_logger = SimpleNamespace(create_logger_file=lambda *args, **kwargs: None, info=lambda *args, **kwargs: None, exception=lambda *args, **kwargs: None)
    fake_coco_voc = SimpleNamespace(download=fake_download)

    class FakeApi:
        def get_version_list(self, _project_id):
            return [SimpleNamespace(name=name) for name in version_names]

    fake_common = SimpleNamespace(
        init_yaml_config=lambda _config: {"tator": {"project": "p1", "host": "http://example"}},
        init_api_project=lambda *_args, **_kwargs: (FakeApi(), SimpleNamespace(id=1)),
        find_project=lambda *_args, **_kwargs: SimpleNamespace(id=1, name="project"),
    )

    monkeypatch.setitem(sys.modules, "mbari_aidata.logger", fake_logger)
    monkeypatch.setitem(sys.modules, "mbari_aidata.generators.coco_voc", fake_coco_voc)
    monkeypatch.setitem(sys.modules, "mbari_aidata.plugins.loaders.tator.common", fake_common)
    return captured


def test_download_rejects_version_and_exclude_versions_together():
    runner = CliRunner()
    result = runner.invoke(
        download,
        [
            "--token",
            "token",
            "--config",
            "config.yml",
            "--version",
            "v1",
            "--exclude-versions",
            "v2",
        ],
    )

    assert result.exit_code == 2
    assert "--version and --exclude-versions cannot be used together" in result.output


def test_download_exclude_versions_filters_api_versions(monkeypatch, tmp_path):
    captured = _setup_download_mocks(monkeypatch, version_names=["v1", "v2", "v3"])
    runner = CliRunner()
    result = runner.invoke(
        download,
        [
            "--token",
            "token",
            "--config",
            "config.yml",
            "--exclude-versions",
            "v2, v3",
            "--base-path",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert captured["version_list"] == ["v1"]


def test_download_delete_requires_crop_roi():
    """Test that --delete is rejected unless --crop-roi is set."""
    runner = CliRunner()
    result = runner.invoke(
        download,
        [
            "--token",
            "token",
            "--config",
            "config.yml",
            "--delete",
        ],
    )

    assert result.exit_code == 2
    assert "--delete/--clean requires --crop-roi" in result.output


def test_download_clean_requires_crop_roi():
    """Test that --clean is rejected unless --crop-roi is set."""
    runner = CliRunner()
    result = runner.invoke(
        download,
        [
            "--token",
            "token",
            "--config",
            "config.yml",
            "--clean",
        ],
    )

    assert result.exit_code == 2
    assert "--delete/--clean requires --crop-roi" in result.output


def test_download_crop_roi_keeps_full_frames_by_default(monkeypatch, tmp_path):
    """Test that --crop-roi keeps full-frame media unless --delete or --clean is set."""
    captured = _setup_download_mocks(monkeypatch, version_names=["v1"])
    runner = CliRunner()
    result = runner.invoke(
        download,
        [
            "--token",
            "token",
            "--config",
            "config.yml",
            "--version",
            "v1",
            "--crop-roi",
            "--base-path",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert captured["crop_roi"] is True
    assert captured["delete_full_frames"] is False


def test_download_delete_requests_full_frame_removal(monkeypatch, tmp_path):
    """Test that --delete with --crop-roi asks the generator to remove full frames."""
    captured = _setup_download_mocks(monkeypatch, version_names=["v1"])
    runner = CliRunner()
    result = runner.invoke(
        download,
        [
            "--token",
            "token",
            "--config",
            "config.yml",
            "--version",
            "v1",
            "--crop-roi",
            "--delete",
            "--base-path",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert captured["delete_full_frames"] is True


def test_download_clean_requests_full_frame_removal(monkeypatch, tmp_path):
    """Test that --clean with --crop-roi asks the generator to remove full frames."""
    captured = _setup_download_mocks(monkeypatch, version_names=["v1"])
    runner = CliRunner()
    result = runner.invoke(
        download,
        [
            "--token",
            "token",
            "--config",
            "config.yml",
            "--version",
            "v1",
            "--crop-roi",
            "--clean",
            "--base-path",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert captured["delete_full_frames"] is True
