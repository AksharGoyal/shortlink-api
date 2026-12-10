"""Contract tests: every LinkRepository implementation must pass all of these."""

from shortlink_api.repository import LinkRepository


def codes(page: list[tuple[str, str]]) -> list[str]:
    return [code for code, _ in page]


def add_links(repo: LinkRepository, n: int) -> None:
    for i in range(n):
        repo.add(f"code{i:02d}", f"https://example.com/{i}")


def test_get_returns_added_url(repo: LinkRepository) -> None:
    repo.add("abc123", "https://example.com/")
    assert repo.get("abc123") == "https://example.com/"


def test_get_unknown_returns_none(repo: LinkRepository) -> None:
    assert repo.get("nope42") is None


def test_delete_removes_link(repo: LinkRepository) -> None:
    repo.add("abc123", "https://example.com/")
    assert repo.delete("abc123") is True
    assert repo.get("abc123") is None


def test_delete_unknown_returns_false(repo: LinkRepository) -> None:
    assert repo.delete("nope42") is False


def test_count_counts_links(repo: LinkRepository) -> None:
    assert repo.count() == 0
    repo.add("abc123", "https://example.com/")
    assert repo.count() == 1
    repo.add("def456", "https://example.org/")
    assert repo.count() == 2
    repo.delete("abc123")
    assert repo.count() == 1


def test_list_links_returns_insertion_order(repo: LinkRepository) -> None:
    for code in ["ccc333", "aaa111", "bbb222"]:
        repo.add(code, f"https://{code}.example/")
    assert codes(repo.list_links(10, 0)) == ["ccc333", "aaa111", "bbb222"]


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
    assert repo.add("abc123", "https://example.com/") is True
    assert repo.add("abc123", "https://example.org/") is False
    assert repo.get("abc123") == "https://example.com/"


def test_create_link_rejects_url_over_2048_chars(client):
    url = "https://example.com/" + "a" * 2029  # 2049 characters
    response = client.post("/links", json={"url": url})
    assert response.status_code == 422
