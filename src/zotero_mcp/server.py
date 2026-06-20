"""MCP Server implementation for Zotero integration."""

from __future__ import annotations

import json
import logging

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    GetPromptResult,
    Prompt,
    PromptArgument,
    PromptMessage,
    Resource,
    TextContent,
    Tool,
)
from pydantic import BaseModel, Field

from .config import ZoteroConfig
from .zotero_client import ZoteroClient

logger = logging.getLogger(__name__)

app = Server("zotero-mcp-server")
_client: ZoteroClient | None = None


def get_client() -> ZoteroClient:
    global _client
    if _client is None:
        config = ZoteroConfig()
        if not config.validate_config():
            raise RuntimeError(
                "Zotero API credentials not configured. "
                "Set ZOTERO_LIBRARY_ID and ZOTERO_API_KEY environment variables."
            )
        _client = ZoteroClient(config)
    return _client


# ── Tool Input Schemas ──


class SearchInput(BaseModel):
    query: str = Field(description="Search query string")
    limit: int = Field(default=10, description="Maximum number of results", le=50)


class ArxivAddInput(BaseModel):
    arxiv_id: str = Field(description="arXiv paper ID (e.g., '2301.00234') or URL")


class UpdateMetadataInput(BaseModel):
    item_key: str = Field(description="Zotero item key")
    updates: dict = Field(description="Dictionary of field names and new values to update")


class GetItemInput(BaseModel):
    item_key: str = Field(description="Zotero item key")


class CollectionItemsInput(BaseModel):
    collection_key: str = Field(description="Zotero collection key")
    limit: int = Field(default=50, description="Maximum number of results", le=100)


class RecentItemsInput(BaseModel):
    limit: int = Field(default=20, description="Number of recent items to retrieve", le=50)


