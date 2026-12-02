# Your first task, start to finish

This chapter takes you through one annotation task, from your first login to a submitted text. Do it once in this order; afterwards, look things up in the [annotator reference](annotator.md). Back to the [handbook overview](README.md).

Before you start: you need the address of your Ontotator server, your username and a setup code from your administrator, and a lead must have assigned a text to you.

Want to try first? A private practice project with invented texts lets you do every step without it counting; see [Try it out in a practice project](getting-started.md#try-it-out-in-a-practice-project).

## 1. Log in

1. Open the address of your Ontotator server.
2. The first time: click **I have a setup or reset code**, enter your **Username**, the code and a new password twice, then click **Set password and log in** ([details](getting-started.md#set-your-password-with-a-setup-or-reset-code)).
3. Later: enter your **Username** and **Password** and click **Log in**.

## 2. Find your task

After login you see **My tasks**. Leads and administrators see **Projects** the first time.

1. Click **My tasks** in the sidebar.
2. On the tab **To do**, find a row whose **Task** is *Annotation, from scratch* or *Annotation, from proposals*. On a phone, the task and its status stand under the name of the text.
3. Click **Start**. A task marked **Waiting for translation review** cannot be started yet; it opens by itself once the translation review is accepted.

The editor opens. If you have no task, you see **No texts are assigned to you yet.**; ask your lead.

## 3. Read the guidelines

The first time you open a task in a project with guidelines, a notice asks you to read them. Click the read button in the notice, for example *Read guidelines v2* (or *Read guidelines 3.1 (v2)* when your lead gave the version its own number). Later you find them under **More** in the toolbar. On a wide screen they open in the right column, as a tab next to **Details**, so the text stays in view; see [The guidelines in the editor](annotator.md#the-guidelines-in-the-editor).

The guidelines tell you what to mark and how: which findings count, how much text to mark, how to handle negations or family history. When in doubt, follow the guidelines; if they do not answer your question, ask your lead.

## 4. Get to know the screen

The editor has three columns: the list of **Findings** on the left, in the order of the text, the text in the middle and the details of the selected finding on the right. The toolbar shows the mode, for example **Annotate from scratch**, and the save status. Everything is saved automatically; **Saved** means your work is stored, and **Note not saved** that a note you are typing is saved when you leave the field. In a project that records working time, the toolbar also shows a timer with **Pause timer**; see [Working time](annotator.md#working-time). The dividers between the columns, and the one above the ontology tree when it is open, can be dragged to share out the room. On a wide screen the round button on the right column's edge folds that column to a strip, so the text gets the room; marking text opens it again. See [The editor screen](annotator.md#the-editor-screen).

## 5. Mark a finding

1. Read the text from the start. When it names a finding, for example "seizures", select the words with the mouse.
2. The panel **New finding** opens. **Search term** already holds the marked words, and the hits are listed under **Terms**. The copy icon (**Copy text**) right after the marked words, or `Ctrl+C` (`Cmd+C` on a Mac), copies all of them on one line, for example to look them up in a web search; see [Mark text and add a finding](annotator.md#mark-text-and-add-a-finding).
3. Read the hits before you choose: the search matches words, not meaning, and only a term whose name or synonym equals your words is sure to be on top. If the top hit is the right term, press Enter; a hit tagged **Weak match** is added only after you choose it with `↓`. Otherwise, click another hit, or try another word or a synonym in **Search term**. If you picked the wrong term, click **Change term** in the finding: the search starts with the marked words again. If the hits show codes without a prefix (`N18.1`), your project's lead chose that; point at a code to see it in full.

![The New finding panel with the marked text and the term search open](images/annotator-new-finding.png)

## 6. Choose the values

The new finding starts with the project's prefilled values, for example **Present** for the assertion and **Patient** for the experiencer. They are tagged **Default** and do not count as chosen yet.

1. Read the passage again in context. Does the text say the finding is there, absent ("no seizures") or uncertain? Is it the patient's or a family member's?
2. If a value is wrong, choose the right one under **Values**.
3. If all shown values are right, click **Confirm defaults** (or press `d`).

![A new finding on “seizure”: under Values, Present, Patient and Current are tagged Default, with the Confirm defaults (3) button above them](images/annotator-finding-values.png)

Repeat steps 5 and 6 for every finding in the text.

## 7. Check the tool proposals (tasks from proposals only)

In a task *Annotation, from proposals*, the column **Review Proposals** lists findings a tool suggested. Tools make mistakes, especially with negations: a tool may propose "Keine Krampfanfälle" (no seizures) as **Present**.

1. Select the first proposal. The text shows where it was found, and the line *Source* names the tool that made it.
2. Check three things: the marked text, the term and every value. To see broader and narrower terms of the proposed term, click **Show in tree** (the tree icon next to the term); the tree only shows terms until you confirm one.
3. Click **Confirm** if all three are right, **Reject** if the proposal is wrong, or **Edit & Replace** to correct it in a copy, listed under the proposal (focus moves to the copy's row). Changing the term, a value or the text span in the copy saves automatically and replaces the proposal; confirming a default alone does not. Once changed (a note counts as soon as you type it), click **Next open proposal** to move on or **Back to the proposal** to view it. Changed your mind? Click **Discard copy**: the copy is removed and the proposal is open again (an unchanged copy goes without asking; a changed copy asks first). Only if you really cannot decide, click **Unresolved**, write a **Reviewer note** saying why and click **Save decision**; until there is a note, the button is greyed and says *Enter a reason first.*
4. The next open proposal is selected. Go on until every proposal is decided.
5. Then read the whole text for findings the tool missed. Mark text that has no proposal and add the finding as in step 5. It appears under **Your own findings**, next to the proposals.

![The tool proposed “Keine Krampfanfälle” (no seizures) as Present. The annotator chose Edit & Replace: the editable copy keeps Seizure and sets the assertion to Absent](images/annotator-proposal-review.png)

Details: [Review tool proposals](annotator.md#review-tool-proposals).

## 8. Submit

Before you start: submitting means you checked the whole text, not only the findings you marked.

1. Click **Next open item** until nothing is left. It takes you to every proposal, value or finding that still needs you.
2. Click **Finish & submit text**. (A consolidation is submitted on its own screen; see [Consolidator](consolidator.md).)
3. The dialog counts your findings and lists what is still open, with **Go to** for each item. **Modifier warnings**, such as a modifier without a linked text span, come before the values; **Go to** on one lands on its **Link a text span**. Values you have not confirmed are under **Values not chosen yet**: confirm them only if you checked that they are right. A value you leave is submitted as shown but recorded as defaulted, not chosen; the lead and the export see this.
4. Click **Submit text**.

![The submit dialog with the Values not chosen yet group](images/annotator-submit-dialog.png)

Details: [Submit the text](annotator.md#submit-the-text).

## 9. What happens next

- Your task shows **Submitted** in **My tasks**. It is read-only now; click **View** to look at it. A translation review names your decision below, for example *Your decision: Rejected*; one you submitted as a **Query** before it was retired shows *Answer from the lead* there once the lead decided.
- The next open task opens on its own, or **My tasks** if none is left.
- The lead sees your submission next to the other annotators' work on the same text, and accepts one result or starts a consolidation. You do not see other people's work.
- Your task is done. You do not need to do anything else unless the lead reopens it (**Reopened** in **My tasks**, with the lead's reason under the task name) or you notice a mistake. The bell tells you when the lead reopens or releases a task of yours, and **My tasks** shows it at the same time ([Notifications](getting-started.md#notifications)). A translation review the lead asks for a second time names the lead's reason under the task, for example *Second review requested by the lead on 17 Nov, 14:30: Check the dose in paragraph 2.* If the lead adds to that reason later, each addition stands below it with its date (*Added by the lead on …*).

If you notice a mistake after submitting: open the task, choose **More** › **Work rounds** and click **Continue from this submission** ([Start a new work round](annotator.md#start-a-new-work-round)). Fix the finding, check the carried findings and submit again.

If something is wrong with the text itself (cut off, wrong patient, unreadable): **More** › **Report a text problem…** ([Report a text problem](annotator.md#report-a-text-problem)).

Not sure about a finding: mark the passage or select the finding, then **More** › **Ask the lead…** ([Ask the lead](annotator.md#ask-the-lead)). Your task stays open, and the answer appears at the end of the findings panel.

If a task in **My tasks** is marked **Paused by lead**: the lead stopped the work on that text for now and says why. You can read the task; it opens again when the lead releases the text ([A task paused by the lead](annotator.md#a-task-paused-by-the-lead)).

## If you were given a translation review

A *Translation review* task shows the source and the translation side by side. You correct the translation if needed and choose a decision. See [Review a translation](annotator.md#review-a-translation).
