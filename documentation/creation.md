# Creating and searching in Talk

Use **Job** in the composer to choose the next request, or leave **Auto-detect** on. WOOD recognizes common English requests and lets you explicitly select a job in any language. **Edit** copies a prompt into the composer. **Try again** appends a new answer and keeps the previous one. Follow-ups such as “Make it shorter” can reuse the previous writing or coding job.

## Choose a model for each job

WOOD ships a **ready-made lineup** built from free models that were live-tested on the configured Groq and Gemini keys. On the first launch after updating, WOOD fills empty job assignments and an empty Auto list once per browser. Your later edits always win: after that first seed, reloading never re-applies presets you cleared.

| Ready preset | Jobs |
| --- | --- |
| Groq · `openai/gpt-oss-120b` | General chat, Math, Reasoning, Data analysis, Project planning, Decisions |
| Groq · `qwen/qwen3.8-27b` | Coding (Debug & review and Write tests use Coding unless set separately) |
| Gemini · `gemini-2.5-flash` | Create document, Writing, Editing, Creative writing, Résumés & careers, Business & marketing, Research & fact-checking, UI & design, Translation, Analyze images, Analyze files |
| Groq · `openai/gpt-oss-20b` | Web search, Summaries, Brainstorming |
| Gemini · `gemini-3.5-flash-lite` | Email, Meeting notes, Tutoring, Presentations, Travel, Cooking |

The initial Auto candidate list is those five text models plus OpenRouter’s `openrouter/free` as a last resort. **Runs · Plan & Build** and custom jobs without an assignment stay on Auto.

To change any assignment:

1. Connect local engines or configure free providers in **Settings → Models**. Keys are saved in `.wood/api-models.json`; `WOOD_FREE_MODELS` in `.env` lists extra confirmed-free model IDs (`provider/model`) and is read at startup, so **restart WOOD** after editing `.env`. Presets only route to models that still pass WOOD’s zero-paid policy (`free` or `confirmed_free`) and have a saved key.
2. Open **Job → Models by job** (or **Settings → Advanced → Models by job**). Search a job and pick any local or confirmed-free model, or choose **Auto** on that job to follow your global **Models** setting. Click **Save changes**.
3. **Restore ready presets** refills the built-in ready table (and the ready Auto list if Auto is empty) while keeping your custom-job model choices. **Reset assignments** clears only job model overrides — leaving image engine and custom jobs untouched — and once saved, presets stay cleared.
4. For another specialty, use **Custom job**. Give it a name, optional comma-separated matching phrases and instructions. Choose **Add job**, select its model, then **Save changes**. Pick it manually from **Job → More jobs** or mention a matching phrase.

**Pre-output failover:** an assigned job model fails over only to other confirmed-free candidates in your Auto list (`readyAuto` or your edited list), and only before any answer text has been produced. Manual-only or unverified models are skipped, never used. Once a reply starts streaming, WOOD never silently switches models, and failures are reported instead. **Compare** is independent and never uses job presets or their failover. Private drafts and **Require local inference** keep traffic local (or refuse hosted presets). Consented hosted file analysis pins the exact provider and model you approved and never fails over. Deterministic local tools, project sessions and per-provider chat history behave as before. Choose compatible models, particularly for vision.

## Code and documents

- **Spreadsheets:** Describe the rows, columns and units, or paste data. The **Excel (.xlsx)** button turns each Markdown table into a worksheet. Plain decimal amounts become numbers. Identifiers with leading zeros and formula-like text stay literal. If the response has no table, ask WOOD to format the data as a table.
- **Presentations:** Specify the topic, audience and length. **PowerPoint (.pptx)** builds a title slide and editable slides from the headings and bullets. Long sections can span multiple slides. Open the saved chat to download either file again.
- **Coding:** Ask for a complete file and specify the language. Each fenced code block offers copy, download and **Open in Code Lab**. Check generated code before running it. The editor opens a temporary copy; saving to a project still requires a diff review.
- **Create document:** Describe the audience, sections and source facts. The download card below the finished document offers **Word (.docx)** and **PDF**. Both use the title as the filename and format headings, bullets, bold text and simple tables. Files are built locally when you click. For scripts outside the bundled PDF font’s coverage, use Word. The **Save** menu also offers these formats for ordinary answers, plus Markdown and plain text.
- **Web search:** DuckDuckGo retrieves up to three public excerpts. The chosen search model summarizes them. The original links appear below the answer. Only the public query goes to search; the summarizer receives the question and excerpts without past turns or saved facts. If the model fails, WOOD shows the original excerpts. Search requires local Talk, explicit DuckDuckGo consent, enabled web search and a public query of at most 240 characters. New profiles start with search off; local-only inference and private drafts always disable it.

## Images and photos

Use local storage on your PC. Choose **Job → Create image**, enter a prompt up to 1,800 characters and choose the shape when available. **Download PNG** saves a copy. **New variation** resubmits the prompt using the current settings. Some local models give repeatable results. The prompt and picture are saved together in the local chat database. Deleting that chat removes its saved pictures. Exported files and copies kept by an external engine have independent lifetimes.

Choose **Image & photo generation** in **Models by job**:

- **Auto:** Uses the active local Stable Diffusion WebUI checkpoint, then DreamShaper if WebUI has no checkpoints. Without either, non-photographic prompts can use local AI illustrations.
- **DreamShaper · local photos:** Runs on a Windows x64 CPU. Choose square (512 × 512), landscape (704 × 448) or portrait (448 × 704). A picture can take a few minutes. **Stop response** cancels the local process. Prompt and image stay on the PC.
- **Stable Diffusion WebUI:** Start a trusted local AUTOMATIC1111-compatible installation with a compatible checkpoint and `--api` at `http://127.0.0.1:7860`. Keep it on loopback. Refresh and select the active model or an installed checkpoint. WOOD requests one image and asks the engine to restore checkpoint overrides afterward. Model weights are separate from the Windows package.
- **Local AI illustrations:** Choose an installed Ollama or Magnitude model. It describes a small scene using colored shapes, which WOOD renders to PNG. This works best for simple illustrations. Small models can return incomplete scenes or invalid drawing instructions.
- **Cloudflare:** Only use an account with billing disabled and verified free access. Configure `WOOD_CLOUDFLARE_ACCOUNT_ID`, save the Cloudflare key in Models, and include the eligible model in `WOOD_FREE_MODELS`. The recognized identifiers are `cloudflare/@cf/black-forest-labs/flux-1-schnell` and `cloudflare/@cf/stabilityai/stable-diffusion-xl-base-1.0`. Restart WOOD and refresh. FLUX uses the engine's own dimensions. Each hosted image prompt requires confirmation. Private drafts and **Require local inference** block hosted images.

**Installing local photos on another PC:** After setting up WOOD, run `.\.venv-win\Scripts\python.exe -m backend.photo` from the project root, then refresh **Models by job**. The installer verifies pinned SHA-256 checksums for [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp/releases/tag/master-1352-400a530) and [DreamShaper 8 LCM](https://huggingface.co/Lykon/dreamshaper-8-lcm) (CreativeML Open RAIL-M). Review the model’s license and use restrictions. The downloads occupy about 2.2 GB under `.wood/photo` with default storage. You can remove that folder when WOOD is closed to uninstall the engine. Existing chat images are stored separately.

Generated PNGs are separate from uploaded attachments. WOOD strips image metadata before storage. The image endpoint receives the new prompt without chat history, attached files or memory. Stopping a request disconnects Talk; an engine may finish work already submitted.
