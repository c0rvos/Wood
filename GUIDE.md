# WOOD user guide

Start with the [Windows quick start](README.md#quick-start). Run **run.bat** for first-time setup or after dependency changes. For subsequent launches, double-click **Start WOOD.cmd**. WOOD uses a sandboxed Electron window, a React interface and a private local API. Close the window to stop WOOD, voice and the desktop helper.

Use `/` to focus chat, Enter to send, Shift+Enter for a new line. Try “Add task: buy coffee”, “Show my day”, “Remember: I prefer tea”, “Show memories”, or “Start focus”. My day shows tasks due today. In Talk on local storage, the paperclip attaches files for analysis (paste and drag-and-drop also work); in Plan/Build it inserts a small text file into the draft. Choose **Code Lab** beside Talk for the full-screen Dr. WOOD coding workspace.

WOOD runs locally by default. Conversations, the assistant profile and model usage are saved in `.wood/wood.sqlite3`. Tasks and agent runs share the local notebook database. On first launch, Electron copies local preferences from the old WebView2 profile into `.wood/electron-profile`, leaving `.wood/desktop-profile` intact. Use **Ctrl+K** for chat history, **Ctrl+N** for a new chat and the top-left sidebar button for more room.

**WOOD helper:** In **Settings → General**, turn on **WOOD helper**. A small WOOD logo stays at the top center of your Windows desktop. Click it for quick chat. Hover for **Chat**, **Tasks**, **Voice** and **More**. A peach dot signals pending Build reviews or unread routine reports. Hover to see the count and open the corresponding panel.

Drag the logo along the top edge or onto a second monitor. Right-click for **Center at top**, **Logo size** (16, 24, 32 or 40 px) and additional tools. It starts centered each session. The logo defaults to 24 px. Size and alert changes apply immediately and persist in `.wood/helper.json`. The existing `.wood/pip.enabled` flag preserves your choice across upgrades.

**Local models:** To connect an existing [Magnitude](https://magnitude.dev/) installation, start the local engine with a downloaded model. Choose **Settings → Models → Magnitude → Refresh models**. Choose Manual and save, or explicitly prefer the model in Auto. WOOD uses `http://127.0.0.1:10100/inference/v1` for model discovery and streaming without sending an API key. Magnitude handles hardware placement. Keep the engine local. WOOD does not install model weights or launch a server for you.

**Reply preferences:** In **Settings → Advanced**, combine direct wording, independent critique, plain tone and short replies. These are device-specific instructions for model calls. **Check recent replies** examines up to 20 model answers in the open chat for word counts and possible stock English openings. This check runs locally. It does not evaluate factual accuracy. Model weights and saved WOOD Local answers stay unchanged.

**Quick chat** handles greetings, simple check-ins and memory requests offline. For open-ended conversation, check **Use local Ollama + relevant memories** with an installed local chat model, or open WOOD for your usual model settings. Closing quick chat discards its transcript. With Supabase sign-in, use the authenticated WOOD window for chat and memory access.

**Automatic web search:** In Talk with local storage, WOOD can send a short public question to DuckDuckGo when local recall has no answer or a model explicitly says it doesn’t know. It shows a search excerpt and up to three sources. Search is off for new profiles; the first likely search asks for permission, explains the DuckDuckGo disclosure and remembers your answer. Existing saved choices are retained. You can change **Settings → Models → Search the web when unsure** at any time. **Require local inference** and private drafts always disable search. The search excludes chat history, saved facts, attachments and private drafts. Filters can miss sensitive content; turn search off before discussing confidential topics. Web results stay in chat history and are excluded from automatic learning. Quick chat, Plan and Build do not initiate web searches.

**Memory** is a local SQLite notebook (`.wood/pip-local.sqlite3`, or a separate file per Supabase owner). Learning starts on. WOOD recognizes short English statements about your name, interests, favorites, goal, project or pets. Try “My favorite color is green”, then “What’s my favorite color?” in a new conversation. A correction replaces the previous value for that topic. Open **Memory** to pause learning, import old browser notes, search, edit or delete. **Remember: …** still saves explicit notes while learning is paused. The notebook is unencrypted. Deleting a note leaves old chats intact. Messages in WOOD chat follow your usual history and model settings, including Supabase sync if enabled.

## Create in Talk

Choose **Create photo**, **Create document**, **Spreadsheet** or **Presentation** in a new chat or use the **Job** menu. Download photos as PNG, documents as Word or PDF, spreadsheets as Excel workbooks and slides as editable PowerPoint presentations. **Save** also exports ordinary answers to Word, PDF, Markdown or plain text. Code blocks can be copied, downloaded or opened in Code Lab.

Open **Job → Models by job** or **Settings → Advanced → Models by job** to change a preset or create a custom job. Auto uses available local models and eligible free providers. The image picker supports local DreamShaper, Stable Diffusion WebUI, local illustrations and eligible Cloudflare models. For a fresh Windows x64 checkout, run `.\.venv-win\Scripts\python.exe -m backend.photo` once after setup to install DreamShaper (2.2 GB). [Preset table, setup and privacy](documentation/creation.md).

## Natural requests, skills and AI teams

Open **Tools → Offline tools** in local WOOD for calculations, unit conversions, days between dates, countdowns, statistics, word counts, reading time and key excerpts. These tools run without a model and leave the chat unchanged.

In **Talk** with local storage, try “I want an appointment on 15/Mar/27 at 3 pm”, “Lunch with Jo tomorrow at noon”, “I need to buy tea by Friday”, “Jot down the door dimensions” or “Show me my agenda”. Review inferred changes in the conversation or later under **Runs**. Appointments go into WOOD’s calendar; booking with a business requires contacting it separately. See [actions and learning](documentation/agent.md).

**Tools** offers twelve starters. Talk automatically selects a relevant specialist instruction for writing, coding, study, decisions and other requests. Try `15% of 80`, `2 kg in g`, `Statistics: 1,2,3,8` or `Word count: ...` offline. WOOD Local can also extract key sentences from `Summarize: ...`.

**Tools → Supervisor** controls Auto collaboration. Complex requests qualify by default. Select **Solo** to minimize calls, or **Every request** for eligible prompts. The supervisor chooses two distinct specialists from installed local and approved free Auto models. They work in parallel, then the supervisor combines their findings. This uses up to four calls and requires two eligible models. With one, WOOD answers solo. Hosted collaboration asks for permission per request. Declining keeps normal Auto routing; enable **Require local inference** to keep everything local. Team runs omit prior chats, saved memories and web searches. Manual and Compare keep their own routing.

**AI automation** in the sidebar turns a description into a paused routine. Try “Every weekday at 8 am, show my agenda and pick my top task”. Review the trigger and steps before enabling. Optionally ask local Ollama or Magnitude to summarize each agenda and focus report. [Automation guide](documentation/automation.md).

## Talk attachments and Code Lab

The two main workspaces are **Talk** and **Code Lab**. **Plan** and **Build** approvals stay under **Runs**.

- **Talk attachments:** On desktop with local storage, attach up to 3 files (8 MB total) in PDF, DOCX, XLSX, PPTX, PNG/JPEG/WebP, JSON or source/text formats, with a question up to 1,800 characters. Text inputs are bounded at 1 MB; extraction runs in an isolated subprocess with XML entity defenses and stops at 100,000 characters per file. Excerpts relevant to your question are capped near 5,100 characters. Images are checked locally for dimensions, palette and Windows OCR text, and resized as JPEGs only when a vision model receives them.
- **Attachment privacy:** Raw uploads are never stored in chat history, learned by WOOD Local, sent to web search or passed to agent tools. **Auto** tries local Ollama vision and falls back to a local inspection report (metadata, frequent terms and OCR/excerpt preview); **Auto** never sends attachments to hosted providers. Manual local Ollama/Magnitude runs locally. A manually chosen hosted model receives the question, excerpts and resized images only after you confirm that send; cancelling uses local inspection. **Private draft** never shares hosted. Possible credentials in your question, file text or OCR refuse the request. Saved analysis replies are labelled `WOOD · local inspection` (or the local model route), are excluded from later model history and are not offered for **Teach WOOD**. `/api/v1/analyze` is unavailable on public cloud deployments. Still review attachments before opening them outside WOOD.
- **Code Lab:** Open with **Ctrl+Shift+D**. Use **Ctrl+N** for another temporary coding session and **Ctrl+P** to switch sessions or open tools. Ask Dr. WOOD for a plan, review or replacement draft. **Local AI** keeps inference on the PC. Open a project file in a session, add a reference with **@**, and review the diff before saving. [Workspace guide](documentation/developer.md).
- **Projects in Code Lab:** Switch to **Projects** for trusted-folder file search, diffs, Git, PowerShell and MCP tools. File saves, Git changes, terminal commands and MCP calls keep their explicit approval previews. PowerShell and MCP run with your Windows permissions.

## Desktop icon and shortcuts

The desktop window, portable launcher, browser favicon and Android app use the WOOD sprout character. To rebuild the icon assets from [the vector artwork](art/wood-logo.svg), install Chrome and run `.\.venv-win\Scripts\python.exe art/logo.py`. The pixel-art welcome character has its own source in `art/sprites.py`.

## WOOD for Android

Install `WOOD-Android.apk` (version 3.1, Android 8.0+ with an updated WebView). See [Android build instructions](documentation/mobile.md#build-and-test) for a source checkout. Open **Pair phone** in the updated Windows app with local storage, choose the private Wi-Fi address and create a QR. Scan it in WOOD Android, then enter the six phone digits on your PC. Allow notifications when Android asks.

Android runs the shared WOOD interface. Keep WOOD running on the PC and both devices on the same private Wi-Fi to access your chats, tasks, calendar, knowledge, memories, runs, workflows and creation tools. The PC hosts the SQLite databases. Android can deliver already synced reminders and check code syntax offline. Provider keys, project folders and Windows controls stay on your PC. [Pairing, security and limits](documentation/mobile.md).

## WOOD Local

WOOD now has its own offline AI mode for local installations: **WOOD Local**. Speak or type to Ollama or an API provider, and WOOD saves eligible completed exchanges as local examples. Switch to **Settings → Models → WOOD Local** to ask similar questions offline without calling a provider. In **Auto**, WOOD can fall back to WOOD Local when no eligible model is available and Private draft is off.

- **Teach and correct:** Click **Teach WOOD** under any model answer (or a WOOD recall), open **Memory → WOOD Local**, or type/say `Teach WOOD: question => answer`. Lessons you teach take priority over model examples.
- **Personal facts:** WOOD can learn your name, favorites, interests, reply style, role, goals, current project or what you are learning. Personal facts stay separate from model examples.
- **Control:** Search, edit, forget or clear examples in **Memory → WOOD Local**. Delete a chat to remove its learned examples. Pause automatic learning with **Memory → Learn from my messages**. Private drafts, secrets, emails, “do not remember” and “off the record” messages are never learned.
- **Honest recall:** WOOD labels recalled model answers with the source provider and how long ago they were saved instead of pretending they are fresh checks. It does not retrain Ollama or API providers.

Local examples are stored in `.wood/wood.sqlite3` and are never sent to train providers. See the [WOOD Local reference](documentation/wood-local.md) for design details inspired by the supplied `src` memory modules, API and limits.

See the [setup and API guide](documentation/foundation.md) for optional Supabase sync, privacy, backups and tests. Local storage is unencrypted. Avoid putting credentials in chat.

## Advanced automation

Open **Tools → Workflows** in Talk, use the helper menu, or say “Open workflows”. Choose **New workflow** to start with a morning agenda and focus suggestion. Add steps, move them up, give the routine a name and save. **Run now** creates an inbox report. Daily and weekday schedules require the enable switch. WOOD must be running to check schedules.

**Recall** searches memories and knowledge notes together. **Plugins** installs reusable JSON steps. Tasks, calendar events, memory updates and note drafts require review in Build. Import Todoist or spreadsheet task CSVs, export tasks for Excel or Sheets and download Markdown reports. See [automation and plugin reference](documentation/automation.md).

## Deployment and recovery

In the desktop app with local storage, choose **Settings → Account → Download local backup**. Keep the ZIP private: it contains unencrypted personal data. Close WOOD before [restoring the databases](documentation/deployment.md#backup-and-restore).

The **Windows x64 portable build** is `releases/WOOD-windows-x64.zip`. Extract it into a writable folder and launch **WOOD.exe**. The portable copy starts with a separate profile. For the existing workspace, keep using **run.bat**. See [packaging, HTTPS deployment, mobile installation and backups](documentation/deployment.md) and [security review](documentation/security.md).

## Developer workspace

Open **Code Lab → Projects** (or **Developer workspace** from the helper menu), or say “Open developer workspace” in Talk. Choose **Open folder** for an existing trusted project or **New project** to create a folder. The Windows picker accepts pasted paths. **Forget** removes a recent project without deleting its files.

- **Files:** Filter paths, press Enter to search source, jump to a symbol, or follow a local Python or JavaScript/TypeScript import. Use **New file** to create a draft in an existing folder. **Ctrl+S** opens a diff. Only **Approve · Save file** writes the edit.
- **Ask WOOD:** Explain a selection or suggest a replacement for a small file using local Ollama. Suggestions enter the editor as drafts. The project overview, search and editing work without a model.
- **Git:** Inspect the current branch, history and staged or working changes. Review initialization, staging, unstaging or a local commit. Install Git for Windows for this tab.
- **Terminal:** Review a PowerShell command, watch its output or stop it. Each command starts in the project root in a fresh noninteractive shell.
- **MCP:** Discover **Project inspector** and call `project_summary` with `{}` or `find_references` with `{"query":"example"}`. See [Developer workspace and MCP setup](documentation/developer.md) for additional servers and limits.

PowerShell and MCP servers run with your Windows permissions and may access the network or files outside the project. Review every command and use trusted servers only. Update an existing installation with `.\.venv-win\Scripts\python.exe -m pip install -r requirements.txt` and restart WOOD.

## Voice

Click **Voice**, press **Ctrl+Shift+Space** in the app, or choose **Voice controls** from the helper menu. Choose a Windows speech language, speaking voice and speed. Use **Preview** to test playback. For English voice commands, select an English recognizer.

- **Dictate once** puts one phrase in your draft. Edit it before sending.
- **Start voice conversation** sends each recognized phrase through the current mode and reads the reply. Low-confidence phrases stay in the draft. The microphone pauses after 25 seconds without a phrase.
- **Listen for “Hey WOOD”** enables one-turn wake mode for this session. Say “Hey WOOD”, pause, then speak when the indicator says **Listening**. The app returns to standby after the reply. The microphone starts off at every launch.
- Say **“Switch to plan mode”**, **“Build mode, add task buy tea”**, **“Read my plan”**, or **“Talk mode, show my day”**. Switching from a draft plan to Build opens review. Voice cannot approve tool calls or PC requests.
- During hands-free replies, say **“Hey WOOD”** to interrupt and ask again. **“Stop speaking”** silences playback, **“Stop response”** cancels generation, and **“End conversation”** or **Esc** turns voice off. The on-screen controls work even when recognition misses a phrase. Use headphones if the microphone picks up playback.
- **Read aloud** plays any chat answer. **Read typed replies aloud** enables automatic playback for typed prompts.

Windows handles speech recognition, wake detection and synthesis locally. WOOD does not write microphone recordings to disk. Sent transcripts follow your existing chat, memory, model and optional Supabase settings. Only enable hands-free listening where others cannot issue unwanted prompts. If input is unavailable, check **Windows Settings → Privacy & security → Microphone → Let desktop apps access your microphone** and install a speech language under **Time & language**.

## Computer control

Open **Tools → Computer control**, right-click the WOOD helper, or type **Open computer control** in Talk. Existing installations need the updated `requirements.txt`. The controls work without an AI model.

| Tab | What you can do |
| --- | --- |
| Desktop | Enable the WOOD helper, launch Calculator, Notepad or Paint, and minimize, restore or maximize supported windows. Local playback and volume buttons take effect immediately. |
| Screen | Choose one screen, window, tab or image. Check the preview, then **Analyze locally** for Windows OCR, dimensions and dominant colors. You can edit the extracted text before inserting it into a draft. |
| Files | Create, read, edit, copy, rename, download, archive and restore small text files in WOOD’s own folder. |
| Browser | Search Python documentation or MDN Web Docs in a temporary Edge or Chrome window. Follow a result, scroll, go back or read the page text. |
| Remote | Pair one phone or computer on trusted private Wi-Fi. Review each volume or playback request on the PC. |

Try **Analyze my screen**, **Open WOOD files**, **Open research browser** or **Pair my phone**. These commands open a panel. You choose what to capture, change or share. Inserted text defaults to local inference; normal history and Supabase settings apply when you send it.

**Remote uses HTTPS only.** WOOD opens a temporary request page on the selected local address with a short-lived self-signed certificate; it never falls back to plaintext HTTP. If a phone browser warns, compare the certificate’s SHA-256 fingerprint with the fingerprint shown on the PC before continuing. Its regular UI and API stay on loopback. See [pairing, limits and privacy](documentation/computer.md).

## Personal management

Use the **calendar** and **bell** at the top of WOOD. The Calendar, Alerts and Knowledge tabs also open from the helper’s right-click menu. These features use the same device-local SQLite database as Memory. Existing installations need the updated `requirements.txt` for iCalendar and time zone support.

- **Memory:** pin important facts to prioritize relevant recall and protect them from automatic changes. Explicit edits and “Remember” commands can still replace a fact. Memory sharing remains a per-model-provider choice.
- **Calendar:** select a date, add an event or link a task. WOOD suggests an available 30-minute time and warns about conflicts. The calendar uses this PC’s time zone. Import or export `.ics` files to exchange one-time events with external calendars. This is manual transfer; WOOD does not connect to your calendar account. Import skips recurring events, duplicate IDs, alarms, attendees and descriptions.
- **Tasks:** assign high, normal or low priority. Search and filter open, overdue or completed items. Use the calendar icon beside a task to reserve time without moving its deadline. **My day** shows the day’s events and tasks together.
- **Scheduling:** In local Talk, “Make a task to call Jo tomorrow at 2 pm”, “Schedule study tomorrow at 18:00 for 45 minutes” and “I need to finish my report on Friday, remind me” save immediately. “Add it” can use the preceding user message or confirm a single, unchanged task or calendar proposal that WOOD parsed locally. WOOD asks for missing details or flags calendar conflicts. Mixed requests and Plan/Build retain review. Calendar blocks alert 10 minutes before; explicit reminders alert at the start.
- **Alerts:** Set a task reminder time in Tasks. The default is 9 AM on the due date, or one hour from now for undated tasks and tasks added after 9 AM today. WOOD uses the PC time zone. Keep WOOD running for Windows alerts. Browser notifications require permission and a running tab. The bell keeps missed reminders. Snooze for 10 minutes or dismiss. Completing a task suppresses its alerts.
- **Knowledge:** write, tag, search, edit and delete reference notes. Use “Search notes: travel” in Talk. Approved agent notes have a **Save to Knowledge** button. Inserting a reference into a draft selects local inference by default. Usual chat history and optional Supabase sync apply when you send it.

## Agent intelligence

Switch modes above the message box. **Talk** keeps the usual conversation, learning and direct commands. **Plan** creates an editable draft without running tools. **Build** prepares actions for approval. From a draft, select **Review in Build** to keep the same steps. Open **Runs** to resume work, inspect approvals, download notes or delete a run.

Try this in **Plan**: `Add task: Buy tea tomorrow; calculate 12 * 3; list tasks`. Edit the date or reorder steps. Approve or reject the next step, approve all remaining steps after confirmation, or cancel. Cancelling leaves completed work in place. Check off actual tasks separately in **Tasks**.

Available tools are add or complete a task, list open tasks, calculate, save memory, draft a note, save to Knowledge and schedule. Each run accepts up to 12 steps. Explicit commands work offline. Other goals use your selected model and spending policy. Built-in mode and Auto without an eligible model produce a local checklist. See [agent behavior and API](documentation/agent.md).

## Configure your assistant

Open **Settings → Models**, click the model name below the chat input, or send `/models`.

- **Auto** prefers local models and chooses eligible hosted models from your configured keys. In **Settings → Models → Auto → API provider**, choose a provider and paste your key. For OpenRouter, **Save key** enables `openrouter/free`. For supported free-tier providers such as Groq and Gemini, use **Save free-tier key** or **Enable saved key for Auto** only when billing is disabled on the account. WOOD discovers chat models without individual approvals. Use **Refresh Auto models** to update the list. **Preview route** checks the global configuration. Available job assignments take precedence in Talk.
- **Compare** streams 2–4 answers side by side in Talk. Pick saved models or select a provider, choose a model and click **Add to comparison**. Repeat for other models, including ones from the same provider, then **Save changes**. Each selected model receives the prompt and uses its own quota. Only local and approved free models qualify. **Stop response** cancels all streams. Successful answers save together; expand any answer to read it in full. Plan and Build use Auto.
- **Manual → Built-in** handles local commands without an LLM. Use **Tools** for writing, translation, coding, tutoring and brainstorming prompts, or personal utilities. “Open calculator”, “Open Notepad” and “Open Paint” require confirmation on this PC.
- **Ollama** uses `127.0.0.1:11434`. Install [Ollama](https://ollama.com/download/windows), start it and pull a local chat model, for example `ollama pull llama3.2:3b`. Select **Manual → Ollama → Refresh models**, choose your installed model and save. For Auto, select **Prefer this local model** to narrow the local candidates.
- **Manual → API provider** supports Anthropic (Claude), Cerebras, Cloudflare Workers AI, Cohere, DeepSeek, Fireworks AI, Google Gemini, Groq, Hugging Face, Mistral, NVIDIA NIM, OpenAI, OpenRouter, SambaNova, Together AI, xAI (Grok), Z.ai (GLM) and a custom OpenAI-compatible endpoint. Save a key, refresh or enter an exact chat model ID, and select **Save changes**. Paid models remain manual only and require server configuration.
- **Public catalogs**: Select Cerebras, NVIDIA NIM or SambaNova and click **Refresh models** to browse without a key. Catalogs can include non-chat models. Chat requires a key and an eligible model. See [provider policy](documentation/foundation.md) before enabling inference.

**Save key** on Windows writes to **Windows Credential Manager** under `WOOD/{provider}` and verifies the saved value by reading it back. Existing JSON keys are migrated the same way; model IDs remain in `.wood/api-models.json`. If Windows storage is unavailable or verification fails, WOOD keeps the key in JSON and shows a warning instead of deleting it. **Save changes** stores edited model IDs in the JSON file. The active mode, job assignments and privacy preferences stay in your browser.

Keep any JSON fallback private: it can contain a plaintext key, is ignored by Git and stays on this PC. WOOD checks JSON first, then Windows credentials, then `.env`. Removing a saved key attempts to remove both the JSON and Windows copies; check the source shown in Settings because removing one source can reveal a fallback. **Refresh models** checks connectivity without generating a chat response. Model access still follows the [spending policy](documentation/foundation.md#models-and-costs). `WOOD_FREE_MODELS` in `.env` is a JSON array of confirmed-free `provider/model` IDs read at startup — restart WOOD after changing `.env`. If API keys were ever pasted into a chat or shared screenshot, rotate them at the provider and keep provider billing disabled so leaked or misused keys cannot incur charges.

**General** sets your name, preferred response language and style, scene, animation and keyboard controls. **Advanced** adjusts instructions, temperature, output tokens, history, memory sharing and app shortcuts. Model requests include your current message (including any inserted text), name, instructions, local time and up to six previous exchanges with that provider in the current chat by default. Memory sharing is off by default and enabled separately per provider. Set history to zero to send only the current turn. Model chats do not automatically access your task list, calendar, files or the web.

## Manual Windows setup

For a fresh checkout, install Python 3.14 and Node.js 22.12+ on Windows. The launcher `run.bat` automates these steps. To do them manually, run from the project root:

```powershell
py -3.14 -m venv .venv-win
.\.venv-win\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run desktop:install
py -3.14 -c "import secrets; open('.env', 'x').write('WOOD_API_TOKEN=' + secrets.token_urlsafe(32) + '\n')"
```

For accelerated local memory search, install Rust with the x64 MSVC toolchain and run `cargo build --locked --release --manifest-path native/Cargo.toml`. WOOD uses the Python implementation if the library is missing. The portable ZIP includes Electron and the Rust library. Source installations without Electron can still use WebView2.

For an existing installation update Python dependencies with `.\.venv-win\Scripts\python.exe -m pip install -r requirements.txt`. Then double-click **Start WOOD.cmd**. The window starts its own loopback service on port 17483 and uses an app-specific session. Node.js is needed when rebuilding the interface. For startup diagnostics run `.\.venv-win\Scripts\python.exe -m backend.desktop` in PowerShell.

### Development only

Start the API alone:

```powershell
.\.venv-win\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --no-access-log
```

In another PowerShell window in the project root:

```powershell
$token = ((Get-Content .env | Where-Object { $_ -match '^WOOD_API_TOKEN=' }) -split '=', 2)[1]
Invoke-RestMethod http://127.0.0.1:8000/chat -Method Post -Headers @{ Authorization = "Bearer $token" } -ContentType 'application/json' -Body '{"message":"Hello WOOD"}'
```

Keep `.env` private. The token is for local development only. Keep the server on loopback. `.env.example` lists the optional browser origins. Use `.\.venv-win\Scripts\python.exe -m pytest -q` for the API tests.

`GET /health` is public on the standalone API. The versioned chat API is `/api/v1/chat/stream`. The legacy `/chat` endpoint defaults to a development echo. Vite forwards allowlisted loopback calls to FastAPI with a server-held development token. Anyone with access to the PC can use local development mode. Keep both servers on loopback. `npm.cmd --prefix frontend run build` compiles the React interface. Native voice requires the Windows launcher. The optional browser development view retains browser dictation, which may use a browser speech service.

The original scenes and mascot are bundled. To redraw them, run `py -3.14 art/lake.py` and `py -3.14 art/sprites.py` with NumPy and Pillow installed.
