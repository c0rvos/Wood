# Phase 2 · Agent intelligence

Talk is the default when WOOD opens. Explicit commands such as “Make a task to buy tea tomorrow at 4 pm”, “Add a date for dinner on Friday at 6 pm” and “Remind me to stretch in 20 minutes” save immediately in local Talk. Missing details and calendar conflicts prompt clarification. The Plan and Build modes use separate runs. Sending another goal starts a new run; earlier runs remain in **Runs**.

## Natural requests

On a local installation, **Talk → Tools → Understand app requests locally** enables natural action detection. WOOD recognizes common date, task, note and navigation requests offline. In Auto or manual local model mode, ambiguous requests can also use a local classifier. WOOD looks for Ollama first, then Magnitude. Its outputs must match supported app panels or validated actions. Private drafts and attachments skip this route. File, terminal, MCP and Windows controls retain separate approval screens.

Try “I need a dentist appointment on 15/Mar/27 at 2 pm”, “I finished buy tea”, “Jot down the receipt number” or “Take me to settings”. Dates use day/month/year or ISO format and the PC clock. A date without a time defaults to a suggested 09:00, normally for 30 minutes. Edit before approving. Task completion requires a unique open title. Use “then” or semicolons to propose multiple actions.

When learning is enabled, WOOD checks the latest 60 local runs for a completed, approved single action. It can reuse an appointment time and duration for the same event title or match an approved phrase around a new task, note or memory. The new proposal still requires approval. Remove the example from **Runs** to forget it or pause learning in Memory.

## Planning and execution

- Use one command per line, separate commands with semicolons, or join them with “then”. Examples: `Task: Read chapter 2 tomorrow`, `List tasks`, `Calculate 12.5 * 4`, `Remember: My favorite color is blue`, `Note: Bring the printed agenda`.
- Local task commands default to today. Specify `tomorrow` or `YYYY-MM-DD` for another date. A blank due date in the editor keeps the task out of My day.
- Schedule an event with `Schedule reading tomorrow at 19:00 for 30 minutes`. The `schedule` tool uses `due` for the local start (`YYYY-MM-DDTHH:MM`), `minutes` for duration and `at_start` to select an alert at the start instead of ten minutes before. Existing timed events block overlapping tool calls. A calendar editor can explicitly allow overlaps.
- For other requests the selected model proposes a JSON list of tool calls through the existing streaming provider interface. The planner uses the current goal and profile fields, without conversation history, saved memories or previous results. The model router enforces local-only and spending constraints. Automatic fallback follows the existing provider policy. In Built-in mode or when Auto has no eligible model, local templates and line splitting can propose tasks. Unsupported actions become manual to-dos. An invalid model plan fails before execution.
- Plans have 1–12 actions. The server validates tool names, fields, dates, lengths and simple arithmetic. Calls cannot run arbitrary commands, browse, send messages, or access filesystem paths. Notes are kept in run history and downloaded manually as Markdown. Saving a memory can replace a fact on the same subject.
- Review the exact arguments before approval. Edits and reordering are allowed before the first decision. Editing changes the revision. Moving a draft into Build only starts review. Approval accepts the next stored action or all remaining actions. A tool failure stops the batch. Review remaining actions separately. Rejecting skips one step; cancelling skips all outstanding steps.
- Every decision requires the current run revision. SQLite commits the tool effects, step states, approval timestamps and revision together. A stale or repeated request gets HTTP 409. WOOD never automatically resumes execution at startup. A completed task creation means the item is on the task list; its real-world completion is tracked separately.

## Local storage and privacy

Tasks and runs use the device's existing notebook database, scoped by owner. They stay local even with Supabase history enabled. Goals may be sent to the selected hosted provider, and model usage follows the existing account settings. A run can contain copies of notes, open tasks and memory text. Deleting a run removes these copies and its downloadable notes. Tasks and memories persist until removed separately. The local database is unencrypted.

Existing `wood:tasks` browser data can be imported from Tasks. WOOD keeps the browser copy until the database accepts the import. Duplicate IDs leave existing database tasks intact.

## Authenticated API

Routes below use `/api/v1`, the local bridge token and the same session checks as chat.

| Method | Route | Purpose |
|---|---|---|
| GET | `/agent/runs?offset=0` | Most recent 30 summaries |
| POST | `/agent/runs` | Propose `{"mode":"plan","request":{"message":"Calculate 9 * 7"}}` or start in `build` |
| GET | `/agent/runs/{id}` | Load steps, results and current revision |
| POST | `/agent/runs/{id}` | Send `{"revision":1,"action":"build"}`. Decisions: `edit`, `build`, `approve`, `approve_all`, `reject`, `cancel`. Only `edit` accepts `plan: {steps:[...]}`. |
| DELETE | `/agent/runs/{id}?revision=1` | Delete a run |
| GET, POST | `/tasks` | Read tasks or save `{items:[{id,text,due,done}]}`; `importing:true` skips existing IDs |
| DELETE | `/tasks/{id}` | Remove a task |
| GET, POST | `/calendar` | List events and time zone or save an event. `?overlap=true` confirms a conflict. |
| DELETE | `/calendar/{id}` | Delete the event and its alert |
| POST, GET | `/calendar/import`, `/calendar/export` | Exchange iCalendar text in `{content}`. Import accepts up to 1,000 events and 750,000 characters. |
| GET, POST | `/notifications` | Read due alerts or send `{id,action}` with `snooze` or `dismiss` |
| GET, POST | `/knowledge` | List or save `{id?,title,body,tags}` |
| DELETE | `/knowledge/{id}` | Remove a note |
| PATCH | `/memories/{id}` | Pin or unpin `{pinned:true}` |
