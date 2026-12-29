# Operating WOOD

## Windows portable distribution

Extract the entire ZIP into a private, writable directory. Launch `WOOD.exe`. It starts a bundled Python 3.14 runtime, Electron window and compiled React interface, creates a random API token on first use and stores data alongside the launcher. Windows x64 is required. Git, Chrome/Edge for browser control, installed speech languages and Ollama are optional. This is an unsigned portable build.

Use the original `run.bat` for your existing source profile. To move databases, use the backup procedure below. Keep credentials, projects and device settings separate. For upgrades, extract into a fresh folder and verify the restored data before retiring the old copy.

Rebuild on Windows with Python 3.14 x64, Node.js 22.12+, the Rust x64 MSVC toolchain, the .NET Framework x64 C# compiler and a **clean** virtual environment containing only `requirements.txt` and its dependencies:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run desktop:install
npm.cmd --prefix frontend run build
.\.venv-win\Scripts\python.exe deployment/package.py
```

The packager copies the runtime and installed libraries, filters local configuration and caches, compiles the launcher and checks imports before writing `releases/WOOD-windows-x64.zip`. Inspect third-party licenses and sign the release before wider redistribution.

## Hosted gateway and mobile PWA

Use an existing Linux host with Docker Engine and Compose, DNS and ports 80/443. Hosting, domains and provider usage may incur fees. WOOD does not provision accounts or upgrade plans. For a zero-cost setup keep the desktop installation unless you already have suitable infrastructure. The hosted service is separate from the Windows host.

1. Set up Supabase using [the owner and RLS guide](foundation.md#configure-supabase). Disable public sign-ups. Configure a dedicated owner account. Do not use a service-role key.
2. Point your DNS name to the host. Create `.wood/cloud.env` in the checkout, readable only by the deployment owner. Use a new random API token of at least 32 characters. Example names and placeholders:

```dotenv
WOOD_PUBLIC_ORIGIN=https://wood.example.org
WOOD_API_TOKEN=REPLACE_WITH_NEW_RANDOM_SERVER_SECRET
WOOD_SUPABASE_URL=https://projectref.supabase.co
WOOD_SUPABASE_PUBLISHABLE_KEY=sb_publishable_REPLACE_ME
WOOD_SUPABASE_OWNER_ID=REPLACE_WITH_OWNER_UUID
TZ=Etc/UTC
```

3. Configure any approved free providers through environment variables. No billable overrides are accepted. The browser cannot change server credentials. The cloud process cannot access your PC’s Ollama endpoint. Choose a server-side provider or use built-in features.
4. Run from the checkout on the host:

```sh
export WOOD_DOMAIN=wood.example.org
docker compose config --quiet
docker compose up --build -d
docker compose ps
curl --fail "https://$WOOD_DOMAIN/health"
```

The domain must match `WOOD_PUBLIC_ORIGIN` exactly. Caddy terminates TLS and handles compression. Keep port 8080 private on the isolated Compose network; the app trusts forwarded protocol information from its reverse proxy. Run one app process because sessions are in memory and routines use a single local volume. Restarting requires signing in again. Use `docker compose down` to stop; preserve volumes.

5. Open the HTTPS origin on Android Chrome or iOS Safari. Sign in as the owner. Use **Install app** or **Share → Add to Home Screen**. Refresh the second device to see updates. If the network is unavailable a reconnect page is shown. The service worker caches only that page and public icons.

Supabase synchronizes chat, profile and usage. Tasks, knowledge, memory, workflow state and Build runs live on the selected server. Clients of one hosted instance share those records. Separate desktop installations maintain independent notebooks and schedules. Device preferences remain per profile. Desktop control, native speech, the WOOD helper, developer tools and credentials are excluded from the hosted API.

## Backup and restore

For a desktop profile using local storage, open **Settings → Account → Download local backup**. This downloads the active conversation database and local companion database as `wood.sqlite3` and `pip-local.sqlite3`, plus a checksum manifest. It excludes other profiles, provider configuration, downloaded models and project folders. The ZIP is unencrypted and can contain private messages and images. For a custom conversation database path, restore to a separate directory and use the restored `wood.sqlite3` at the configured path while WOOD is closed.

The command snapshots `wood.sqlite3` and `pip-local.sqlite3` or `pip-<owner UUID>.sqlite3` in the selected folder. This covers local chat data, WOOD Local learned examples and opt-out markers, facts, tasks, events, knowledge, runs, workflows, reports and installed workflow plugins. It excludes environment files, provider keys, browser storage, external project files, MCP configuration, project paths and Supabase remote data. Back those up separately with appropriate access controls. The ZIP is **unencrypted**. Store it on encrypted media and use a new filename each time.

From the portable folder (substitute `.\.venv-win\Scripts\python.exe` in a checkout):

```powershell
.\runtime\python.exe -E -s -m backend.backup create profile.wood-backup.zip
.\runtime\python.exe -E -s -m backend.backup verify profile.wood-backup.zip
.\runtime\python.exe -E -s -m backend.backup restore profile.wood-backup.zip --data .wood-recovery
```

Check the restored copy. Close WOOD before restoring into `.wood`. To replace existing data, explicitly add `--replace`; this creates a dated safety snapshot first. Each database is snapshotted independently, so stop writes for a consistent multi-database cutoff. Recovery verifies names, SHA-256 checksums, SQLite integrity and expected tables, then replaces validated files. The limit is 1 GiB total, 30 databases. Checksums detect corruption, not malicious changes to a manifest. Only restore trusted backups.

For the Compose deployment, run `docker compose exec wood python -m backend.backup create /data/snapshot.wood-backup.zip --data /data`, then `docker compose cp wood:/data/snapshot.wood-backup.zip ./snapshot.wood-backup.zip`. To restore, stop the service and use `docker compose run --rm --no-deps wood python -m backend.backup restore /data/snapshot.wood-backup.zip --data /data --replace`. Keep a separate Supabase backup. Never expose the backup directory to the public web server.

## Verification

Run `python -m pytest -q`, `npm --prefix frontend run build` and `npm --prefix frontend run test:db`. For the optional Windows PWA smoke test use `python -m tests.device_smoke` in the configured virtual environment with Google Chrome installed. It creates a temporary TLS certificate, isolated owner and database, uses two independent Chromium profiles and simulates Supabase. Use a staging owner to test physical devices, actual Supabase login, DNS, certificate renewal and recovery before production use.
