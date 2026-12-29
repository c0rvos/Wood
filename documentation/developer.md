# Developer workspace

Start `run.bat` and press **Ctrl+Shift+D**. The desktop window and its signed-in owner have access to the workspace. The development server, phone remote and agent tool list do not expose these operations. Voice can open the panel; approvals require the desktop controls.

## Sessions

**Ctrl+N** opens a session, **Ctrl+B** toggles the sidebar, **Ctrl+P** searches sessions and commands, and **Ctrl+`** switches between the terminal and your current session. Up to eight sessions keep separate in-memory conversations, editor contents and draft prompts. Closing Code Lab discards them. Download important work or save through review.

Choose **Ask** for questions, **Plan** for an implementation outline, or **Build** to generate a complete replacement. Enter submits and Shift+Enter inserts a newline. **Use as draft** only applies to the unchanged editor; the restore button brings back the preceding source. Syntax checks for JavaScript, TypeScript, Python, JSON, HTML and CSS run offline without executing code. Other project languages open as plain text.

In **Projects**, choose a file and **Open in session**. Use **@** in an empty prompt to add the first 2,200 characters of another file from the same project. Reviews use the selection or entire source; replacements use the entire source. The combined limit is 6,500 characters. Use **Review diff** and approve the exact save. Version checks prevent overwriting changes from another editor.

Project sessions allow only local inference. On a local installation, the model menu lists installed Ollama and Magnitude models. Pick one for that session or use **Local AI** for automatic selection. Scratchpad sessions can also use the manual model or Compare group configured in Talk, with confirmation for hosted sharing. Single-model requests can include up to three recent rounds with the same model. The local supervisor follows **Talk → Tools → Supervisor** for complex requests. Explicit supervisor options run a team when two eligible models are available. A model is required for generated code.

## Projects and source files

Choose a local folder you trust. Double-click a folder to enter it, or paste an absolute path in the picker. For **New project**, enter the new name first and select its parent. Up to 40 recent paths are stored in `.wood/projects-<owner>.json` on this PC. Removing a project from the list leaves it on disk.

The file explorer scans on open or refresh. It filters common dependency and build directories, hidden paths, links, sensitive names and unsupported extensions. It does not implement `.gitignore`. Search and editing support UTF-8 source files up to 256 KiB. The scan stops at 12,000 entries or 3,000 files. Search stops at 16 MiB or 150 matches. Symbol and import navigation uses simple source patterns; aliases and dynamic imports may require a text search.

An edit is checked against the file revision at review and at save. If another editor changed the file, copy your draft before reopening it. File creation requires an existing parent directory. There is no background save. Use the refresh button after external changes.

**Ask WOOD** sends a short file list and selected source or the first 5,100 characters to the local Ollama service. Suggestions require the complete draft to fit within 5,100 characters. The workspace uses the configured Ollama model or local automatic selection, with no hosted fallback. Responses are displayed in the workspace and excluded from chat history and memory. Normal usage accounting still applies. Inspect suggestions before applying them: a model can omit or change unrelated lines.

## Reviews and execution

Review tickets expire after two minutes and can be used once. The server checks the stored operation and recomputes its preview before executing. File edits, Git writes, PowerShell commands and MCP process launches all require a review. These checks cannot guarantee what a script, executable or tool will do. Use trusted projects and inspect commands yourself.

- **Git** expects a standard `.git` directory at the project root. Linked worktrees, local configuration includes, external filters and some unusual repositories are unsupported. The Git controls disable hooks, signing, external diffs and automatic maintenance. Use your regular Git workflow when your project requires hooks or signed commits. Set `user.name` and `user.email` locally or globally. Commit review covers all staged paths and blocks unsupported files. The Git panel does not fetch or push.
- **Terminal** starts Windows PowerShell with a limited environment, no profile and no interactive input. Use a single multi-line command for related steps. Output retains the last 64 KiB. A job stops after three minutes, a missed 15-second heartbeat or app shutdown. Stopping a process cannot reverse earlier changes.
- **Windows permissions** apply to commands and external servers. They can read files, make network requests and incur third-party charges independently of WOOD’s inference policy. Never paste secrets into commands, tool arguments or configuration.

## Model Context Protocol (MCP)

The bundled Project inspector runs locally through the official Python MCP SDK. Each approved discovery or tool call starts a fresh stdio server with the selected project as its working directory. No server starts automatically. The client lists the first page of up to 100 tools, checks the selected tool’s schema again before a call, and displays text or structured output as plain text. Calls time out after 25 seconds. Results are not automatically passed to a model or shell.

To add a trusted local server, create `.wood/mcp.json` beside WOOD’s local database, then refresh the **MCP** tab. Example with placeholder paths:

```json
{
  "mcpServers": {
    "my-tools": {
      "command": "C:\\Tools\\my-tools\\python.exe",
      "args": ["-I", "C:\\Tools\\my-tools\\server.py"]
    }
  }
}
```

Use an existing absolute `.exe` path and a JSON array of string arguments. The registry accepts `command` and `args` only. Server definitions from opened projects are ignored. Choose a server, click **Discover tools**, check the executable and arguments, and approve discovery. Select a tool, supply a JSON object matching its schema, and review the call separately. HTTP servers, persistent sessions, resources and prompts are outside this client’s current scope.
