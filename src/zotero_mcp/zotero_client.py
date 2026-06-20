"""Zotero API client wrapper using pyzotero."""

from __future__ import annotations

import re
from typing import Any

import httpx
from pyzotero import zotero

from .config import ZoteroConfig


class ZoteroClient:
    """Wrapper around pyzotero with convenience methods for MCP tools."""

    def __init__(self, config: ZoteroConfig):
        self.config = config
        self.zot = zotero.Zotero(config.library_id, config.library_type, config.api_key)

    def search_items(self, query: str, limit: int = 10) -> list[dict]:
        """Search items in the Zotero library."""
        items = self.zot.items(q=query, limit=limit, sort="date", direction="desc")
        return [self._format_item(item) for item in items]

    def get_item(self, item_key: str) -> dict:
        """Get a single item by key."""
        item = self.zot.item(item_key)
        return self._format_item(item)

    def get_collections(self) -> list[dict]:
        """List all collections (paginated)."""
        collections = self.zot.everything(self.zot.collections())
        return [
            {
                "key": c["key"],
                "name": c["data"].get("name", ""),
                "parent": c["data"].get("parentCollection", None),
                "num_items": c["meta"].get("numItems", 0),
            }
            for c in collections
        ]

    def get_collection_items(self, collection_key: str, limit: int = 50) -> list[dict]:
        """Get items in a specific collection."""
        items = self.zot.collection_items(collection_key, limit=limit)
        return [self._format_item(item) for item in items]

    def add_by_arxiv_id(self, arxiv_id: str) -> dict:
        """Add a paper to Zotero by arXiv ID."""
        arxiv_id = arxiv_id.strip()
        if arxiv_id.startswith("http"):
            match = re.search(r"(\d{4}\.\d{4,5})(v\d+)?", arxiv_id)
            if match:
                arxiv_id = match.group(1)

        url = f"https://export.arxiv.org/api/query?id_list={arxiv_id}"
        resp = httpx.get(url, timeout=30)
        resp.raise_for_status()

        from xml.etree import ElementTree

        ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
        root = ElementTree.fromstring(resp.text)
        entry = root.find("atom:entry", ns)
        if entry is None:
            raise ValueError(f"arXiv paper not found: {arxiv_id}")

        title = entry.findtext("atom:title", "", ns).strip().replace("\n", " ")
        summary = entry.findtext("atom:summary", "", ns).strip()
        published = entry.findtext("atom:published", "", ns)[:10]
        authors = [
            a.findtext("atom:name", "", ns) for a in entry.findall("atom:author", ns)
        ]

        template = self.zot.item_template("preprint")
        template["title"] = title
        template["abstractNote"] = summary
        template["date"] = published
        template["url"] = f"https://arxiv.org/abs/{arxiv_id}"
        template["creators"] = [
            {"creatorType": "author", "name": name} for name in authors
        ]
        template["extra"] = f"arXiv:{arxiv_id}"

        result = self.zot.create_items([template])
        if result.get("successful"):
            key = list(result["successful"].values())[0]["key"]
            return {"status": "success", "key": key, "title": title}
        return {"status": "failed", "errors": result.get("failed", {})}

    def update_item_metadata(self, item_key: str, updates: dict[str, Any]) -> dict:
        """Update metadata fields of an existing item."""
        item = self.zot.item(item_key)
        applied = []
        skipped = []
        for field, value in updates.items():
            if field in item["data"]:
                item["data"][field] = value
                applied.append(field)
            else:
                skipped.append(field)
        self.zot.update_item(item)
        result: dict[str, Any] = {"status": "success", "key": item_key, "updated_fields": applied}
        if skipped:
            result["skipped_fields"] = skipped
            result["warning"] = f"Fields not found on item: {', '.join(skipped)}"
        return result

    def get_recent_items(self, limit: int = 20) -> list[dict]:
        """Get recently added items."""
        items = self.zot.items(sort="dateAdded", direction="desc", limit=limit)
        return [self._format_item(item) for item in items]

    def _format_item(self, item: dict) -> dict:
        """Format a Zotero item into a clean dictionary."""
        data = item.get("data", {})
        creators = data.get("creators", [])
        author_names = []
        for c in creators:
            if "name" in c:
                author_names.append(c["name"])
            elif "lastName" in c:
                author_names.append(f"{c.get('firstName', '')} {c['lastName']}".strip())

        return {
            "key": item.get("key", ""),
            "title": data.get("title", ""),
            "authors": author_names,
            "date": data.get("date", ""),
            "abstract": data.get("abstractNote", ""),
            "item_type": data.get("itemType", ""),
            "url": data.get("url", ""),
            "doi": data.get("DOI", ""),
            "tags": [t.get("tag", "") for t in data.get("tags", [])],
            "extra": data.get("extra", ""),
        }
