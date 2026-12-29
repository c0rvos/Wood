# Workflow and plugin reference

Open **Tools → Workflows**. A workflow has a name, an ordered list of steps, and either a manual trigger or an explicitly enabled daily or weekday schedule. The inbox retains the latest 100 reports. A report can include private facts or notes; deleting the original source does not erase previous reports, exported files or Build runs. Delete those separately.

## Drafting with AI

From **AI automation** on a local PC, describe a routine in 400 characters or fewer and click **Draft with AI**. WOOD looks for a local Ollama model, then Magnitude, and falls back to built-in rules if inference fails. Daily, weekday and manual triggers are supported. Check the steps, especially dates and times. Generated routines start paused; only saving after selecting the enable switch schedules them. Templates cover a weekday briefing, end-of-day review and study sprint.

For routines with Day planner or Focus coach, optionally enable an AI brief. After the report and any pending actions are committed, WOOD sends up to 5,000 characters of agenda and focus results to the local model. The summary is appended to the inbox report. It cannot approve, add or change steps. Without a working model, the original report remains available.

## Execution

The server checks every 30 seconds using the time zone shown by the editor. At the first check at or after the scheduled time, a SQLite transaction records the day, the report and any proposed Build actions. Each routine runs at most once automatically per local date, even across restarts. If the server is asleep all day there is no backlog. Manual runs are independent. Editing a routine does not reset today’s automatic run. Disable automatic check-ins or select Manual to pause. A failed scheduled validation produces an inbox report; correct the steps and run manually to retry.

Specialists are deterministic and work without model access. They read the server’s local data:

| Step | Behavior |
| --- | --- |
| Day planner | Today’s events and open tasks due today or earlier. |
| Focus coach | Recommends a 25-minute session using due dates and priority. |
| Memory researcher | Retrieves matching facts and knowledge notes, with source labels. |
| Project planner | Drafts a checklist for study, travel, software or a general project. |
| Propose task / memory / event | Adds a pending Build action. Tasks default to today. Events use `14:00 Team review` for a 30-minute slot today. |
| Draft note | Adds a note to the proposed run. After approval choose **Save to Knowledge** to retain it there. |

`{today}` and `{tomorrow}` expand to ISO dates. `{previous}` inserts up to 1,000 characters from the immediately preceding report. Text substitution never executes code. The workflow can expand to 12 steps and propose at most 12 calls. Task and memory text is limited to 500 characters. Reports go to the inbox. Use **Open Build** to review, edit, approve or reject. Removing a workflow does not cancel its existing proposals.

## Plugins

In **Plugins**, paste a JSON manifest and choose **Install plugin**. Example:

```json
{
  "version": 1,
  "name": "Project briefing",
  "steps": [
    {"kind": "research", "text": "{input}"},
    {"kind": "note", "text": "{today}: {previous}"}
  ]
}
```

Add **Use plugin** to a routine, select the plugin, and supply the project name as input. Allowed kinds are `agenda`, `focus`, `research`, `planner`, `task`, `remember`, `schedule`, and `note`. A plugin has one to four steps. Nested plugins, scripts, executable paths and permission grants are unsupported. Remove references before uninstalling. MCP servers remain separate, explicitly approved desktop operations.

## Retrieval and integrations

SQLite FTS5 indexes facts, titles, tags and bodies using Unicode tokenization and English stemming. Recall uses up to 12 literal prefix terms, ranks matching pinned records first, then uses BM25 with a title boost. Updates and removals change the index in the same transaction. The chat context uses a separate fact-only relevance score with rare-term weighting and limited synonym handling. Existing provider permissions still apply. Recall and researcher results do not automatically enter chat.

Import a UTF-8 CSV with `Task` or Todoist `CONTENT`. Up to 12 open rows, optional `Due` as `YYYY-MM-DD`; non-task rows and completed rows are skipped. Spreadsheet formulas, invalid dates and credential-like task text are rejected. Imported tasks use normal priority. The export includes status and priority. Download a Markdown report for Obsidian or save it directly to Knowledge. Calendar interchange remains available through the Calendar panel’s iCalendar import and export.

## API

Authenticated routes under `/api/v1`: `GET /workflows`, `GET /workflows/unread`, `POST /workflows` and `POST /workflows/tasks`. Use `action` values `save`, `run`, `remove`, `install`, `uninstall`, `search`, `read` or `clear`. Include the current workflow `id` and `revision` when updating, running or removing. CSV requests use `{"csv_text":"Task\nRead"}`. See `backend/automation.py` and the generated `frontend/src/contracts.d.ts`.
