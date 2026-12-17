"""Tenant-scoped SaaS search reranking with a small HTTP boundary."""

from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import dataclass
from typing import Any, Callable, Sequence
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from openai import OpenAI


class InfraiError(RuntimeError):
    """A business response carried by the API envelope."""

    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class SearchCandidate:
    document_id: str
    text: str
    tenant_id: str


@dataclass(frozen=True)
class RerankRequest:
    tenant_id: str
    account_state: str
    admin_query: str
    candidates: tuple[SearchCandidate, ...]
    top_k: int = 3


@dataclass(frozen=True)
class RerankResult:
    document_id: str
    text: str
    score: float


class InfraiRerankClient:
    """Minimal client for the rerank business call."""

    def __init__(self, api_key: str, opener: Callable[..., Any] = urlopen):
        self.api_key = api_key
        self.opener = opener

    def embed(self, text: str) -> list[float]:
        client = OpenAI(api_key=self.api_key, base_url="https://api.infrai.cc/v1")
        response = client.embeddings.create(model="text-embedding-3-small", input=text)
        return list(response.data[0].embedding)

    def rerank(self, request: RerankRequest) -> list[RerankResult]:
        allowed = [c for c in request.candidates if c.tenant_id == request.tenant_id]
        payload = {
            "query": request.admin_query,
            "candidates": [c.text for c in allowed],
            "top_k": min(request.top_k, len(allowed)),
            "model": "auto",
            "vendor": "cohere",
        }
        envelope = self._post("/v1/ai/rerank", payload)
        data = envelope.get("data") or {}
        ranked = data.get("results", data if isinstance(data, list) else [])
        results: list[RerankResult] = []
        for item in ranked:
            index = int(item.get("index", 0))
            if 0 <= index < len(allowed):
                results.append(RerankResult(allowed[index].document_id, allowed[index].text, float(item.get("relevance_score", 0))))
        return results

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        request = Request(
            f"https://api.infrai.cc{path}",
            data=body,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        for attempt in range(4):
            try:
                with self.opener(request, timeout=20) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode("utf-8"))
            except HTTPError as error:
                if error.code == 429 and attempt < 3:
                    retry_after = error.headers.get("Retry-After")
                    time.sleep(float(retry_after) if retry_after else 2**attempt)
                    continue
                raise
            except URLError:
                raise
            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(str(error.get("code") or "request rejected"), error, status)
            return envelope
        raise RuntimeError("request retry budget exhausted")


def choose_local(request: RerankRequest) -> list[RerankResult]:
    """Apply the service policy used before the remote model call."""
    if request.account_state != "active":
        return []
    allowed = [c for c in request.candidates if c.tenant_id == request.tenant_id]
    terms = set(request.admin_query.lower().split())
    ranked = sorted(allowed, key=lambda c: len(terms & set(c.text.lower().split())), reverse=True)
    return [RerankResult(c.document_id, c.text, 1.0) for c in ranked[: request.top_k]]


def demo() -> None:
    request = RerankRequest(
        tenant_id="clinic-a",
        account_state="active",
        admin_query="deactivate an account",
        candidates=(
            SearchCandidate("account-lifecycle", "Deactivate an account from Admin > Accounts", "clinic-a"),
            SearchCandidate("member-invite", "Invite a new workspace member", "clinic-a"),
            SearchCandidate("other-tenant", "Deactivate an account", "clinic-b"),
        ),
    )
    chosen = choose_local(request)
    print(f"{chosen[0].document_id}: {chosen[0].text}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Rerank tenant-scoped SaaS search results")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.demo:
        demo()
        return
    key = os.environ["INFRAI_API_KEY"]
    print("Set a typed RerankRequest in your service and call InfraiRerankClient(key).rerank(request).")
    print(f"API key loaded: {bool(key)}")


if __name__ == "__main__":
    main()
