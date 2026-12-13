"""
Jejak Sitasi - Type Definitions & Helpers (Python)
"""

from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
import json
import hashlib
import os

@dataclass
class TextCoordinates:
    x: float
    y: float
    width: float
    height: float

@dataclass
class JejakSitasi:
    id: str
    title: str
    pdf_path: str
    page: int
    quote_text: str
    cite_key: Optional[str] = None
    authors: List[str] = field(default_factory=list)
    year: Optional[int] = None
    journal: Optional[str] = None
    doi: Optional[str] = None
    url: Optional[str] = None
    pdf_hash: Optional[str] = None
    context_before: Optional[str] = None
    context_after: Optional[str] = None
    text_coordinates: Optional[TextCoordinates] = None
    mendeley_id: Optional[str] = None
    notes: Optional[str] = None
    aliases: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        """Serialise using the camelCase wire format shared with the JS clients."""
        return {
            "id": self.id,
            "citeKey": self.cite_key,
            "title": self.title,
            "authors": list(self.authors),
            "year": self.year,
            "journal": self.journal,
            "doi": self.doi,
            "url": self.url,
            "pdfPath": self.pdf_path,
            "pdfHash": self.pdf_hash,
            "page": self.page,
            "quoteText": self.quote_text,
            "contextBefore": self.context_before,
            "contextAfter": self.context_after,
            "textCoordinates": asdict(self.text_coordinates) if self.text_coordinates else None,
            "mendeleyId": self.mendeley_id,
            "notes": self.notes,
            "aliases": list(self.aliases),
            "createdAt": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JejakSitasi":
        coords_data = data.get("text_coordinates") or data.get("textCoordinates")
        coords = None
        if coords_data:
            coords = TextCoordinates(
                x=coords_data.get("x", 0),
                y=coords_data.get("y", 0),
                width=coords_data.get("width", 0),
                height=coords_data.get("height", 0)
            )

        return cls(
            id=data["id"],
            title=data.get("title", "Untitled Document"),
            pdf_path=data.get("pdf_path") or data.get("pdfPath", ""),
            page=int(data.get("page", 1)),
            quote_text=data.get("quote_text") or data.get("quoteText", ""),
            cite_key=data.get("cite_key") or data.get("citeKey"),
            authors=data.get("authors", []),
            year=data.get("year"),
            journal=data.get("journal"),
            doi=data.get("doi"),
            url=data.get("url"),
            pdf_hash=data.get("pdf_hash") or data.get("pdfHash"),
            context_before=data.get("context_before") or data.get("contextBefore"),
            context_after=data.get("context_after") or data.get("contextAfter"),
            text_coordinates=coords,
            mendeley_id=data.get("mendeley_id") or data.get("mendeleyId"),
            notes=data.get("notes"),
            aliases=[str(a) for a in (data.get("aliases") or []) if str(a).strip()],
            created_at=data.get("created_at") or data.get("createdAt") or datetime.now(timezone.utc).isoformat()
        )

    def calculate_pdf_hash(self) -> Optional[str]:
        if os.path.isfile(self.pdf_path):
            hasher = hashlib.sha256()
            with open(self.pdf_path, "rb") as f:
                while chunk := f.read(65536):
                    hasher.update(chunk)
            self.pdf_hash = hasher.hexdigest()
            return self.pdf_hash
        return None
