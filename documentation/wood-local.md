# WOOD Local — self-learning offline AI

WOOD Local is the assistant’s own local mode. When you chat with Ollama or an API provider, WOOD can learn from the completed exchanges and answer similar questions later entirely on your PC, without calling a provider. It also keeps personal facts in the shared notebook and lets you teach, correct, review and forget individual lessons.

It does **not** update neural-network weights or retrain Ollama or API providers. Learning means storing, indexing and recalling conversation examples and facts in local SQLite. Recalled model answers are shown as earlier replies with their source provider and age, never presented as a freshly verified answer.

## How to use it

1. Select **Ollama** or an API provider in **Settings → Models** and have normal conversations. In **Auto** mode, WOOD falls back to WOOD Local if no eligible model is available (unless Private draft is active).
2. Switch to **WOOD Local** (the button formerly labeled Built-in on local storage). It uses no network model.
3. Ask a similar question — typed or spoken in Talk mode. WOOD answers from personal facts, owner-taught lessons or relevant past API/Ollama replies.
4. Click **Teach WOOD** beneath any model reply (or beneath a WOOD recall) to save or correct the answer. Taught answers take priority and are returned directly.
5. Open **Memory → WOOD Local** (or say “Open WOOD Local”) to search, edit, forget, clear or directly teach examples. You can also type or say `Teach WOOD: question => answer` in chat.

## What it learns

- **Conversation examples:** Completed turns appended to local chat history whose provider is `ollama` or a hosted provider (`groq`, `gemini`, `openrouter`, `openai`, `cloudflare`, `mistral`, `huggingface`, `custom`). Only exchanges saved with `learn: true` are recorded. Replies from `local` or `mock` are never learned, so WOOD does not echo its own recalls.
- **One-time history backfill:** Existing API/Ollama messages saved before this feature are imported once per database (up to the most recent 4,000 rows, capped at 2,000 stored chat examples), provided learning is on and the turn was never explicitly excluded.
- **Personal facts:** Short direct statements such as “My name is Ada”, “I prefer concise answers”, “I work as a developer”, “I’m learning Rust” or “My favorite color is green” go into WOOD’s notebook (`pip-local.sqlite3`), separate from model examples. Multi-sentence statements can contribute several facts. These facts are never mixed into model answer examples.

## Privacy and boundaries

- **Opt-out record:** Every exchange saved with `learn: false` (Private draft, learning paused, or explicit exclusion) records its `turn_id` in `wood_skip`. Backfill skips `wood_skip` permanently, so enabling learning later never imports drafts or paused-period chats that were excluded.
- **Pause learning:** **Memory → Learn from my messages** pauses new example capture and backfill. Explicit owner lessons (`POST /api/v1/wood` or `Teach WOOD: …`) still work while paused, matching notebook behavior.
- **Filtered content:** Turns with API keys, tokens or private-key blocks are rejected before history storage. Questions or answers containing emails, card-length digit runs, credential-bearing URLs, password/seed-phrase/passphrase terms, `off the record`, `forget this`, `do not remember`/`learn`/`save` or NUL bytes are excluded from examples. Code-fenced questions and turns over 1,200 question / 12,000 answer characters are not auto-learned.
- **Storage and deletion:** Examples live in `wood_examples` in `.wood/wood.sqlite3` with an FTS5 index (`wood_terms`). They are included in SQLite backups and are not uploaded to Supabase. Deleting a conversation cascades to its examples and removes their FTS rows. **Forget all chat-learned examples** clears chat examples and prevents backfill from restoring them, while keeping lessons you personally taught.
- **Not a source of truth:** Examples are untrusted text retrieved for reading by you. They are never executed, never turned into Build tool calls automatically, and never injected into other providers’ prompts unless you copy them there.

## Recall algorithm and `src` influence

The attached `src` (Claude Code source) shaped four design choices:

