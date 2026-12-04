"""Minimal PostgREST client for Supabase (service role)."""
from __future__ import annotations

from typing import Any, Optional

import httpx

from app.core.config import get_settings


class SupabaseRestError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class SupabaseRest:
    def __init__(self, url: str, key: str):
        self.base = url.rstrip("/") + "/rest/v1"
        self.key = key
        self._client = httpx.Client(
            base_url=self.base,
            headers={
                "apikey": key,
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Prefer": "return=representation",
            },
            timeout=30.0,
        )

    def close(self) -> None:
        self._client.close()

    def _raise(self, res: httpx.Response) -> None:
        if res.is_success:
            return
        try:
            detail = res.json()
            msg = detail.get("message") or detail.get("error") or res.text
        except Exception:
            msg = res.text
        raise SupabaseRestError(res.status_code, str(msg))

    def select(
        self,
        table: str,
        *,
        params: Optional[dict[str, str]] = None,
        eq: Optional[dict[str, str]] = None,
        order: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        q: dict[str, str] = {"select": "*"}
        if params:
            q.update(params)
        if eq:
            for k, v in eq.items():
                q[k] = f"eq.{v}"
        if order:
            q["order"] = order
        res = self._client.get(f"/{table}", params=q)
        self._raise(res)
        data = res.json()
        return data if isinstance(data, list) else []

    def insert(self, table: str, rows: list[dict[str, Any]] | dict[str, Any]) -> list[dict[str, Any]]:
        payload = rows if isinstance(rows, list) else [rows]
        res = self._client.post(f"/{table}", json=payload)
        self._raise(res)
        data = res.json()
        return data if isinstance(data, list) else [data]

    def upsert(
        self,
        table: str,
        rows: list[dict[str, Any]] | dict[str, Any],
        *,
        on_conflict: str,
    ) -> list[dict[str, Any]]:
        payload = rows if isinstance(rows, list) else [rows]
        res = self._client.post(
            f"/{table}",
            json=payload,
            headers={"Prefer": "resolution=merge-duplicates,return=representation"},
            params={"on_conflict": on_conflict},
        )
        self._raise(res)
        data = res.json()
        return data if isinstance(data, list) else [data]

    def update(self, table: str, patch: dict[str, Any], *, eq: dict[str, str]) -> list[dict[str, Any]]:
        params = {k: f"eq.{v}" for k, v in eq.items()}
        res = self._client.patch(f"/{table}", params=params, json=patch)
        self._raise(res)
        data = res.json()
        return data if isinstance(data, list) else []

    def delete(self, table: str, *, eq: dict[str, str]) -> None:
        params = {k: f"eq.{v}" for k, v in eq.items()}
        res = self._client.delete(f"/{table}", params=params)
        self._raise(res)

    def delete_all(self, table: str, *, pk: str) -> int:
        """Delete every row (PostgREST requires a filter). Returns deleted count."""
        rows = self.select(table, params={"select": pk})
        n = 0
        for r in rows:
            key = r.get(pk)
            if key is None or key == "":
                continue
            self.delete(table, eq={pk: str(key)})
            n += 1
        return n


_client: Optional[SupabaseRest] = None


def get_supabase() -> SupabaseRest:
    global _client
    s = get_settings()
    if not s.supabase_configured():
        raise RuntimeError(
            "Supabase is not configured (SUPABASE_URL + SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY)"
        )
    if _client is None:
        _client = SupabaseRest(s.supabase_url.strip(), s.supabase_api_key())
    return _client


def reset_supabase_client() -> None:
    global _client
    if _client is not None:
        _client.close()
    _client = None
