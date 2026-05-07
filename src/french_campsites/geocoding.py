from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests


class ReverseGeocoder:
    def __init__(
        self,
        *,
        reverse_url: str,
        cache_path: Path,
        enabled: bool,
        timeout_seconds: int,
        session: requests.Session | None = None,
    ) -> None:
        self.reverse_url = reverse_url
        self.cache_path = cache_path
        self.enabled = enabled
        self.timeout_seconds = timeout_seconds
        self.session = session or requests.Session()
        self.cache: dict[str, dict[str, str]] = self._load_cache()

    def lookup(self, latitude: float, longitude: float) -> dict[str, str]:
        if not self.enabled:
            return {}
        key = f"{latitude:.6f},{longitude:.6f}"
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        try:
            response = self.session.get(
                self.reverse_url,
                params={"lat": latitude, "lon": longitude},
                timeout=self.timeout_seconds,
                headers={"User-Agent": "french-campsites/0.1"},
            )
            response.raise_for_status()
        except requests.RequestException:
            return {}
        result = self._parse_response(response.json())
        self.cache[key] = result
        self._save_cache()
        return result

    def _load_cache(self) -> dict[str, dict[str, str]]:
        if not self.cache_path.exists():
            return {}
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
        if not isinstance(data, dict):
            return {}
        return {
            str(key): {str(inner_key): str(inner_value) for inner_key, inner_value in value.items()}
            for key, value in data.items()
            if isinstance(value, dict)
        }

    def _save_cache(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps(self.cache, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    @staticmethod
    def _parse_response(payload: dict[str, Any]) -> dict[str, str]:
        features = payload.get("features")
        if not isinstance(features, list) or not features:
            return {}
        first = features[0]
        if not isinstance(first, dict):
            return {}
        properties = first.get("properties")
        if not isinstance(properties, dict):
            return {}
        return {
            "full_address": str(properties.get("label") or ""),
            "city": str(properties.get("city") or properties.get("municipality") or ""),
            "postal_code": str(properties.get("postcode") or ""),
        }
