import pytest
from agentic_qa.policy import check_url, is_allowed, PolicyError


def test_blocklist_blocks_exact():
    with pytest.raises(PolicyError):
        check_url("https://blocked.example.com/path")


def test_blocklist_blocks_subdomain():
    with pytest.raises(PolicyError):
        check_url("https://api.blocked.example.com/path")


def test_allows_unblocked():
    assert is_allowed("https://duckduckgo.com/?q=hi")


def test_invalid_url():
    with pytest.raises(PolicyError):
        check_url("not-a-url")
