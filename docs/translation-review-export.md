# Translation review export v1

The generic UTF-8 JSONL format is `ontotator-translation-review/v1`. Consumer-specific mappings belong in the consumer repository. The export contains one compact JSON object per immutable review, ordered by ascending numeric review ID, followed by LF. A history with no reviews exports zero bytes. No annotation submission is needed.

Request `POST /api/v1/projects/{key}/exports/translation-reviews`; the response is `{ "job_id": ... }`. Poll the existing job endpoint; success returns only `{ "sha256": "...", "reviews": 3 }`. Download the authenticated artifact from `/api/v1/jobs/{id}/download`. Current full-export permission is required at enqueue, worker execution and download, including for the requester. Downloads use `application/x-ndjson` and a server-generated `project-translation-reviews-YYYYMMDDTHHMMSSZ.jsonl` attachment name.

CLI: `ontotator admin export-translation-reviews PROJECT OUT.jsonl [--no-wait]`. Default execution waits, writes the exact artifact and refuses overwrite. `--no-wait` only queues a project-associated job and prints its ID; it creates no local output.

## Record fields

Every record has exactly these keys, in this serialization order. The four `guideline_*` keys were added later without a format change, so older consumers may ignore them:

| Key | Value |
| --- | --- |
| format | `ontotator-translation-review/v1` |
| review_id | Immutable numeric review ID |
| project | Project key |
| case_id | Reviewed variant's actual case ID |
| reviewed_variant | `document_id`, `language`, `version`, `origin`, `text_sha256`, `translation` |
| source_variant | `document_id`, `language`, `version`, `text_sha256` |
| reviewer | Recorded `pseudonym`, `qualification`, `languages` |
| decision | `accepted_unchanged`, `accepted_corrected`, `query` (old reviews only, see below), or `rejected` |
| clinical_change | Recorded boolean |
| categories | Recorded English category codes |
| rationale | Recorded text or explicit null |
| machine_text_sha256 | Exact reviewed baseline hash from the review record |
| proposed_text | Exact immutable proposed text |
| proposed_text_sha256 | SHA-256 of the exact UTF-8 proposed_text |
| created_variant | `document_id`, `version`, `text_sha256`, or explicit null |
| status_before | Recorded reviewed-variant status before this review |
| status_after | Recorded reviewed-variant status after this review |
| review_policy | Recorded review policy |
| reviewed_at | Record timestamp converted to UTC, seconds only: `YYYY-MM-DDTHH:MM:SSZ` |
| guideline_version | Upload number of the project guideline version the reviewer worked under, or explicit null when the project had no guideline then |
| guideline_ref | `urn:ontotator:{project}:guidelines:v{n}#sha256={hash of that version's text}`, or explicit null with `guideline_version` |
| guideline_withdrawn | Whether that guideline version is withdrawn at export time (not at review time); false without a version |
| guideline_label | The project's own version of that guideline (for example `3.1`), or explicit null |

All `document_id` values in this format are **external** document IDs. Internal storage IDs are not exported. Hashes are lowercase 64-digit hexadecimal SHA-256 strings. Reviewer metadata comes from the immutable review snapshot; later account/name/qualification/language edits do not rewrite it. No user ID, login name, display name, email, ORCID or session identifier is included in the reviewer object.

## Translation ancestry and correction context

`reviewed_variant` identity, language, version, origin and hash always describe the **exact reviewed variant**, including a reviewed correction. Its `translation` field is an **export-context projection**: the original translation-origin ancestor's provider/model/run/recipe/checks. This does not assert that the correction itself owns a translation run or that automatic checks were rerun on the correction.

For EN source → DE translation v1 → DE correction v2 → DE correction v3, a review of v2 exports v2's identity/hash, the DE v1 translation run/checks, and the original EN source as `source_variant`. It does not substitute v1's baseline hash, v2's immediate DE predecessor as the source language, or a later unrelated EN sibling. `machine_text_sha256` and proposed hashes remain those of that exact review record.

Corrections' **stored** and **T1** `translation` fields remain null. The inherited projection exists only in this review JSONL field. A genuinely absent run is null. A run has exactly `provider`, `model`, `run_id`, `recipe`, `checks`; each check has exactly `code`, `passed`, `detail`. Optional values use explicit null and checks retain their recorded order.

`created_variant` identifies only the correction created by that record, using its actual external ID/version/hash. It is explicit null for unchanged/query/rejected reviews. Later corrections or mutable current status never replace historical record values. Missing/corrupt lineage, mismatched baseline/proposed hash or invalid created-variant association refuses export rather than fabricating context.

