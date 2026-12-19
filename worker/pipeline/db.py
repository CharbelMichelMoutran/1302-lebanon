"""Thin Supabase client over its REST APIs (PostgREST for tables, Storage for files).

The worker uses the service-role key, which bypasses Row Level Security: it is the only
writer. requests instead of supabase-py keeps the container small and every call visible.
"""

from __future__ import annotations

import os

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Every call has a timeout: without one, a connection that drops silently hangs forever.
TIMEOUT = (10, 120)  # seconds to connect, seconds between bytes received


def _with_timeout(request):
    def wrapped(method, url, **kw):
        kw.setdefault("timeout", TIMEOUT)
        return request(method, url, **kw)
    return wrapped


class Supabase:
    def __init__(self, url: str = "", key: str = ""):
        self.url = (url or os.environ["SUPABASE_URL"]).rstrip("/")
        key = key or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        self.h = {"apikey": key, "Authorization": f"Bearer {key}"}
        self.s = requests.Session()
        # retry transient failures (dropped connections, 5xx) with backoff, including POSTs:
        # our writes are idempotent (upserts, or per-segment cleanup before writing)
        retry = Retry(total=5, backoff_factor=1.5, status_forcelist=(502, 503, 504), allowed_methods=None)
        self.s.mount("https://", HTTPAdapter(max_retries=retry))
        self.s.request = _with_timeout(self.s.request)

    def _check(self, r: requests.Response) -> requests.Response:
        if r.status_code >= 400:
            raise RuntimeError(f"{r.request.method} {r.url} -> {r.status_code}: {r.text[:300]}")
        return r

    # --- tables ---
    def insert(self, table: str, rows):
        r = self.s.post(f"{self.url}/rest/v1/{table}", json=rows,
                        headers={**self.h, "Prefer": "return=representation"})
        return self._check(r).json()

    def update(self, table: str, match: dict, values: dict):
        params = {k: f"eq.{v}" for k, v in match.items()}
        r = self.s.patch(f"{self.url}/rest/v1/{table}", params=params, json=values,
                         headers={**self.h, "Prefer": "return=representation"})
        return self._check(r).json()

    def select(self, table: str, params: dict):
        return self._check(self.s.get(f"{self.url}/rest/v1/{table}", params=params, headers=self.h)).json()

    def rpc(self, fn: str, args: dict):
        r = self._check(self.s.post(f"{self.url}/rest/v1/rpc/{fn}", json=args, headers=self.h))
        return r.json() if r.content else None  # functions returning void send an empty body

    def delete(self, table: str, match: dict) -> None:
        params = {k: f"eq.{v}" for k, v in match.items()}
        self._check(self.s.delete(f"{self.url}/rest/v1/{table}", params=params, headers=self.h))

    # --- storage ---
    def upload(self, bucket: str, path: str, data: bytes, content_type: str = "image/jpeg") -> str:
        r = self.s.post(f"{self.url}/storage/v1/object/{bucket}/{path}", data=data,
                        headers={**self.h, "Content-Type": content_type, "x-upsert": "true"})
        self._check(r)
        return path

    def download(self, bucket: str, path: str, dest) -> None:
        with self.s.get(f"{self.url}/storage/v1/object/{bucket}/{path}", headers=self.h, stream=True) as r:
            self._check(r)
            with open(dest, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
