"""Contract tests: every LinkRepository implementation must pass all of these."""

from datetime import UTC, datetime

from shortlink_api.repository import Link, LinkRepository

T0 = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
T1 = datetime(2026, 12, 13, 10, 1, tzinfo=UTC)
# Expiry times must be in the future: Postgres checks expires_at > created_at,
# and created_at is the real time of the insert.
E0 = datetime(2099, 1, 1, tzinfo=UTC)
E1 = datetime(2099, 1, 2, tzinfo=UTC)


def codes(page: list[tuple[str, Link]]) -> list[str]:
    return [code for code, _ in page]


def add_links(repo: LinkRepository, n: int) -> None:
    for i in range(n):
        repo.add(f"code{i:02d}", f"https://example.com/{i}", E0)


def test_get_returns_added_url(repo: LinkRepository) -> None:
    repo.add("abc123", "https://example.com/", E0)
    assert repo.get("abc123") == Link("https://example.com/", E0)


def test_get_unknown_returns_none(repo: LinkRepository) -> None:
    assert repo.get("nope42") is None


def test_delete_removes_link(repo: LinkRepository) -> None:
    repo.add("abc123", "https://example.com/", E0)
    assert repo.delete("abc123") is True
    assert repo.get("abc123") is None


def test_delete_unknown_returns_false(repo: LinkRepository) -> None:
    assert repo.delete("nope42") is False


def test_count_counts_links(repo: LinkRepository) -> None:
    assert repo.count() == 0
    repo.add("abc123", "https://example.com/", E0)
    assert repo.count() == 1
    repo.add("def456", "https://example.org/", E0)
    assert repo.count() == 2
    repo.delete("abc123")
    assert repo.count() == 1


def test_list_links_returns_insertion_order(repo: LinkRepository) -> None:
    for code in ["ccc333", "aaa111", "bbb222"]:
        repo.add(code, f"https://{code}.example/", E0)
    assert codes(repo.list_links(10, 0)) == ["ccc333", "aaa111", "bbb222"]


def test_list_links_includes_expiry(repo: LinkRepository) -> None:
    repo.add("aaa111", "https://a.example/", E0)
    repo.add("bbb222", "https://b.example/", E1)
    assert repo.list_links(10, 0) == [
        ("aaa111", Link("https://a.example/", E0)),
        ("bbb222", Link("https://b.example/", E1)),
    ]


def test_list_links_paginates(repo: LinkRepository) -> None:
    add_links(repo, 10)
    assert codes(repo.list_links(3, 0)) == ["code00", "code01", "code02"]
    assert codes(repo.list_links(3, 3)) == ["code03", "code04", "code05"]
    assert codes(repo.list_links(3, 9)) == ["code09"]
    assert codes(repo.list_links(3, 10)) == []


def test_list_links_offset_past_end_returns_empty(repo: LinkRepository) -> None:
    add_links(repo, 5)
    assert repo.list_links(3, 10) == []


def test_add_existing_code_returns_false_and_keeps_original(
    repo: LinkRepository,
) -> None:
    assert repo.add("abc123", "https://example.com/", E0) is True
    assert repo.add("abc123", "https://example.org/", E0) is False
    assert repo.get("abc123") == Link("https://example.com/", E0)


def test_first_hit_returns_one(repo: LinkRepository) -> None:
    assert repo.hit("203.0.113.7", T0) == 1


def test_hits_in_same_window_add_up(repo: LinkRepository) -> None:
    repo.hit("203.0.113.7", T0)
    assert repo.hit("203.0.113.7", T0) == 2


def test_new_window_starts_over(repo: LinkRepository) -> None:
    repo.hit("203.0.113.7", T0)
    assert repo.hit("203.0.113.7", T1) == 1


def test_clients_are_counted_separately(repo: LinkRepository) -> None:
    repo.hit("203.0.113.7", T0)
    assert repo.hit("203.0.113.8", T0) == 1


def test_purge_removes_only_old_windows(repo: LinkRepository) -> None:
    repo.hit("203.0.113.7", T0)
    repo.hit("203.0.113.8", T0)
    repo.hit("203.0.113.7", T1)
    assert repo.purge_rate_limits(T1) == 2
    assert repo.hit("203.0.113.7", T1) == 2


def test_purge_with_nothing_old_returns_zero(repo: LinkRepository) -> None:
    repo.hit("203.0.113.8", T1)
    assert repo.purge_rate_limits(T1) == 0
    assert repo.hit("203.0.113.8", T1) == 2


def test_purge_expired_removes_only_older_links(repo: LinkRepository) -> None:
    repo.add("aaa111", "https://a.example/", E0)
    repo.add("bbb222", "https://b.example/", E1)
    assert repo.purge_expired(E1) == 1
    assert repo.get("aaa111") is None
    assert repo.get("bbb222") is not None
