# WOOD security review

Scope: desktop and cloud boundaries, routine execution, stored data, backup recovery, packaging and client caching. This is a code review and targeted test record, not independent certification.

| Area | Controls and residual risk |
| --- | --- |
| Hosted access | The gateway refuses startup without HTTPS configuration and a Supabase owner. It validates host, origin, JSON size and allowed routes, sets security headers and limits sign-in attempts. Sessions use secure, HTTP-only, strict same-site cookies. Keep the proxy private upstream; the process-wide login limiter can also temporarily block the owner. |
| Desktop separation | The public gateway excludes provider writes, Windows control, remote pairing, microphone, the desktop helper, developer workspace, legacy endpoints and API docs. The desktop uses a separate loopback cookie. Desktop PowerShell and MCP still run with Windows user permissions. |
| Automation | Inputs use strict schemas. No dynamic code, browser controls or external programs can be invoked through a workflow plugin. A database transaction claims the scheduled day. Mutating actions are proposals in the existing revision-checked Build queue. Review task imports and generated text before approval. |
| Data | Queries use bound parameters. Search terms are quoted before FTS matching. Knowledge is excluded from automatic companion context. WOOD Local examples stay in local SQLite, exclude secrets and explicit opt-outs (`wood_skip`), never echo into themselves, and are excluded from the cloud gateway. Reports, drafts, learned examples, local databases, exported CSVs and backups may contain sensitive information. Local storage is unencrypted. Use disk encryption and protect the user account. |
| PWA | No API requests or authenticated pages are cached by the service worker. Only public icons and an offline page persist in its cache. Shared devices retain browser preferences; sign out and clear site data after use. |
| Recovery | Archive entries are allowlisted and size-limited. Snapshots use SQLite’s backup API. Integrity checks and a safety copy precede replacement. Recovery is an offline administrative action; never use unknown archives. |
| Distribution | The cloud build uses an allowlisted context. The Windows build excludes hidden local configuration, generates a new API token and requires a clean virtual environment. The portable executable is unsigned. Review dependencies and verify the release from a trusted source. |

Automated evidence: `tests/test_automation.py`, `tests/test_voice.py`, `tests/test_developer.py`, `tests/device_smoke.py` and `frontend/tests/database.test.mjs`. Recheck dependencies using `python -m pip check` and `npm --prefix frontend audit --omit=dev`. Dependency compatibility checks do not replace a vulnerability review. No live cloud account or physical mobile device is required by these tests.
