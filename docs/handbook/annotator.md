# Annotator reference

This chapter is for annotators and translation reviewers. It explains the editor, how to mark findings, check tool proposals and carried findings, submit a text and review a translation. Back to the [handbook overview](README.md).

New here? Start with [Your first task, start to finish](first-task.md). How to log in, find your tasks and open one is in [Getting started](getting-started.md). Words such as finding, mention, value field and modifier are explained in the [glossary](README.md#glossary).

## Contents

- Basics: [The editor screen](#the-editor-screen), [When is a task done?](#when-is-a-task-done), [Working time](#working-time)
- Findings: [Mark text and add a finding](#mark-text-and-add-a-finding), [Search a term](#search-a-term), [Browse the ontology tree](#browse-the-ontology-tree), [Set values and confirm defaults](#set-values-and-confirm-defaults), [Manage mentions](#manage-mentions-of-a-finding), [Add a finding without a text span](#add-a-finding-without-a-text-span), [Change term, note or delete a finding](#change-term-note-or-delete-a-finding), [Add modifiers](#add-modifiers-to-a-finding), [Undo, redo and reset](#undo-redo-and-reset-your-changes), [Turn a finding into a modifier](#turn-a-standalone-modifier-finding-into-a-modifier), [Work in several layers](#work-in-several-layers)
- Special tasks: [Review tool proposals](#review-tool-proposals), [Review carried findings](#review-carried-findings), [Re-create findings after a text correction](#re-create-findings-after-a-text-correction)
- Finishing: [Submit the text](#submit-the-text), [Confirm values and acknowledge warnings](#confirm-values-and-acknowledge-warnings-in-the-submit-dialog), [View your submissions](#view-your-submissions), [Start a new work round](#start-a-new-work-round)
- Problems: [Ask the lead](#ask-the-lead), [Report a text problem](#report-a-text-problem), [Resume a paused task or withdraw a report](#resume-a-paused-task-or-withdraw-a-report)
- [Review a translation](#review-a-translation)
- [Keyboard shortcuts](#keyboard-shortcuts)

## The editor screen

![The editor: the findings list on the left, the text in the middle and the selected finding Hypotonia with its values on the right; the toolbar shows Annotate from scratch and Saved](images/annotator-editor.png)

The editor has three columns:

| Column | What is in it |
| --- | --- |
| Left: **Findings** | The list of your findings. In a task from proposals: **Review Proposals** and **Your own findings**. |
| Middle: the text | The text you annotate. Marked passages are highlighted. |
| Right: details | The selected finding: **Values**, **Modifiers**, its mentions, **Note** and the term search. With nothing selected, the **New finding** panel opens here when you mark text. |

The findings in the list follow the text: a finding stands where its first marked passage begins, so a finding you add in the middle of the text appears between its neighbours, not at the end. Findings without a text span come last. Carried findings stay at the top of the list, in the order of the earlier round.

To make the findings list wider or narrower, drag the divider between the findings list and the text (**Resize findings column**), or focus it and press `←` or `→`.

The right column works the same way on a wide screen (three columns): drag its left edge (**Resize details panel**), or focus it and press `←` or `→`; `Home` and `End` go to the least and the most, a double click or `Enter` restores the usual width. The round button on that edge, **Collapse details panel**, folds the column, with the ontology tree, to a narrow strip, so the text gets the room. Click the strip (**Expand details panel**) to bring it back. While the column is folded, the strip names the selected finding or proposal under *Details*. When you mark text, the column opens again by itself, for the term search. Width and folding are kept in this browser, for you.

The small actions of a finding sit next to it as icons: **Show in tree** next to the term's name, **Copy text**, **Add segment** and **Move to a new finding** (a small card that leaves a larger one) at each mention. Point at an icon to see its name.

Some hints have a small close icon (**Hide this hint**). A hidden hint stays hidden in this browser; **More** › **Show hints again** brings all of them back.

On a narrow screen, the tabs **Findings**, **Document** and **Details** switch between the columns; **Back to text** returns to the text.

From a width of 1025 pixels, the toolbar of the text shares one line with the app header: **Sections**, the product name, **My tasks**, **Handbook** and your user menu (with your initials) come first, then the text's controls. The text and the tree get the height of a whole bar. In the one bar, **Next open item** is an arrow icon with that name. On a narrower screen the toolbar has its own line under the header, as before.

The toolbar shows the text name, its language and the mode:

| Mode | Meaning |
| --- | --- |
| **Annotate from scratch** | You see neither tool proposals nor other people's work. |
| **Annotate from proposals** | You see a tool's proposals, never other people's work. See [Review tool proposals](#review-tool-proposals). |
| **Review carried findings**, or the round name such as *Round 2, continued from Round 1* | Findings were carried over from earlier work. See [Review carried findings](#review-carried-findings). |
| **Check after text change** | The text was corrected and some findings are marked **Check needed**. See [Re-create findings after a text correction](#re-create-findings-after-a-text-correction). If nothing needs a check, the toolbar shows the round instead, such as *Round 1, carried over from the earlier text version*. |

Next to the mode, the save status tells you whether your work is stored: **Saved**, **Saving...** or **Unsaved changes**. Work is saved automatically; there is no save button. If it reads **Offline** or shows an error, click **Retry**.

The **More** menu holds **Work rounds**, **Report a text problem…**, **Report a technical problem…**, the guidelines (for example *Guidelines v2*), **Keyboard shortcuts (?)** and **Help for this screen**.

### The guidelines in the editor

Open the guidelines with **More** › *Guidelines v2* or, the first time, with the button in the notice, for example *Read guidelines v2*. On a wide screen they open in the right column, so the text keeps its place in the middle:

- The right column gets two tabs, **Details** and *Guidelines v2* (*Guidelines 3.1 (v2)* when the version has the lead's own number). Click a tab to switch, or focus a tab and press `←` or `→`.
- Selecting a finding in the list or in the text keeps the guidelines in front. The decision keys `1`, `2` and `0` act on the selected proposal from there.
- When you mark text, use the term search (`/`) or the values (`V`), or a decision needs a note (`4`, **Unresolved**), **Details** comes to the front by itself. The guidelines tab stays until you close it.
- **All versions** opens the guidelines page in a new tab. **Close**, the ✕ next to the tabs or `Esc` closes the guidelines and returns to **Details**.

On a narrower screen, or while you view an older version of your work, the guidelines open in a window over the page instead; on a phone they fill the screen.

If the text was changed elsewhere, a **Revision conflict** notice appears; click **Reload case**. A submitted task is read-only.

### Marks and badges

| You see | Meaning |
| --- | --- |
| Fill colour of a mark | The term. The same term keeps one colour in the text; the colour says nothing about the state. Different terms that overlap or stand close together in a sentence always have different colours. |
| Bands of colour | Text that belongs to several findings: one band per finding, in its colour, stacked over the words with a thin gap between them. Up to three bands; with four or more findings the top band is striped. |
| Solid underline | Your own finding. |
| Dashed underline | A tool proposal under review. |
| Dotted underline | A read-only reference finding. |
| Diagonal hatching | A finding with the value **Absent**. |
| Thicker underline | Overlapping findings. |
| Frame | The finding you point at or selected. |
| **AI** | Proposed by a tool. Point at the badge to see which tool. A proposal carried over to a corrected text version names the tool that proposed it. |
| **Pending** | A proposal you have not decided yet. Decided proposals show **Confirmed**, **Rejected**, **Replaced** or **Unresolved**. |
| **Being replaced** | A proposal with your copy from **Edit & Replace** that has no changes yet. |
| **Defaults to confirm** | The finding still has prefilled values you have not confirmed. |
| **Check needed** | A carried finding you have not checked yet. |
| **No text span** | A finding without a text passage. |
| **Modifier without text span** | A modifier of the finding is not linked to the words that state it. With several: *2 modifiers without text span*. |

## When is a task done?

A task is done when you submit it. Before that:

- every finding the text states is marked, following the project guidelines;
- every value is chosen or confirmed (no **Default** left that you did not check);
- in a task from proposals, every proposal is decided;
- in a carried round, every carried finding is checked;
- you have read the whole text once more for findings you missed.

**Next open item** takes you to everything that still needs you. After you submit, the lead receives your work; see [What happens next](first-task.md#9-what-happens-next).

## Working time

What for: know what the timer in the toolbar counts, in projects that record working time.

A lead can switch on working time for a project. On your first task in such a project a notice, **This project records working time**, says so. The toolbar of an annotation task, and the bar of a translation review, then shows your own active time on this task, for example *12:05*, or *1:02 h* from one hour on. It adds up over all the times you opened the task.

- The timer starts when you open the task.
- It pauses by itself after 3 minutes without input (typing, clicking, moving the pointer, scrolling or selecting text) and while the tab or window is in the background. It then reads *auto-paused* and goes on with your next input. The 3 minutes before an automatic pause still count as working time, as reading time.
- Click **Pause timer** for a break. Input does not restart it; **Resume timer** or a change to your work does.
- A submitted or paused task shows no timer.

The project lead sees only sums per text and task type, never your single work periods. The research export lists the periods under your pseudonym.

## Mark text and add a finding

What for: record a term that the text mentions.

1. Select the words in the text with the mouse. With the keyboard: click before the first word (or press Tab until the text has focus), hold Shift and move with the arrow keys.
2. The panel **New finding** shows the marked text. To adjust it, drag the edge handles at its start and end, or focus a handle and press `←` or `→`.
   - On a phone, the text stays where it is and a **New finding** bar appears at the bottom of the screen. Tap **Choose term** to go on to the term search, or **Discard**. On a phone held sideways there is no bar: the panel **New finding** with the term search stands beside the text.
3. **Search term** is already filled with the marked words, and the hits are listed under **Terms**. Change the words, or type a code such as `HP:0001250`, if the right term is not among them. A code with letters or dots, such as `E11.621` or `ICD10CM:E11.621`, also goes straight to its term when your project's ontology has it.
4. Press Enter to add the top hit, or click a hit. Enter adds nothing when the top hit is a **Weak match**: click a hit, or choose it with `↓` and press Enter.
5. The finding is created with the project's prefilled values. [Confirm or change them](#set-values-and-confirm-defaults).

To drop a mark without adding a finding, click **Discard** or press Esc.

To look the marked words up elsewhere, for example in a web search, click the copy icon (**Copy text**) right after them or press `Ctrl+C` (`Cmd+C` on a Mac). Both copy the marked text of the new finding, or the selected (otherwise the first) mention of the selected finding or tool proposal, always in full and on one line: line breaks become spaces, and parts of a mention with words in between are joined by a space. Right after you mark text, `Ctrl+C` copies the whole marked text, although **Search term** holds it selected and may show only its first 80 characters. Text you have selected in a field yourself is copied as usual. Text you select in the text itself is copied as it stands, line breaks included, without the colours of the marks. Once copied, the icon shows a check for a moment; if the clipboard fails, a warning. The copy icon is also at each mention under **Mentions**.

## Search a term

What for: find the right ontology term quickly.

1. Press `/` or click **Change term** to focus the search.
2. Type a name or a code. Hits appear in the list **Terms**.
3. Move with `↓` and `↑`, or point at a hit (pointing skips a **Weak match**). On a phone or tablet, tap a hit to take it; a swipe that scrolls the list does not change the active hit. Below the hits, the full definition of the active hit is shown; in a narrow window, scroll down to it. Read it, then press Enter or click the hit to take it, or press Esc to cancel. Enter and a click take the hit at once.

Search options:

- To search only modifier terms (severity, onset, …), switch on **Modifiers only**, or type `mod:` before the word.
- Some projects show codes without the ontology prefix, for example `N18.1` instead of `ICD10CM:N18.1` (a lead's setting, see [Show codes without the ontology prefix](lead-settings.md#show-codes-without-the-ontology-prefix)). Point at a code to see it in full.
- The language of the text is searched too. To search names in other languages, click the language button next to the field (it lists the languages searched, for example *EN, DE*) and tick them under **Search languages**. English names are always searched.
- Hits tagged **Modifier** are modifier terms. Use one as a finding only if it names the finding itself; otherwise add it under **Modifiers**. Obsolete terms cannot be chosen.
- Hits tagged **Weak match** do not match your words closely: at least one word is not at the start of a word of the name, even allowing for a typo or a plural. They are listed last, and Enter takes one only after you choose it with `↓` or `↑`. If all hits are weak, the line under the field says "no close match".

The search compares the words you type with term names and synonyms, letter by letter; it does not understand what they mean. Terms whose name or synonym equals your words come first. Next come terms whose name or synonym contains all your words, those with the fewest other words first. Other similar terms follow in a shuffled order, weak matches last, so the best one is not always on top. Read the hits before you choose one. If nothing matches, try another word or a synonym, type a code or switch search languages.

## Browse the ontology tree

What for: pick a broader or narrower term than the one you have, or look at the neighbours of a term before you decide.

1. Select a finding and click **Show in tree** (the tree icon next to the term's name). The **Ontology tree** opens at the current term.
2. Click a term in the tree. Its **Synonyms**, **Translated names** and other parents (**Also under**) are shown.
3. Click **Use this term** to give the selected finding this term.
4. Click **Close tree**.

**Show in tree** is also there where you cannot, or not yet, change a term. The tree then opens only to look: a note under its header says so, and clicking a term only shows its details.

| Where | **Show in tree** opens the tree at | Taking a term |
| --- | --- | --- |
| A proposal you have not decided yet | the proposed term | **Use this term instead…**, then **Confirm**: you get a copy with that term, as with **Edit & Replace**, and the proposal reads **Replaced**; the confirmation says so, for example *Proposal: decide as Replaced with Seizure (HP:0001250)* |
| A hit of the term search of a **New finding** (next to the definition of the highlighted hit) | that hit | **Use this term instead…**, then **Confirm**: the new finding gets the term, as if you had chosen the hit, for example *New finding: choose Seizure (HP:0001250)* |
| A reference, other people's findings in a consolidation, a decided proposal, or your own finding in a submitted or read-only task | its term | not possible: there is no button |

The confirmation names what happens; **Cancel** or `Esc` closes it and changes nothing. Nothing changes until you click **Confirm**. On a proposal, the confirmed term is one change: one **Undo** takes back the copy and its term, and the proposal is open again.

In a wide window the tree sits under the annotation panel. To give the tree more or less room, drag the divider between the two (**Resize ontology tree**) up or down, or focus it and press `↑` or `↓`. A double click or `Enter` restores the usual split. The height is kept in this browser. Opened from a hit of the term search, the tree leaves the panel enough room for the search field and the first hits (at 1280 × 720 it is a little lower than otherwise), and the panel scrolls to that hit if it is further down.

In a low window (for example 1280 × 600) the open tree takes the whole right column. The annotation panel shrinks to one line above the tree: the marked words and the term of the finding, or of the proposal or reference the tree was opened from. **Use this term** changes the term in that line too. **Show finding** brings the whole panel back above the tree, with the divider; **Hide finding** gives the tree the column again. When you close the tree, the panel is back as before.

On a tablet or a phone held sideways, the tree stands in place of the annotation panel, beside the text. The selected finding stays marked in the findings list and in the text. Close the tree to bring the panel back.

To give the tree more room, click **Hide details** next to the name of the term below the tree: only its name and code stay, on one line. **Show details** brings the definition, synonyms and other parents back. Your choice is kept in this browser.

The tree follows your work: select another finding, a proposal or a reference and it opens at its term, with the button that fits there. After **Use this term** it stays open and marks the new term as the current one; after **Confirm** it stays with the finding that now has the term. While you search a term for a new finding it steps aside and comes back afterwards, unless you opened it from a hit of that search. Clear the selection, or select something without a term, and it closes.

## Set values and confirm defaults

What for: record the context of a finding: whether it is present, who has it and when.

1. Select the finding. The section **Values** lists each value field, such as the assertion (**Present**, **Absent**, **Uncertain**) or the experiencer (**Patient**, **Family member**, …). Press `v` to jump there with the keyboard.
2. Read the passage in context. "No seizures" is **Absent**; "his mother has seizures" is not the patient.
3. To change a value, choose another one. Value fields with few values are buttons; others are a dropdown.
4. Values the project prefills are tagged **Default**. They count as not confirmed until you confirm or change them. If all shown values are right, click **Confirm defaults** or press `d`. This confirms every default of this finding. To confirm one default only, click its highlighted button on a button field, or **Confirm** next to a dropdown field.

Findings with open defaults show **Defaults to confirm** in the list.

![A new finding on “seizure”: under Values, Present, Patient and Current are tagged Default, with the Confirm defaults (3) button above them](images/annotator-finding-values.png)

## Manage mentions of a finding

What for: link a finding to every place in the text that supports it.

1. Select the finding.
2. Use the action you need:
   - **Add mention**, then mark the text: adds another place. Esc cancels.
   - **Add segment** on a mention, then mark the text: adds a second piece to the same mention, for words that are apart.
   - Drag a mention's edge handles, or focus an edge and press `←` or `→` (`Ctrl+←` / `Ctrl+→` moves by word): resizes it.
   - **Move to a new finding**: gives one mention its own finding with the same term and values. The new finding is selected, so you can change it right away; modifiers stay with the original finding.
   - **Remove**, then **Yes, remove**: detaches the mention.

You cannot remove the last mention when the project requires a text span. If the project allows findings without a span, enter a reason in the note first. Until then **Remove** is greyed and says why when you point at it, focus it or press it, for example *This project requires a text span for findings.* In a submitted or read-only task nothing can be changed: **Add mention**, **Add segment**, **Move to a new finding**, **Remove** and **Delete finding** are not shown, the values show the chosen one on a grey band without the colour of a choice, and the note is shown on a grey band, not as a field to type in. On a copy made by **Edit & Replace**, **Back to the proposal** takes you back to the proposal.

## Add a finding without a text span

What for: record a finding that the text implies but does not state in one passage.

Before you start: the project must allow findings without a text span. Otherwise the button is greyed and says *This project requires a text span for findings.* when you point at it, focus it or press it.

1. In the **Findings** header, click **Add finding without a text span**.
2. In the panel **New finding without a text span**, fill in **Reason for no text span** (if the project requires a reason).
3. Search and choose the term. If you chose the term first, click **Add finding**.
4. The finding is listed with a **No text span** badge in the findings list, and the submit dialog reminds you before you submit.

Click **Cancel** to stop. The reason is kept as the finding's note.

## Change term, note or delete a finding

What for: correct a finding you made.

1. Select the finding.
2. Use the action you need:
   - **Change term**, then search a new one: changes the term and keeps the mentions. The search starts with the words of the first mention, as for a new finding; type over them to search something else.
   - **Note**: type a comment. It is saved with the finding and the lead can read it.
   - **Delete finding**, then **Yes, delete**: deletes the finding and all its mentions. The message that follows offers **Undo**. Undo puts the finding back with its mentions, values, note and modifiers.

A deleted finding can also be put back later with **Undo** in the header, see [Undo, redo and reset your changes](#undo-redo-and-reset-your-changes). A restored carried finding may need a new check.

If a term has become obsolete, the panel says so. Change the term or delete the finding.

## Add modifiers to a finding

What for: add severity, onset, pattern and similar details to a finding.

1. Select the finding. In **Modifiers**, click **+ Add modifier…**, type into **Search modifier** and choose the modifier.
2. Recommended: to link the modifier to the words that state it, click **Link a text span** and mark the text. The span is linked as soon as you let go of the mouse (with the keyboard: of `Shift`); you do not need to press Enter. Esc or **Cancel** stops without a change.

Every modifier row names the modifier and its code, for example *Severe · HP:0012828*, followed by the linked words. The line *Modifiers:* in the findings list names the codes too, as do the text view and the consolidation. A modifier without a linked text span is flagged in the findings list with a **Modifier without text span** badge and *(no text span)* next to the modifier, in the finding's details with *no text span* (also in a read-only task), and raises an acknowledgeable warning under **Modifier warnings** when you submit. On a rejected or replaced proposal nothing is flagged: it is not submitted.

You can also start from the text:

1. Mark the words, for example "severe", and pick a modifier hit.
2. The panel asks which finding it belongs to. Click the finding in the list or in the text. The nearest ones are listed under **Nearest in this sentence:**.
3. If the modifier names the finding itself, choose the option to use it as the finding instead.

If the modifier's words lie inside the finding's text span, for example "severe" in "severe periorbital oedema", a box under **Modifiers** offers to take them out of the span. It shows the span now, with the words that go struck through, and the span after. Click **Exclude from span** to apply it; the finding then marks the remaining words, in two parts if the modifier was in the middle. Click **Keep span** to leave the span as it is. **Undo** in the message or in the header takes the change back.

You can take up the offer later. When you open a finding and one of its modifiers still lies inside its span, that modifier's row shows a small link *In span · Exclude*. Click **Exclude**, or choose **Exclude from finding's span** in the row menu: the same box opens. There is no link and no menu item when the modifier covers the whole span, would cut a word in half, or the mention has imported negation cues. A tool proposal's span is never changed: once your change makes the copy, the offer is for the copy.

To change a modifier later, open its row menu: **Link a text span…**, **Remove text span**, **Exclude from finding's span** or **Remove modifier**. A removal can be undone with **Undo** in the message or in the header. On a modifier with a span, **Link a text span…** reads **Change text span…**. While the editor waits for the new words, the finding's own edges cannot be dragged, so the finding's span stays as it is.

A tool proposal's modifiers change the same way while the proposal is open; see [Review tool proposals](#review-tool-proposals).

## Undo, redo and reset your changes

What for: step back through your own changes before you submit, or start the round again.

- **Undo** and **Redo** in the header step back and forward one change at a time. One change is one action: adding, deleting or moving a finding, changing its term, text span, a value, a modifier or the note, or deciding a proposal. A note counts once it is saved. Values you change on one finding in quick succession are saved together, so they are one change. Point at the button to see the step, for example "Undo: delete finding Seizure".
- `Ctrl+Z` (macOS: `Cmd+Z`) undoes, `Ctrl+Shift+Z` (macOS: `Cmd+Shift+Z`) or `Ctrl+Y` redoes. Inside a text field these keys undo your typing instead.
- **More** › **Reset all my changes…** returns the task to how this round started, after a confirmation: the tool proposals are all open again, the carried findings are back as they were, or the task has no findings. The reset is one step, so **Undo** brings your changes back. While nothing has changed in this round, the item is unavailable and says so.

Every undo, redo and reset is saved like any other change, and the history stays after a reload. A new change after an undo drops the steps you could redo. Undo and reset are not available after submitting, in a paused or read-only task, or in a consolidation.

## Turn a standalone modifier finding into a modifier

What for: fix a finding that is really a modifier of another finding.

1. Select the finding. A warning says it is a modifier term.
2. Click **Turn into modifier…**.
3. Click the finding it belongs to. The list marks candidates with **Becomes a modifier of the finding you choose**.

## Work in several layers

What for: work in projects with more than one layer (for example two ontologies). With one layer this panel is not shown.

1. Open **Layers & Ontologies** in the findings list.
2. Use the visibility toggle next to a layer to show or hide it. Layers tagged **Reference** are read-only.
3. Click **Activate** on the layer you want to annotate. **Locked** layers cannot be edited.
4. Choose the **Annotation type** for new findings.

## Review tool proposals

What for: check a tool's proposals one by one and add what the tool missed. Your mode reads **Annotate from proposals**.

Tools make mistakes. Check every proposal as if you had marked it yourself: the marked text, the term and every value. Negations are a common error: a proposal for "Keine Krampfanfälle" (no seizures) with **Present** is wrong.

1. The list **Review Proposals** shows every proposal. Your additions are under **Your own findings**.
2. Select a proposal, or move with `j` and `k`. The text shows where it was found. On a phone, where the details replace the text, the details show the sentence around the quoted passage, with the passage marked.
3. Check the marked text, the term and each value. To see the broader and narrower terms of the proposed term, click **Show in tree** (the tree icon) next to it; to replace the term with one from the tree, click **Use this term instead…** and **Confirm** (see [Browse the ontology tree](#browse-the-ontology-tree)). To look the passage up elsewhere, click the copy icon (**Copy text**) next to the quoted passage in the details, or press `Ctrl+C` (`Cmd+C` on a Mac): both copy the passage of the selected proposal, as for a finding ([Mark text and add a finding](#mark-text-and-add-a-finding)). A proposal with several mentions has the copy icon at each.
4. Decide:
   - **Confirm**: the passage, term and all values are right. Values tagged **Defaulted** were not set by the tool but prefilled; Confirm accepts them as shown, so check them too.
   - **Reject**: the proposal is wrong and nothing should replace it.
   - A wrong or missing modifier: change it right in the proposal's **Modifiers**, with **+ Add modifier…**, **Remove modifier** or **Link a text span…**, as on your own finding. The line *A change makes your copy of the proposal (Edit & Replace).* says what happens: the first change makes your copy (as **Edit & Replace** does), the change goes to the copy, and the proposal is **Replaced**. The copy's details open with the line *Your change made a copy; the proposal is decided as Replaced.* and **Undo**, which takes back the copy and the change together: the proposal is open again. For **Link a text span…**, the copy is made once you mark the text. A decided proposal, or one with a copy, lists its modifiers without these controls. One exception: on a confirmed or unresolved proposal, a modifier without a text span keeps *no text span · Link a text span*, with the line *Linking a text span resets your decision and makes your copy of the proposal (Edit & Replace).* Once you mark the text, the editor asks **Replace existing decision?**; **Reset decision and edit copy** makes the copy with the linked span, and the proposal is **Replaced**.
   - **Edit & Replace**: the proposal is nearly right. You get an editable copy that replaces it; correct the term, values or text span in the copy. The copy is listed indented under its proposal in **Review Proposals**, as *Your copy*, with the line *replaces this proposal*, not under **Your own findings**. The row shows *No changes yet* or what you changed, for example *Assertion: Present → Absent*; a note counts as soon as you type it. The proposal reads **Being replaced** until the copy differs, then **Replaced**. In the details, the editor names the proposal it replaces and what you changed. Changes are saved as you edit: once the copy differs, click **Next open proposal** to move on to the next undecided proposal (the line above the details says, for example, *Replaced Seizure. Next open proposal: 2 of 5*), or **Back to the proposal** to view the replaced proposal (which reads *Replaced by* with the term and your changes). While the copy has no changes yet, only **Discard copy** is shown: clicking it removes the copy without asking and opens the proposal again. Confirming a default in the copy changes no value, so the proposal is not replaced by that alone. While the copy exists, the proposal's button reads **Open your copy**.
   - **Unresolved**: only if you really cannot decide; the other three decisions are the normal case. Write a **Reviewer note** saying why, then click **Save decision**. Until you save, the panel reads *Unresolved decision not saved yet.*; without a note, **Save decision** is greyed and says *Enter a reason first.* The proposal is submitted with your note and a reviewer flag. It does not block submitting. Another annotator's Confirm does not settle it: the finding does not count as agreed, and whoever decides, the consolidator or the lead, sees your flag and note. Only **Confirm** confirms a proposal's prefilled values: on an unresolved proposal they stay recorded as defaults, and its row shows **Defaults not confirmed**. The result line under **Your own findings** counts such a proposal as unresolved, for example "1 confirmed proposal, 1 unresolved proposal, 1 own finding".
5. After each decision, the next open proposal is selected. Press `k` right after a decision to go back to it.
6. When all proposals are decided, read the whole text again and add findings the tool missed: mark text that has no proposal, choose the term in **New finding** and set the values, as in [Mark text and add a finding](#mark-text-and-add-a-finding). Your additions appear under **Your own findings**, next to the proposals.

To undo a decision without a copy, click **Reset decision (open)** or press `0`.

To drop your copy, click **Discard copy**, in the copy's details or in the proposal's details, or press `0` on the proposal. The copy is removed and the proposal is open (**Pending**) and selected again. A copy without changes goes at once. A changed copy asks first and names the changes you lose; click **Discard copy** to confirm or **Keep editing** to keep it.

**Unresolved** is a flag for the lead, not clinical uncertainty. For clinical uncertainty ("possible seizures"), use the value **Uncertain**.

A lead may correct the text span or a modifier's span of a proposal you confirmed or marked **Unresolved**, and then reopen your task. The proposal keeps your decision, and the lead's correction is listed under it as your copy, so the proposal reads as one finding with the corrected span. Submit it as it is, or decide again: **Reject** drops the proposal and the correction; **Edit & Replace** continues from the corrected copy. If you delete the copy, the correction is gone and the proposal is open again, so you decide it anew.

![The tool proposed “Keine Krampfanfälle” (no seizures) as Present. The annotator chose Edit & Replace: the editable copy keeps Seizure and sets the assertion to Absent](images/annotator-proposal-review.png)

## Review carried findings

What for: check findings that were carried over from an earlier round, for example after you continued from your submission, or after the text changed and your work moved to the new version. When a lead reopens your submission, nothing is carried: you continue on your submitted work as it was.

1. The toolbar names the round, for example *Round 2, continued from Round 1*, or reads **Review carried findings**. The progress line counts checked findings.
2. Click **Next unchecked** (or press `n`) to select the next finding marked **Check needed**.
3. Read **What to check**: the text span, the values or the note. For a finding without a text span the note is listed as its **Reason for no text span**. Carried values are not confirmed.
4. Optional: to see the finding as it was, click **Show original evidence**. It names who made the finding; in a consolidation of a project that hides annotator names, it reads *Annotator A*, *Annotator B* and so on.
5. If it is right (after any edits), click **Mark as checked** or press `c`.
6. If it does not apply to this text, open **Does not apply…**, give a reason and click **Dismiss**.

If you change a finding after checking it, it needs a new check. The (?) next to **Mark as checked** says so too.

In a task from proposals, your decisions on the proposals are carried to the new version: accepted, edited and added findings come along, and only those in a changed passage, or without a matching proposal in the new version, are marked **Check needed**. A proposal you rejected that has no counterpart in the new version is dropped. One you left **Unresolved** keeps its note.

A row **Not on this text** means the finding could not be placed in this text. Select it and choose one: **Mark in text**, **Link to an existing finding**, or **Dismiss with reason…**. A finding re-created with **Mark in text** keeps the original's term, values and note. Both rows then read *Linked to …*, also after you reload the page; the carried finding still needs **Mark as checked**.

### See what changed since the earlier version

When the carried work comes from an earlier version of the text, for example after **Carry to v2…** or **Handle text change…**, the line above the text offers **Show changes since** v1 (with the number of that version). It is off by default.

1. Tick **Show changes since** v1 (or press `Space` on it). Each changed passage gets a dashed frame, and added text is underlined. The line next to it counts the passages, for example *1 passage changed*.
2. Click **Next ›** or **‹ Previous** to scroll to the next or previous passage; it gets a solid frame and the line reads, for example, *1 passage changed · 1 of 1*.
3. Where text was removed, a small **−** marker stands in the text. Point at it or move to it with `Tab` to see the earlier wording, with the removed words struck through. `Esc` closes it. On a phone or tablet, tap the marker: the earlier wording stays until you tap the marker again or tap somewhere else.

The marks are only shown over the text: the text stays exactly this version, so you can mark text, add or re-create findings and check carried findings as usual while they are on. A changed sentence the tool did not propose a finding for may need a new finding. The marks compare the two versions word by word, while **Check needed** is decided from the exact characters under each finding, so a finding inside a marked passage is not always marked **Check needed**, and the other way round. Untick the box to hide the marks.

![A carried finding with What to check and the Mark as checked button](images/annotator-carried-finding.png)

## Re-create findings after a text correction

What for: move your findings to the corrected text after the text got a new version, for example from a translation review, a lead's correction or an upload, and your task moved to it. The toolbar reads **Check after text change** while findings are marked **Check needed**. This works the same in a task from proposals: only findings in changed passages need you; your other decisions on the proposals are already carried. In a task from proposals that starts on the corrected text, the panel also lists the tool's proposals whose words the correction changed, even when that was every proposal; one that nobody re-created stays listed after a further correction of the text, with the words it was proposed on.

1. The panel **Needs review after the text change** lists the findings to place again, one row each: the term, the words it was on, and its values when they differ from the defaults. Each item is also marked in the text with a dashed frame: where its words are now, or the new wording that replaced them. Point at a mark to see the term and the old words. Clicking a mark selects its row; clicking the term in a row scrolls the text there.
2. If the words are still in the corrected text, for example in a sentence that was only reordered, the row offers **Use this location**. One click re-creates the finding there with its term and values and completes its review. If the words occur more than once nearby, **Next place** next to it, which shows the count, for example *1 of 2 ›*, moves the offer to the next one. Two findings on the same words each get the offer.
3. Otherwise, or to use other words, click **Mark in text** and mark the supporting text in the corrected version. A row that reads *now “…”* names the new wording in place of the old words; *not found in the corrected text* means there is no reliable place, and the text only scrolls near it. Check the term, then click **Save re-created finding**. You can choose a different term below.
4. After each item the next one is selected, in the panel and in the text, and its first action has the focus. Press `N` to move to the next item yourself, `Shift + N` to go back.

Saving completes the review of the item. Values the tool defaulted stay marked **Defaults to confirm**, as on any finding. Only where the project requires chosen values does the saved finding open first: confirm or change its values, then click **Complete text-change review**. A later change to a re-created finding needs **Complete text-change review** again.

If the finding no longer fits, click **Dismiss…**, fill in **Reason for dismissal** and click **Save dismissal**. **Show text change** in a row shows the reason, the original and the current context, and the changes between them. The current context marks the place the row offers, or the new wording; the changes are compared around those words, so a reordered sentence does not pair unrelated words.

To see which passages the correction changed, tick **Show changes since** v1 above the text ([See what changed since the earlier version](#see-what-changed-since-the-earlier-version)).

### After a typo fix by the lead

When the lead fixes only spacing or a typo in a text you already submitted (a typo fix, without a review), your annotation can move to the new version by itself: when every one of your findings is placed on the new text without doubt and no number in the text changed. You do nothing. In **My tasks** the text then shows its new version, for example *case-0465 de v2 corrected*, as **Submitted**, with the day you were assigned; the task on the old version is gone. The task keeps the time you submitted, in its *Submitted* status and in **My submissions**. **View** shows the corrected text with your findings, placed on it, and the round reads *Round 1, moved to v2 after a typo fix*; your findings are not shown as carried findings to check, as you checked nothing. **Show changes since** v1 shows what the lead changed. It is still your annotation: nothing was added or removed. If a finding marked words the lead changed, or a number changed, your annotation stays on the old version and the lead moves it the usual way; you then check the carried findings ([Review carried findings](#review-carried-findings)).

### After a correction by the lead

A lead may fix a small formal error in an annotation you submitted without reopening your task: a mention one word too long or too short, a modifier linked to its words, or an exact duplicate removed. You do nothing. Your original submission stays, and the project's agreement statistics still compare it; where the lead compares the annotations of one text to choose its final result, your corrected version is compared.

- **My tasks** says it under the submitted task, for example *Editorial correction by Project lead on 2 Dec, 10:14: Trim the full stop*; after several corrections *Corrected 2 times by a lead, last by …*.
- **My submissions** in the task lists the corrected version with the same line; **View** opens it.
- **Submissions** in the text view lists your original and each corrected version, all with the time you submitted. A corrected version says *Corrected by a lead, 2 Dec, 10:14* and the reason; only the newest is *latest*. In the text view's list of annotations to show, it reads, for example, *My annotation, from scratch, 1 Dec, 15:52, corrected by a lead 2 Dec, 10:14*.

## Submit the text

What for: hand your finished work to the lead.

Before you start: submitting says you checked the whole text for further findings, not only the ones you marked. See [When is a task done?](#when-is-a-task-done).

1. Click **Next open item** to jump to things that still need attention.
2. Click **Finish & submit text**. While items are open, the button shows how many. The full editor of a consolidation has no submit button; see [Work in the full editor](consolidator.md#work-in-the-full-editor).
3. A dialog named after the text, for example *Submit CASE-1 en?*, first counts the findings and names those you left **Unresolved**, for example *34 findings, 1 unresolved, nothing open.* Then it lists what is still open: **Carried findings to check**, **Findings that need attention**, **Findings after text correction**, **Proposals not decided**. Click **Go to** to fix an item.
4. When nothing blocks, click **Submit text**. If only warnings are left, the button reads **Submit with** and the number of warnings; see [Confirm values and acknowledge warnings](#confirm-values-and-acknowledge-warnings-in-the-submit-dialog) first.
5. The next open task opens, preferably one of the same kind (another review after a review), or **My tasks** if none is left. It is the first such task in the order of **My tasks** ([See your tasks](getting-started.md#see-your-tasks)). Paused tasks are passed over. To see what you sent, click **View result** in the message.

The task is now read-only. To change it later, [start a new work round](#start-a-new-work-round) yourself under **More** › **Work rounds**; you do not need the lead for that. The submit dialog says the same.

## Confirm values and acknowledge warnings in the submit dialog

What for: finish prefilled values and modifier warnings without leaving the dialog.

Check each value before you confirm it. **Confirm as shown** says "I checked this value and it is right"; it is not a way to make the warning go away. A value you leave unconfirmed is submitted as shown, but recorded as *defaulted*, not chosen. The lead and the export see this difference.

1. The group **Modifier warnings** comes first. It lists, for example, a modifier without a linked text span (*Severe has no text span.*), a modifier used as a finding or two severities on one finding. Click **Go to** to fix one: for a modifier without a text span you land on its **Link a text span**, also on a confirmed proposal. If allowed findings without a text span are present, a notice names how many before you submit.
2. The group **Values not chosen yet** lists findings with prefilled values. When both groups are there, a line above them names both, for example *Warnings: 1 modifier warning, 4 findings with values not chosen yet.* The dialog scrolls as a whole; scroll down to see every row.
3. Click **Go to** to check a finding in the text and change a value. If the shown values are right, click **Confirm as shown** on the row, or, with more than one row, **Confirm all as shown**.
4. Click the submit button. Warnings you leave are submitted as they are; the group **Values not chosen yet** says so in one line.

If the project requires chosen values, unconfirmed values block submitting instead of warning.

![The submit dialog with the Values not chosen yet group](images/annotator-submit-dialog.png)

## View your submissions

What for: look at what you submitted earlier.

1. Open the task. On a narrow screen, switch to **Details**.
2. Under **My submissions**, click **View** next to a round.
3. The dialog **Historical submission** shows the findings, values, notes and decisions of that submission.
4. Click **Close**.

## Start a new work round

What for: change your work after you submitted it, or start over. A submission itself never changes; a new round replaces it once you submit the round.

1. Open the task, then open **More** and choose **Work rounds**.
2. The table **Rounds** lists each round with its state and submission. **You are here** marks the current one; **Open** opens another.
3. Under **Start a new round**, choose one:
   - To continue from your work: choose the submission under **Continue from**, read what the dialog says will happen, and click **Continue from this submission**. Your findings are carried into the new round, and each must be checked again ([Review carried findings](#review-carried-findings)). You can do this yourself; you do not need the lead.
   - To start over: click **Start empty round**. The new round has no findings. This button is there only while the task has no round and no submission yet. After a submission, only your lead can restart it: [report a text problem](#report-a-text-problem) and ask for a restart. The new round has none of your findings; a task from proposals starts again on the newest tool proposals, all open.
4. Click **Close**, make your changes and [submit the text](#submit-the-text) again.

What happens to your earlier work:

- The earlier round stays in the history and is marked *Replaced by Round 2* (or the next number). Starting a round does not change the final result.
- Your earlier submission no longer counts as submitted. Your task shows **Open** in **My tasks** again, with **Continue**, and the number after **My tasks** in the sidebar counts it again.
- The lead sees your task as not submitted, and a new consolidation cannot start from the replaced submission. The lead can still read it.
- If the lead had already accepted your earlier submission as the final result, the lead is asked to review that choice.
- You must [submit](#submit-the-text) the new round to hand in your work again.
- While your submission is being consolidated, you cannot continue from it. The dialog then shows no choice and no button under **Start a new round**, only: *Your submission is being consolidated, so you cannot continue from it now. Ask your project lead.* The lead can finish the consolidation or withdraw it; after that the dialog offers your submission again.
- In a task from tool proposals you cannot continue from a submission yourself. The dialog says: *In a task from tool proposals you cannot continue from a submission yourself. Ask your project lead to start a new round.*

## Ask the lead

What for: ask the project lead a question about the task you are working on, for example whether a translated term is right, or whether a finding is meant as negated. It is offered in a translation review, an annotation and a consolidation. Your task stays open: you keep working and decide yourself once the lead answers. If the text itself is unusable, use [Report a text problem](#report-a-text-problem) instead; each dialog names the other.

1. Optional: select the passage you ask about.
   - In a translation review, select it in the translation.
   - In an annotation, mark it in the text, or select the finding (or proposal) it is about.
   - In a consolidation, select it in the text, or select the group it is about.
2. Open the dialog:
   - In a translation review, click **Ask the lead…** in the header, or **Ask the lead…** under **Questions to the lead** in **Your review**.
   - In an annotation, open **More** and choose **Ask the lead…** (below **Report a text problem…**).
   - In a consolidation, click **Ask the lead…** in the header.
3. Write **Your question**. **Passage you ask about (optional)** holds the passage you selected. In a translation review, write in **Your wording for this passage (optional)** how you would put it; the lead can take it into your text with the answer. An annotation and a consolidation have no wording field: a text span is not text to replace.
4. Optional: tick **Pause my task until the lead answers** if you cannot go on without the answer.
5. Click **Send question**.

With **Pause my task until the lead answers** ticked, your task is paused as soon as you send; your edits are saved first. The banner reads *Paused until the lead answers your question* followed by your question (up to three lines on a phone; **Show more** shows the rest). The lead's answer opens your task again, also while you stay in it: as soon as your bell shows the answer (within about a minute). To go on without waiting, click **Resume my task…** on the question under **Questions to the lead**, write **Why can you continue?** and click **Resume my task**: the question stays open and the lead can still answer it. A question is not a text problem: **Report a text problem** does not count it.

Above the review (in an annotation, above the text; in a consolidation, above the groups), a notice keeps your question in sight: *Your question “…” waits for the lead's answer. You can keep working.* (a question that pauses your task has the paused banner instead). When the lead has answered, it reads *The lead answered your question “…”.*; click **Show the answer** to go to it under **Questions to the lead**. **Show the answer** or closing the notice marks the answer as read, and **My tasks** then no longer shows *Answer from the lead* at the task.

**Questions to the lead** lists your questions: *Waiting for the lead's answer*, then *Answered by the lead* with **Answer from the lead**. In a translation review it is in **Your review**. In an annotation it is at the end of the findings panel (**Findings** on a phone), and in a consolidation below the groups; there it appears once you asked a question. The notice *Question sent. …* above the list goes once the lead has answered. In a translation review, if the lead took your wording, it reads *The lead put your wording into your text.*; click **Show it in my text** to select it in your text. Check it and submit your review as usual. If you had changed that passage meanwhile, so that your text was kept (see below), it reads *The lead chose your wording. It is not in your text now: you changed that passage.*, and **Show the lead's wording** shows the notice with the wording again.

You can keep typing while the lead answers: nothing you type is lost. When the review is open, the wording comes into your text as soon as your screen learns of the answer (when you come back to the window, when your bell shows the answer, within 15 seconds, or with your next save), and your other edits stay. A notice says *The lead's wording is in your text now: …*. If you changed the passage yourself meanwhile, your text wins: the notice *Your text was kept* names the lead's wording, and **Use the lead's wording** puts it in place of your version with one click. The line above the button names the version it replaces, for example *Replaces “low muscle tone” in your text.*; a rewrite into several words is replaced as a whole. If the review was changed elsewhere in another way, for example in a second window, the status reads **Conflict** and you choose: **Keep my text** saves your text over the other change, **Load the saved review…** discards your edits here.

## Report a text problem

What for: tell the lead that the text cannot be annotated as it is, for example cut off or the wrong text. For a question or a doubt, for example about the translation or a finding, use [Ask the lead](#ask-the-lead): it does not pause your task, and the dialog says so. For questions about the rules, ask your lead directly instead. For an error message, a crash or something that does not load, use [Report a technical problem](getting-started.md#report-a-technical-problem): it goes to the administrators and does not pause your task.

Before you start: a report pauses your task. You cannot save or submit until the pause is released. Your saved work stays.

1. Open **More** and choose **Report a text problem…**. In a translation review or consolidation, use the button **Report a text problem** in the header.
2. Describe the problem under **What is the problem?**. Only you and project leads can read it.
3. Click **Report and pause my task**.

While your task is paused, and after you submitted it, the menu item reads **Text problems**, for example *Text problems (Paused, 1 open)*. The dialog is named after the text, for example *Problems with CASE-1 de*. It lists **Your reports** and offers **New report**.

## Resume a paused task or withdraw a report

What for: continue work after a report, or take a report back.

A paused task shows a one-line banner *Task paused: …* above the text with the reason. Click **Show more** to read all of it, **Show less** to fold it again. A term search in a task that was paused while you had it open is answered with the reason of the pause, not with terms.

1. Open **More**, then **Text problems**. Your report card shows its state and your task's state.
2. Choose one:
   - To continue: click **Resume my task…**, fill in **Why can you continue?** and click **Resume my task**. The card confirms it, for example *Resumed. The report stays open.*, and the dialog shows *Your task: Active*. The report stays open for the lead.
   - To take the report back: click **Withdraw report…**, fill in **Why are you withdrawing it?** and click **Withdraw report**. Your task is no longer paused by this report.

When the lead answers, the task shows a banner with **Open the answer**, and **My tasks** shows **Answer to your report**. If a project lead paused the task, only a project lead can release the pause.

### A task paused by the lead

The lead can pause the work on a text, for example while the text is being clarified. Your task stays in **My tasks**, marked **Paused by lead** with the lead's reason. You can open and read it; a banner *Paused by lead: …* above the text gives the reason. You cannot save or submit until the lead releases the text. Then the mark goes away and you continue where you stopped. There is nothing for you to do meanwhile.

- If the pause arrives while you have the task open, the next thing you do there (a term search, a saved change, a submit) is refused and the banner appears. In a narrow window or on a phone, where one pane shows at a time, the **New finding** panel repeats the reason (*Paused by lead: … Nothing can be saved now. What you marked is kept until you leave the task.*), because the banner is above the pane you work in. Nothing you saved is lost. What you had typed but not saved stays on the screen until you leave the task; when you leave, the editor asks before it discards it.
- A task you are assigned on a paused text is paused from the start.
- A task can be paused by the lead and by a problem report at the same time. **My tasks** then shows **Paused** with the report's reason and **Paused by lead** with the lead's. Each is released on its own, and the task opens when neither is left: after you resume your report, the task may still be **Paused by lead**.
- Your submitted tasks are not paused.

## Review a translation

What for: check a machine or human translation before it is annotated. Your task is *Translation review*.

Before you start: your profile must contain your **Qualification** ([Edit your profile](getting-started.md#edit-your-profile)). A submitted review cannot be changed.

What to check: compare each paragraph with the source. Look for the problems the app lets you record:

| Category | Look for |
| --- | --- |
| **Omission** | Something in the source is missing in the translation. |
| **Addition** | The translation says something the source does not. |
| **Negation or certainty** | "no", "possible", "suspected" lost or changed. |
| **Number or unit** | Numbers, doses, units, dates. |
| **Anatomy or laterality** | Body parts, left and right. |
| **Terminology** | A clinical term translated wrongly or too loosely. |
| **Problem in the source** | The source itself is wrong or unreadable. |

Then decide:

| Decision | Use it when | What happens next |
| --- | --- | --- |
| **Accepted unchanged** | The translation is right as it stands. | It becomes available for annotation. Annotation tasks already assigned open by themselves. |
| **Accepted with corrections** | You corrected it and it is now right. Editing chooses this for you. | Your corrected text is saved as a new text version, which is accepted for annotation. |
| **Rejected** | The translation changes the clinical meaning. | Not accepted. The lead decides: a new review, a correction or discarding it. Annotation tasks already assigned keep waiting. |

Not sure? Use [Ask the lead](#ask-the-lead) before you decide; your review stays open. **Query** is no longer a decision. Reviews submitted as **Query** before stay readable, with the lead's decision.

A problem in the source that does not affect the translation needs no question. Examples: a dose that looks too low but is what the source says, a footnote digit stuck to a year, a word broken by a hyphen at a line end. If the translation gives the source correctly, accept it (**Accepted unchanged**, or **Accepted with corrections** if you corrected something else) and put your remark in the **Rationale**. It is kept with your review. The lead reads the **Rationale** of every review, also of an accepted one, under **Translation reviews** in the text card and in the list of all translation reviews.

Steps:

1. Open the task. The **Source** is on the left, the **Translation** on the right.
2. Read the automatic checks band at the top. Click **Details** to see which checks failed and why.
   - The band may also read *More passages in brackets than in the source: 2 in the translation, 1 in the source*. Ontotator found this itself, on the version you review. A translation sometimes adds a second name in brackets, for example a lay term followed by the Latin or English term; one finding is then named twice. **Details** lists the passages. If the translation added one, remove it; your decision is then **Accepted with corrections**. If you are not sure, [ask the lead](#ask-the-lead). If the passages are right, decide as usual: this check asks for no rationale and is not counted in **My tasks**.
3. Type your corrections directly in the translation column. Your edits are saved as you type, and the decision switches to **Accepted with corrections**. Use **Show changes** to see your edits, also a double space you typed, and **Couple scrolling** to scroll both columns together. **Show matching paragraph** (`Alt+M`; on a touch-only phone the button shows no key) jumps to the paired paragraph.
4. Optional: to compare with another text, click **Compare** above the texts. With several texts to compare, it opens a menu. In the review of a later version (v2, v3, …), the first entry is the previous version ([Review a later version](#review-a-later-version)).
5. Under **Your review**, choose a **Decision** (or press `1` to `3`).
6. Fill in what the decision needs:
   - **Rejected** always counts as a clinically relevant change: choose at least one category and write a **Rationale**.
   - **Accepted with corrections**: tick **Clinically relevant change** if your correction changes the clinical meaning; then a category and a **Rationale** are required.
   - **Accepted unchanged** after a failed automatic check: say in the **Rationale** why the flagged difference is correct.
7. Click **Submit review…** (or press `Ctrl+Enter`), read what will happen, then click **Submit review**.
   - If the text has spacing errors or invisible characters, the confirmation says so, for example *2 typography hints in your text: double space (2).* Click **Show them** to see each place with a little text around it; spaces are drawn as dots. To fix them, click **Keep editing**. The line blocks nothing: you can submit all the same. It names a double space, a space before or a missing space after punctuation, spaces at the end of a line or of the text, tabs, invisible characters and a doubled full stop. It does not find two words run together or a grammar slip; read your corrections once more.
8. A message confirms the review, with **View result**. Your next open task opens on its own, another translation review first, or **My tasks** if none is left. If you also annotate this text and your review finished its translation, your annotation of the text opens instead and the message adds *Annotate this text now*. Finished means: the translation is accepted (with corrections, on the corrected version), every other translation of the text is accepted too, and no further review or decision of the lead is pending. After **Rejected** it does not come first.

On a wide screen, **Your review** is a column on the right. To give the texts more room, drag its left edge (**Resize review panel**), or focus the edge and press `←` or `→`; `Enter` restores the default width. **Collapse review panel** folds it to a narrow strip: the bar at the bottom then shows the decision and **Submit review…**, and **Expand review panel** or **Change ↓** opens it again. Width and folding are remembered in this browser.

In **My tasks** a submitted review names your decision under **Submitted**, for example *Your decision: Rejected*. When you open it, **Submitted review** lists the decision and **Status after this review**: *Accepted* after **Accepted unchanged**, *Reviewed; the corrected text was accepted as the next version* after **Accepted with corrections**, and *Reviewed, not accepted* after **Rejected** or **Query**. That is the status your review gave the version, not necessarily its status today: the lead may have decided since. If you also have an annotation task on this text that is ready to open (including on the corrected version), **Open my annotation task** in the bar returns straight to it.

A review submitted as **Query** before this change is decided by the lead. **My tasks** then shows *Answer from the lead* at your submitted review (tab **Submitted**). Open the task: above **Submitted review** you read what was decided, for example *The lead decided your query on 18 Nov, 10:12. Your text was accepted as v2.* (or *v1 was accepted as it is.*), and the lead's answer, for example *Answer from the lead: Yes, as proposed.*

A project lead who corrects a translation themselves sees only **Accepted with corrections**. When the lead corrects a translation that was already accepted, the corrected version is reviewed again: it then appears as a new translation review task, usually for you ([Correct a translation yourself](lead-results.md#correct-a-translation-yourself)).

#### Why the lead asked for this review

When the lead asked for the review with **Ask a reviewer to correct…**, or reopened a review you had submitted, the lead's words stand above **Decision**:

- *Second review requested by the lead on 17 Nov, 14:30: Check the dose in paragraph 2.* The same line is under the task name in **My tasks**.
- *Added by the lead on 17 Nov, 16:05: Paragraph 3 as well.* The lead can add to the reason while your review is open; each addition stands below the reason, with its date, here and in **My tasks**.
- *Reopened by the lead on 18 Nov, 10:00: The unit is mg in my copy.* In **My tasks** it stands under the task name, as the reason for a second review does; on a narrow screen it stands under the **Reopened** badge. Without a reason from the lead it ends with *No reason given.*

A reopened review starts again from the text of its version; your earlier decision is listed under **Previous reviews**.

#### Review a later version

What for: review a translation that already has an earlier version, for example a text the lead uploaded with **Upload a corrected text…** or corrected, or a version another reviewer corrected. The text name in **My tasks** and in the task ends with the version, for example *case-0101 de v2 corrected*.

The task shows the version you were given, not the first one:

- **Translation details** says how this version was made: **This version** (for example *Human translation*, *Machine translation, DeepL, deepl-2026-10*, *Corrected by hand*, *Corrected by the project lead*, *Corrected in a translation review* or, after a typo fix, *Typos fixed by the project lead on 17 Nov, 10:12* with **What was fixed**), when it was uploaded or corrected, the **Version before** and, for an uploaded text, what the lead recorded about who made it and when. The machine translation run of the first version is listed separately, for example *Translation run of v1*. On a phone the details open below the bar across the width of the screen.
- The line under the translation reads *Same as the version you were given (v2).* Your own edits are underlined against that version, and **Show changes** shows them.
- **Compare** shows what changed since the version before. Click **Compare** (with several texts to compare, choose *The previous version (v1)*): the third column, *Changes from v1 to v2*, shows this version with the removed passages struck through and the added ones underlined. **Close** hides it again.
- The automatic checks ran on the first version only. The band says so, for example *The automatic checks ran on v1, not on this version (v2). 1 automatic check failed on v1: Units added in translation.* **Details** lists the checks of v1. A check that failed on v1 is not counted in **My tasks** for this task, and **Accepted unchanged** needs no rationale because of it. Check yourself whether the passage is right in this version. Only the check for passages in brackets is made on this version itself.

#### Review a source update

If the source text was updated after the translation was made, **Source updates to review** appears above **Decision**. The **Source** column of the task still shows the original source.

1. Choose **Accepted unchanged** or, after correcting the translation, **Accepted with corrections**, and fill in what the decision needs.
2. Under **Source updates to review**, click **Review source update**.
3. Compare **Original source** and **Updated source** with **Current translation**. In the updated source, added text is underlined and removed text is struck through.
4. Click **Submit review and resolve source update**. This submits your review and resolves the source update.

**Submit review…** alone does not resolve a source update. If you use it with an accepting decision while one is open, the confirmation says so, for example *1 source update is not reviewed.*, and offers **Review source update**, which opens the comparison. **Submit without the source update** accepts the translation against the original source and leaves the update open: the submitted review can then no longer resolve it, and the lead has to assign another review.

![A translation review: the source on the left, the translation on the right, the failed automatic check above them. Ask the lead… is in the header and above the decisions. On the right, Rejected is chosen with the category Number or unit and a rationale, above Submit review…](images/annotator-translation-review.png)

### Mark checked sentences

What for: keep track of the sentences you have already checked in a long text.

1. Tick **Mark checked sentences** above the texts. Both texts are now split into sentences. To edit the translation again, untick it. Your choice is remembered in this browser.
2. Click a sentence to mark it as checked. Click it again to remove the mark. Source and translation are marked separately.
3. Shift+click a sentence to mark all sentences from the last one you clicked up to this one.
4. The head of each text shows how many of its sentences are checked. **Next unchecked** jumps to the first unchecked sentence of the translation.

Checked sentences are green. If you edit a checked sentence later, it turns amber, and the head of the text counts it as *changed*. Read it again, then click it to mark it as checked.

To see what you changed while you mark, also tick **Show changes**. The translation keeps its sentences and marks, and your changes stand in them as in **Show changes** alone: added words underlined in green, removed words struck through in red. To edit again, untick both.

The text stays selectable while you mark. Drag over it to select words, for example to copy them; a drag marks nothing. A double-click selects a word and leaves its sentence's mark as it was. The browser's find (`Ctrl+F` or `Cmd+F`) finds and highlights words in both texts and steps through all of them; with **Show changes** on, it finds the changed text, not the removed words.

A mark belongs to its sentence, not to its wording. When a text repeats a sentence, for example *Unauffällig.*, and you edit the one you had checked, that sentence turns amber where it stands; the same sentence elsewhere in the text stays as it was, unchecked if you had not checked it. When you add or remove text before checked sentences, their marks move with them. A checked sentence you delete loses its mark; if you take an edit back, the sentence is green again.

The marks are only for you. They are saved with your review, so they are kept when you reload, close the tab or the task is paused. With the review open in two tabs, both keep their marks; a tab shows the marks of the other one after your next mark there or after **Reload from server**. They do not change your decision, and the lead and the exports never see them.

With the keyboard: Tab to a sentence, then press Enter or Space to mark it. Shift+Enter marks the range from the last sentence you marked.

On a touch-only device such as a phone or tablet, **Mark checked sentences** is not offered, because a swipe on the text has to scroll. A review you can only read does not offer it either.

### Check by segment pairs

What for: see which part of the source belongs to which part of the translation, and check them together. *Prototype: this view is still being tested and may change.*

1. Tick **Check by segment pairs** above the texts. The source and the translation are now shown as rows. Each row is one pair: a sentence or a part of a sentence of the source on the left, and its translation on the right. One source sentence can have two translation sentences in one row, and the other way round. Your choice is remembered in this browser.
2. Read the row, then click the box at the end of the row to mark the pair as checked. The row turns green. Click the box again to remove the mark.
3. Click a translation to edit it. It becomes a text box for that pair. Press Esc or click elsewhere when you are done. If the pair was checked, it turns amber, and the head counts it as *changed*. Read it again, then click its box to check it again. Pairs you did not edit keep their marks.
4. If a pair is wrong, click **⋯** at the end of its row: **Merge with the pair above**, **Merge with the pair below** or **Split this pair**. A pair that joins a checked and an unchecked pair turns amber. Splitting a checked pair turns both halves amber: each is a new pair, so check each one again.
5. **Next unchecked** jumps to the first pair that is not checked. **Align again** pairs the texts anew, for example after many edits. Checked pairs and pairs you merged, split or paired by hand stay as they are.
6. To pair a row's sentences differently, choose **⋯** › **Unpair**. The row goes away with its check. Its sentences go back to **Next pair** under the rows, already selected, so you can pair them again (see below). **Undo** brings the row back with its check.

The head above the rows shows how many pairs are checked, for example *12 of 55 pairs checked · 1 changed*. A row that reads *Not in the translation* has a source part without a translation; read it carefully. A row that reads *Pairing unsure* may be paired wrongly, often next to a sentence the translation left out: compare it with the rows around it, and merge or split with **⋯** if it is wrong.

If the texts cannot be paired: some texts cannot be paired with confidence: an empty translation, a translation without sentence ends, very different numbers of sentences, a translation that misses a whole section or most of the source's numbers, or a very long text. Then the texts are shown as usual, with a note such as *These texts cannot be shown as pairs: the texts have very different numbers of sentences.* The box stays ticked, but nothing is paired and nothing is saved for pairs. Check the texts as usual; to tick what you checked, use **Mark checked sentences**. Pairs and marks saved earlier are kept. **Align again** never replaces your pairs with unsure ones: it says *Aligning again would give unsure pairs, so your pairs were kept.*

#### Pair by hand

What for: pair the sentences yourself when Ontotator cannot pair the texts.

1. Under the note, click **Pair by hand**. **Next pair** opens: on the left the source sentences not paired yet, on the right the translated ones.
2. The next sentence of each text is already selected. If they belong together, press Enter or click the **Pair** button (it reads *Pair 1:1*). The pair appears as a row above, and the next two sentences are selected.
3. If one sentence belongs with two, press `S` to add the next source sentence or `T` to add the next translated sentence, or click **+ Source sentence** or **+ Translated sentence**. The button then reads, for example, *Pair 1:2*. Click or tap a sentence to add it to the selection or remove it.
4. If a sentence has no counterpart, unselect the other side. The button then reads *Not in the translation* or *Not in the source*.

A row you paired, merged or split yourself has ✎ next to its number. You check, edit, merge and split it like any other row. Pairs are saved with your review, so they are kept when you reload. **Align again** keeps them and checked pairs, and pairs the rest anew, including what is not paired yet. **Mark checked sentences** stays available: untick **Check by segment pairs** to use it. An empty translation, or one without sentence ends, cannot be paired: there is no **Pair by hand** then.

**Show changes** also works in this view: the changed words are marked in the translation cells. You cannot edit while it is on. **Find in the texts** (`Ctrl+F`, on a Mac `Cmd+F`) searches both columns. **Couple scrolling** and **Show matching paragraph** are not shown here, because the rows already line up. **Mark checked sentences** is hidden while the rows are shown.

Ontotator pairs the texts by itself, from sentence ends, semicolons, numbers, units and similar words. It can be wrong; correct it with **⋯**. The pairs and your marks are only for you. They are saved with your review, so they are kept when you reload. They do not change your decision, and the lead and the exports never see them. When you first turn the view on, sentences you had marked with **Mark checked sentences** are taken over: a pair is checked when all its sentences were checked. Your sentence marks stay as they are: untick **Check by segment pairs**, and they are all there. If the review is open in two tabs, a pair you check in one tab does not undo a pair checked in the other.

With the keyboard: Tab to the box of a row and press Space. `↓` and `↑` move to the box of the next or previous row. Enter on a translation opens it for editing.

### Find in the texts

What for: find a word in the source and the translation at once. It is part of **Check by segment pairs**; without it, `Ctrl+F` is the browser's own find, as before.

1. With **Check by segment pairs** on, press `Ctrl+F` (on a Mac `Cmd+F`). A search field opens above the texts. Selected words are filled in.
2. Type. The field shows the number of hits, for example *1 of 6 · Source 3 · Translation 3*. All hits are marked, the current one in orange.
3. Press Enter for the next hit, Shift+Enter for the previous one.
4. Press Esc to close it.

Press `Ctrl+F` again in the field to use the browser's own find.

### Show invisible characters

What for: see spacing errors and characters you cannot see otherwise, such as a double space, a tab or a non-breaking space.

1. Tick **Show invisible characters** above the texts. Your choice is remembered in this browser. While the box is ticked, a line below it names the marks: *Marks: · space, ° non-breaking space, → tab, ¶ line end, ¬ soft hyphen, | zero-width character*.
2. Read the marks in all texts:

   | Mark | Character |
   | --- | --- |
   | grey dot `·` | space; two dots are a double space |
   | arrow `→` | tab |
   | small circle `°` | non-breaking space |
   | amber bar between two characters | zero-width character, for example a zero-width space |
   | small `¬` above the line | soft hyphen |
   | `¶` | end of a line; a dot before it is a space at the end of the line |

3. Correct the translation as usual. Untick the box to hide the marks again.

The marks only change what you see. They are not part of the text: selecting, copying and saving give the text without them, and the lines break where they broke before. The marks also show with **Show changes** and **Mark checked sentences**.

Ontotator does not correct anything by itself, and a mark never blocks your review.

## Keyboard shortcuts

What for: work without the mouse. Shortcuts are off while you type in a field or when a dialog is open. Letter keys work in lower and upper case alike. **Keyboard shortcuts (?)** in **More**, or `?`, lists the shortcuts of the current screen, grouped for example under *Finding*, *Decisions* and *Carried findings*. A key that needs something first, such as a selected finding or proposal, is listed with *(not available right now)*. Many buttons also show their key next to the label.

| Key | Action |
|---|---|
| `/` | Focus the term search |
| `↓` / `↑`, Enter | Move through term hits; add the active hit |
| `v` | Focus the values |
| `d` | Confirm all default values of the selected finding |
| Esc | Discard the marked text, clear the selection, cancel adding a mention |
| Shift+arrow keys | Select text with the keyboard (after clicking into the text) |
| `←` / `→`, `Ctrl+←` / `Ctrl+→` | Move the focused mention edge |
| `j` / `k` | Next open / previous proposal. Right after a decision, `k` goes back to that proposal. |
| `1` `2` `3` `4` | Confirm, Reject, Edit & Replace, Unresolved |
| `0` | Reset the decision to open, or discard your copy of the proposal |
| `n` / `Shift+N` | Next / previous unchecked carried finding |
| `c` | Mark carried finding as checked |
| `Ctrl+Z` (macOS: `Cmd+Z`) | Undo the last change |
| `Ctrl+Shift+Z` or `Ctrl+Y` (macOS: `Cmd+Shift+Z`) | Redo |
| `Alt+←` / `Alt+→` | Previous / next text |
| `Alt+P` | Switch project |

In a translation review: `1` to `4` choose a decision (outside the text), `Ctrl+Enter` submits (with a confirmation), `Alt+M` shows the matching paragraph. With **Mark checked sentences** on, Enter or Space marks the focused sentence and Shift+Enter marks a range. With **Check by segment pairs** on, `Ctrl+F` (macOS: `Cmd+F`) finds in the texts, Space on a row's box marks the pair, and `↓` / `↑` move between the boxes.