# ── Tools ──


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="search_papers",
            description="Search for papers in the Zotero library by keyword, title, or author",
            inputSchema=SearchInput.model_json_schema(),
        ),
        Tool(
            name="add_arxiv_paper",
            description="Add a paper to Zotero by its arXiv ID or URL",
            inputSchema=ArxivAddInput.model_json_schema(),
        ),
        Tool(
            name="update_metadata",
            description="Update metadata fields of an existing Zotero item",
            inputSchema=UpdateMetadataInput.model_json_schema(),
        ),
        Tool(
            name="get_item",
            description="Get detailed information about a specific Zotero item by key",
            inputSchema=GetItemInput.model_json_schema(),
        ),
        Tool(
            name="get_collection_items",
            description="List all items in a specific Zotero collection",
            inputSchema=CollectionItemsInput.model_json_schema(),
        ),
        Tool(
            name="get_recent_items",
            description="Get recently added items from the Zotero library",
            inputSchema=RecentItemsInput.model_json_schema(),
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    client = get_client()

    if name == "search_papers":
        params = SearchInput(**arguments)
        results = client.search_items(params.query, params.limit)
        return [TextContent(type="text", text=json.dumps(results, ensure_ascii=False, indent=2))]

    elif name == "add_arxiv_paper":
        params = ArxivAddInput(**arguments)
        result = client.add_by_arxiv_id(params.arxiv_id)
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

    elif name == "update_metadata":
        params = UpdateMetadataInput(**arguments)
        result = client.update_item_metadata(params.item_key, params.updates)
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

    elif name == "get_item":
        params = GetItemInput(**arguments)
        result = client.get_item(params.item_key)
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

    elif name == "get_collection_items":
        params = CollectionItemsInput(**arguments)
        results = client.get_collection_items(params.collection_key, params.limit)
        return [TextContent(type="text", text=json.dumps(results, ensure_ascii=False, indent=2))]

    elif name == "get_recent_items":
        params = RecentItemsInput(**arguments)
        results = client.get_recent_items(params.limit)
        return [TextContent(type="text", text=json.dumps(results, ensure_ascii=False, indent=2))]

    raise ValueError(f"Unknown tool: {name}")


# ── Resources ──


@app.list_resources()
async def list_resources() -> list[Resource]:
    client = get_client()
    collections = client.get_collections()
    resources = [
        Resource(
            uri="zotero://recent",
            name="Recent Items",
            description="Recently added items in the Zotero library",
            mimeType="application/json",
        )
    ]
    for col in collections:
        resources.append(
            Resource(
                uri=f"zotero://collection/{col['key']}",
                name=f"Collection: {col['name']}",
                description=f"Items in collection '{col['name']}' ({col['num_items']} items)",
                mimeType="application/json",
            )
        )
    return resources


@app.read_resource()
async def read_resource(uri: str) -> str:
    client = get_client()
    uri_str = str(uri)

    if uri_str.rstrip("/") == "zotero://recent":
        items = client.get_recent_items(20)
        return json.dumps(items, ensure_ascii=False, indent=2)

    if uri_str.startswith("zotero://collection/"):
        collection_key = uri_str.split("/")[-1]
        items = client.get_collection_items(collection_key)
        return json.dumps(items, ensure_ascii=False, indent=2)

    raise ValueError(f"Unknown resource URI: {uri}")


# ── Prompts ──


@app.list_prompts()
async def list_prompts() -> list[Prompt]:
    return [
        Prompt(
            name="literature_review",
            description="Generate a structured literature review template from papers in a collection",
            arguments=[
                PromptArgument(
                    name="topic",
                    description="Research topic for the literature review",
                    required=True,
                ),
                PromptArgument(
                    name="collection_key",
                    description="Zotero collection key to pull papers from (optional)",
                    required=False,
                ),
            ],
        ),
        Prompt(
            name="paper_summary",
            description="Summarize a specific paper from the Zotero library",
            arguments=[
                PromptArgument(
                    name="item_key",
                    description="Zotero item key of the paper to summarize",
                    required=True,
                ),
            ],
        ),
    ]


@app.get_prompt()
async def get_prompt(name: str, arguments: dict | None = None) -> GetPromptResult:
    client = get_client()
    arguments = arguments or {}

    if name == "literature_review":
        topic = arguments.get("topic", "")
        collection_key = arguments.get("collection_key")

        if collection_key:
            papers = client.get_collection_items(collection_key)
        else:
            papers = client.search_items(topic, limit=20)

        papers_text = "\n\n".join(
            f"- **{p['title']}** ({p['date']})\n  Authors: {', '.join(p['authors'])}\n  "
            f"Abstract: {p['abstract'][:300]}..."
            for p in papers
            if p.get("title")
        )

        return GetPromptResult(
            description=f"Literature review template for: {topic}",
            messages=[
                PromptMessage(
                    role="user",
                    content=TextContent(
                        type="text",
                        text=(
                            f"Please write a structured literature review on the topic: "
                            f"'{topic}'\n\n"
                            f"Based on the following papers from my Zotero library:\n\n"
                            f"{papers_text}\n\n"
                            f"Structure the review with:\n"
                            f"1. Introduction & Background\n"
                            f"2. Key Themes & Findings\n"
                            f"3. Methodological Approaches\n"
                            f"4. Research Gaps\n"
                            f"5. Future Directions\n\n"
                            f"Cite papers using [Author, Year] format."
                        ),
                    ),
                )
            ],
        )

    elif name == "paper_summary":
        item_key = arguments.get("item_key", "")
        paper = client.get_item(item_key)

        return GetPromptResult(
            description=f"Summary of: {paper.get('title', 'Unknown')}",
            messages=[
                PromptMessage(
                    role="user",
                    content=TextContent(
                        type="text",
                        text=(
                            f"Please provide a detailed academic summary of this paper:\n\n"
                            f"**Title:** {paper.get('title', '')}\n"
                            f"**Authors:** {', '.join(paper.get('authors', []))}\n"
                            f"**Date:** {paper.get('date', '')}\n"
                            f"**Abstract:** {paper.get('abstract', '')}\n\n"
                            f"Include:\n"
                            f"1. Research problem & motivation\n"
                            f"2. Key methodology\n"
                            f"3. Main results & contributions\n"
                            f"4. Limitations\n"
                            f"5. Relevance to current research"
                        ),
                    ),
                )
            ],
        )

    raise ValueError(f"Unknown prompt: {name}")


async def run_server():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


def main():
    import asyncio

    asyncio.run(run_server())


if __name__ == "__main__":
    main()
