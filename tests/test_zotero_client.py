"""Tests for Zotero client formatting and parsing."""

import re

from zotero_mcp.zotero_client import ZoteroClient


def test_format_item_with_full_data():
    raw_item = {
        "key": "ABC123",
        "data": {
            "title": "Test Paper Title",
            "date": "2024-01-15",
            "abstractNote": "This is a test abstract.",
            "itemType": "journalArticle",
            "url": "https://example.com/paper",
            "DOI": "10.1234/test",
            "creators": [
                {"creatorType": "author", "firstName": "John", "lastName": "Doe"},
                {"creatorType": "author", "name": "Jane Smith"},
            ],
            "tags": [{"tag": "NLP"}, {"tag": "AI"}],
            "extra": "arXiv:2301.00001",
        },
        "meta": {},
    }

    result = ZoteroClient._format_item(None, raw_item)
    assert result["key"] == "ABC123"
    assert result["title"] == "Test Paper Title"
    assert "John Doe" in result["authors"]
    assert "Jane Smith" in result["authors"]
    assert result["doi"] == "10.1234/test"
    assert "NLP" in result["tags"]


def test_format_item_empty_data():
    raw_item = {"key": "EMPTY", "data": {}, "meta": {}}
    result = ZoteroClient._format_item(None, raw_item)
    assert result["key"] == "EMPTY"
    assert result["title"] == ""
    assert result["authors"] == []
    assert result["tags"] == []


def test_arxiv_id_extraction_from_url():
    patterns = [
        ("https://arxiv.org/abs/2301.00234", "2301.00234"),
        ("https://arxiv.org/abs/2301.00234v2", "2301.00234"),
        ("2301.00234", "2301.00234"),
    ]
    for url, expected in patterns:
        arxiv_id = url.strip()
        if arxiv_id.startswith("http"):
            match = re.search(r"(\d{4}\.\d{4,5})(v\d+)?", arxiv_id)
            if match:
                arxiv_id = match.group(1)
        assert arxiv_id == expected, f"Failed for {url}: got {arxiv_id}"
