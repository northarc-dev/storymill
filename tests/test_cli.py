import subprocess

import pytest

from storymill.cli import main


def test_console_script_shows_help():
    result = subprocess.run(
        ["storymill", "--help"], check=True, capture_output=True, text=True
    )
    assert "storymill" in result.stdout


def test_command_is_required():
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2
