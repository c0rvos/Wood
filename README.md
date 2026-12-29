<div align="center">
  <img src="frontend/public/wood-192.png" width="96" height="96" alt="WOOD's smiling sprout mascot">
  <h1>WOOD</h1>
  <p><strong>A personal assistant for Windows and Android that keeps your work on your PC.</strong></p>
  <p>Turn a conversation into a reminder, a document, or a change you can review in code.</p>
  <p>
    <a href="#quick-start">Quick start</a> ·
    <a href="#try-it-in-talk">Try it in Talk</a> ·
    <a href="#android">Android</a> ·
    <a href="#models-and-privacy">Models &amp; privacy</a> ·
    <a href="GUIDE.md">User guide</a>
  </p>
</div>

![WOOD on Windows with the Twilight Lake scene, chat composer, and shortcuts for My day, Tasks, Memory, and Focus timer](documentation/images/desktop.webp)

## Quick start

You can use tasks, reminders, notes, and offline tools **without an API key**. Start on a Windows x64 PC with [Python 3.14](https://www.python.org/downloads/windows/) and [Node.js 22.12 or newer](https://nodejs.org/en/download).

1. Clone the repository or choose **Code → Download ZIP** on GitHub and extract it to a writable folder.
2. Double-click **`run.bat`** in the project root. The first launch needs internet access to install dependencies. It creates a Python environment, generates a private local token, builds the interface, and opens WOOD.
3. In **Talk**, type `Remind me to stretch in 20 minutes`. Open the bell to review alerts when they come due.

Use **`Start WOOD.cmd`** for everyday launches. Run **`run.bat`** again after dependency changes. If setup stops, see [manual Windows setup](GUIDE.md#manual-windows-setup).

## Try it in Talk

Imagine you're preparing for a presentation. Start with the deadline, reserve time to rehearse, then ask WOOD to help with the slides.

| Say or type | What happens |
| --- | --- |
| `Make a task to review the slides tomorrow at 2 pm` | WOOD saves the task and sets a 2 PM reminder. |
| `Schedule rehearsal on Friday at 4 pm` | WOOD reserves 30 minutes and alerts you 10 minutes before the start. |
| `Show my day` | Today's tasks and calendar appear together. |
| `Create a five-slide presentation about urban gardens for students` | With a chat model configured, you can download the result as an editable PowerPoint. |

<details>
<summary><strong>See the task and calendar requests in action</strong></summary>

![Two messages in Talk with the saved task, reminder time, and calendar confirmation](documentation/images/talk.webp)

</details>

**When does WOOD act?** Direct task, calendar, and reminder requests save immediately in local Talk. “Add it” can refer to your previous message or a single unchanged task or event proposal. WOOD asks for clarification when details are missing or times overlap. Use **Plan** to edit steps and **Build** to approve them before execution.

> [!TIP]
> Keep WOOD running for Windows alerts. Times follow your PC's time zone. The bell keeps missed alerts, with options to snooze for 10 minutes or dismiss. Completing a task stops its pending reminders.

## Inside the workspace

| Area | What you can do |
| --- | --- |
| [My day](GUIDE.md#personal-management) | Prioritize tasks, link them to calendar blocks, import `.ics` events, and start a focus timer. |
| [Memory and Knowledge](documentation/wood-local.md) | Pin personal facts, search notes, teach WOOD an answer, and correct or forget what it learned. |
| [Create](documentation/creation.md) | Analyze attachments and export PNG, Word, PDF, Excel, PowerPoint, Markdown, or plain text. |
| [Code Lab](documentation/developer.md) | Open a trusted project, ask Dr. WOOD to review a selection, and inspect a diff before saving. |
| [Voice](GUIDE.md#voice) | Dictate a draft, hear a reply, or enable “Hey WOOD” for the current Windows session. |
| [Routines](documentation/automation.md) | Draft a weekday briefing from your agenda and top tasks, review the steps, then enable it. |

**Keyboard shortcuts** &nbsp; <kbd>/</kbd> Focus chat &nbsp; · &nbsp; <kbd>Ctrl</kbd> + <kbd>K</kbd> History &nbsp; · &nbsp; <kbd>Ctrl</kbd> + <kbd>N</kbd> New chat &nbsp; · &nbsp; <kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>D</kbd> Code Lab

## Android

**WOOD for Android 3.1** opens the same conversations, tasks, calendar, and notes as the Windows app. The PC hosts the SQLite databases, so completing a task on your phone updates the PC's task list.

1. [Build the APK](documentation/mobile.md#build-and-test) and install `releases/WOOD-Android.apk` on Android 8 or newer.
2. Keep Windows WOOD open with local storage enabled. Connect both devices to the same trusted private Wi-Fi.
3. On Windows, select **Pair phone → Create pairing QR**. Scan it in the Android app, then enter the phone's six-digit code on the PC.
4. Allow notifications on Android. Reopen the connected app after changing reminders on the PC.

The shared workspace requires a connection to the PC. Previously received alerts and the Code Lab syntax checker work offline. Android may delay alerts to conserve power. Pairing lasts up to eight hours or until the PC app exits. [Pairing and privacy details →](documentation/mobile.md)

## Models and privacy

Open **Settings → Models** or type `/models`. Choose the setup that fits your work:

| Setup | How to use it |
| --- | --- |
| **Built-in tools** | Start with local commands, calculations, conversions, and saved answers. |
| **Local chat** | Run [Ollama](https://ollama.com/download/windows) or [Magnitude](https://magnitude.dev/) on the PC, then refresh the model list. Enable **Require local inference** to keep model requests on the PC. |
| **Auto** | WOOD checks installed models and eligible free options from configured providers. Use **Preview route** to inspect the selection. Provider limits and billing terms still apply. |
| **Local photos** | On Windows x64, run `.\.venv-win\Scripts\python.exe -m backend.photo` after setup. The optional DreamShaper installation downloads about 2.2 GB. [Image setup and license](documentation/creation.md#images-and-photos) |

> [!IMPORTANT]
> Local storage is the default. The SQLite files and exported backups are **unencrypted**. Keep `.wood/`, `.env`, backups, and Android signing keys private. Windows uses Credential Manager when available; a fallback file can contain plaintext keys.
>
> Hosted models receive the prompt and configured context. Web search is optional and sends the public query to DuckDuckGo. Review [model costs and data sharing](documentation/foundation.md#models-and-costs) before connecting a provider.

## Development

The Windows app runs a React and TypeScript interface in Electron. FastAPI handles local commands, model requests, and SQLite storage. The Android app bundles the interface and connects to the paired PC over HTTPS. Rust acceleration for memory search is optional.

Run these checks from PowerShell in the project root after setup:

```powershell
.\.venv-win\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run test:db
```

If Vitest reports a `localStorage` error on Node.js 26, use `npm.cmd --prefix frontend test -- --execArgv=--no-experimental-webstorage`. [GitHub Actions](.github/workflows/ci.yml) uses Node.js 22.

<details>
<summary><strong>Repository map and API contract updates</strong></summary>

| Path | Contents |
| --- | --- |
| [`backend/`](backend/) | FastAPI routes, model providers, scheduling, memory, and local tools |
| [`frontend/`](frontend/) | Shared React interface, public artwork, and TypeScript tests |
| [`desktop/`](desktop/) · [`android/`](android/) | Electron shell and native Android integration |
| [`native/`](native/) · [`database/`](database/) | Optional Rust library and Supabase migration |
| [`art/`](art/) · [`deployment/`](deployment/) | Artwork sources, icon generation, and packaging scripts |
| [`tests/`](tests/) · [CI](.github/workflows/ci.yml) | Backend tests, desktop and mobile smoke checks, and GitHub Actions |

After changing an API schema, regenerate the TypeScript definitions and include the updated `frontend/src/contracts.d.ts` in your change:

```powershell
.\.venv-win\Scripts\python.exe -m backend.export_api
npm.cmd --prefix frontend run contracts
```

</details>

## Documentation

[User guide](GUIDE.md) · [Actions and approvals](documentation/agent.md) · [Windows controls](documentation/computer.md) · [API and storage](documentation/foundation.md) · [Security](documentation/security.md) · [Packaging and recovery](documentation/deployment.md)
