import pytest

from shortlink_api.main import links


@pytest.fixture(autouse=True)
def clear_links():
    links.clear()
