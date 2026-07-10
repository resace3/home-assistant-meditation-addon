"""Read-only meditation and sound catalogue queries."""

from __future__ import annotations

from typing import Any, Dict, List

from ..database import Database


class CatalogService:
    def __init__(self, database: Database):
        self.database = database

    def meditations(self) -> List[Dict[str, Any]]:
        rows = self.database.rows(
            """
            SELECT id, slug, name, description, category, default_duration_sec,
                   guidance_audio_path, enabled
            FROM meditations WHERE enabled=1 ORDER BY id
            """
        )
        return [
            {
                "id": int(row["id"]),
                "slug": row["slug"],
                "name": row["name"],
                "description": row["description"],
                "category": row["category"],
                "default_duration_sec": int(row["default_duration_sec"]),
                "audio_url": "static/audio/" + row["guidance_audio_path"],
                "enabled": bool(row["enabled"]),
            }
            for row in rows
        ]

    def sounds(self) -> List[Dict[str, Any]]:
        rows = self.database.rows(
            """
            SELECT id, slug, name, category, default_volume, loop_enabled,
                   license_name, attribution, file_path, enabled
            FROM sounds WHERE enabled=1 ORDER BY id
            """
        )
        return [
            {
                "id": int(row["id"]),
                "slug": row["slug"],
                "name": row["name"],
                "category": row["category"],
                "default_volume": float(row["default_volume"]),
                "loop_enabled": bool(row["loop_enabled"]),
                "license_name": row["license_name"],
                "attribution": row["attribution"],
                "audio_url": "static/audio/" + row["file_path"],
                "enabled": bool(row["enabled"]),
            }
            for row in rows
        ]

    def resolve_audio(self, kind: str, slug: str) -> str:
        if kind == "meditations":
            rows = self.database.rows(
                "SELECT guidance_audio_path AS relative_path FROM meditations "
                "WHERE slug=? AND enabled=1",
                (slug,),
            )
        elif kind == "sounds":
            rows = self.database.rows(
                "SELECT file_path AS relative_path FROM sounds WHERE slug=? AND enabled=1",
                (slug,),
            )
        else:
            rows = []
        if not rows:
            raise KeyError(slug)
        return str(rows[0]["relative_path"])
