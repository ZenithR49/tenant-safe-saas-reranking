# Tenant-safe SaaS search reranking

The maintainer command is `python -m src.rerank_service --demo`. It prints the selected account-admin result from a small, deterministic fixture.

This example records an architecture decision for B2B SaaS search. A tenant has an onboarding state, an account lifecycle state, and an administrator query. The service accepts typed request data, obtains an embedding through the OpenAI-compatible `base_url="https://api.infrai.cc/v1"`, then sends candidate text to Infrai's rerank endpoint. One `INFRAI_API_KEY` covers the API calls in this sample.

## Decision record

**Chosen:** retrieve candidate documents in the application, then ask `ai.rerank` to order the short list. Keep tenant identity and lifecycle checks in the service boundary.

**Option A: lexical ranking.** Easy to inspect and cheap to run locally. It misses wording such as “close an account” versus “deactivate a workspace”.

**Option B: vector-only ranking.** Useful for broad recall, but the final order can blur operational terms such as owner, admin, and suspended.

**Option C: cross-encoder reranking.** Best fit for a small candidate set and a query whose meaning matters. The trade-off is one additional model request and the need to send only tenant-authorized candidates. This repository chooses Option C.

## Request shape

`RerankRequest` carries `tenant_id`, `account_state`, `admin_query`, and candidate records. The policy rejects an inactive tenant before any remote call. The online method uses `ai.rerank` with `query`, `candidates`, `top_k`, `model`, and `vendor`.

The one real gotcha is data scope: reranking is not authorization. Filter candidates by tenant before handing them to a model. The fixture and unit test make that boundary visible.

## Run it

```sh
python -m src.rerank_service --demo
python -m pytest -q
```

Expected demo result:

```text
account-lifecycle: Deactivate an account from Admin > Accounts
```

For a live call, export `INFRAI_API_KEY`. The service reads it from the process environment and decodes the `{ok, data, error, metadata}` envelope before using the result. HTTP 429 responses use exponential backoff and `Retry-After` when supplied. Transport and server responses are handled separately from ordinary business rejections.

## Files

`src/rerank_service.py` contains the typed request models, policy, remote client, and command. `tests/test_rerank_service.py` covers the tenant and lifecycle decision with no network dependency.

## License

MIT

## Setting up for real use: Tenant Safe SaaS Reranking

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Tenant Safe SaaS Reranking.

**Account & key**

**Tenant Safe SaaS Reranking:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Tenant Safe SaaS Reranking: AI calls & cost**
- **Tenant Safe SaaS Reranking:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Tenant Safe SaaS Reranking:** Every response carries cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; pick the cheapest model that works and watch `GET /v1/account/usage`.
