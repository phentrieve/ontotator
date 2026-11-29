# Lead: change course in a running project

This chapter is for project leads whose project is already under way and must change direction: a better translation turns up, finished texts must be annotated again, or there are more texts than the team can finish. Each procedure says what Ontotator does today and where it stops. Back to the [lead overview](lead.md).

What stays fixed in every case:

- Texts cannot be deleted. A text you no longer want stays in the project; you take it out of the plan ([Narrow the scope](#narrow-the-scope)).
- A submission never changes. New work is a new round or a new submission; the earlier one stays in the history.
- A final result can be replaced with **Change final…** or withdrawn with **Withdraw final…** ([Withdraw a final result](lead-results.md#withdraw-a-final-result)). For many texts, **More actions** › **Change final…** on **Documents** moves the final results to the newest submissions, with **Undo** in the message that follows ([Accept or change the final result of several texts](lead-results.md#accept-or-change-the-final-result-of-several-texts)). While a text has a final result, its annotation mode cannot be changed.
- There is no pause button for texts. A task is paused only by a problem report ([Decide on a problem report](lead-results.md#decide-on-a-problem-report)).

## Use another translation of a text

What for: bring in a translation made elsewhere, for example by another machine translation system or a person, for a text that already has a translation in the project.

Before you start: decide whether the new text replaces the current translation or stands beside it.

- *Replace*: the new text becomes the next version of the translation, for example v2. Annotation moves on to it; the old version stays in the history.
- *Beside it*: the new text is a parallel translation of the same source in the same language. Each one is reviewed on its own. With **Annotate only after the translation review is accepted** on, annotation of the text waits until every translation of it is accepted.

### Replace the translation in the app

This works without building a bundle. You upload the new text at the version, or it is pasted into a translation review.

1. Open the text card and click **Translation**.
2. If the current version is accepted: at the version, click **Ask a reviewer to correct…**, choose the **Translation reviewer**, enter the **Reason for another review** (say where the new text comes from) and click **Ask the reviewer**. The reviewer replaces the text, writes the origin into the **Rationale** and submits **Accepted with corrections** ([Request a translation correction](lead-documents.md#request-a-translation-correction)). The corrected text becomes the next version and counts as accepted.
3. Or, if the current version is accepted, paste the new text yourself: at the version, click **Edit the translation…**, choose **The meaning changes** and click **Continue**. The dialog lists the annotation work that stays on the accepted version. Your corrected text becomes the next version and starts as a correction with review On, so it is reviewed again ([Correct a translation yourself](lead-results.md#correct-a-translation-yourself)).
4. If the current version was rejected or queried: click **Resolve…**, then **Correct it myself (counts as accepted)…** (for a query under **Other ways…**), paste the new text yourself and submit. The corrected text becomes the next version and counts as accepted. If the reviewer proposed the new text with a query, **Accept the reviewer’s text as v2…** under **Resolve…** takes it without retyping ([Resolve a rejected or queried translation](lead-results.md#resolve-a-rejected-or-queried-translation)).
5. Or, whatever the state of the current version, upload the new text: at the newest version, click **Upload a corrected text…**, paste the text or choose a .txt file, say how the text was made (for a machine translation with its provider and model), check the changes and save. The text becomes the next version, a correction that starts as *Ready for review*; accept it with **Accept this version…** if it was reviewed outside Ontotator ([Upload a new version of a translation](lead-results.md#upload-a-new-version-of-a-translation)).

**Ask a reviewer to correct…** is offered only at an accepted version that is the newest of its translation, **Edit the translation…** at the newest accepted version (for a rejected or queried one it is **Correct it myself (counts as accepted)…** under **Resolve…**), and **Upload a corrected text…** at the newest version of every translation that has no open translation review. Only **Upload a corrected text…** has fields for the provider and model of the new text; in a translation review they can only be named in the **Rationale**. A typo, a missing space or a grammar slip needs none of these steps: **Edit the translation…** › **Only spelling, spacing or grammar** (or **Fix typos (no review)…** where the version is not accepted) fixes it without a review and keeps the status of the text ([Fix a typo in a translation without a review](lead-results.md#fix-a-typo-in-a-translation-without-a-review)).

### Replace or add a translation by file

1. Build an Ontospan bundle with the new text, as described in [Corrections and parallel translations in a bundle](lead-documents.md#corrections-and-parallel-translations-in-a-bundle).
2. On **Documents**, click **Upload texts…**, choose the **Format** **Ontospan bundle**, choose the file and click **Check**.
3. In the preview, open **Texts in this upload** and choose **Corrections** (or **Translations**) under **Show** to check that each new text was recognised as you meant.
4. Import the upload.
5. Decide whether the new version is reviewed:
   - With **Translation review** on for the text, the row's next step is **Assign review…**. Assign a reviewer as usual ([Assign work for one text](lead-documents.md#assign-work-for-one-text)).
   - With it off, the row's next step is **Assign review or accept…** ([Accept a translation that was not reviewed](lead-results.md#accept-a-translation-that-was-not-reviewed)).
   - To accept only the new version without a review: open the text card, click **Translation** and, at the version, click **Other ways…** › **Accept this version…**, enter a **Reason** and click *Accept v2* ([Accept one translation version](lead-results.md#accept-one-translation-version)). Other translations of the text stay as they are.
   - Setting **Review** to **Off** in the **Translation** part instead accepts the newest version of every translation of the text, parallel translations included, not only the one you uploaded.
6. If someone is still annotating the old version, or a submission exists on it, the row shows **Handle text change…** or *Carry to v2…*. Decide as in [Handle a text change for open annotation work](lead-results.md#handle-a-text-change-for-open-annotation-work) and [Carry submitted work to a new text version](lead-results.md#carry-submitted-work-to-a-new-text-version).
7. If the text already has a final result, the row asks you to confirm it: [Review changes to a final result](lead-results.md#review-changes-to-a-final-result).

The checkbox **These translations were reviewed outside Ontotator — accept them as they are** in the upload applies only to texts new to the project. A correction of an existing text is accepted with step 5.

To drop a translation, it must first be rejected or queried in a review: the discard item is offered only under **Resolve…** › **Other ways…** ([Resolve a rejected or queried translation](lead-results.md#resolve-a-rejected-or-queried-translation)).

## Annotate texts again

What for: have texts annotated again, for example after a guideline change, with new tool proposals, or by more people.

Before you start: [publish the new guideline version](lead-settings.md#publish-the-first-or-a-new-guideline-version) if the rules changed.

### The same annotators revise their work

1. Open the text card and click **Annotation**.
2. In each person's row, click **Reopen…**, enter a **Reason (optional)** (for example what changed in the guidelines) and click **Reopen assignment**.
3. The task shows **Reopened** in their **My tasks**. They continue on their submitted work as it was: nothing is carried and nothing is marked **Check needed**.
4. When they submit again and the text already has a final result, the row's next step is **Confirm final result**. Choose the newer result or keep the old one ([Review changes to a final result](lead-results.md#review-changes-to-a-final-result)).

For many texts at once, select them and choose **More actions** › **Reopen…** in the selection bar ([Reopen or withdraw the tasks of several texts](lead-documents.md#reopen-or-withdraw-the-tasks-of-several-texts)). Texts with a final result are skipped.

Annotators can also do this themselves: **More** › **Work rounds** › **Continue from** starts a new round from their submission, where each carried finding must be checked again ([Start a new work round](annotator.md#start-a-new-work-round)). While you or a consolidator work on a consolidation of the text, they cannot: the dialog tells them *Your submission is being consolidated, so you cannot continue from it now. Ask your project lead.* Finish the consolidation or withdraw its task first. In a task from tool proposals the dialog also sends them to you; start the round for them with **Start a round…**. You can start such rounds for the submitted annotations of many texts: **More actions** › **Start a round…** › **Continue from the submission** ([Start a new round for several texts](lead-documents.md#start-a-new-round-for-several-texts)).

An empty start is possible only before the first submission (**Start empty round**). After a submission, a fresh start needs your agreement: the annotator [reports a text problem](annotator.md#report-a-text-problem) and you choose **Agree clean restart…** ([Decide on a problem report](lead-results.md#decide-on-a-problem-report)). The new round has none of the earlier findings; a task from scratch starts empty, a task from proposals starts again on the newest tool proposals of the text, all open. For submitted annotations you can restart without a report: **More actions** › **Start a round…** › **Restart**, with a reason.

### Work from new tool proposals

A proposal set you import later is used only by annotation rounds that start after the import, for example for a new assignment of a text planned **Annotate from proposals**. A task keeps the proposals its round started with, also after **Reopen…** or a new round from a submission. A restart starts it again on the newest proposals: **Restart** under **More actions** › **Start a round…** for submitted annotations, or a restart agreed on a problem report (**Agree clean restart…**).

The text card shows which set a text's tasks work on: **Annotation** names it, for example *Proposals set 2026-10-02 (phentrieve 1.4), 24 proposals*, and adds *Newer set available: 2026-11-10* once a newer set of the text is imported. The note stays until every task of the text works on the newest set; until then the line names the older set still in use, and a person who is already on the newest set, or will start on it, has *newest set* in their row. Tasks that started before Ontotator recorded sets show *set not recorded*. The card itself offers no restart button; select the text and use **More actions** › **Start a round…**.

1. Import the new proposals in an Ontospan bundle ([Upload texts](lead-documents.md#upload-texts)). Only sets of kind `tool_output`, made entirely by tools, can be imported.
2. For a text without assignments, assign it: it starts from the newest proposals.
3. For submitted annotations, of one text or many: select the texts and choose **More actions** › **Start a round…** › **Restart** ([Start a new round for several texts](lead-documents.md#start-a-new-round-for-several-texts)). Each task starts a new round on the newest proposals, all open.
4. For one task already under way, its annotator can [report a text problem](annotator.md#report-a-text-problem) and you choose **Agree clean restart…** ([Decide on a problem report](lead-results.md#decide-on-a-problem-report)). The task starts a new round on the newest proposals; the earlier rounds stay in the history. Other people's tasks on the text keep their proposals.
   Without a report, restart the task through the API or the MCP server: `POST /api/v1/assignments/{id}/rounds` with `kind` `clean_restart` and a `reason` (scope `project-admin`), or the MCP tool `start_new_round` with `kind` `clean_restart`, a `reason` and, after its dry run, `confirm`. The task ID is in the text card's **Details**. The current round and its draft are dropped; submitted work stays in the history. Afterwards the card names the newest set and *Newer set available* is gone once every task of the text is on it.
5. To restart the whole text instead: open the text card, click **Annotation** and click **Change mode…**. Enter the **Reason** and click **Discard work and change mode** (or **Change mode**). The text is now from scratch, and the work on the whole text is discarded, submitted work included; the assignments are removed ([Change the annotation mode of one text](lead-documents.md#change-the-annotation-mode-of-one-text)). Then choose **From proposals** under **Annotation** and assign the text again.
   To do this for many texts at once, select them and choose **More actions** › **Change mode…** ([Change the annotation mode of several texts](lead-documents.md#change-the-annotation-mode-of-several-texts)).

For a text with a final result this is not possible: **Change mode…** is refused with *A final result was chosen for this text, so its annotation mode stays.* (error code `ANNOTATION_MODE_FINAL_SELECTED`). Withdraw the final result first ([Withdraw a final result](lead-results.md#withdraw-a-final-result)), or, to annotate such a text again without discarding work, add annotators as in [More annotators on finished texts](#more-annotators-on-finished-texts).

### More annotators on finished texts

1. Raise the limit: **Settings**, tab **Workflow**, **Annotators per text** ([Set annotators per text and the consolidation rules](lead-settings.md#set-annotators-per-text-and-the-consolidation-rules)). For a few texts only, give them their own limit in the assign dialog instead: the info button (i), **Only for the selected text** ([Assign work for one text](lead-documents.md#assign-work-for-one-text)); the API and MCP do the same (`PUT /api/v1/projects/{key}/texts/{case}/{language}/annotations-per-text`, MCP `set_annotations_per_text`).
2. For texts without a final result, assign as usual: select them and click **Assign annotation…**.
3. Texts with a final result are left out of the assign dialog, for one text as for many: it says *This text is at another step of the plan.* Only the command line or the API add an annotator to such a text ([On the command line](#on-the-command-line)).
4. When their submissions arrive, the row asks you to confirm the final result. To use another result, click **Change final…** and **Use as final** ([Change a final result](lead-results.md#change-a-final-result)), or start a consolidation.

## Narrow the scope

What for: finish fewer texts than planned, for example when the work goes slower than hoped.

1. Select the texts to take out. Use **Select by case IDs…** with a list from a spreadsheet, or a filter and the checkbox in the table header ([Select texts](lead-documents.md#select-texts)). To keep a list of texts and take out all others, paste the list and tick **Select all except these**. One selection holds at most 2000 cases.
2. Click **Plan…** in the selection bar.
3. Under **Annotation**, choose **Off (not annotated)** for each language. Under **Translation review**, choose **Off** if the reviews should stop too.
4. Optional: enter a **Reason (optional)**, for example *Adults only in this study*. The final export names the texts you take out with this reason. The (?) next to the field says where the reason is kept.
5. Read what will change. Open tasks are withdrawn; annotation drafts are kept. Final results of these texts stay in the history but are no longer exported.
6. Tick **I understand** (or **I understand — withdraw the open tasks**) and save again.

Texts with neither a translation review nor an annotation planned leave the main list. To see them, tick **Show texts not in plan** on the tab **All**. On **Export**, those that still have a final result are listed under **Not planned, not exported**; the others just leave the list. A line below the check counts the texts taken out of the work plan, for example *1 text taken out of the work plan is listed in planned-out.csv*. The final export names those texts with the plan revision, the time and the reason, in README.txt and planned-out.csv ([Export final results](lead-results.md#export-final-results)).

To take the change back, click **Undo** in the message. It restores the plan and the final results as they were, without asking you to confirm them again, but not the withdrawn tasks: the message then offers their texts, for example *Select the 2 texts with withdrawn tasks*; select them and assign them again. Planning a text again later, instead of Undo, asks you to confirm its earlier final result.

Other ways to make the work smaller:

- Fewer people per text: lower **Annotators per text**. Nobody is removed; texts that already have more annotators keep them. Lowered with **Change…** in the assign dialog, the limit says how many texts already have more. To list them, tick **More annotators than the limit** under **Flags** in **Filter** ([Filter the list](lead-documents.md#filter-the-list)). To take the extra open tasks back, select those texts and choose **More actions** › **Withdraw open tasks…** with **Only annotations above the limit of annotators per text** ([Reopen or withdraw the tasks of several texts](lead-documents.md#reopen-or-withdraw-the-tasks-of-several-texts)), or remove one person at a time with **Remove…** in the text card ([Remove, reassign or reopen an assignment](lead-documents.md#remove-reassign-or-reopen-an-assignment)).
- Order of work: **My tasks** lists a person's tasks by status, then in the order of assignment ([Assign work to the selected texts](lead-documents.md#assign-work-to-the-selected-texts)). To have urgent texts done first whose tasks are already assigned, select them and click **Move to front** ([Move texts to the front of the queue](lead-documents.md#move-texts-to-the-front-of-the-queue)).
- Stop work for a while without withdrawing it: select the texts and choose **More actions** › **Pause texts…**; **Release texts…** lets it go on ([Pause and release the work on texts](lead-documents.md#pause-and-release-the-work-on-texts)). Submitted work and final results stay as they are and are exported.

## On the command line

Whoever runs the server can do some of this on the command line ([Server operations](../operations.md#users-ontologies-and-projects)):

- `ontotator admin import PROJECT FILE` imports a bundle as **Upload texts…** does. `--accept-translation EXTERNAL_ID:LANG:VERSION=REASON` accepts exactly one translation version of the bundle, a correction included, as reviewed outside Ontotator; repeat it for more.
- `ontotator admin assign PROJECT USER --document ID` assigns an annotation of the text with that document ID (see **Technical details** in the text card's **Details**), also on a text with a final result, within **Annotators per text**. Repeat `--document` for more texts. It cannot assign translation reviews or consolidations.

There is no command to request a translation correction, to discard a translation or to change the annotation mode; use the app for these.
