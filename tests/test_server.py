"""Tests for MCP server schema definitions."""

from zotero_mcp.server import (
    ArxivAddInput,
    CollectionItemsInput,
    GetItemInput,
    RecentItemsInput,
    SearchInput,
    UpdateMetadataInput,
)


def test_search_input_defaults():
    s = SearchInput(query="test")
    assert s.query == "test"
    assert s.limit == 10


def test_search_input_limit_validation():
    s = SearchInput(query="test", limit=50)
    assert s.limit == 50

    import pytest
    with pytest.raises(Exception):
        SearchInput(query="test", limit=100)


def test_arxiv_add_input():
    a = ArxivAddInput(arxiv_id="2301.00234")
    assert a.arxiv_id == "2301.00234"


def test_update_metadata_input():
    u = UpdateMetadataInput(item_key="KEY1", updates={"title": "New Title"})
    assert u.item_key == "KEY1"
    assert u.updates["title"] == "New Title"


def test_collection_items_input_defaults():
    c = CollectionItemsInput(collection_key="COL1")
    assert c.limit == 50


def test_recent_items_input_defaults():
    r = RecentItemsInput()
    assert r.limit == 20
