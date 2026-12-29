# WOOD · Phase 1 operating guide

## Local and cloud storage

The default owner is the person using the local Windows account. SQLite is created on first launch. Stop WOOD before copying or restoring `.wood/wood.sqlite3`. Store backups on encrypted storage. Browser-only data and Windows credentials require separate backups. Source snapshots exclude `.env` and the database.

Optional Supabase mode uses the same UI. Each PC runs its own loopback backend. The configured owner can open the same conversations from a second installation. History refresh fetches the latest list, and opening a conversation reloads messages. Profile changes load on the next page load. Device-specific model choices and memory-sharing permissions stay local. This phase does not publish a phone-facing server.

### Configure Supabase

1. Create a [Supabase project](https://supabase.com/pricing) and review current free limits, inactivity rules and data region. Use a dedicated project. Disable open signups for personal use.
2. Create and confirm the owner in **Authentication → Users**. Copy the user's UUID.
3. In SQL Editor run [`001_foundation.sql`](../database/migrations/001_foundation.sql) once. The migration creates four RLS-protected tables and a security-invoker function. Do not disable RLS.
4. Add these values to the root `.env` on each installation. Use the publishable key from the project settings. Never use a service-role or secret key.

   ```dotenv
   WOOD_SUPABASE_URL=https://PROJECT_REFERENCE.supabase.co
   WOOD_SUPABASE_PUBLISHABLE_KEY=sb_publishable_REPLACE_ME
   WOOD_SUPABASE_OWNER_ID=REPLACE_WITH_OWNER_UUID
   ```

5. Restart both servers, sign in with email and password, and check **Settings → Account**. A partial configuration stops startup. A cloud outage never switches a signed-in account to local storage.

Supabase stores conversations, display name, reply language and style, custom instructions, and usage metadata. Messages can contain personal information, tool output and inserted file text. **Require local inference** controls model selection only. For fully local storage, remove all three Supabase variables and restart. Switching stores never copies or deletes data. Browser history import asks before copying into the active store. SQLite history stays on the original PC.

The backend validates identity against Supabase Auth's `/user` endpoint and checks the configured owner's UUID. It sends the signed-in access token to PostgREST so PostgreSQL enforces RLS. Access and refresh tokens stay in server memory. The browser gets a random, HttpOnly, SameSite=Strict session cookie, scoped to `/api`, with a 12-hour maximum session. A restart signs users out. This design assumes one local FastAPI process. HTTPS termination, multi-worker session storage and public deployment are separate work.

**Rollback:** stop clients, back up the four `wood_*` tables, remove the three cloud settings and restart to return to SQLite. Keep the cloud data until the export is verified. For schema removal on an empty project, drop `public.wood_append(uuid,integer,jsonb)` first, then `wood_messages`, `wood_conversations`, `wood_settings` and `wood_usage`. Never drop `auth.users`.

## Models and costs

| Route | Policy |
|---|---|
| Ollama | Local `/api/tags` discovery and `/api/chat` inference. Cloud-tagged and remote models are excluded. Use [Ollama's local-only setting](https://docs.ollama.com/faq) for additional protection. |
| OpenRouter | Only `openrouter/free` or IDs ending in `:free`. Check [limits](https://openrouter.ai/docs/api/reference/limits). |
| Groq, Gemini, Cloudflare, Cerebras, NVIDIA NIM, SambaNova, Cohere, Z.ai and custom | With provider-enforced billing disabled, use **Save free-tier key** in local Auto settings or specify exact IDs in `WOOD_FREE_MODELS`. An explicit list for a provider takes precedence and disables free-tier discovery for that provider. |
| Other hosted models | Blocked unless an administrator lists the exact model in `WOOD_MANUAL_BILLABLE_MODELS`. Manual selections can then incur charges. Never eligible for Auto. |

No automatic paid upgrade. WOOD cannot verify billing or guarantee that every listed model supports chat. Saving a free-tier key confirms that billing is disabled for the account. WOOD filters the catalog and stores the model IDs with a fingerprint of the key and endpoint. Removing or replacing the key clears that list. Public deployments use only server-configured rules. Keep the manual billable list empty and verify the provider's own spending limits.

The additional provider IDs for JSON and spending rules are `anthropic`, `cerebras`, `cohere`, `deepseek`, `fireworks`, `nvidia`, `sambanova`, `together`, `xai` and `zai`. Each accepts a `model` and `api_key` under `providers` in `.wood/api-models.json`. Environment keys follow `WOOD_<PROVIDER>_API_KEY` with the ID in uppercase. Cerebras, NVIDIA and SambaNova catalog requests never send credentials. Anthropic and Cohere use their OpenAI-compatible chat APIs and native model listings. Inference uses the selected provider’s own credentials. A manual billable entry takes precedence over a conflicting free entry.

Example `.env` format:

```dotenv
WOOD_FREE_MODELS=["groq/REPLACE_WITH_VERIFIED_MODEL_ID"]
WOOD_MANUAL_BILLABLE_MODELS=[]
```

Cloudflare requires `WOOD_CLOUDFLARE_ACCOUNT_ID`. A custom provider requires `WOOD_CUSTOM_BASE_URL` including the compatible API prefix, for example `https://inference.example.org/v1`. Only set a trusted endpoint; its operator receives the custom provider key and selected context.

Settings writes keys and per-provider model IDs to `.wood/api-models.json` (UTF-8, with or without BOM). For example, `{"providers":{"gemini":{"api_key":"","model":""},"ollama":{"model":""}}}`. The file is plaintext. Keep it out of source snapshots, shared folders and unencrypted backups. Saves restrict file access to the current account and use atomic replacement. Invalid JSON blocks updates until repaired. Lookup order: JSON, existing Windows Credential Manager entry, `.env`. Clearing a JSON key restores any fallback. Neither storing a model ID nor listing models changes the spending policy or Auto approvals.

Auto evaluates privacy and cost, available keys, installed local models, user-specified capabilities, optional conservative context estimates, and list priority. It tries at most three distinct candidates. Only an availability or rate-limit failure **before** any text can trigger an approved fallback. Choose Manual for a fixed provider. Auto sends only history from the selected provider and sends stored memories only to providers with separate sharing permission. Inserted files default to local inference. Credential detection is best effort. Never paste secrets into conversations, profiles or prompts.

Compare runs only the 2–4 distinct targets selected for Talk. The device remembers the comparison list separately from Auto approvals. Each stream enforces privacy, memory sharing, installed-model checks and spending rules independently. A failed target cannot trigger another provider or a web search. Local shortcuts and direct notebook replies still run once. The UI saves successful answers as a single batch of ordinary exchanges in selection order. Labels use `Compare 1/2 · model-id` so older clients can show the answers individually. Each answer counts toward the history limit. The `comparison_model` field restricts reuse of a compared answer to its original provider and model. Automatic reading uses the first successful answer.

## API

OpenAPI: `http://127.0.0.1:8000/docs`. FastAPI requests require the local development bearer token, plus an active session when cloud mode is configured. In the browser, the Vite bridge accepts only allowlisted methods and routes with `X-Wood-Client: local`; it never sends the bearer token to JavaScript.

| Method | `/api/v1` path | Result |
|---|---|---|
| GET | `/auth/me` | Storage and login status |
| POST | `/auth/sign-in`, `/auth/sign-out` | Start or end a configured Supabase session |
| GET, PATCH | `/settings` | Read or replace the four profile fields |
| GET | `/conversations?offset=0` | Latest 100 summaries per page |
| GET | `/conversations/{id}/messages?offset=0` | Up to 100 exchanges in order |
| POST | `/conversations/{id}/messages` | Atomic append; `expected: 0` creates a new chat |
| DELETE | `/conversations/{id}?revision=1` | Delete matching revision, including messages |
| GET | `/providers` | Key sources, model IDs and cost policy; no secret values |
| GET, POST | `/desktop-pet` | Read state or set `{"enabled":true}` on this PC |
| GET, POST, PATCH | `/memories` | List the local notebook, add/edit `{text,id?}`, or set `{learning}` |
| DELETE | `/memories/{id}` | Forget one local note |
| POST | `/companion` | Process a user statement locally, returning recall, offline responses and relevant notes |
| PATCH | `/providers` | Merge `{"models":{"ollama":"llama3.2:3b"}}`; use `null` to clear an ID |
| POST | `/providers/credentials` | Save a local JSON key, or remove it with `key: null`. Include `remove_windows: true` to delete a legacy Windows key instead |
| POST | `/models` | Discover model IDs and eligibility |
| POST | `/routing/preview` | Select without generating |
| POST | `/chat`, `/chat/stream` | One reply or an SSE stream of `route`, `delta`, `done` or `error` |
| POST | `/chat/compare` | `{request: Generation, targets: [{provider, model}, ...]}`; SSE events carry a zero-based `slot`. Each slot ends with `done` or `error`. Disconnect to cancel all slots. |
| GET | `/usage` | Last 100 model attempts, including latency and reported token counts |

Generation and conversation commits are separate. The client saves a completed exchange with a stable `turn_id`. A retried identical append is idempotent. Stale edits return 409. A failed save can be retried without repeating inference. Stop aborts the streaming HTTP connection through the bridge. A provider may continue computing after disconnection. Only completed turns enter conversation history.

## Verification

```powershell
.\.venv-win\Scripts\python.exe -m pytest -q
.\.venv-win\Scripts\python.exe -m backend.export_api
npm.cmd --prefix frontend run contracts
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run test:db
```

The PostgreSQL test runs the actual migration with PGlite and simulated Supabase roles. Backend tests use temporary SQLite databases, simulated auth and model transports. Live verification requires the owner's project, an installed Ollama model or an approved provider key. Check that a second installation can refresh and open a chat and that signing out blocks access. Keep live secrets out of tests and CI.