## Old `query` reviews and questions to the lead

A review is no longer submitted as `query`. Since questions to the lead replaced it (issue 597), `POST /api/v1/translation-reviews/{id}/submit` refuses a draft that still holds `query` with 422 `REVIEW_DECISION_RETIRED` and records nothing. Reviews submitted as `query` before that stay stored as they were, and the export keeps them: such a record has `decision` `query`, `clinical_change` true, the reviewer's question in `rationale`, the text they proposed in `proposed_text`, `status_after` `reviewed` and `created_variant` null. Its format is unchanged, so `query` stays a valid value of `ontotator-translation-review/v1`, but a project that started after the change has none.

The lead's decision on an old query is not a review, so it is no record of this export. It shows in the texts: the decided version becomes `accepted`, or, when the lead takes the reviewer's text, the next version is a correction with status `accepted` (in the T1 export and the text versions). The decision itself, with the lead's answer and whether the text was taken, is in the project's audit trail (`translation.query_decided`) and in the project archive (table `translation_query_decisions`).

Questions to the lead are not in this export or any other export. A question is a problem report of kind `question`; it changes a text only when the lead takes the asker's proposed wording into their open review draft, and that wording then reaches this export as the `proposed_text` of the review the reviewer submits. The questions themselves, with their passage, proposed wording, answers and pauses, travel only in the project archive ([Move a project to another server](operations.md#move-a-project-to-another-server)).

## Reviewing generated texts against a structured profile

A translation review can also check a text that a model wrote from structured data, for example a referral letter generated from a blinded HPO profile (issue 712). The format, the review screen and this export stay the same: the profile is the source on the left, the generated text is the version under review on the right, and each review is one record of this export.

In the import bundle (Ontospan format 1.1):

- The profile is a native text of its case. Its language is the language of its wording with a private-use part, for example `en-x-profile`. A case holds one text per language, so a plain `en` would make the profile and an English letter one row of the work plan, and the English letter could not be planned or assigned. For assignments, `en-x-profile` counts as `en`: a reviewer who lists English and the letter's language needs no language confirmation.
- Each generated text is a variant of the same case with `origin` `machine_translation`, `derived_from` the `text_sha256` of the profile, its own `document_id` (for example `D1-0001-letter-de`) and a `translation` object naming the run: `provider`, `model`, `run_id` and the run's `checks`. An English letter is `en` like any other.
- The annotation sets carry no annotations. In the work plan, plan only the translation review.

```json
{"document_id": "D1-0001-profile", "case_id": "D1-0001", "language": "en-x-profile",
 "text": "Case profile (blinded)\n\nAge at presentation: 6 years\nSex: female\n\nObserved phenotypic features:\n- Seizure\n\nExcluded phenotypic features:\n- Microcephaly\n",
 "text_sha256": "<sha of the profile>"}
{"document_id": "D1-0001-letter-de", "case_id": "D1-0001", "language": "de",
 "text": "Sehr geehrte Kollegin, …", "text_sha256": "<sha of the letter>",
 "variant": {"version": 1, "origin": "machine_translation", "derived_from": "<sha of the profile>"},
 "translation": {"provider": "anthropic", "model": "anthropic/claude-sonnet-5.5", "run_id": "<run>",
                 "checks": [{"code": "zero_leak", "passed": true}]}}
```

Without new decisions, the export separates three outcomes:

| Outcome | Recorded as | When |
| --- | --- | --- |
| Accepted | `accepted_unchanged`, `rationale` null | The text renders the profile correctly. |
| Accepted with a remark | `accepted_unchanged` with a `rationale` | Weaknesses without clinical consequence, such as awkward wording or an unusual term. |
| Rejected | `rejected`, `clinical_change` true, at least one category and a `rationale` | A reader would draw a different clinical picture from the text than from the profile. |

There is no category for a text that gives away what the profile hides (such as the diagnosis). Record it as **Rejected** with the category `addition` and a rationale that starts with a fixed marker agreed in the project guidelines, for example `LEAK:`, so that a summary can count it without reading the text. Put these rules in the project's own guidelines: each review records the guideline version it was made under. Tell reviewers not to edit the text, because **Accepted with corrections** creates a new version, and to use **Ask the lead** only for technical problems: questions are not in this export.

A summary without text leaves out `proposed_text` and the wording of `rationale`. It counts the records by `reviewed_variant.language`, `decision`, whether `rationale` is null, `categories` and the marker; the export job's `sha256` identifies the file it was made from.
