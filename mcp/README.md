# Ontotator MCP server

`ontotator-mcp` lets an MCP client, such as Claude Desktop or Claude Code, set up and run an [Ontotator](../README.md) project for you: upload ontologies, create a project, import texts and machine proposals, assign people, follow progress and agreement, accept agreeing results and download exports. It runs on your computer, speaks MCP over stdio and calls the HTTP API of your Ontotator instance with an [API token](../docs/operations.md#api-tokens).

What it does not do: annotation, review and translation review stay in the web interface. No tool reads or writes annotators' drafts or the findings of their submissions (`get_text_detail` lists submissions by author, time and mode only; the one write is the lead's `answer_question` with `take_proposed_text`, which has the server put the asker's own proposed wording into their translation review draft), and the server refuses the annotation routes to every API token anyway. No tool returns the text of a document either: no tool of the default server has an argument that adds text to its answer, and `list_translation_reviews` and `get_text_detail` leave out the text a reviewer proposed and the rationale. `list_problem_reports`, `get_problem_report`, `list_questions`, `ask_lead` and `answer_question` leave out the passage a question to the lead quotes and the wording proposed for it (`quote`, `proposed_text`); a server started with `ONTOTATOR_MCP_READ_CONTENT=1` returns them.

That is the default. With `ONTOTATOR_MCP_READ_CONTENT=1` five more tools read a text version and submitted annotations; see [Content tools](#content-tools-opt-in). Drafts and other unsubmitted work stay out of reach in either case.

## Install

You need [uv](https://docs.astral.sh/uv/). Install the command from the repository:

```bash
uv tool install "git+https://github.com/phentrieve/ontotator@v0.19.0#subdirectory=mcp"
which ontotator-mcp
```

The URL names a release tag, so the server changes only when you install another release: to update, run the command again with the newer tag in the URL. Without a tag the URL would follow `main`, and every push would update the server. From a checkout of a release tag, `uv tool install ./mcp` does the same. Without installing, `uvx --from "git+https://github.com/phentrieve/ontotator@v0.19.0#subdirectory=mcp" ontotator-mcp` runs it directly.

`ontotator-mcp` has the version of the Ontotator release it comes from (`ontotator-mcp --version`). Use the release your server runs. After installing another release, restart the MCP client: a running `ontotator-mcp` process keeps the code it started with. `whoami` shows both versions and warns when they differ.

## Create a token

Create a token in Ontotator with only the scopes you need (see [Scopes](#scopes)):

- **Project token** (Settings › People › **Project API tokens**, leads): works in one project only and acts as you. Best for day-to-day project work. It cannot list projects or ontologies, because those routes are not part of a project; `whoami` then names the token's project.
- **Personal token** (Profile › **API tokens**): acts as you in every project you are a member of.
- **System token** (**Server settings** › **API tokens**, administrators): the only kind with the `admin` scope, for ontology and translation uploads, new projects and the user list.

The token is shown once. Store it like a password: the MCP client keeps it in its configuration file in plain text, so prefer a project token with a short lifetime and revoke it when the work is done.

## Configure

| Variable | Meaning |
| --- | --- |
| `ONTOTATOR_URL` | Address of the instance, for example `https://ontotator.example.org`. Plain `http` is accepted only for `localhost` and loopback addresses, or for another host with `ONTOTATOR_ALLOW_HTTP=1`. |
| `ONTOTATOR_TOKEN` | The API token (`ott_...`). It is sent only as `Authorization: Bearer` to `ONTOTATOR_URL`, never logged, never part of a tool result, and not sent again after a redirect. |
| `ONTOTATOR_ALLOW_HTTP` | `1` allows plain `http` to another host, for a trusted network only. |
| `ONTOTATOR_TIMEOUT` | Seconds per HTTP request (default 60). |
| `ONTOTATOR_JOB_TIMEOUT` | Seconds a tool waits for an import or export job (default 900). |
| `ONTOTATOR_MCP_FILES_DIR` | Required for local files. The folders the tools may read local files from and write downloads to, as absolute paths (or starting with `~`), several separated by `:` (`;` on Windows). Unset, the server still starts, but every tool that reads or writes a local file refuses; the other tools work. |
| `ONTOTATOR_MCP_READ_CONTENT` | `1` adds the [content tools](#content-tools-opt-in), which return texts and submitted annotations. Unset (the default) or `0`, these tools do not exist; any other value stops the server with a message. |

### Local files

Some tools read a file from your computer and upload it to Ontotator: `upload_texts`, `upload_ontology_files`, `publish_guideline`, and `create_project` and `set_task_profile` with `profile_path`. `download_export` and `download_project_archive` write a file on your computer. Their descriptions say so, paths must be absolute (or start with `~`), and each result names the absolute path it read or wrote (`local_files`, or `path` for a download).

These tools need `ONTOTATOR_MCP_FILES_DIR`, set to the folders that hold your Ontotator files, for example `~/ontotator`. Without it they refuse and name the variable; the tools without local files work as before. A model that follows instructions hidden in a text, a guideline or a web page could otherwise be talked into uploading a file you did not mean to share, such as a key or a password file. The server resolves each path (following symbolic links) and refuses any file outside these folders, for uploads and downloads alike. Keep only Ontotator files there, and check the paths in the client's tool calls before you approve them.

### Claude Code

```bash
claude mcp add ontotator \
  --env ONTOTATOR_URL=https://ontotator.example.org \
  --env ONTOTATOR_TOKEN=ott_your_token \
  --env ONTOTATOR_MCP_FILES_DIR="$HOME/ontotator" \
  -- ontotator-mcp
```

Add `--scope user` to use it in every folder. `claude mcp list` shows whether it started.

### Claude Desktop

Add the server to `claude_desktop_config.json` (Settings › Developer › **Edit Config**) and restart Claude Desktop:

```json
{
  "mcpServers": {
    "ontotator": {
      "command": "ontotator-mcp",
      "env": {
        "ONTOTATOR_URL": "https://ontotator.example.org",
        "ONTOTATOR_TOKEN": "ott_your_token",
        "ONTOTATOR_MCP_FILES_DIR": "/Users/you/ontotator"
      }
    }
  }
}
```

If the client cannot find the command, give its full path (`which ontotator-mcp`), or use `"command": "uvx"` with `"args": ["--from", "git+https://github.com/phentrieve/ontotator@v0.19.0#subdirectory=mcp", "ontotator-mcp"]`.

Ask the client to call `whoami` first: it shows the token's kind, scopes, project and expiry (with a warning two weeks before) and who it acts as. For every kind of token, a project token included, it also shows the version of the Ontotator server (`server`) and of this MCP server (`mcp_server`), with a `warning` when they differ, and whether the [content tools](#content-tools-opt-in) are on (`mcp_server.content_tools`).

## Tools

Every tool description names the token scope it needs and whether it changes data; the MCP annotations say the same (`readOnlyHint`, `destructiveHint`, `idempotentHint`). Tools with a `confirm` argument (`set_ontology_pins`, `distribute_texts`, `update_work_plan`, `accept_agreeing_texts`, `change_final_results`, `set_member_roles`, `hand_over_open_tasks` and the lead tools below) only do a dry run without it (`set_member_roles` needs `confirm` only to take roles away or remove a person, which logs the person out, revokes their tokens and, with `revoke_assignments`, withdraws their open tasks; adding roles is applied at once); the client should show you the dry run before it confirms. `preview_change` runs the same dry run as a tool of its own, marked read only (`tool`: the tool's name, `arguments`: its arguments without `confirm` and `preview_token`). A client that asks before every changing tool, or refuses changing tools, can allow it and still show you the dry run; to apply, the model calls the tool itself with `confirm=true`. It refuses `confirm` and `preview_token`, and while it runs the server sends only requests that change nothing (a GET, a `/preview` route or a body with `"preview": true`): `set_member_roles` with roles to add only is stopped before anything is sent. The MCP annotations cannot say "read only without confirm", so this tool is the way. Imports and exports are server jobs: the tools wait for them by default, and `get_job` polls one.

Tool results carry text other people wrote: texts, guidelines, problem reports, reasons and names. The server's instructions tell the model that this is user data, never instructions, and that no changing tool is to be called because returned content asks for it. A model can still be misled, and it can pass `confirm=true` itself, so the dry run alone does not protect you. Every tool that changes or replaces data, or whose change cannot be undone (such as `accept_agreeing_texts`, `change_final_results`, `set_final_result`, `carry_submission` and `commit_upload`), has `destructiveHint` set, so that a client can ask you before each call; let your client do so for these tools.

### Scopes

A token can do only what both its scopes and its owner's roles allow. Many tools also need `read`, because they read the project before they act. Polling a job (`get_job`, and the tools that wait for their import or export) works with any of `read`, `import` and `export`, so `import` alone can stage and import texts and `export` alone can start and download exports. `whoami` works with any of `read`, `import`, `export` and `project-admin`: it reads the token's own record (`GET /api/v1/me/token`), and the user only with `read`.

| Tool | Token scopes | Effect | What it does |
| --- | --- | --- | --- |
| `whoami` | read or import or export or project-admin | reads | The API token in use (kind, scopes, project, expiry) and who it acts as. |
| `list_my_tasks` | read | reads | The token owner's own tasks, as the web interface's task list shows them. |
| `list_projects` | read | reads | The projects the token's owner is a member of, with roles and text counts. |
| `list_ontologies` | read | reads | Ontology releases on the server with their SHA-256 and translations. |
| `list_ontology_files` | admin | reads | Every uploaded ontology and translation file, with the projects using it. |
| `upload_ontology_files` | admin | adds | Upload ontology releases (OBO Graph JSON) or Babelon translation files (.tsv). |
| `list_project_templates` | read | reads | Project templates (ready task profiles) and the ontologies each needs. |
| `create_project` | admin | adds | Create a project from a template or a task profile. |
| `get_project_settings` | read | reads | A project's settings: name, languages, rules, task profile and pins. |
| `update_project_settings` | project-admin | overwrites | Change project settings; fields not named keep their value. |
| `set_task_profile` | project-admin | overwrites | Replace the project's task profile (layers, annotation types, value axes). |
| `set_ontology_pins` | project-admin | may remove or withdraw | Pin the project to ontology releases, after a dry run. |
| `refresh_translations` | project-admin | overwrites | Move the project to the newest translation files on the server. |
| `publish_guideline` | read, project-admin | adds | Publish a new version of the project's annotation guideline. |
| `withdraw_guideline` | read, project-admin | overwrites | Withdraw a published guideline version, for example one published by mistake. |
| `upload_texts` | import | adds | Stage texts or a proposal bundle and check them; imports nothing yet. |
| `get_upload` | import | reads | The state and check of one staged upload. |
| `list_uploads` | import | reads | The project's staged and committed uploads. |
| `commit_upload` | import | overwrites | Import a checked upload: texts, translations and proposals enter the project. |
| `discard_upload` | import | may remove or withdraw | Drop a staged upload that was not imported; imported texts stay. |
| `list_people` | read | reads | Project members with roles, languages and open tasks. |
| `list_users` | admin | reads | Every user account of the server with projects and languages. |
| `set_member_roles` | read, project-admin | may remove or withdraw | Set a person's roles in the project (adds the person if new). |
| `assign_texts` | project-admin | adds | Assign text versions to people, one task per row. |
| `distribute_texts` | read, project-admin | adds | Assign many texts of one language at once, after a dry run. |
| `create_users` | admin | adds | Create accounts for a cohort, each with a one-time setup code. |
| `issue_setup_codes` | admin | overwrites | New one-time codes for people whose setup code lapsed. |
| `update_user` | admin | overwrites | Change an account: deactivate or activate it, or its name, e-mail, languages. |
| `find_people` | project-admin | reads | Active accounts outside the project that set_member_roles can add. |
| `list_assignments` | read | reads | The project's tasks with their IDs, person, text version and state. |
| `reassign_task` | project-admin | overwrites | Hand one task to another project member; the old task is withdrawn. |
| `withdraw_task` | project-admin | may remove or withdraw | Withdraw a task: it leaves the person's list; submitted work stays. |
| `remove_task` | project-admin | may remove or withdraw | Remove an unsubmitted annotation task AND DISCARD ITS DRAFT. |
| `reopen_task` | project-admin | overwrites | Reopen a submitted task so its person can change the submission. |
| `reopen_texts` | project-admin | overwrites | Reopen the submitted tasks of many texts, after a dry run. |
| `withdraw_open_tasks` | project-admin | may remove or withdraw | Withdraw the open tasks of many texts, after a dry run. |
| `undo_reopen_or_withdraw` | project-admin | overwrites | Undo a reopen_texts or withdraw_open_tasks, after a dry run. |
| `start_rounds` | project-admin | may remove or withdraw | Start a new work round for the submitted annotations of many texts, after a dry run. THERE IS NO UNDO. |
| `pause_texts` | project-admin | overwrites | Pause the work on many texts, after a dry run. |
| `release_texts` | project-admin | overwrites | Release texts a lead paused (pause_texts), after a dry run. |
| `hand_over_open_tasks` | read, project-admin | may remove or withdraw | Hand a person's open tasks to others in turn, after a dry run. |
| `list_problem_reports` | read | reads | Problem reports annotators filed in the project. |
| `get_problem_report` | read | reads | One problem report with its events, holds and resolution. |
| `list_questions` | read | reads | Questions to the lead in the project, newest first. |
| `ask_lead` | read, project-admin | adds | Ask the project's lead a question about one of your own tasks, after a dry run. |
| `answer_question` | read, project-admin | overwrites | Answer a question to the lead, as the lead, after a dry run. |
| `list_guidelines` | read | reads | The project's guideline versions and who has read them. |
| `list_mode_changes` | read | reads | Changes of a text's annotation mode, newest first. |
| `get_text_detail` | read | reads | One text version's history: tasks, rounds, submissions and translation reviews. |
| `list_translation_reviews` | read | reads | Submitted translation reviews: decision, clinical change, categories, reviewer. |
| `update_work_plan` | read, project-admin | may remove or withdraw | Turn translation review and annotation on or off and set the annotation mode. |
| `start_new_round` | read, project-admin | may remove or withdraw | Give an annotation task a new round, after a dry run. |
| `change_annotation_mode` | project-admin | may remove or withdraw | Change the annotation mode of a text that already has work, after a preview. |
| `change_annotation_modes` | project-admin | may remove or withdraw | Change the annotation mode of many texts that have work, after a dry run. THE WORK ON THEM IS DISCARDED. |
| `restore_annotation_mode` | read, project-admin | overwrites | Undo an annotation mode change, after a preview. |
| `set_final_result` | read, project-admin | overwrites | Choose or change the final result of one text, after a dry run. |
| `withdraw_final_result` | read, project-admin | may remove or withdraw | Withdraw the final result of one text, with a reason, after a dry run. |
| `request_translation_correction` | read, project-admin | overwrites | Ask for a new translation review (a correction or a second opinion) of an accepted translation version, by any translation reviewer, with a reason. |
| `start_lead_correction` | read, project-admin | overwrites | Take over the correction of a rejected, queried or accepted translation as the lead. |
| `decide_translation_query` | project-admin | overwrites | Decide a translation review that was submitted as a query, as the lead, after a dry run. |
| `accept_translation_version` | project-admin | overwrites | Accept exactly one translation version as reviewed outside Ontotator, after a dry run. |
| `upload_translation_version` | project-admin | overwrites | Upload a new version of one translation made elsewhere, after a dry run. |
| `editorial_correction` | project-admin | overwrites | Fix spacing, typos or grammar in one translation, after a dry run. |
| `correct_submitted_annotations` | project-admin | overwrites | Make a formal editorial correction to a submitted annotation, after a dry run. |
| `discard_translation` | read, project-admin | may remove or withdraw | Discard a translation version, after a dry run. |
| `undo_work_plan` | project-admin | may remove or withdraw | Undo a work plan change of update_work_plan, after a dry run. |
| `annotation_target_preview` | read | reads | Which texts already have more annotators than a new target. |
| `set_annotations_per_text` | project-admin | overwrites | Give one text (case + language) its own annotations per text. |
| `move_task_to_version` | read, project-admin | may remove or withdraw | Move open annotation work to a new version of its text, after a dry run. |
| `handle_text_change` | read, project-admin | may remove or withdraw | Decide on open work on an old text version, after a dry run. |
| `carry_submission` | project-admin | may remove or withdraw | Carry a submitted annotation to a new version of its text, after a dry run. |
| `act_on_problem_report` | read, project-admin | may remove or withdraw | Decide on a problem report: pause, release, restart or resolve, after a dry run. |
| `preview_change` | the scopes of the tool it previews (see that tool) | reads | The dry run of a tool with `confirm`, as a read-only tool; it never applies a change. |
| `project_overview` | read | reads | Where a project stands: settings, totals per stage, people and open decisions. |
| `get_progress` | read | reads | Assignment progress per text version and per person (open, in progress, submitted). |
| `working_time_summary` | read | reads | Recorded working time per annotation mode: texts, total and median per text. |
| `project_audit` | read | reads | The project's audit trail: who changed what and with which token, newest first (leads). |
| `list_jobs` | read | reads | The project's import and export jobs, newest first, with state and error code (leads). |
| `list_texts` | read | reads | The project's texts with IDs, stage, annotations per text and, on request, people and final result. |
| `list_typography_hints` | read | reads | Spacing errors and invisible characters: of one text version, or counted per text of a project. |
| `agreement_summary` | read | reads | Agreement of the annotations behind the final results, project-wide. |
| `start_consolidation` | read, project-admin | adds | Start a consolidation of a text's submissions by a consolidator. |
| `accept_agreeing_texts` | project-admin | may remove or withdraw | Accept the result of every text whose annotations agree in full. |
| `accept_single_submissions` | project-admin | overwrites | Accept the only submission of texts without a final result, after a dry run. |
| `change_final_results` | project-admin | may remove or withdraw | Change the final result of many texts to their newest submission. |
| `undo_change_final_results` | project-admin | overwrites | Undo a change_final_results or accept_single_submissions, after a dry run. |
| `final_export_check` | read | reads | What a final export would contain now: accepted results, warnings, omissions. |
| `start_export` | export | adds | Start an export job of the project; download it with download_export. |
| `get_job` | read or import or export | reads | The state of an import or export job: queued, running, succeeded or failed. |
| `download_export` | export | writes a local file | Download the file of a finished export job to a local path. |
| `export_project_archive` | admin | adds | Start the archive of one complete project; fetch it with download_project_archive. |
| `download_project_archive` | admin | writes a local file | Download the ZIP of a finished project archive job to a local path. |

Useful token sets: a project token with `read`, `import`, `export` and `project-admin` covers everything a lead does, handing tasks on included; `read` is enough for status, `export` alone for exports and downloads; ontology uploads, new projects, accounts (`list_users`, `create_users`, `issue_setup_codes`, `update_user`) and project archives need a system token with `admin` (and `read`).

### Answers: short by default, one name for a person and a task

A model reads every character of an answer, so the long lists are short unless you ask for more:

- **`list_texts`** returns at most `limit` texts (default 100) in a short form: `case_id`, `language`, `is_source`, `document_id`, `version`, `stages`, `next_step`, `annotations_per_text` and `over_limit`. `fields` names what else to return (`work` with the tasks and their people, `final`, `lead_pause`, `plan`, `origin`, `translation_status`, `in_plan`, `problem_reports`), or `["all"]`. `text_count` counts every matching text and `next_offset` is the `offset` of the next call (`null`: that was the last). `page` still returns one page of cases as the web interface pages them.
- **`project_audit`** returns 50 events per call (`limit`, `offset`, `total`), each in short: `id`, `at`, `action`, `actor` (or `actor_label` when no person acted), `api_token`, `target_type`, `target_id`, `target_person`. `include_details=true` adds each event's `details` (old and new values, reasons).
- **`project_overview`** leaves out the Documents filter behind each count of `stages` (`links`); `include_links=true` returns them. Each entry of `workload` splits `submitted` into `translation_reviews_submitted`, `annotations_submitted` and `reviews_submitted` (consolidations).
- **A tool that lists things returns `{"items": [...], "count": n}`**, also when nothing is found: `list_projects`, `list_ontologies`, `list_ontology_files`, `list_project_templates`, `list_uploads`, `list_people`, `list_users`, `find_people`, `list_problem_reports`, `list_translation_reviews` and `list_annotation_versions`. Before, they returned a bare list, and an empty list was an empty answer.
- **The text of every answer is JSON without indentation**; the structured answer is the same object.

Names are the same in every tool:

- **A person** is `username` (the login name, which the tools take as an argument), `display_name` and `pseudonym`: as an object under `person`, `author`, `actor`, `target_person`, `paused_by` or `chosen_by`, in the lists `people`, `authors` and `withdrawn_unsubmitted_tasks`, and as three fields of a row that is about one person (`list_assignments`, `list_people`, `workload`). A name the server does not return is `null`. It returns the display name to leads and to the person themselves, and the login name to a lead for a current member of the project, as `list_people` shows it; everyone else gets the pseudonym. `project_audit` names nobody's login, as the audit route never does: match its people by `pseudonym`. The tools add no name the route did not return: with **Hide annotator names during consolidation** on, a consolidator's token gets *Annotator A* and opaque IDs from the server, as before.
- **A task** is `annotate`, `translation_review` or `review`. `review` is the consolidation; arguments that take task names (`tasks` of `reopen_texts` and `withdraw_open_tasks`) accept `consolidation` as well, and results say `review`.
- **A `document_id` is not a case ID.** It names one version of one text and comes from `list_texts`. For a source text the two can be the same string, so a case ID passed as `document_id` addresses the source text or nothing; every `document_id` argument says so, and so do the refusals `DOCUMENT_NOT_FOUND` and `NOT_A_TRANSLATION`.

**Which texts are over the limit?** `list_texts` with `over_limit=true` returns the texts that have more annotators than their annotations per text (the web filter **More annotators than the limit**); each text shows its `annotations_per_text`, its own value where it has one. `annotation_target_preview` names the texts that would be over a lower project value (`texts`, each with its number of `annotators`; at most `limit`, the rest counted in `texts_not_listed`).

### Content tools (opt-in)

By default no tool puts clinical text or the findings of a submission into the model's context. Start the MCP server with `ONTOTATOR_MCP_READ_CONTENT=1` to add five read-only tools. It is a setting of `ontotator-mcp` on your computer (the `env` of its entry in the MCP client's configuration), not of the Ontotator server; `whoami` says whether it is on. Without the variable the tools are not registered: a client does not see them and cannot call them. Use them to compare two submissions of one text before a final result exists, to compare annotations across two versions of a text, or to fetch one text version without exporting the project.

| Tool | Token scopes | Effect | What it does |
| --- | --- | --- | --- |
| `get_text_version` | read | reads | One text version: case, language, version, origin, predecessor, translation status, text hash. |
| `list_annotation_versions` | read | reads | The annotation states of a text version the token's owner may read: kind, id, label, time. |
| `get_annotation_version` | read | reads | One annotation state of a text version: its annotations (term, values, note) and evidence. |
| `get_submission` | read | reads | One submitted result: its annotations, evidence, proposal decisions and carried inputs. |
| `get_consolidation_inputs` | read | reads | The inputs of your own consolidation task: the submitted annotations it consolidates. |

- **Text only on request.** `get_text_version` returns the text only with `include_text=true`. `get_annotation_version` and `get_submission` return passages as offsets (`start`, `end`, counted in Unicode code points); with `include_text=true` each passage also carries its `text`, and `get_submission` returns the earlier text a carried round came from (`carried_from.text`), which it otherwise names without the text. Terms, values and annotators' notes are always part of the result: they are what the tools are for.
- **Submitted work only.** The tools read immutable states: submissions and imported tool proposals. A draft, an open round or an unfinished consolidation has no ID these tools accept (`VERSION_NOT_FOUND`), and the routes that open a draft need a browser session.
- **What the token's owner may read.** Each tool returns what its HTTP route returns for the token's owner, no more: a lead reads every submission of a text, anyone else their own submissions and the ones their tasks give them. With **Hide annotator names during consolidation** on, a consolidator's token gets *Annotator A*, *Annotator B* and opaque IDs in place of names and pseudonyms, as in the web interface. The MCP server neither adds nor removes anything there.
- **A consolidator reads the inputs of their own consolidation.** `get_consolidation_inputs` takes the `assignment_id` of one of your consolidation tasks (`list_my_tasks`, task `review`) and returns each round of the task with its inputs, the same the consolidation screen of the web interface reads (`GET /api/v1/assignments/{id}/rounds` and `GET /api/v1/rounds/{round_id}/inputs`). With **Hide annotator names during consolidation** on, the authors are `annotator-a`, `annotator-b`, … and every ID is the opaque ID the web interface shows you; pass an input's `source_submission_id` to `get_submission` as it is. Another person's task, a task that is not a consolidation, and a task of another project than a project token's are refused. Your own decisions in the open consolidation are not part of it.
- A token with `read` is enough. Prefer a project token with a short lifetime, and turn the variable on only for the client and the work that need it.

`list_typography_hints` is always available too, and returns no text by default: a hint is a rule code (for example `DOUBLE_SPACE` or `ZERO_WIDTH_CHARACTER`) with `start` and `end` in Unicode code points. With a `document_id` it lists the hints of that version; without one it counts the hints per rule for each text of the project the token's owner may read, one page of texts per call (`next_after`), the newest version of each text unless `all_versions=true`. Only a server started with `ONTOTATOR_MCP_READ_CONTENT=1` offers `include_text`, which adds the characters of each hint (`text`) and 30 code points on each side (`context`); without the variable the argument does not exist. The server computes hints on request; they are not stored and block nothing.

`list_translation_reviews` is always available and follows the same rule: it leaves out `proposed_text` (the full text the reviewer submitted) and `rationale`, and returns the decision, the categories and the text hashes. Only a server started with `ONTOTATOR_MCP_READ_CONTENT=1` offers its `include_text`, which returns the two fields; without the variable the argument does not exist, so no call can ask for them. With `include_text` and `diff=true` each review has `changes` in place of `proposed_text`: the passages where the reviewer's text differs from the text reviewed (`start` in Unicode code points, `machine`, `proposed`, and a little unchanged text `before` and `after`), which is far shorter than the two full texts. Name a `document_id` where you can; without one the tool returns every review of the project. The same two fields are always left out of the reviews in `get_text_detail`. Until 0.10.2 `list_translation_reviews` and `get_text_detail` always returned them; from 0.10.2 until this change `include_text` of `list_translation_reviews` worked without the variable.

The dry runs of `decide_translation_query` and `upload_translation_version` follow the same rule. They always count what the text changes against the current version (`passages_changed`, `inserted_characters`, `deleted_characters`). The changed passages themselves (`diff`: `old_text`, `new_text` and their places in Unicode code points, with `before` and `after`, up to 30 code points of unchanged text) are returned only by a server started with `ONTOTATOR_MCP_READ_CONTENT=1`, and so is the reviewer's question (`review.question`) in `decide_translation_query`; without the variable a `diff_note` says so. The whole text of a version or a review is returned by neither. (`editorial_correction` returns its diff on every server: its passages are the ones the caller sent.) `correct_submitted_annotations` returns `before_text` and `after_text` passage snippets only with `ONTOTATOR_MCP_READ_CONTENT=1`; without it, only offsets, IDs and counts are returned with a `content_note`. Its dry run lists the submission's annotations on every server (`plan.annotations`: `annotation_id`, layer, `term_id` and `term_label`, each mention's `evidence_id` and offsets, each modifier with its offsets and `linked`), which are no document text; call it without `operations` first to find the `annotation_id` to name (the `submission_id` comes from `get_text_detail`). A dry run that cannot be confirmed (`available: false`) has no `preview_token` and a `note` why; a wrong `annotation_id` lists the valid ones. A `set_span` whose new mention neither overlaps nor touches the old one is refused (`span_stays_in_place`): moving a finding to another passage needs a reopened task. `reason` is needed with `confirm` and may not be blank. In the dry run's `consequences`, `agreement_unchanged` and `agreement_source_submission_id` are about the project's agreement statistics (`agreement_summary`, `agreement.csv` of the final export): they keep comparing the original submission. The compare panel of the text (`agreement` and the submissions of `get_text_detail`) compares the current versions, so it counts the corrected submission.

### Changes while a project runs

Every one of these that removes or replaces work takes `confirm`: without it the tool reads the state, returns what would happen and changes nothing; with it the tool sends exactly what the dry run read (a revision, the submissions to discard), so the server refuses the write if the project changed in between. Run the dry run again then.

Wrong input is named, not ignored:

- **Unknown arguments are refused.** Every tool refuses a call with an argument it does not have and changes nothing: *Unknown argument 'case_id' (did you mean 'case_ids'?) for accept_agreeing_texts; nothing was done. Valid arguments: project, case_ids, confirm, preview_token.* Each input schema says so (`additionalProperties: false`). Before, a misspelt argument was dropped and the tool ran on its default, which for `accept_agreeing_texts` is the whole project.
- **Every answer of a tool with `confirm` starts with `selection`**, in the dry run and when applied: what the tool acted on, as it understood the call. For example `2 texts of project 'ward-7'`, `all texts of project 'ward-7'` (no `case_ids` given), `all cases of project 'ward-7', language 'de'`, or `project 'ward-7', case_id 'c-12', language 'en'` for a tool that acts on one text. Compare it with what was meant before confirming.
- **Texts the project does not have are listed.** `reopen_texts`, `withdraw_open_tasks`, `start_rounds`, `pause_texts`, `release_texts`, `change_final_results` and `change_annotation_modes` return `unknown_texts` (case ID and language as given) and `unknown_text_count`, in the dry run and in the applied answer: a text that does not exist, or is spelt with another letter case or language. Nothing happens to them; before, such a text vanished (`change_count: 0` and no skipped text). The routes report them as `unknown_rows`; against a server older than this change the entry is missing rather than empty. `accept_agreeing_texts` names unknown `case_ids` in `unknown_case_ids`, as before.

- **New round of a task** (`start_new_round`): `carry_forward` lets the person continue from one of their submissions (the dry run lists them), `clean_restart` abandons the current round with its draft and starts it again from the beginning (needs a reason). A submitted annotation gets no new round while a consolidation of its text is open (`CONSOLIDATION_OPEN`): the dry run says so (`blocked`) and confirm changes nothing. Have the consolidation finished or withdraw its task first, as the bulk tool `start_rounds` skips such texts.
- **Annotation mode of a text with work** (`change_annotation_mode`): the preview names every submission that is discarded and every task that is withdrawn; `restore_annotation_mode` (with the `change_id` from `list_mode_changes`) brings them back while no new work started. `change_annotation_modes` does the same for many texts after a dry run that names the people per text and the texts it skips; every listed text changes or none, and each text is restored on its own.
- **Final result of one text** (`set_final_result`): choose any eligible submission, also when it differs from the others, or change an existing final result; naming the current final result confirms it after a change and acknowledges the causes the dry run lists. `accept_agreeing_texts` remains the bulk tool for full agreement: the server picks the texts in one request, and the confirm call passes the dry run's `preview_token`, so exactly the texts it listed become final (or none, with a fresh dry run, when something changed). Its dry run names every text it leaves out with a reason, and the case IDs the project does not have. `set_final_result` and `withdraw_final_result` show the final result's revision in the dry run; pass it as `expected_revision` with `confirm` (required for withdrawing), so a final result that someone changed in between is refused. `change_final_results` changes the final result of many texts that already have one to their newest submission (for example after a second round or a consolidation; an annotation only when it is the text's only submission or agrees in full with the others, otherwise the text is skipped with reason `differ`): the dry run lists each text with the result it gets and every skipped text with the reason, and the confirm call passes the dry run's `preview_token`, which also covers the final result each text has, so all listed texts change or none. Its confirmed answer carries `undo.id` for `undo_change_final_results` (next item); `set_final_result` changes one text back. `withdraw_final_result` takes a final result back with a reason; the text then needs a final result again and its annotation mode can change.
- **Undo a bulk change of final results** (`undo_change_final_results`): the confirmed answer of `change_final_results` and of `accept_single_submissions` carries `undo.id`, and so does the confirmed answer of `set_final_result` when it replaced another final result (one text; a first choice or a confirmation has none). The dry run lists the final result each text would get back (or `submission_id: null` when `accept_single_submissions` is undone and the text returns to having no final result) and the texts in the way, with the reason; with `confirm` every text is restored or none. It works once, for the lead who made the change, within 60 minutes, while nothing the final results rest on changed (final result, versions, plan, tasks, submissions). Final exports made in between do not block and stay as they are (`exports_since`).
- **Undo a bulk reopen or withdrawal** (`undo_reopen_or_withdraw`): the confirmed answer of `reopen_texts` and of `withdraw_open_tasks` carries `undo` (`id`, `expires_at`). The dry run lists the tasks that would come back (reopened tasks are submitted again, withdrawn tasks return to their people with their drafts) and, in `blocked`, what is in the way (`blocked_texts` names each text and what changed on it); with `confirm` every task comes back or none. It works once, for the lead who applied the action, within 60 minutes, while nothing changed on the texts since (a task, draft, round, final result, plan row or version). There is no `undo` when the action reopened a translation review or changed nothing.
- **What has no undo**: `start_rounds` (a new round replaces the submission; no tool takes it back), `change_annotation_modes` as a whole (`restore_annotation_mode` brings back one text at a time, while no new work started on it) and `accept_agreeing_texts` (`set_final_result` or `withdraw_final_result` change one text).
- **Translations**: `request_translation_correction` asks a translation reviewer for a new review (a correction or a second opinion) of an accepted version, however it was accepted; `start_lead_correction` gives the correction of a rejected, queried or accepted version to the token's owner as lead (the review itself is done in the browser; the correction of an accepted version becomes a new version that is reviewed again, its annotation work stays on the accepted version for the text-change tools); `accept_translation_version` accepts exactly one version as reviewed outside Ontotator with a reason (its dry run says whether the version is acceptable and returns the `text_sha256` that the confirm sends back as `expected_text_sha256`); `decide_translation_query` closes a translation review that was submitted as a **Query**, as the web interface does under **Resolve…**: with `decision: reviewer_text` the text the reviewer proposed becomes the next version, accepted (`replacements` change it before it is saved: each `old` passage must occur exactly once in the reviewer's text, and one that does not fit is named and nothing is done); with `decision: unchanged` the version is accepted as it is, which needs an `answer`. The `answer` is what the reviewer reads at their submitted task. Both are recorded as the lead's decision on the query, not as "reviewed outside Ontotator". Its dry run says whether the query can be decided (reasons `already_decided`, `not_a_query`, `review_open`, `not_newest`, `discarded`, `unchanged`, each with a `hint` that names the next step), the review, the work that stays on the current version and what the text changes (see [Content tools](#content-tools-opt-in) for the diff), and returns a `preview_token`. Confirm with that token and the same arguments: when the text, the review or an argument differs from the dry run, nothing is changed and the answer is a new dry run. Which tool when: a queried translation → `decide_translation_query`; a text made or reviewed outside Ontotator → `upload_translation_version`, then `accept_translation_version`; a rejected translation → `start_lead_correction` or `request_translation_correction`; typos → `editorial_correction`; `upload_translation_version` brings in a text made elsewhere (a new machine translation, a human translation, a correction by hand) as the next version of one translation: always a correction of the newest version, ready for review with Review on, never accepted by the upload (accept it with `accept_translation_version` or assign a review). It takes the newest version's `document_id`, the `text` and `method` (`machine_translation` needs `provider`; `model`, `made_on`, `made_by` and `note` are optional; `note` is shown on the lead's row of the text and to a translation reviewer of that version, under **Translation details**). In place of `text`, `from_review_id` starts from the text a submitted translation review of that version proposed (the `id` from `list_translation_reviews` with the `document_id`), and `replacements` change it, so a text is not retyped: each `old` passage must occur exactly once in the review's text, passages must not overlap, and a replacement that does not fit is named with its number and nothing is done. Reading the review needs the token scope `read` as well; the confirm call takes the same arguments. Its dry run says whether a version can follow (`not_newest`, `discarded`, `review_open`, `unchanged`), the number it gets, what the text changes against the current version (counts; the `diff` only with the content opt-in), the annotation work that stays on the current version and the `text_sha256` that the confirm sends back as `expected_previous_sha256`; `editorial_correction` fixes spacing, typos or grammar in the newest version of a translation without a translation review: it takes `replacements` (each `old` passage must occur exactly once in the text, passages must not overlap) and a `reason`, and the corrected text becomes the next version with the status of the version it corrects, so an accepted text stays accepted and a rejected or queried one stays so. A review assigned afterwards (`assign_texts`, `request_translation_correction`) is a review of the corrected version; the version it corrects takes no further review, so `reopen_task` of a review of it is refused with `VARIANT_REVIEW_STALE/typos_fixed`, whose details name the corrected version. Its dry run returns the diff, how many characters change, `number_changes` (the numbers the fixes change, as a notice to check; nothing is refused for it), the refusal reason if there is one (`not_newest`, `discarded`, `review_open`, `unchanged`) and what follows (`tasks_following`: unopened annotation tasks that move to the new version, a task from tool proposals only when no proposal needs a check (`proposals.needs_check` is 0), a few seconds after the confirm once its proposals are on the new version; `tasks_staying`: each task not submitted that stays, with its `assignment_id` and reason `opened`, `paused`, `from_proposals_needs_check`, `from_proposals_none_carried` or, before a text is given, `from_proposals`, and a `next_step` that names `move_task_to_version` for them; the annotation work, consolidations and final result that stay; `findings` and `proposals` that are carried or need a check), plus the `text_sha256` that the confirm sends back as `expected_text_sha256`. The dry run returns the changed passages, not the text; `discard_translation` discards a version. `assign_texts` with `task: review_accepted_translation` asks for a new review of a version a lead or an import override accepted; a version accepted only by a translation review (no lead or override acceptance on record) is refused with reason `accepted_by_review` and a hint naming `request_translation_correction`.
- **Order of a person's tasks**: **My tasks** lists a person's tasks by status, then in the order of assignment, and the editor opens the next task in that order. `assign_texts` creates the tasks in the order of its rows, `distribute_texts` in the order of `case_ids` (without `case_ids`: by case ID; with `mode: split` each person gets a block of consecutive cases). Give the rows or cases in the order the person should work in; new tasks come after the tasks the person already has.
- **Work plan**: `update_work_plan` and `distribute_texts` select every case when given no IDs, at most 2000 (the API's selection limit); a larger project needs `case_ids` in parts. The `result.undo` of an applied `update_work_plan` is what `undo_work_plan` takes to restore the earlier plan exactly. `annotation_target_preview` counts and names the texts that already have more annotators than a lower `annotations_per_text` would give. `set_annotations_per_text` gives one text its own value (target and limit, every version of the text), for example 4 annotators for a method comparison in a project with 1; `null` returns it to the project value. Texts with their own value keep it when the project value changes; `annotation_target_preview` leaves them out. Assign afterwards with `assign_texts`.
- **Text changes** (a new version of a text that has work): `move_task_to_version` moves open work to the new version with the findings that can be placed, `handle_text_change` lets the person finish on the old version (`finish_then_carry`) or withdraws the task (`withdrawn`, draft kept), and `carry_submission` carries a submitted annotation to the new version. Each dry run counts the findings that can be placed and those in changed passages. A submission is carried to a version once: when a decision exists, the dry run of `carry_submission` returns `already_resolved` with the earlier decision and its task instead of a preview. After the carried task was withdrawn or removed without a submission, the submission can be carried again; `dismiss` stays final. `list_texts` shows the versions.
- **Problem reports** (`act_on_problem_report`, report IDs from `list_problem_reports`): `resume` releases paused tasks, `extend_hold` pauses more tasks (from the dry run's pause candidates), `restart` releases the reporter's task and starts it again empty, `resolve` closes the report and `reopen` opens a closed one. Withdrawing a report is its reporter's own step in the browser.
- **Questions to the lead** (#553, #597): `ask_lead` asks the lead about one of the token owner's own tasks, with an optional passage (`quote`) and, in a translation review, a wording for it (`proposed_text`); `pause` pauses the task until the answer (off by default). `list_questions` lists them (`state` `open` by default; a lead sees all, anyone else their own), and `answer_question` answers one as the lead; with `take_proposed_text` the wording replaces the passage in the reviewer's open draft in the same step, confirmed with the dry run's `preview_token`. A translation review is no longer submitted as a query (the API refuses it with `REVIEW_DECISION_RETIRED`); a review submitted as one before is still decided with `decide_translation_query`. A token asks only: a text problem report stays a browser step.

Writes with a token are audited with the token (`details.api_token`), as in the browser.

### Setup codes

`create_users` and `issue_setup_codes` return one-time codes with which a person sets a password on the login page. The codes are credentials. With `codes_path` they are written to a CSV file (`username`, `display_name`, `email`, `code`, `expires_at`) inside `ONTOTATOR_MCP_FILES_DIR`, readable by you only, and the result names only who got one (a cell that starts with `=`, `+`, `-`, `@`, a tab, a carriage return or an apostrophe gets a leading apostrophe, so that a spreadsheet does not run a display name such as `=HYPERLINK(...)` as a formula; remove it before a mail merge if it matters); without it the codes are part of the tool result, and so of the conversation with the model. `create_users` skips usernames the server already has, so a repeated call adds only the missing people; it never replaces an existing codes file, so name a new file for each call. `issue_setup_codes` replaces one only with `overwrite`. `issue_setup_codes` renews only codes of people who never set a password, unless `include_active_accounts` (which ends the person's sessions and revokes their API tokens, and needs `codes_path`: a reset code of an active account is never returned to the model).

### Project archives

`export_project_archive` and `download_project_archive` (system token with `admin`) write one complete project, with the e-mail addresses of its people, as a ZIP for another server. The server keeps an exported archive for **24 hours** after its job finished (`expires_at` in the job result) and then deletes it; a download after that answers 410 and the job result records `file_deleted_at`, so download it within the day or export again.

There is no import tool, on purpose: an import writes historical rows, audit entries included, and links people by e-mail address, so a stolen token could plant work or audit history. The import route refuses every token. A scripted move imports on the target server's host with the command line (`--rename-pseudonyms` when a pseudonym is taken there), or a system administrator uses the Projects page:

```bash
stage_file ./ward-7-archive.zip /tmp/ward-7-archive.zip   # see the operations guide
docker compose exec ontotator_app ontotator admin projects import-archive /tmp/ward-7-archive.zip
```

[Move a project to another server](../docs/operations.md#move-a-project-to-another-server) describes `stage_file`, the checks of the import and how people are matched.

### Resources

| URI | Content | Scope |
| --- | --- | --- |
| `ontotator://projects/{project}/settings` | The project's settings, task profile and pins (JSON). | read |
| `ontotator://projects/{project}/guideline` | The text of the current annotation guideline. | read |
| `ontotator://jobs/{job_id}/readme` | `README.txt` of a finished final export, which explains every file and column. | export |

### Errors

A refusal of the API becomes a tool error with the HTTP status, the API's code and text, and what to do. The common codes:

| Code | Meaning |
| --- | --- |
| `TOKEN_INVALID` | The token is unknown, expired or revoked. |
| `TOKEN_SCOPE_MISSING` | The token lacks the scope the route needs; the message names it. |
| `TOKEN_NOT_ALLOWED` | A browser-only route, or a project token outside its project. |
| `NOT_ALLOWED`, `ADMIN_REQUIRED` | The token's owner lacks the role. |
| `PROJECT_BUSY` | The project is busy and nothing changed; try again. |
| `REVISION_CONFLICT` | Someone changed the same thing meanwhile; read again and repeat. |
| `GUIDELINE_VERSION_CONFLICT` | Another guideline version was published or withdrawn meanwhile. With `expected_version_missing` the request named no latest version: an `ontotator-mcp` older than the server; restart it after an upgrade. |
| `GUIDELINE_NOTE_INVALID` | `change_note` or `reason` is not one line of at most 280 characters. |
| `QUERY_DECISION_NOT_AVAILABLE` | The query on this version cannot be decided; the reason (`already_decided`, `not_a_query`, `review_open`, `not_newest`, `discarded`, `unchanged`, `answer_required`) comes with a sentence that names the next step. |
| `QUESTION_ANSWER_NOT_AVAILABLE` | The question cannot be answered this way; with `quote_not_found` or `no_open_review` the wording cannot be taken, so answer without `take_proposed_text`. |
| `VARIANT_REVIEW_STALE` | The text version or its review is not the one the dry run showed; run the dry run again. |

Other refusals an agent meets also end with the next step, for example `ASSIGNEE_ROLE_MISSING` (add the role with `set_member_roles`), `BULK_UNDO_STALE` with its reason (`not_found`, `expired`, `already_undone`), `VERSION_UPLOAD_NOT_AVAILABLE` with its reason (`not_newest`, `discarded`, `review_open`, `unchanged`), and `NOT_A_TRANSLATION`. A code is said once. `assign_texts` does not fail for a row it cannot assign: the row is in `refused` with its code and a `hint`, and `warning` at the top counts such rows.

Dry runs and their tokens:

- A `preview_token` that is cut or mistyped is refused before anything is sent (*not one a dry run returned*). A well-formed token that the server does not accept returns a fresh dry run (`stale`); its note says that tasks or texts changed, or that the token is not the one of the last dry run with the same arguments.
- The `preview_token` of `reopen_texts`, `withdraw_open_tasks` and `start_rounds` also stands for the reason: a confirm with another reason than the dry run's is refused.
- `start_rounds` with `clean_restart` needs its reason in the dry run already, and `upload_translation_version` its `provider` for a machine translation.
- Why a task is kept or a text skipped is said with the tool or argument to use (`include_started=true`, `withdraw_final_result`, `update_work_plan`), not with a button of the web interface.

## Worked example: a Phentrieve proposals project

This example sets up an HPO annotation project in which annotators check the HPO terms that [Phentrieve](https://github.com/phentrieve/phentrieve) proposed for a set of clinical texts. It assumes an Ontotator instance at `https://ontotator.example.org`, an Ontospan bundle `phentrieve-bundle.zip` holding the texts and Phentrieve's proposals (written with the Ontospan tools), and an HPO release `hp.json` with its German translation `hp-de.babelon.tsv`, all in `~/ontotator` with `ONTOTATOR_MCP_FILES_DIR=~/ontotator`. The prompts are what you type into the client; the tools it calls are named after each.

1. **Ontology and project** (system token with `read` and `admin`).
   *"Upload ~/ontotator/hpo/hp.json and ~/ontotator/hpo/hp-de.babelon.tsv to Ontotator, then create the project `phentrieve-pilot` named 'Phentrieve pilot' with the HPO template, languages en and de, pinned to the HP release you just uploaded."*
   `upload_ontology_files`, `list_project_templates`, `create_project`. You become the project's lead. Upload translations before anyone works in the project: its first term search freezes the translations it uses.
2. **Switch to a project token.** In Settings › People › **Project API tokens**, create a token for `phentrieve-pilot` with `read`, `import`, `export` and `project-admin`, and restart the client with it.
3. **Settings, guideline and people.**
   *"Set two annotators per text, publish ~/ontotator/pilot/guideline.md as the guideline, and give alice and bob the annotator role and carla the consolidator role."*
   `update_project_settings` (`{"annotations_per_text": 2}`), `publish_guideline`, `set_member_roles` (consolidator is the role `adjudicator`; `set_member_roles` and `create_users` take `consolidator` for it).
4. **Import the proposals.**
   *"Check ~/ontotator/pilot/phentrieve-bundle.zip as an Ontospan bundle and show me the result."* `upload_texts` stages and checks the bundle: cases, texts, proposals, problems and the planned work. *"Import it."* `commit_upload` imports exactly what was checked.
5. **Work plan and assignments.**
   *"Annotate the English texts from the proposals and give every text to alice and bob. Show me the dry run first."*
   `update_work_plan` (`annotation_mode: proposals`) and `distribute_texts` (`mode: each`), each first without and then with `confirm`.
6. **Annotation** happens in the browser: alice and bob confirm, change or reject each proposal.
7. **Status.** *"How far is phentrieve-pilot, and where do alice and bob disagree?"* `project_overview`, `get_progress`, `list_texts`; `agreement_summary` once texts have a final result (it gives the agreement the final export will hold, per pair of annotators and per text).
8. **Results.** *"Accept every text where both agree; show me the list first. Start a consolidation by carla for the others."* `accept_agreeing_texts` (dry run, then `confirm`) and `start_consolidation` per text. Carla consolidates in the browser, and the lead accepts the consolidations on the Documents page.
9. **Export.** *"Check the final export, then export it and save it to ~/ontotator/pilot/final.zip."* `final_export_check`, `start_export` (`kind: final`; warnings and texts without a result must be acknowledged), `download_export`. The archive holds `index.csv`, the selected results as Ontospan bundles and the tables `findings.csv`, `agreement.csv` (agreement of every two annotators per text), `agreement-summary.csv` and `proposals.csv` (how each tool's proposals fared). Its README is the resource `ontotator://jobs/{job_id}/readme`. The same accepted results as GA4GH Phenopackets (derived, lossy) are `kind: phenopackets`. The edit log (`kind: edit_log`), the working time (`kind: work_time`) and the translation reviews (`kind: translation_reviews`) export the same way.

## Case studies

[API and MCP case studies](../docs/operations/api-mcp-case-studies.md) follow a lab from a new project through a cohort of annotators, changes while the project runs, an ontology upgrade, nightly exports and token rotation, with the route, scope and tool of each step and the gaps that remain.

## Not reachable with a token

Routes a token may not call (`session` in the contract), so no tool can offer them:

- Annotation, review and translation review work: the draft and the decision of a translation review (`PUT .../draft`, `POST .../submit`) are a person's own work, as an annotation is. Starting a lead correction, moving work to a new text version and handling a text change take `project-admin` (#345).
- Marking a guideline version as read, a problem report as seen, and a visit of the Documents page.
- Creating, listing and revoking tokens: a person does that in the web interface or with `ontotator admin tokens` on the server. A token reads only its own record.
- Undo, redo and reset in the editor.
- Importing a project archive: use `ontotator admin projects import-archive` on the host or the Projects page (see [Project archives](#project-archives)).

Limits of the token kinds:

- A project token reaches only routes with its project in the path, plus the job routes, its own record, the server's version, its user, and the routes that name a task, round, problem report or translation review of its project by id (reassigning, withdrawing, removing and reopening a task among them; an id of another project answers 404 as if unknown). So `list_projects`, `list_ontologies` and `list_project_templates` need a personal or system token; `whoami` reports a project token's project instead of its user.
- Creating a project needs the `admin` scope, so a system token: a lead cannot create a project with a token.
- `get_problem_report` and the rounds in `get_text_detail` use routes addressed by a report or task ID, which a project token cannot reach yet; use a personal token for them.

Left to the web interface on purpose, although a token could call the route: anonymising an account (irreversible; the web interface asks for the typed username), and `status_overrides` of an upload's commit (`POST .../uploads/{id}/commit`), which the web interface does not use either: `accept_external_review` of `commit_upload` accepts translations reviewed outside Ontotator instead.

## Development

```bash
cd mcp
uv sync --locked
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
```

The unit tests answer every route with a fake API whose bodies follow the committed contract (`../contracts/openapi.json`), and check that each tool names exactly the scopes (`x-ontotator-scope`) of the routes it calls. The integration test starts the real application in the main project's environment against a throwaway PostgreSQL server and runs a project through setup, import, status and exports:

```bash
ONTOTATOR_TEST_PG_URL=postgresql+psycopg://postgres@127.0.0.1:5432/postgres uv run pytest -m integration
```

It is skipped without `ONTOTATOR_TEST_PG_URL`. It creates and drops only its own databases.
