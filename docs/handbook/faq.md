# Frequently asked questions

Short answers to problems people often meet. Each answer links to the chapter with the full steps.

Your problem is not listed? For an error message, a page that does not load or a crash, [report a technical problem](getting-started.md#report-a-technical-problem) to the system administrators. For questions about the texts or the rules, ask your project lead.

## Logging in

### I forgot my password

Ask a system administrator for a reset code. Ontotator sends no e-mail. Then click **I have a setup or reset code** on the login page and set a new password. See [Set your password with a setup or reset code](getting-started.md#set-your-password-with-a-setup-or-reset-code). Administrators: see [Issue a new setup or reset code](admin.md#issue-a-new-setup-or-reset-code).

### The login says "Username or password is wrong, or the account is temporarily locked."

Check the spelling of your username. After 5 wrong passwords within 15 minutes, login for that username from your network is locked for up to 15 minutes; wait and try again. If you no longer know the password, ask an administrator for a reset code.

### My setup or reset code does not work

Codes work once and expire: setup codes after 7 days by default (the administrator can change this), reset codes after 2 hours. A newer code also cancels an older one. Ask an administrator for a new code. Capital letters, spaces and hyphens in the code do not matter.

### A login window appears while I am working

Your session has ended. Log in again in that window. Your unsaved edits stay in the open editor and are saved after you log in. See [Log in](getting-started.md#log-in).

### The page says "The page is out of date; reload it." or "Your page is out of date."

Reload the page in the browser, then repeat the last action. If the message asks you to, log in again ([Log in](getting-started.md#log-in)).

## Tasks and projects

### I see an error message that is not explained here

Open the user menu at the top right and click **Technical problem…**, or use **Report a technical problem…** in the editor under **More**. Describe what you did. Ontotator adds the last error it received. The report goes to the system administrators and does not pause your task. See [Report a technical problem](getting-started.md#report-a-technical-problem).

### The page says "Something went wrong while displaying this text."

The editor could not show the text. Your saved changes are kept on the server. Click **Reload case**. If it happens again, click **Report a technical problem…** on the same screen: the error message is added to the report for you.

### The page says "Something went wrong while displaying this page."

A screen outside the editor, such as My tasks, Documents or a page under Administration, could not be shown. Work that was already saved is kept on the server, and the sidebar still works: open another page there, click **Go to My tasks**, or click **Reload page**. If it happens again, click **Report a technical problem…** on the same screen: the error message is added to the report for you.

### The page says "The project is busy right now."

Another operation, often a running import, is holding the project. What you just did was not applied, so nothing needs undoing. Wait a moment and click **Retry**, or repeat the action. In the editor the save status says **Project busy – changes not saved**, and your unsaved edits stay on the page until the save goes through.

### After login I see Projects, not My tasks

Ontotator opens the project you used last. The first time, leads and administrators see **Projects** and everyone else **My tasks**. Click **My tasks** in the sidebar. See [Log in](getting-started.md#log-in).

### My tasks is empty

A project lead has not assigned you a text yet. Assigned texts appear under **My tasks** automatically. Also check the status tabs: **All** shows every task. See [See your tasks](getting-started.md#see-your-tasks).

### I see "You are not a member of any project yet."

Ask your project lead or an administrator to add you to a project, then click **My tasks** or reload the page. Leads: see [Add a member](lead-settings.md#add-a-member).

### A task opens with "Task not found or not yours"

The task was removed or given to someone else, or you followed a link meant for another person. Go back to **My tasks** ([See your tasks](getting-started.md#see-your-tasks)).

### My task is paused

A problem report pauses the task, yours or the lead's. A one-line banner *Task paused: …* above the text gives the reason; click **Show more** to read all of it. You can read your saved work but not change or submit it. If you reported the problem yourself, you can resume with a reason. If the lead paused it, only the lead can release it. See [Resume a paused task or withdraw a report](annotator.md#resume-a-paused-task-or-withdraw-a-report).

A task marked **Paused by lead** is paused because the lead paused the work on its text; the mark and the banner *Paused by lead: …* give the lead's reason. You can read the task and wait: it opens again when the lead releases the text. A save that is refused meanwhile says *The project lead paused the work on this text: …*; your saved work is kept. See [A task paused by the lead](annotator.md#a-task-paused-by-the-lead).

### My submitted task is read-only

A submission cannot be edited. To change your work, open the task, choose **More** › **Work rounds** and click **Continue from this submission**. Your findings are carried into a new round; check them, make your changes and submit again. See [Start a new work round](annotator.md#start-a-new-work-round). A lead can also reopen your task; it then shows **Reopened** with the lead's reason.

### A project cannot be deleted: "This project has … so it cannot be deleted"

Only a project nobody has worked in can be deleted, so that no texts, tasks or results are lost. A project with texts, tasks, a guideline or other work stays; the message names the work it found. See [Delete a project without work](admin.md#delete-a-project-without-work).

### I cannot open project settings, Ontologies or New project

Project settings are for project leads. **Ontologies**, **Users**, **Technical reports** and **New project** are for system administrators. The page tells you whom to ask. See [Roles](README.md#roles).

## Annotating

### Why is "Finish & submit" disabled?

Only for the moment a submit is running. Otherwise the button stays available, and if something is still open it shows how many items. Click **Next open item** to jump to one, or open the submit dialog: it lists every open item with **Go to**. Typical open items are undecided proposals, carried findings not yet checked, findings after a text correction, or values not yet chosen. See [Submit the text](annotator.md#submit-the-text).

### The submit dialog shows "Values not chosen yet"

Some findings still have prefilled values you did not confirm. Click **Confirm as shown** per finding, or **Confirm all as shown**, or **Go to** the finding and choose another value. In some projects you must confirm them before you can submit. See [Confirm values and acknowledge warnings in the submit dialog](annotator.md#confirm-values-and-acknowledge-warnings-in-the-submit-dialog).

### The submit dialog shows "Modifier warnings"

A finding uses a modifier term (such as a severity) as the finding itself, has two modifiers of one kind, or has a modifier without a linked text span. Check it with **Go to**; for a missing span you land on **Link a text span**. If it is correct, submit anyway with the button that names the number of warnings. See [Add modifiers to a finding](annotator.md#add-modifiers-to-a-finding).

### Submitting fails with "Replace obsolete terms" or "Replace unknown terms"

The project moved to a newer ontology release and a term in your draft, or in a proposal you confirmed, is retired or no longer exists there. Your task stays open and your draft is kept. Pick another term for that finding, or reject or replace the affected proposal. Then submit again. See [Change term, note or delete a finding](annotator.md#change-term-note-or-delete-a-finding).

### "Add finding without a text span" is disabled

Your project requires a text span for every finding; the greyed button says so when you point at it, focus it or press it. Mark the text passage instead. See [Add a finding without a text span](annotator.md#add-a-finding-without-a-text-span).

### The save status says "Changed elsewhere – reload required"

The same task was changed in another window or by someone else. Click **Reload case**. See [The editor screen](annotator.md#the-editor-screen).

### The save status says "Offline – changes not saved"

The connection to the server is lost. Keep the window open; your input stays in the editor. When the connection is back, saving usually resumes on its own; if the status stays, click **Retry**. See [The editor screen](annotator.md#the-editor-screen).

### The term search does not find the right term

The search compares your words with term names and synonyms; it does not understand meaning. Terms whose name or synonym equals your words come first, then terms whose name or synonym contains all your words; other similar terms follow in a shuffled order, those tagged **Weak match** last. Enter takes a weak match only after you choose it. Read all hits, then try another word, a synonym, the English name or a code. See [Search a term](annotator.md#search-a-term).

## Translation review

### I cannot submit my review: "Your qualification is required to submit."

Add your qualification (for example "physician, native German speaker") in your profile, then submit again. Use the link **Add your qualification in your profile**; after saving, **Back to the task** returns you to the review. See [Edit your profile](getting-started.md#edit-your-profile).

### What does "automatic check failed" mean?

The translation tool checked its own output and found a possible problem, for example numbers or units that differ from the source. Click **Details** to read the check, what the tool reported and what to do if the translation is right anyway. Open **Technical details** for the technical code of the check. If Ontotator has no description for a check, ask the project lead what it checks. See [Review a translation](annotator.md#review-a-translation).

A line *More passages in brackets than in the source* in the same band is a check of Ontotator itself on the version you review. It asks for no rationale ([Review a translation](annotator.md#review-a-translation)).

The checks of the translation tool run once, on the first version of a translation. In the review of a later version the band reads *The automatic checks ran on v1, not on this version (v2).* and names a check that failed on v1; it asks for nothing there ([Review a later version](annotator.md#review-a-later-version)).

## Consolidating

### Why is "Submit consolidation" disabled?

Some groups are still open. Decide each open group first; the progress card counts what is left. See [Finish a consolidation](consolidator.md#finish-a-consolidation).

### I submitted a consolidation with a mistake

A submitted consolidation cannot be changed. Tell the lead: they can start a new consolidation on the text, which can include yours as one of the submissions. See [Finish a consolidation](consolidator.md#finish-a-consolidation) and [Accept a consolidation](lead-results.md#accept-a-consolidation).

### "Could not add the finding. Nothing changed."

The finding was not saved, for example because the connection dropped. Reload the page and add it again. If it keeps failing, tell your lead. See [Add a finding everyone missed](consolidator.md#add-a-finding-everyone-missed).

### The consolidation asks me to "Check before you submit"

The result has findings with values filled in by default, modifier terms used as findings, or modifier warnings. Check them; if they are correct, submit with the warnings. See [Finish a consolidation](consolidator.md#finish-a-consolidation).

## Leading a project

### The app says "Guidelines v2", but our guideline is version 3.1

The number after *v* counts the guideline files published in this project; it is not the version of your document. When you publish, enter your document's version in **Your version of the guideline (optional)**. The app then shows it first, for example *Guidelines 3.1 (v2)*. A version that is already published keeps its name: publish the text again with your version to change it. See [Publish the first or a new guideline version](lead-settings.md#publish-the-first-or-a-new-guideline-version).

### I cannot accept a result

In projects where the consolidator of a text may not be one of its annotators, you cannot choose a result you made yourself. Another lead must choose it. See [Accept a result or compare results](lead-results.md#accept-a-result-or-compare-results).

### Undo after Reopen… or Withdraw open tasks… says "Undo is no longer possible: the texts changed since."

Undo of these bulk actions works once, for the lead who made the change, within an hour, and only while nothing changed on the texts since, for example nobody saved a draft and nobody was assigned. Reopen or withdraw the remaining tasks again, or assign the work anew. If the dialog itself says *The texts changed since the preview. Check the new preview.*, nothing was changed yet: read the new preview and confirm again. See [Reopen or withdraw the tasks of several texts](lead-documents.md#reopen-or-withdraw-the-tasks-of-several-texts).

### My uploaded texts do not show up

An import runs in the background; reload **Documents** when it is done. If the project plan for new imports is **Plan nothing; I plan texts on Documents**, the new texts show as *Not decided* until you plan them. See [Upload texts](lead-documents.md#upload-texts).

### The upload says "The file name is not a valid text ID."

For plain text, each file name without `.txt` becomes the text ID. Rename the file: letters, digits, dots, hyphens and underscores, up to 128 characters, starting with a letter or digit. See [Prepare files for upload](lead-documents.md#prepare-files-for-upload).

### I cannot change the ontology release or the task profile

The ontology release can be chosen freely only until the first work is submitted; after that, use **Move to another release**. The task profile can only be replaced before work starts, and only by a file with the same ontology ID as the project (upper and lower case count as the same) and the checksum of the chosen release. See [Move a started project to a newer release](lead-settings.md#move-a-started-project-to-a-newer-release) and [Replace the task profile](lead-settings.md#replace-the-task-profile).

### I uploaded a translation file, but term searches do not use it

The project froze its translations at the first use of its ontology. A later file reaches it only when a lead clicks **Use the newest translations** under **Settings**, tab **Ontology**, card **Translations**. Findings do not change. See [Use the newest translations](lead-settings.md#use-the-newest-translations).

### My bundle is refused: the ontology settings do not match

The check names, per text, what the bundle uses, what the project uses and who can change it: a lead changes the release, branches or annotation scheme under **Settings**, tab **Ontology**; the ontology ID of a project cannot change. See [What must match a bundle](lead-settings.md#what-must-match-a-bundle).

### A text has no assign button

The text is not in the work plan. Plan it first. See [Add a text to the plan](lead-documents.md#add-a-text-to-the-plan).

### "This person already submitted this review. To let them review it again, use Reopen."

You assigned a translation review to someone who already reviewed this version, for example after they rejected it. A second assignment is not possible; reopen their review instead: **Resolve…**, then **Other ways…** and the reopen item, for example *Reopen Ana Weber's review…*. See [Resolve a rejected or queried translation](lead-results.md#resolve-a-rejected-or-queried-translation).

### "This version can no longer be accepted here."

**Accept this version…** was refused: the version was accepted or reviewed meanwhile, a newer version exists, it was discarded, or a translation review of it is open. The dialog names the reason. Close it and look at the version list again. See [Accept one translation version](lead-results.md#accept-one-translation-version).

### "A new version cannot be uploaded here any more."

**Upload a corrected text…** was refused when you saved: a newer version of the translation arrived meanwhile, the translation was discarded, or a translation review of the version was assigned. The dialog names the reason. Close it and look at the version list again; your text is not saved, so keep it. See [Upload a new version of a translation](lead-results.md#upload-a-new-version-of-a-translation).

### "Fix typos" did not save

The typo fix (**Edit the translation…** › **Only spelling, spacing or grammar**, or **Fix typos (no review)…**) did not save: a newer version arrived, a translation review of the version is open, it was discarded, or the text is the same as before. The dialog names the reason; your text stays in the dialog until you close it. See [Fix a typo in a translation without a review](lead-results.md#fix-a-typo-in-a-translation-without-a-review).

### "This query can no longer be decided here."

**Accept the reviewer’s text as v2…** or **Accept v1 as it is…** was refused: the query was already decided, a newer version of the translation arrived, the translation was discarded, or a translation review of the version is open (withdraw it with **Remove…** first). The dialog names the reason. Reload the row to see its current state. See [Resolve a rejected or queried translation](lead-results.md#resolve-a-rejected-or-queried-translation).

### "This question cannot be answered this way."

The answer to a question was refused, and the question may have been answered already; reload the page. When the wording could not be taken, the dialog says so instead: *The quoted passage is no longer in the reviewer's text, so the wording cannot be taken.* (the passage is not in their text exactly once) or *The reviewer's review is no longer open…*. Untick **Take the proposed wording into the reviewer's text** and send the answer without it. See [Answer a question](lead-results.md#answer-a-question).

### "The question could not be sent."

**Send question** was refused: a wording needs a quoted passage, and passage and wording may have at most 2000 characters each. See [Ask the lead](annotator.md#ask-the-lead).

### "Nothing can be added to this reason any more."

**Add to the reason…** was refused: the reviewer submitted the review, the task was removed, or the task is no longer the one you asked for with **Ask a reviewer to correct…**. An addition is possible only while the requested review is open. Reload the row to see its current state. See [Add to the reason of a correction request](lead-documents.md#add-to-the-reason-of-a-correction-request).

### A review of a version cannot be reopened or assigned after a typo fix

*A lead fixed typos in this version: v2 is the text to review. Assign a review of the newest version.* A translation review always reviews the corrected text. In the row, use **Assign review…** or **Resolve…** › **Other ways…** › **Assign a new review…**; the person who reviewed the earlier version can be chosen again. See [Fix a typo in a translation without a review](lead-results.md#fix-a-typo-in-a-translation-without-a-review).

### A task is still paused after I closed the report

Closing a report does not always release the pause. The row shows **Resume task…**; click it and release the pause. See [Decide on a problem report](lead-results.md#decide-on-a-problem-report).

### I chose myself as consolidator: where do I work?

While your consolidation runs, **Open consolidation** in the text card opens your task, as does **Open my task** in the row on **Documents** or the row in **My tasks**. After you submitted, **Open consolidation** shows the read-only result. See [Start a consolidation](lead-results.md#start-a-consolidation).

### The consolidator list does not show a person

Only you and the members with the **Consolidator** role are listed; the hint under the list says so and links **Settings → People**. Give the role first. See [Change a member's roles](lead-settings.md#change-a-members-roles).

### "A final result was chosen for this text, so its annotation mode stays."

**Change mode…** is refused while the text has a final result. Withdraw it first: **Withdraw final…** in the text card's **Finalization**, then change the mode. See [Withdraw a final result](lead-results.md#withdraw-a-final-result).

### A new round is refused: a consolidation is open

*A consolidation is open on this text: finish or withdraw it first.* A submitted annotation gets no new round while a consolidation of its text is not submitted: the consolidation works on that submission. As an annotator, ask your lead. As a lead, wait for the consolidation, or withdraw its task in the text card and start the round then. **More actions** › **Start a round…** skips such texts for the same reason. See [Start a new round for several texts](lead-documents.md#start-a-new-round-for-several-texts).

### The export asks me to tick a box

Some texts still need your decision or have no final result. Either decide them in **Documents** first, or tick the box to export the ready results and leave the others out. See [Export final results](lead-results.md#export-final-results).

### "You already have several jobs waiting"

You have 3 exports or uploads waiting already; one more is refused until one of them has started. Wait a moment and try again. Download a finished export within 24 hours; after that the server deletes its file and you create it again. See [Export research data](lead-results.md#export-research-data).

### The Phenopackets could not be created

A final result holds something a Phenopacket cannot, for example findings of one text made under two HPO releases. **Technical diagnostics** names the text. The results with receipt are not affected: choose that format to export them. See [Phenopackets](lead-results.md#phenopackets).

### I cannot remove a lead

A project needs at least one lead. Add another lead first, then remove the role. See [Change a member's roles](lead-settings.md#change-a-members-roles).

### "Save changes" is disabled in the settings

Nothing has changed yet. The button turns on as soon as you edit a field. **People** and **Guidelines** save on their own and have no save button. See [Open project settings](lead-settings.md#open-project-settings).

## Administration

### I cannot close the setup-code dialog

Tick **I have handed over or stored the code** first. The code is shown only once. See [Hand over a setup or reset code](admin.md#hand-over-a-setup-or-reset-code).

### "You cannot remove your own administrator role."

This protects you from locking yourself out. Another system administrator must do it; you also cannot deactivate yourself. The last active system administrator always keeps the role. See [Edit a user's profile and administrator role](admin.md#edit-a-users-profile-and-administrator-role).

### An ontology upload is refused

The file could not be read, is too large, or is an incomplete HPO release. Read the detail below the message and upload a complete release. See [Upload ontology releases and translation files](admin.md#upload-ontology-releases-and-translation-files).

### A project archive import is refused

The message says why, and nothing was imported. An incomplete or damaged file (*damaged or incomplete*): export the archive again and copy it unchanged. A file that expands too far (*refused*): ask the operator, who can raise the limit. An archive from another Ontotator version: upgrade the older server, export the project again and import the new archive. Missing ontology files: upload them on **Ontologies**, or export the archive with **Include ontology files**. Pseudonyms that are taken here: tick **Give people new pseudonyms where theirs are taken here**, or give each person the same e-mail address on both servers. See [Move a project to another server](admin.md#move-a-project-to-another-server).

### A user sent a technical report

Click the gear at the top right and open **Technical reports**. Mark it as done when it is handled. Reports are not sent anywhere; copy one into an issue by hand and leave out clinical content. See [Handle technical reports](admin.md#handle-technical-reports).

### The administrator lost the password

This is fixed on the server, not in the app. See [Lost admin password](../operations.md#lost-admin-password) in the server operations guide.

### A script with an API token gets "The API token lacks the scope this needs."

The token was created without the scope the request needs, for example **Export** to start an export. Tokens cannot be changed: create a new one with the scope and revoke the old one. A token can also never do more than its owner may, and never annotation work. See [Create an API token](getting-started.md#create-an-api-token).

### A script's API token suddenly stops working

The token expired or was revoked. A new password, a reset code and deactivation revoke all of the owner's tokens. Losing the lead role revokes the owner's project tokens for that project, and losing the administrator role the owner's system tokens (and project tokens of projects they do not lead). A personal token is not revoked when its owner loses a role, but it can no longer do what the role allowed: a project that disappears from its answers or a 403 means exactly that. Check its **Status** under **API tokens** and create a new one if needed.
