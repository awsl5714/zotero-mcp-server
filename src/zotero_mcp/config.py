"""Configuration for Zotero MCP Server."""

import os
from pydantic import BaseModel, Field


class ZoteroConfig(BaseModel):
    library_id: str = Field(default_factory=lambda: os.environ.get("ZOTERO_LIBRARY_ID", ""))
    library_type: str = Field(
        default_factory=lambda: os.environ.get("ZOTERO_LIBRARY_TYPE", "user")
    )
    api_key: str = Field(default_factory=lambda: os.environ.get("ZOTERO_API_KEY", ""))

    def validate_config(self) -> bool:
        return bool(self.library_id and self.api_key)
