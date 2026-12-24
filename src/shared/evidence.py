"""Evidence contract shared by the growth engine modules."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from urllib.parse import urlsplit, urlunsplit


SOURCE_TYPES = {"reddit", "review", "competitor_site", "documentation", "community", "other"}
PROVENANCE = {"observed", "synthetic"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalized_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc or parts.username or parts.password:
        raise ValueError("A public http(s) source URL is required")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", parts.query, ""))


@dataclass
class Evidence:
    source_url: str
    title: str
    excerpt: str
    source_type: str
    collection_method: str
    provenance: str = "observed"
    published_at: str | None = None
    collected_at: str = field(default_factory=utc_now)
    engagement: dict = field(default_factory=dict)
    competitor: str | None = None
    id: str = ""

    def __post_init__(self) -> None:
        self.source_url = normalized_url(self.source_url)
        self.title = self.title.strip()[:300]
        self.excerpt = self.excerpt.strip()[:3000]
        if not self.title or not self.excerpt:
            raise ValueError("Evidence needs a title and permitted excerpt")
        if self.source_type not in SOURCE_TYPES or self.provenance not in PROVENANCE:
            raise ValueError("Invalid source type or provenance")
        if not self.collection_method.strip():
            raise ValueError("Collection method is required")
        for value in (self.published_at, self.collected_at):
            if value:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not isinstance(self.engagement, dict):
            raise ValueError("Engagement must be an object")
        self.id = hashlib.sha256((self.source_url + "\n" + self.excerpt.casefold()).encode()).hexdigest()[:32]

    def to_dict(self) -> dict:
        return asdict(self)


def evidence_from_dict(row: dict, *, default_provenance: str = "observed") -> Evidence:
    allowed = set(Evidence.__dataclass_fields__) - {"id"}
    data = {k: v for k, v in row.items() if k in allowed and v not in ("", None)}
    data.setdefault("provenance", default_provenance)
    if isinstance(data.get("engagement"), str):
        data["engagement"] = json.loads(data["engagement"])
    return Evidence(**data)
