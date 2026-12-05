from typing import Protocol


class LinkRepository(Protocol):
    def get(self, code: str) -> str | None: ...

    def add(self, code: str, url: str) -> None: ...

    def delete(self, code: str) -> bool: ...

    def list_links(self, limit: int, offset: int) -> list[tuple[str, str]]: ...

    def count(self) -> int: ...


class InMemoryLinkRepository:
    def __init__(self) -> None:
        self._links: dict[str, str] = {}

    def get(self, code: str) -> str | None:
        return self._links.get(code)

    def add(self, code: str, url: str) -> None:
        self._links[code] = url

    def delete(self, code: str) -> bool:
        return self._links.pop(code, None) is not None

    def list_links(self, limit: int, offset: int) -> list[tuple[str, str]]:
        links = list(self._links.items())
        return links[offset : offset + limit]

    def count(self) -> int:
        return len(self._links)
