# Getting started

This chapter is for everyone. It shows how to log in, find your tasks and keep your profile up to date. Back to the [handbook overview](README.md).

## Before you start

- Your administrator gives you the address of your Ontotator server, your username and a one-time setup code.
- Use a current version of Chrome, Firefox, Edge or Safari.
- Everything you do is saved automatically. There is no **Save** button in tasks, and you can close the browser tab at any time and continue later.

## Set your password with a setup or reset code

What for: your first login, or a new password after an administrator reset it.

Before you start: you need a setup or reset code from your administrator. A code works once. Setup codes expire after 7 days by default (your administrator can change this; the message with your code says when it expires), reset codes after 2 hours.

1. Open the address of your Ontotator server in your browser. You see the login screen.
2. Click **I have a setup or reset code**. The form **Set your password** opens.
3. Enter your **Username**.
4. Enter the code in **Setup or reset code**.
5. Enter a password in **New password**: 12 to 256 characters, different from your username.
6. Enter it again in **Repeat the new password**.
7. Click **Set password and log in**.

![The Set your password form with the fields Username, Setup or reset code, New password and Repeat the new password](images/getting-started-set-password.png)

Ontotator sets the password and logs you in at once. The first time, you land on **My tasks**, or on **Projects** if you lead a project or are an administrator (see [Log in](#log-in) for where you land later). Only if that login fails afterwards, for example because the account is locked for a while, the login screen opens with **Your password is set. Log in with it now.**; the password is set, so [log in](#log-in) with it later. If you see **The two passwords differ.**, type both passwords again. To go back without a code, click **Back to login**.

## Log in

What for: start working.

1. Open the address of your Ontotator server in your browser. You see the heading **Log in to Ontotator**.
2. Enter your **Username** and **Password**.
3. Click **Log in**.

After logging in, Ontotator opens the project you used last on this browser:

- annotators and consolidators see **My tasks** for that project;
- leads see the project's **Documents** page.

The first time, or if that project is no longer yours, you see **My tasks**; if you lead a project or are an administrator, you see **Projects** instead. Click **My tasks** in the sidebar to see your work. On **Projects**, **Needs your decision** counts texts that wait for a lead's decision, and **Your open tasks** counts your tasks.

If your session ends while you work, a login box opens with **Your session has ended. Please log in again.** Log in there. Your unsaved input is kept.

## Log out

What for: end your session, for example on a shared computer.

1. Open the user menu: the button with your name at the top right.
2. Click **Log out**.
3. If a dialog **Unsaved changes** opens, click **Save and log out**.
4. If a dialog **Unsaved profile changes** opens, click **Save and log out** to keep your changes, or **Discard and log out**.

## Find your way around

What for: know where things are.

The header is the same on every page:

- **Ontotator** on the left takes you to the start page.
- The breadcrumb shows where you are, for example **My tasks** or **Documents**. In the editor on a wide screen the text's name is in the toolbar next to it, not again in the breadcrumb.
- At the top right is the user menu: a button with your display name, your pseudonym and your roles in the project, the same on every page (in a translation review the task follows: *Annotator · translation review*). It holds **Profile**, **My technical reports**, **Technical problem…**, the **Theme** (**System**, **Light** or **Dark**) and **Log out**. Open it with a click, or with Enter or the arrow keys; Escape closes it. In the editor the button shows your initials: on a phone, and on a wide screen, where the header and the text's toolbar share one bar.
- System administrators also see a gear next to it. It opens **Administration** (see [Administration](admin.md)). A number on the gear counts the open technical reports.
- The bell next to the user menu shows your notifications. A number on it counts the unread ones. See [Notifications](#notifications).
- **Handbook** in the header opens this handbook inside the app. On the Documents, consolidation and translation review screens, **Help** opens the handbook section about that screen; in the editor it is **More** > **Help for this screen**. On the project forms, a link next to the task profile opens the section that explains it. In the text card, **How to use it** next to *Newer set available* opens the section on new tool proposals. Click a screenshot in the handbook to open it at full size in a new tab.
- Below the chapter list, the handbook shows the app's version and commit, for example `Ontotator 0.3.0 · commit cc65cea`. Quote it when you report a problem.

![The user menu, open at the top right: Profile, My technical reports, Technical problem…, the theme choice and Log out](images/getting-started-user-menu.png)

The sidebar is for your work. It lists the project switcher, **My tasks** and **Projects**. The number after **My tasks** counts your open tasks, the same tasks as the **To do** tab; it updates as soon as you submit a text. Clicking **My tasks** or **Projects** loads your projects and the count again, so a project you were just added to shows up without reloading the page. Leads also see their project's pages (**Documents**, **Questions**, **Progress**, **Settings**, **Export**); the number after **Questions** counts the open questions to the lead and updates as soon as you answer one or your bell's count changes; the list **Translation reviews** opens from **Progress**, which stays marked while the list is open. In the editor, the sidebar folds into **Sections**; click it to open it. The user menu and the gear stay at the top right there too.

## Notifications

What for: learn about new work without looking for it.

The bell at the top right, next to the user menu, tells you about:

- a new task for you (*New task: annotation of case-0102 de*);
- a task of yours that the lead reopened (*Task reopened: …*) or released after a pause (*Task released: …*). An annotation that still waits for its translation review gets no *Task released*: it opens only once the translation is accepted;
- the lead's answer to a question you asked with **Ask the lead** (*Answer from the lead: case-0102 de*). If you paused your task until the answer, the answer also opens it again; you get this one notification, not a second *Task released*;
- for leads: a text problem that someone reported in your project (*Text problem from Ana Weber (ann-0004): case-0042 de*), or a question to the lead (*Question from Ana Weber (ann-0004): case-0102 de*). Every lead of the project gets the question.

A number on the bell counts the unread notifications. It updates every minute, when you come back to the window and when you move to another page in Ontotator. **My tasks** loads your tasks again at the same moments, and when a new notification arrives, so the list shows a reopened or released task as the bell does.

1. Click the bell. A short list opens with the newest notifications first. Unread ones have a dot and bold text. Each one names the project and the time.
2. Click a notification to open its place: the task, or the problem report. It is then marked as read.
   - A question to the lead opens **Questions** at that question: its tab is selected (**Open**, or **Answered** if another lead answered it already) and the question is marked.
   - An answer from the lead opens your task. The answer is under **Questions to the lead** in **Your review**.
3. To mark one as read without opening it, click **Mark as read** next to it. **Mark all as read** below the list marks all of them. Once everything is read, it is greyed and says *Everything is read.*

With the keyboard, Tab to the bell and press Enter; Tab moves through the list and Escape closes it. On a phone the list opens as a full screen sheet.

Notifications never contain the text of a case, a reason, a comment, a question or an answer: only the names of the task, the text and the person. They are kept for 30 days once read and for 180 days at most; you keep the newest 200. A notification about a task that is no longer yours, or from a project you left, is not shown.

## Report a technical problem

What for: tell the system administrators about an error message, a page that does not load, a crash, or give general feedback. For a problem with the text of a task, such as a cut-off or wrong text, use [Report a text problem](annotator.md#report-a-text-problem) instead.

1. Open the user menu at the top right and click **Technical problem…**. In the editor, you can also open **More** and choose **Report a technical problem…**. If a text cannot be displayed, the message *Something went wrong while displaying this text.* offers **Report a technical problem…** too, and so does *Something went wrong while displaying this page.* when another screen, such as My tasks or Documents, cannot be displayed.
2. Under **What happened?**, write what you did and what you saw.
3. Click **Send report**.
4. The dialog shows *Sent as TR-12.* (your reference). Quote it if you ask an administrator about your report. Click **See my reports** to open the list of your reports.

The report goes to the system administrators, not to your project lead. Your task is not paused.

Ontotator adds what the administrators need to find the cause: the app version, the task if you send it from one (its kind, the project and the text), the screen, your browser, the window size and the last error the app received. From the crash message it also adds the error. Open **Added automatically** to see it before you send.

The report stays inside Ontotator; nothing is sent by e-mail or elsewhere. Do not write patient details beyond what is needed to describe the problem.

### See your technical reports

What for: look up a report you sent and whether it was handled.

1. Open the user menu at the top right and click **My technical reports**. It opens your **Profile** at that section. From the report dialog, click **My reports** (before sending) or **See my reports** (after sending).
2. The table shows each report you sent, newest first: **Ref.** (for example *TR-12*), **Sent**, **What happened** (your text; open a long text to read all of it) and **Status**. If you sent 100 reports or more, the newest 100 are shown; click **Show older reports** below the table for the rest.

**Open** means the administrators have not handled the report yet; **Done** means an administrator marked it as handled. Only you and the system administrators see your reports. Administrators do not answer in Ontotator; if you need an answer, contact an administrator and quote the reference.

If you have typed text in the dialog, **My reports** does not close it: send or cancel the report first. The crash screens do not show these links.

## Switch project

What for: work in another project.

1. Click the project switcher in the sidebar. It shows **Project** and the current project name. The shortcut is `Alt+P`.
2. Type part of the name in **Find project**.
3. Click the project, or choose it with the arrow keys and press Enter.

**All projects** opens the **Projects** page. There you see each project with **Your roles** and **Your open tasks**; click **Open** to go to a project. System administrators also find **Project archives** there, to move a project to another server (see [Move a project to another server](admin.md#move-a-project-to-another-server)). They can also remove a project created by mistake in its **Settings** with **Delete project…**, as long as nobody has worked in it (see [Delete a project without work](admin.md#delete-a-project-without-work)).

## See your tasks

What for: find the texts you have to work on.

1. Click **My tasks** in the sidebar.
2. Choose a tab: **To do**, **Submitted** or **All**. The tab **Paused** appears only while one of your tasks is paused.
3. If you work in several projects, choose a project in **Filter my tasks by project**, or **All my tasks**.

**Last change** is when you last saved or submitted the task, or when the lead last changed it, for example by reopening it.

![My tasks with the status tabs and a table of tasks, each with its Text, Task, Status and an action button](images/getting-started-my-tasks.png)

The list is ordered by status: **Reopened** first, then **In progress**, **Open** and **Submitted**. Within a status the tasks are in the order in which the lead assigned them; texts the lead moved to the front come first. Work from the top unless the lead says otherwise. You cannot sort the list yourself.

Each row is one task. The **Task** column says what to do, for example **Annotation, from scratch**, **Annotation, from proposals**, **Consolidation** or **Translation review**. The **Status** column shows **Open**, **In progress**, **Submitted** or **Reopened**.

- **Reopened**: the lead reopened your submission. The lead's reason stands under the task, for example *Reopened by the lead on 17 Nov, 14:30: The onset in sentence 2 is missing.* (on a narrow screen under the badge). Without a reason, click the badge to read when it was reopened.
- A **Translation review** the lead asked for a second time shows the lead's reason under the task, for example *Second review requested by the lead on 17 Nov, 14:30: Check the dose in paragraph 2.* What the lead added to it later stands below it, for example *Added by the lead on 17 Nov, 16:05: Paragraph 3 as well.* The translation review and the consolidation show the lead's reason again when you open the task.
- *Your decision: …* under a submitted **Translation review**: what you decided in it, for example *Your decision: Accepted with corrections*.
- *Answer from the lead* at a task: the lead answered a question you asked with **Ask the lead**, and you have not read the answer in the task yet ([Ask the lead](annotator.md#ask-the-lead)). At a submitted **Translation review** it can also mean that you submitted it as a **Query** (no longer offered) and the lead decided. Open the task to read the decision and the answer ([Review a translation](annotator.md#review-a-translation)).
- A **Consolidation** task shows the lead's reason under the task, for example *Reason from the lead: Term and assertion differ*, if the lead gave one.
- **Paused**: the task waits for a decision on a problem report. A long reason is cut off here; the task shows all of it. **Answer to your report** means the lead has replied.
- **Paused by lead**: the lead paused the work on this text and gives the reason below the mark. You can open and read the task (**View paused task**), but not save it, until the lead releases the text ([A task paused by the lead](annotator.md#a-task-paused-by-the-lead)).
- **Waiting for translation review**: the lead assigned the annotation ahead, and the translation is still being reviewed. You cannot start yet; the **Action** column says **Opens once a translation is accepted**. Once it is accepted, the task shows **Start** by itself. A rejected review keeps the task waiting. If the review leads to a corrected version, the task opens on that version.
- **Waiting for the project lead**: the text of this task was corrected and the task cannot follow by itself. You cannot start it; the lead decides how it continues, and it may leave your list.

On a phone, each row has two parts: under **Task** the text, what to do and the status below each other, and beside it the **Action**. The reason of a **Paused** or **Reopened** task is written out in full under its badge, so there is no badge to tap. The project is shown under the text when the list mixes several projects; the dates **Assigned** and **Last change** are left out. Nothing needs to be swiped sideways.

If the project has guidelines, a link such as *Project guidelines v2* (or *Project guidelines 3.1 (v2)*) appears above the table. Read them before you start: they say what to mark and how.

If you see **No texts are assigned to you yet.**, wait until your lead assigns texts to you.

## Try it out in a practice project

What for: learn the work on invented texts before your first real task.

A practice project is private. Only you see it, your lead does not. It has short, invented letters in German, no real patients. You can start it without German in your Profile. Nothing you do there counts: it is not in any project list, count or export.

You get practice if you are an annotator or a translation reviewer in at least one project.

1. In **My tasks**, the card **New here? Try it out first** appears. Click **Try it out**.
2. Your practice tasks appear in their own group, marked **Practice**, above your real tasks:
   - **Annotate from scratch**: mark findings yourself.
   - **Annotate from proposals**: check a tool's proposals. One is right, one has a prefilled value, one needs **Edit & Replace**, and the tool missed one finding. **Discard copy** takes a copy back if you change your mind.
   - **Translation review**: the German translation has one error. Find and correct it. To edit the text, **Mark checked sentences** and **Show changes** must be off.
   - **Consolidation**, if you are also a consolidator: two virtual colleagues disagree. Decide. Nobody accepts the result afterwards.
3. Open a task with **Start**. Above the task you see **Nothing here counts. Invented texts only.**
4. The panel **Your practice** lists the steps of the task. A step ticks itself when you have really done it. **Next:** says what to do now. Each step has a **Help** link to its handbook section.
5. To stop, click **Leave practice**. You return to **My tasks**.

When all practice tasks are done, the group folds to **Practice complete**. Click **Delete** to remove the practice project.

Click **Not now** to hide the card for good. Practice stays in your [profile](#practice-in-your-profile).

If practice is not available, **Try it out** says why. For example, the server may have no suitable HPO release yet; ask your administrator.

## Open a task

What for: start or continue your work on a text.

1. In **My tasks**, find the row of the task.
2. Click the button in the **Action** column:
   - **Start** for a new task,
   - **Continue** for a task in progress or a reopened one,
   - **View** for a submitted task (read-only),
   - **View paused task** for a paused task (read-only).
3. The task opens. While it loads you see **Opening task…**. In a project that records working time, a timer starts in the toolbar ([Working time](annotator.md#working-time)).

If you lead the project, **Text card** in the **Action** column opens that text's card on **Documents** (also for waiting tasks).

A link to a task that still waits shows **Waiting for translation review** instead of the text. Nothing is lost; the task opens by itself once the review is accepted. A link to a task the lead has to decide on shows **Waiting for the project lead**.

To move to your next or previous task without going back, use **Previous text** and **Next text** in the toolbar (`Alt+←` and `Alt+→`), or pick one in **Select text**.

How to work inside the task: [Your first task, start to finish](first-task.md), the [annotator reference](annotator.md) and, for consolidations, the [consolidator chapter](consolidator.md).

If you see **Task not found or not yours**, the task was withdrawn or is assigned to someone else. Click **My tasks** to go back.

## Read the project guidelines

What for: check the annotation rules of the project.

1. Open a task.
2. Open **More** in the toolbar and choose the guidelines, for example *Guidelines v2*, or *Guidelines 3.1 (v2)* when your lead gave the version its own number: *3.1* is the version of the guideline document, *v2* counts the uploads in the app. *(new)* after it means the guidelines changed since you last read them. In a translation review or consolidation, the guidelines are a button in the header instead, with a **New** badge.
3. The guidelines open beside the text; in the editor they take the right column as a tab next to **Details** (see [The guidelines in the editor](annotator.md#the-guidelines-in-the-editor)). Click **All versions** to see older versions, or **Close** to hide them.

The first time you open a task in a project with guidelines, a notice asks you to read them. Click the read button in the notice, for example *Read guidelines v2*. The notice also says where you find them later: under **More** › *Guidelines* in the editor, or the guidelines button in the header of a translation review or consolidation.

The guidelines are your project's rules: what counts as a finding, how much text to mark, how to handle negation or family history. The handbook explains the app, not these rules. If the project has no guidelines or they do not answer your question, ask your lead.

## Edit your profile

What for: keep your name, languages and qualification up to date.

1. Open the user menu at the top right and click **Profile**.
2. Change **Display name**, **E-mail**, **Languages you can read**, **Qualification** or **ORCID**.
3. To be named in exports, tick **Name me (display name and ORCID) as a contributor in exports**.
4. Click **Save**. You see **Saved.**

Your **Username** and **Pseudonym** cannot be changed. Exports show your pseudonym, not your name, unless you tick the box in step 3.

Fill in **Qualification** if you do translation reviews: you cannot submit a translation review without it.

## Choose a light or dark theme

What for: read comfortably, for example in a dim room.

1. Open the user menu at the top right.
2. Under **Theme**, choose **System**, **Light** or **Dark**. The page changes at once; there is nothing to save. The menu stays open, so you can compare.

The same setting is on your **Profile** under **Appearance**.

**System** follows the light or dark setting of your device and changes with it. **Light** and **Dark** stay as chosen.

The choice is kept in this browser, for everyone who uses it, and also applies to the login page. On another computer or in another browser, choose again. The images in this handbook show the light theme.

## Practice in your profile

What for: start, continue or remove your practice project at any time.

1. Open the user menu at the top right and click **Profile**.
2. Go to **Practice**.
3. Without a practice project, click **Start practice**.
4. With a practice project, you see the progress, for example *1 of 4 tasks done*, and the date it will be deleted:
   - **Continue** opens **My tasks** with your practice tasks.
   - **Reset…** deletes the practice project and makes a fresh one with the same texts.
   - **Delete…** deletes the practice project.
5. Tick or clear **Show the card New here? on My tasks**.

A practice project is deleted after 30 days without activity. Every change in it moves the date. Deleting it removes only the practice project, never real work.

A practice project keeps the translations it started with. If your administrator uploads a newer translation file, **Reset…** makes a fresh practice project that uses it.

## Set your search preferences

What for: search ontology terms in your own languages too.

1. Open the user menu at the top right and click **Profile**.
2. Go to **Search preferences**.
3. Tick **Search translated names** to search the translated names of terms.
4. Choose your **Preferred search languages**.
5. Tick **Automatically include the document language** to also search in the language of the text you work on.
6. Click **Save search preferences**. You see **Search preferences saved.**

## Change your password

What for: replace your password with a new one.

1. Open the user menu at the top right and click **Profile**.
2. Go to **Change password**.
3. Enter your **Current password**.
4. Enter a **New password** with 12 to 256 characters. It must differ from your username.
5. Enter it again in **Repeat new password**.
6. Click **Change password**. You see **Password changed. Other sessions were logged out and your API tokens were revoked.**

A new password also revokes all your API tokens, the project tokens you created included: a script that used one needs a new token.

If you forgot your password, ask an administrator for a reset code and follow [Set your password with a setup or reset code](#set-your-password-with-a-setup-or-reset-code).

## Create an API token

What for: let a script or another program read or export your projects without your password.

1. Open the user menu at the top right and click **Profile**.
2. Go to **API tokens** and click **New token…**.
3. Enter a **Token name** that says what uses it.
4. Tick the scopes the program needs: **Read**, **Import**, **Export** or **Project administration**.
5. Set **Valid for (days)**: 1 to 365, 90 by default.
6. Click **Create token**. The dialog, titled with the name of the token (*New token “Laptop script”*), shows the token once. Click **Copy token** and store it, for example in your password manager.
7. Tick **I have stored the token**, then click **Close**. Until the box is ticked, the dialog cannot be closed, not with **Close** and not with the Escape key.

The program sends the token in the header `Authorization: Bearer <token>`. It acts as you: it can do only what its scopes allow and what you may do yourself. Annotation, review and translation review work always needs the browser, and a token cannot create other tokens. Every change made with a token is in the audit trail with the token's name.

An AI assistant that speaks MCP, such as Claude Desktop, can use a token too: the Ontotator MCP server lets it set up a project, follow progress and download exports for you. Installing and configuring it is described in the [MCP server guide](../../mcp/README.md). Prefer a project token with a short lifetime for it. The line *Also for the Ontotator MCP server (AI assistant): see the handbook.* under your tokens opens this section.

To stop a token, click **Revoke…** in its row, then **Revoke token**. Every program that uses it stops working at once. All your tokens are also revoked when you change your password, when an administrator issues you a reset code and when your account is deactivated. Losing a project role does not revoke a personal token, but the token at once loses what the role allowed: it can only ever do what you may do yourself right now.