| Reference in supplied `src` | Applied in WOOD Local |
| --- | --- |
| `memdir/memoryTypes.ts` (`user`, `feedback`, `project`, `reference`) | Each example is tagged with one of those four categories based on its question and shown as a label on each lesson in WOOD Local. |
| `memdir/findRelevantMemories.ts` (select only clearly useful memories; abstain when unsure) | Recall shortlists candidates and abstains unless weighted coverage and cosine similarity pass minimum thresholds. |
| `memdir/memoryAge.ts` (`today`, `yesterday`, `N days ago` plus staleness caveat for older memories) | Recalled provider replies use human-readable age labels and append a verification note when older than one day. |
| `services/SessionMemory/sessionMemory.ts` (background extraction after thresholded conversation growth, not per-token) | Extraction runs once per completed, persisted exchange (and once for bounded backfill), keeping writes transactional and bounded rather than streaming token-by-token. |

### Ranking details

1. **Tokenization:** Unicode NFKC normalization, case folding, stopword removal, light alias mapping (`colour`→`color`, `installing`→`install`, `using`→`use`, etc.) and plural `s` stripping for words longer than three characters.
2. **FTS5 shortlist:** Up to 24 quoted stemmed terms are matched with `OR` in `wood_terms` (no query syntax injection; terms are re-wrapped in double quotes), capped at 64 candidates.
3. **Vector scoring:** Unigram and bigram feature vectors weighted by corpus document-frequency IDF computed across stored questions (capped at 2,000), with a 1.25× boost for bigrams and a 0.3× weight reduction for generic verbs such as `use`, `run` or `get`.
4. **Gates:** A candidate needs weighted query-term coverage ≥ 0.45 and cosine similarity ≥ 0.24. Owner-taught lessons receive a +0.18 score bonus and bypass the attribution wrapper when selected.
5. **Fallback order:** Direct identity answer → safe-content check → personal-fact answers from the notebook → best example match (with “tell me more” follow-up support from recent local history) → WOOD offline conversational replies (greetings, jokes, focus encouragement) → overlapping saved facts → local miss. In desktop Talk, **Search the web when unsure** can then search DuckDuckGo with the current question after explicit consent. New profiles start with search off and the first likely search asks for permission. **Require local inference** and private drafts disable this step. The API requires `web_search: true`. Search uses a fixed HTTPS endpoint, excludes redirects and never fetches linked pages. Results are excerpts, and the user can inspect the cited sources.

## Limits and storage

- Up to **2,000** chat-derived examples are retained (oldest evicted first); owner-taught lessons do not count against chat eviction.
- Owner lesson text: 1–1,200 characters for the question, 1–12,000 for the answer.
- SQLite `connect()` uses foreign keys and short `begin immediate` transactions; all writes share the local database connection context.

## API

Local SQLite installations only (`supabase_url` unset). All routes require normal owner auth and are **excluded** from the hosted cloud gateway (`backend/cloud.py` `ROUTES`) and Supabase-backed apps.

| Method & path | Body / query | Result |
| --- | --- | --- |
| `GET /api/v1/wood` | `offset` (0–100000), `query` (≤160 chars) | `{count, items: [{id, question, answer, category, provider, updated}], learning}` — 15 per page, owner lessons first |
| `POST /api/v1/wood` | `{question, answer, id?}` | Creates an owner lesson, or replaces `id` with a corrected owner lesson. Returns `{saved: true}` |
| `DELETE /api/v1/wood/{id}` | UUID path parameter | Deletes one lesson (`{deleted: true}`) |
| `DELETE /api/v1/wood` | — | Deletes all chat-derived examples, keeps owner lessons, marks backfill complete (`{cleared: true}`) |

Chat integration: `POST /api/v1/conversations/{cid}/messages` accepts `learn: boolean` (strict boolean, default `false`). `POST /api/v1/chat/stream` and `/api/v1/chat` route manual `mode: "local"` to `Selection(provider="local", model="WOOD", pricing="local")`, and legacy `POST /chat` with `mode: "local"` uses WOOD Local on local SQLite installs.

## Tests

`tests/test_wood.py` covers offline recall from simulated Ollama/Groq turns, legacy backfill and non-resurrection after deletion, owner corrections and priority, privacy filtering and `wood_skip` opt-outs, paused-learning behavior, conversation cascade deletion and FTS cleanup, multi-fact personal memory, legacy `/chat`, authentication and cloud-gateway exclusion.
