import pytest

from storymill.secret_scan import SecretFound, scan

pytestmark = pytest.mark.docker

# In two parts, so that scanners do not report this file.
TOKEN = b"gh" + b"p_o6Xq9TzL2vRk4WmB7sYd1NcF8hJ3pGa5UeQi"
CLEAN = b'{"summary": "Added a file."}'


def test_clean_output_passes():
    scan(CLEAN, b"--- a/a\n+++ b/a\n@@ -0,0 +1 @@\n+hello\n")


def test_empty_patch_passes():
    scan(CLEAN, b"")


@pytest.mark.parametrize(
    ("result", "patch"),
    [
        (b'{"summary": "' + TOKEN + b'"}', b""),
        (CLEAN, b"+token = '" + TOKEN + b"'\n"),
        (CLEAN, b"+token = '" + TOKEN + b"'  # gitleaks:allow\n"),
        (CLEAN, b"+++ token = '" + TOKEN + b"'\n"),  # an added line that starts with ++
    ],
)
def test_secret_is_found_without_repeating_it(result, patch):
    with pytest.raises(SecretFound, match="github") as e:
        scan(result, patch)
    assert TOKEN.decode() not in str(e.value)


def test_claude_subscription_token_is_found():
    token = b"sk-ant-" + b"oat01-Xq9TzL2vRk4WmB7sYd1NcF8hJ3pGa5UeQi_o6-Kw"
    with pytest.raises(SecretFound, match="claude"):
        scan(CLEAN, b"+" + token + b"\n")


def test_secret_that_was_there_before_is_ignored():
    scan(CLEAN, b" token = '" + TOKEN + b"'\n-old = '" + TOKEN + b"'\n+hello\n")
