# API and MCP case studies

These case studies follow a lab through the life of its annotation projects, using only the HTTP API with [API tokens](../operations.md#api-tokens) and the [MCP server](../../mcp/README.md). Each step names the API route, the token scope the route needs (`x-ontotator-scope` in `contracts/openapi.json`, enforced by `src/ontotator/api/token_scopes.py`) and the MCP tool that calls it. They were written against the code, not against earlier documentation, to find what a script or an assistant cannot do yet.

Status in the tables:

- **covered**: the route and the MCP tool are on `main` already, including the API tokens (#323), the MCP server (#324), the project archive (#325), the Phenopacket export (#322), the blind consolidation (#326) and undo in the editor (#327).
- **added in this PR**: added with these case studies (route, scope rule, MCP tool or tool argument).
- **remaining gap**: still missing; the last section says why each one was left.

A token can only do what both its scopes and its owner's roles allow, so the scope is necessary but never sufficient. Paths below are relative to `/api/v1`; `P` stands for `/projects/{key}`.

## The lab

The renal genetics group of a university hospital runs Ontotator on its own server. Dr. Weber is a system administrator; Dr. Lang leads the projects. Texts are clinical letters in German and English. Proposals come from Phentrieve, which a pipeline in the group's CI runs every night. The group uses:

| Token | Kind | Scopes | Used by |
| --- | --- | --- | --- |
| `weber-admin` | system | `read`, `admin` | Dr. Weber's MCP client, for accounts, ontologies and new projects |
| `lang-mcp` | project (`nephro-2027`) | `read`, `import`, `export`, `project-admin` | Dr. Lang's MCP client for the daily work in one project |
| `ci-import` | project (`nephro-2027`) | `import` | The nightly proposal import |
| `ci-export` | project (`nephro-2027`) | `read`, `export` | The nightly export to the research data warehouse |

## 1. A new project from scratch

Dr. Weber sets up `nephro-2027`: HPO with German translations, a guideline, five people and the first 200 letters with Phentrieve proposals.

| Step | Route | Scope | MCP tool | Status |
| --- | --- | --- | --- | --- |
| Check the token and its expiry | `GET /me/token`, `GET /auth/me`, `GET /about` | any but `admin` alone, project tokens included (#351) | `whoami` | added in this PR (token record and expiry warning) |
| Upload the HPO release and the Babelon translation | `POST /admin/ontologies/upload-results` | `admin` | `upload_ontology_files` | covered |
| See the releases and their SHA-256 | `GET /ontologies` | `read` | `list_ontologies` | covered |
| Choose a template | `GET /projects/templates` | `read` | `list_project_templates` | covered |
| Create the project with pins | `POST /projects/` | `admin` | `create_project` | covered (system token only, as in the web interface) |
| Settings: two annotators per text, consolidator not an annotator, working time | `PATCH P/settings` | `project-admin` | `update_project_settings` | covered |
| Task profile from a file | `PUT P/profile` | `project-admin` | `set_task_profile` | covered |
| Publish the guideline, or a further version of it | `GET P/guidelines`, `POST P/guidelines` (with `expected_latest_version`) | `read`, `project-admin` | `publish_guideline` | covered |
| Withdraw a guideline published by mistake | `GET P/guidelines`, `POST P/guidelines/{version}/withdraw` | `read`, `project-admin` | `withdraw_guideline` | added in this PR |
| Accounts for five people, with setup codes | `GET /admin/users/`, `POST /admin/users/` | `admin` | `create_users` | added in this PR |
| Hand the setup codes over | none: the server sends no mail | | `create_users` with `codes_path` writes a private CSV | remaining gap (by design) |
| Add an existing colleague | `GET P/member-candidates`, `PUT P/members/{username}` | `project-admin`; `read`, `project-admin` | `find_people`, `set_member_roles` | added in this PR (`find_people`) / covered |
| Stage and check the letters with proposals | `POST P/uploads`, `GET /jobs/{id}`, `GET P/uploads/{id}` | `import` | `upload_texts`, `get_upload` | covered |
| Import exactly the checked upload | `POST P/uploads/{id}/commit` | `import` | `commit_upload` | covered |
| Work plan: annotate German texts from proposals | `POST P/work-plans/bulk/preview`, `PUT P/work-plans/bulk` | `read`, `project-admin` | `update_work_plan` | covered |
| Give every text to two annotators | `GET P/document-rows/case-ids`, `POST P/assignments/batch/preview`, `POST P/assignments/batch` | `read`, `project-admin` | `distribute_texts` | covered |
| Create a project token for daily work | `POST P/tokens` | session only | none | remaining gap (by design) |

Verdict: **sufficient**. Before this work, accounts and setup codes needed the web interface, which broke the flow for an administrator working in an MCP client. Handing the codes to people stays outside Ontotator.

## 2. A cohort of 30 annotators for the winter term

Thirty medical students join `nephro-2027` for three months. Dr. Weber gets a spreadsheet of names and e-mail addresses.

| Step | Route | Scope | MCP tool | Status |
| --- | --- | --- | --- | --- |
| Create 30 accounts with languages and the annotator role in the project | `GET /admin/users/`, `POST /admin/users/` (with `projects`) | `admin` | `create_users` with `project` | added in this PR |
| Repeat the call after a network error without duplicates | (tool reads the user list first) | `admin` | `create_users` skips existing usernames | added in this PR |
| One bad row does not stop the others | | | `create_users` reports `refused` per person | added in this PR |
| Keep the 30 codes out of the conversation | | | `codes_path`: CSV, mode 0600, inside `ONTOTATOR_MCP_FILES_DIR` | added in this PR |
| Renew setup codes that lapsed (after 7 days by default) | `POST /admin/users/{username}/reset-code` | `admin` | `issue_setup_codes` (only for people who never set a password, unless asked) | added in this PR |
| Who has not activated the account yet | `GET /admin/users/` (`setup_pending`, `last_login_at`) | `admin` | `list_users` | covered |
| Give existing accounts a role in the project | `PUT P/members/{username}` | `project-admin` | `set_member_roles`, one call per person | covered (no bulk route; remaining gap: minor) |
| Share the 200 letters among the 30 | `POST P/assignments/batch` (`mode: split`) | `read`, `project-admin` | `distribute_texts` (at most 50 people per call) | covered |

Verdict: **sufficient after this work**. Remaining: no bulk membership route for accounts that already exist (one call per person), and `GET /admin/users/` has no paging, which matters only for installations with thousands of accounts.

## 3. A running project: new letters, a leaving annotator, a new consolidator

In week six, 80 new letters arrive, one student leaves for a clinical rotation, and Dr. Lang adds a second consolidator and requires that consolidators did not annotate the text.

| Step | Route | Scope | MCP tool | Status |
| --- | --- | --- | --- | --- |
| Nightly import of new letters (project token `ci-import`) | `POST P/uploads`, `POST P/uploads/{id}/commit`, `GET /jobs/{id}` | `import` | `upload_texts`, `commit_upload` | covered |
| A letter that changed: new version of an existing text | `POST P/uploads` (collisions in the check), `POST P/text-changes/preview` | `import` (the preview also `project-admin`) | `upload_texts` shows `collisions` | covered |
| Distribute the new texts only | `POST P/assignments/batch` with `case_ids` | `read`, `project-admin` | `distribute_texts` with `case_ids` | covered |
| List the leaving person's tasks | `GET P/assignments?username=` | `read` | `list_assignments` | added in this PR |
| Hand the open tasks to two others in turn, dry run first | `GET P/assignments`, `POST /assignments/{id}/reassign` | `read`, `project-admin` | `hand_over_open_tasks` | added in this PR |
| Same with a project token | `POST /assignments/{id}/reassign` | `project-admin` (project token now allowed; another project's task gets `ASSIGNMENT_NOT_FOUND`, #351) | `reassign_task` | added in this PR (route rule and tool) |
| Withdraw, remove or reopen a single task | `POST /assignments/{id}/revoke`, `/remove`, `/reopen` | `project-admin` | `withdraw_task`, `remove_task`, `reopen_task` | added in this PR |
| Reopen or withdraw the tasks of many texts, with a preview | `POST P/bulk-task-actions/reopen`, `/withdraw` | `project-admin` | `reopen_texts`, `withdraw_open_tasks` (the confirmed answer carries `undo`) | covered (#336) |
| Undo that reopen or withdrawal: every task comes back, or none | `POST P/bulk-task-actions/undo` (`undo_id` of the apply; `preview: true` lists the tasks and what blocks the undo, with each text in the way in `blocked_texts`) | `project-admin` | `undo_reopen_or_withdraw` (dry run, then `confirm`) | covered; until 0.10.2 the route had no tool and the tools dropped `undo` |
| Start a new round for the submitted annotations of many texts (continue or restart), with a preview | `POST P/bulk-task-actions/start-round` | `project-admin` | `start_rounds` | covered (#336) |
| Pause the work on many texts and release it again, with a preview; open tasks stay with their people, read-only, also tasks assigned later; submitted work and final results untouched | `POST P/text-pauses/pause`, `/release` | `project-admin` | `pause_texts`, `release_texts` | covered (#464) |
| Deactivate the account afterwards (sessions end, tokens revoked) | `PATCH /admin/users/{username}` | `admin` | `update_user` | added in this PR |
| Add a consolidator | `PUT P/members/{username}` (`adjudicator`) | `read`, `project-admin` | `set_member_roles` | covered |
| Consolidators must not have annotated the text | `PATCH P/settings` (`adjudicator_not_annotator`) | `project-admin` | `update_project_settings` | covered |
| Hide the annotators' names during consolidation | `PATCH P/settings` (`blind_consolidation`) | `project-admin` | `update_project_settings` | covered (#326) |
| Three annotators per text from now on | `PATCH P/settings` (`annotations_per_text`) | `project-admin` | `update_project_settings` | covered |
| Four annotators on one text in a project with one | `PUT P/texts/{case}/{language}/annotations-per-text` (`value`, `null` for the project value), then `POST P/assignments` | `project-admin` | `set_annotations_per_text`, then `assign_texts` | covered (#422) |
| Start a consolidation by the new consolidator | `GET P/document-rows/.../final-panel`, `POST P/consolidations` | `read`, `project-admin` | `start_consolidation` | covered |
| A translation reviewer for the English versions | `POST /admin/users/` (`qualification`), `POST P/assignments` (`task: translation_review`) | `admin`; `project-admin` | `create_users`, `assign_texts` | added in this PR / covered |
| Switch texts that already have work from proposals to scratch | `POST P/annotation-mode-changes/preview`, `POST P/annotation-mode-changes` | `project-admin` | `change_annotation_mode` (preview names the discarded submissions; `confirm`) | covered (#346) |
| Switch many texts with work to another mode, with a preview that names the people | `POST P/annotation-mode-changes/bulk` (preview, then apply with its `preview_token` and a `reason`) | `project-admin` | `change_annotation_modes` | covered (#336) |
| Undo that mode change | `GET P/annotation-mode-changes`, `POST P/work-plans/bulk/preview`, `POST P/annotation-mode-changes/{id}/restore` | `read`, `project-admin` | `list_mode_changes`, `restore_annotation_mode` | covered (#346) |
| Undo a work plan change | `PUT P/work-plans/rows` (`undo`) | `project-admin` | `undo_work_plan` with the `undo` of `update_work_plan` | covered (#346) |
| A text gets a new version while it is being annotated | `POST P/text-changes/preview`, `POST /assignments/{id}/move-to-version`, `/text-change-resolution`, `POST P/submissions/{id}/carry` | `read`, `project-admin` (the preview also opens to `project-admin` now; project tokens reach the task routes, #345) | `move_task_to_version`, `handle_text_change`, `carry_submission` | covered (#345, #346) |
| Start a task's round again: carry forward or clean restart | `GET /assignments/{id}/rounds`, `/round-sources`, `POST /assignments/{id}/rounds` | `read`, `project-admin` | `start_new_round` | covered (#346) |
| Move a proposal task onto a newer proposal set (the text card says *Newer set available*) | `POST /assignments/{id}/rounds` (`kind: clean_restart`, `reason`); the row's `proposal_set` and `newer_proposal_set` in `GET P/document-rows` | `read`, `project-admin` | `start_new_round` (`clean_restart`) | covered (#337) |
| Problem reports filed by annotators | `GET P/problem-reports` | `read` | `list_problem_reports` | added in this PR (listing) |
| Pause more tasks, release, restart empty or resolve a report | `GET /problem-reports/{id}`, `/pause-candidates`, `POST /problem-reports/{id}/actions` | `read`, `project-admin` | `act_on_problem_report` | covered (#346) |
| A person asks the lead a question about their own task, with an optional passage and, in a translation review, a wording for it | `GET /assignments/{id}`, `POST /assignments/{id}/problem-reports` (`kind: question`; a token cannot file a text problem) | `read`, `project-admin` | `ask_lead` (dry run; the passage and the wording are not echoed without `ONTOTATOR_MCP_READ_CONTENT=1`) | covered (#597) |
| The questions to the lead, open or answered | `GET P/problem-reports?kind=question` | `read` | `list_questions` (a lead sees all, anyone else their own) | covered (#597) |
| The lead answers a question and, in a translation review, puts the asker's wording into their open draft | `GET /problem-reports/{id}`, `POST /problem-reports/{id}/actions` (`action: answer`, `take_proposed_text`) | `read`, `project-admin` | `answer_question` (dry run; with the wording, confirm with its `preview_token`) | covered (#597) |
| A translation reviewer or the lead corrects a rejected translation; discard a translation | `POST P/documents/{doc}/translation-correction-assignment`, `/lead-correction`, `POST P/variants/{doc}/discard` | `read`, `project-admin` (lead correction no longer session only, #345) | `request_translation_correction`, `start_lead_correction`, `discard_translation` | covered (#345, #346) |
| The lead decides a translation review submitted as a query (before questions replaced queries, #597): take the reviewer's text as the next version, or answer and accept the version as it is | `GET` and `POST P/documents/{doc}/query-decision` | `project-admin` | `decide_translation_query` (dry run counts the changes against the version; the changed passages and the reviewer's question only with `ONTOTATOR_MCP_READ_CONTENT=1`; confirm with the dry run's `preview_token`) | covered (#483, #485) |
| Upload a version of a translation made elsewhere without retyping it: start from a review's proposed text, with replacements | `GET P/documents/{doc}/translation-reviews`, `POST P/variants/{doc}/versions/preview`, `POST P/variants/{doc}/versions` | `project-admin`; `read` for the review | `upload_translation_version` (`from_review_id`, `replacements`; the dry run counts the changes, the diff only with `ONTOTATOR_MCP_READ_CONTENT=1`), then `accept_translation_version` | covered (#341, #485) |
| Show the dry run of a changing tool in an MCP client that asks before, or refuses, every changing tool | the dry-run routes of that tool (a GET, a `/preview` route or `preview: true`) | the scopes of that tool | `preview_change` (read only; refuses `confirm` and `preview_token` and sends no request that changes data), then the tool itself with `confirm` | covered (#485) |
| Choose or change the final result of one text | `GET P/document-rows/{case}/{language}/final-panel`, `PUT P/final-selections` | `read`, `project-admin` | `set_final_result` (dry run shows the revision; pass it as `expected_revision` to refuse a final that changed meanwhile) | covered (#346) |
| Change the final result of many texts to their newest submission, with a preview | `POST P/final-selections/bulk-change` (preview, then apply with its `preview_token`) | `project-admin` | `change_final_results` | covered (#336) |
| Undo that change: every text gets its earlier final result back, or none | `POST P/final-selections/bulk-change/undo` (`undo_id` of the apply; `preview: true` lists what is restored and what blocks it) | `project-admin` | `undo_change_final_results` (dry run, then `confirm`) | covered |
| Withdraw the final result of one text | `GET P/document-rows`, `POST P/final-selections/withdraw` | `read`, `project-admin` | `withdraw_final_result` (dry run shows the revision; confirm needs it as `expected_revision`; reason) | covered (#343) |

Verdict: **sufficient after this work**. Before it, the most common change of a running project, a person leaving, needed the web interface for every task, and a project token could not reassign at all because the task routes have no project in their path.

## 4. A new ontology release, other exports, the end of a project

HPO publishes a new release in month four. The data warehouse later also wants the edit log and the results as Phenopackets. At the end of the year the project closes and is moved to the institute's long-term server.

| Step | Route | Scope | MCP tool | Status |
| --- | --- | --- | --- | --- |
| Upload the new release and translation | `POST /admin/ontologies/upload-results` | `admin` | `upload_ontology_files` | covered |
| Which projects use which file; who froze translations | `GET /admin/ontologies/` | `admin` | `list_ontology_files` | covered |
| Dry run of the move: pins, draft terms rewritten or flagged, submitted work counted | `POST P/pins/preview` | `project-admin` | `set_ontology_pins` without `confirm` | covered |
| Apply exactly that dry run | `POST P/pins/apply` (with `report_sha256`) | `project-admin` | `set_ontology_pins` with `confirm` | covered |
| Later, when a newer translation file is uploaded: move the project to it | `POST P/translations/refresh` | `project-admin` | `refresh_translations` | covered. Not a step of the release move: applying the pins ends the project's frozen translations, its first term search then takes the newest files, and until that search the call answers 409 `TRANSLATIONS_NOT_FROZEN`. It applies to a project that froze its translations earlier |
| Choose another export: annotations, edit log, working time, translation reviews | `POST P/exports`, `POST P/exports/translation-reviews` | `export` | `start_export` (`kind`) | covered (a translation review export started with a token runs as the token's job) |
| The accepted results as GA4GH Phenopackets | `POST P/exports/final/preflight`, `POST P/exports/final` (`format: phenopacket`) | `export` | `start_export` (`kind: phenopackets`) | covered (#322); `request_id` added in this PR |
| Close the project: withdraw the open tasks | `POST /assignments/{id}/revoke` | `project-admin` | `withdraw_task`, `hand_over_open_tasks` | added in this PR |
| Close the project: take the roles away | `PUT P/members/{username}` | `read`, `project-admin` | `set_member_roles` with `revoke_assignments` | covered |
| Final export as the record of the project | `POST P/exports/final/preflight`, `POST P/exports/final` | `export` | `start_export` (`kind: final`) | covered |
| Archive the whole project as one file | `POST /admin/project-archives/export`, `GET /admin/project-archives/jobs/{id}`, `GET /admin/project-archives/jobs/{id}/download` | `admin` (system token only) | `export_project_archive`, `download_project_archive` | covered (#325) |
| Import the archive on the long-term server | `POST /admin/project-archives/import` | session only | none | covered by design (#325, #350): an import writes historical rows, audit entries included, and links people by e-mail, so it refuses every token; an administrator runs `ontotator admin projects import-archive` on the host or uses the Projects page |
| Mark the project closed or read-only, or delete it | none | | | remaining gap |

Verdict: **sufficient, one gap remains**. Ontology upgrades are fully covered with a dry run, Phenopackets are an export kind, and a system token archives a whole project into one file that an administrator imports on another server with `ontotator admin projects import-archive` or in the browser; the server keeps the exported file for 24 hours. There is still no project state such as closed or read-only; a project ends by withdrawing its work and its people, and by archiving it.

## 5. Monitoring and the nightly export to a data warehouse

The data warehouse loads the final results every night with `ci-export`, and Dr. Lang asks her MCP client every Monday how the project stands.

| Step | Route | Scope | MCP tool | Status |
| --- | --- | --- | --- | --- |
| Overview: settings, totals per stage, workload, open decisions, export warnings | `GET P/settings`, `GET P/progress`, `GET P/documents/summary`, `GET P/workflow-warnings` | `read` | `project_overview` | covered |
| Texts by language, stage, query, proposals or over the limit, page by page | `GET P/document-rows` (paged, filtered) | `read` | `list_texts` (`limit`, `offset`, `fields`) | covered |
| Progress per text and person | `GET P/progress` | `read` | `get_progress` | covered (not paged: one large answer for big projects) |
| Agreement over the project: summary (macro mean, pooled), per pair of annotators, per text | `GET P/agreement` (leads, like the final export: it names the annotators) | `read` | `agreement_summary` | covered: the figures of the final export's `agreement.csv` and `agreement-summary.csv` for the current final results, in one call |
| Agreement of one text before a result is chosen | `GET P/document-rows/{case}/{language}/final-panel` | `read` | `set_final_result` (dry run) | covered |
| Working time | `GET P/work-time` | `read` | `working_time_summary` | covered |
| Problem reports that would block or warn the export | `GET P/problem-reports` (paged) | `read` | `list_problem_reports` | added in this PR |
| One problem report with its events and holds | `GET /problem-reports/{id}` | `read` | `get_problem_report` | covered (personal token; project tokens with #351) |
| Guideline versions and who has read them | `GET P/guidelines` | `read` | `list_guidelines` | covered |
| Annotation mode changes, per text or for the whole project | `GET P/annotation-mode-changes` (`case_id` and `language` optional) | `read` | `list_mode_changes` | covered |
| One text's tasks, rounds, submissions and translation reviews | `GET P/assignments?document_id=`, `GET /assignments/{id}/rounds`, `GET P/documents/{doc}/submissions`, `GET P/documents/{doc}/translation-reviews` | `read` | `get_text_detail` | covered (rounds: personal token; project tokens with #351) |
| Every translation review of the project | `GET P/translation-reviews` | `read` | `list_translation_reviews` | covered (the proposed text and the rationale only with `ONTOTATOR_MCP_READ_CONTENT=1` and `include_text`, #442) |
| One text version's content and its submitted annotations, without a project-wide export | `GET P/documents/{doc}/variant`, `/text`, `/annotation-versions`, `/annotation-versions/{kind}/{id}`, `/submissions/{id}` | `read` | `get_text_version`, `list_annotation_versions`, `get_annotation_version`, `get_submission` | covered, opt-in (#442): the tools exist only with `ONTOTATOR_MCP_READ_CONTENT=1`; text only with `include_text` |
| A consolidator reads the inputs of their own consolidation task, also with annotator names hidden | `GET /api/v1/me/tasks`, `GET /api/v1/assignments/{id}`, `/assignments/{id}/rounds`, `/rounds/{round_id}/inputs` | `read` (personal token for the task list) | `list_my_tasks`, `get_consolidation_inputs` | covered (#471): the routes of the consolidation screen, with its opaque IDs and *Annotator A*; `get_consolidation_inputs` is opt-in like the other content tools |
| Spacing errors and invisible characters of one text version, or counted per text of the project | `GET P/documents/{doc}/typography-hints`, `GET P/typography-hints` (paged by `after`, at most 200 texts per page) | `read` | `list_typography_hints` | covered (#454): rule code and code-point offsets only; excerpts only with `ONTOTATOR_MCP_READ_CONTENT=1` and `include_text` |
| Accept texts whose annotations agree in full | `POST P/final-selections/accept-agreeing` (preview, then apply with its `preview_token`) | `project-admin` | `accept_agreeing_texts` | covered (#354; choosing among differing results stays in the web interface) |
| Check the final export | `GET P/workflow-warnings` | `read` | `final_export_check` | covered |
| Start the nightly export; a retry must not create a second one | `POST P/exports/final` (`request_id`) | `export` | `start_export` with `request_id` | added in this PR (the route already accepted it; the tool always sent a new one) |
| Wait, download, verify the SHA-256 | `GET /jobs/{id}`, `GET /jobs/{id}/download` | `export` | `get_job`, `download_export` | covered |
| Be told when something changed instead of polling | none | | | remaining gap |

Verdict: **sufficient for nightly batches**. Remaining: no change feed or webhook, and progress is not paged.

## 6. Token lifecycle

Tokens last at most 365 days. The CI tokens are project tokens with one or two scopes; they are rotated every 90 days and revoked at once if a CI log ever shows one.

| Step | Route | Scope | MCP tool | Status |
| --- | --- | --- | --- | --- |
| Create a project token for CI | `POST P/tokens` | session only | none (web interface, or `ontotator admin tokens create --project`) | covered by design: a token cannot mint tokens |
| CI checks how long its token lasts and alerts two weeks ahead | `GET /me/token` | `read`, `import`, `export` or `project-admin`; project tokens included | `whoami` (`expires_in_days`, `warning`) | added in this PR |
| A project token works only in its project | middleware, `PROJECT_RESOLVED` routes check the project themselves | | | covered; the task routes are added to that list in this PR, the round, problem report and translation review routes in #351 |
| Rotation: create the successor, install it, revoke the old one | `POST P/tokens`, `POST P/tokens/{id}/revoke` | session only | none | covered by design (no rotation in place) |
| Revoke a leaked token at once | `POST /admin/tokens/{id}/revoke` | session only | none (web interface or `ontotator admin tokens revoke`) | covered by design |
| A person leaves: all their tokens end | `PATCH /admin/users/{username}` (`active: false`) | `admin` | `update_user` | added in this PR (tool) |
| A lead loses the lead role: the project tokens they created end | `PUT P/members/{username}` | `read`, `project-admin` | `set_member_roles` | covered |
| What a token did | audit entries `api_token.use` with token id and name; the changes name the token (`GET P/audit`, filter `api_token_id`) | `read` (lead) | `project_audit`; `ontotator admin audit` on the server for the requests themselves | covered (#356) |
| A missing scope, a revoked token, a foreign project | `401 TOKEN_INVALID`, `403 TOKEN_SCOPE_MISSING`, `403 TOKEN_NOT_ALLOWED`, `404 PROJECT_NOT_FOUND` | | tool errors with a remedy | covered |

Verdict: **sufficient**. Creating and revoking tokens needs a person on purpose; what was missing was a way for a token to see its own expiry, which a project token could not see at all.

## 7. A CI pipeline with project tokens only

The group's CI never sees a personal or system token. `ci-import` stages and commits each night's bundle and polls its job; `ci-export` exports and downloads. In month five the pipeline also rebalances work: a nightly job hands the open tasks of people marked as absent in the lab calendar to the others.

| Step | Route | Scope | MCP tool | Status |
| --- | --- | --- | --- | --- |
| Import with `import` alone, poll the job | `POST P/uploads`, `POST P/uploads/{id}/commit`, `GET /jobs/{id}` | `import` | `upload_texts`, `commit_upload`, `get_job` | covered |
| Export with `export` alone | `POST P/exports/final/preflight`, `POST P/exports/final`, `GET /jobs/{id}/download` | `export` | `start_export`, `download_export` | covered |
| Translation review export with a token | `POST P/exports/translation-reviews` | `export` | `start_export` (`translation_reviews`) | covered |
| Rebalance the open tasks of an absent person | `GET P/assignments`, `POST /assignments/{id}/reassign` | `read`, `project-admin` | `hand_over_open_tasks` | added in this PR (project tokens could not reach the route) |
| The rebalancing job must not touch another project | `require_project_management` in `AssignmentService` | | | covered (tested) |

Verdict: **sufficient after this work**.

## Remaining gaps and why they stay

| Gap | Why it stays |
| --- | --- |
| Creating, listing and revoking tokens with a token | On purpose: a leaked token must not be able to mint successors. A person uses the web interface or `ontotator admin tokens`. |
| Rotation in place | Creating the successor first and then revoking keeps a pipeline working without a moment without a token; an in-place rotation would need the token-minting route above. |
| Annotation, review and translation review (its draft and decision, `PUT /translation-reviews/{id}/draft`, `POST /translation-reviews/{id}/submit`); undo, redo and reset in the editor (`/workspaces/{id}/history`) | Browser only on purpose: the work of people, not of scripts. Starting a lead correction, moving work to a new text version and handling a text change are the lead's steps and take `project-admin` (#345). |
| Importing a project archive | Session and command line only on purpose (#350): an import writes historical rows, audit entries included, and links people by e-mail address, so a stolen token could plant work or audit history. `ontotator admin projects import-archive` on the host does a scripted move. Exporting one is open to a system token. If a real need appears, a separate `archive-import` scope with a dry run. |
| Anonymising an account | Irreversible; the web interface asks for the typed username. |
| `status_overrides` of an upload commit | The web interface does not use it either; `accept_external_review` of `commit_upload` accepts translations reviewed outside Ontotator. |
| Sending setup codes by mail | The server has no mail delivery. `create_users` writes the codes to a private local file for a mail merge. |
| Bulk role changes for existing accounts | One `set_member_roles` call per person is enough for cohorts of tens. A bulk route would need its own dry run. |
| Project state closed or read-only; deleting a project | A new domain feature with its own rules for running tasks. The project archive (#325) keeps a finished project as one file, but the project stays open on the server. |
| Change feed or webhooks | A new delivery mechanism; nightly polling of `project_overview` and the paged `list_texts` is enough for batch pipelines. |
| Paging of `P/progress`, `P/assignments` and `/admin/users/` | The answers are complete lists; `list_assignments` filters and caps on the client. Paging changes the API's shape and the web interface that uses it. |
