# EOB Denial Automation (UiPath)

A UiPath dispatcher, performer, reviewer and reporter that take EOB PDFs to worked denials. The dispatcher reads each PDF with Document Understanding and queues its claim lines. The performer runs a denial agent on each line: rules or a local AI model choose the action, and code writes the note from a template. Whatever needs a person goes to Action Center. The reviewer saves what they decided. The reporter emails an Excel workbook of the results and lists what has to be processed by hand. All data is fake.

It builds on two other repos:

- [uipath-eob-document-understanding](https://github.com/Pityocamptes/uipath-eob-document-understanding): the EOB extraction, its Document Understanding project and the sample PDFs.
- [eob-denial-agent](https://github.com/Pityocamptes/eob-denial-agent): the denial agent. `WorkDenials` runs its `work_line.py`, so you need a copy of that repo on the same PC. The rules, prompts and checker stay there.

| Project | Role | One transaction is | What it does |
|---|---|---|---|
| `DenialDispatcher` | dispatcher, REFramework | one PDF | Document Understanding reads the EOB. Code cleans the values, checks that the lines add up to the claim totals, and adds one `DenialLines` queue item per claim line. |
| `WorkDenials` | performer, REFramework | one queue item (one claim line) | Runs `work_line.py` on the line and acts on the result. |
| `DenialReviewer` | reviewer, one sequence | no transactions | Reads the finished Action Center tasks and saves each answer next to the result. |
| `DenialReporter` | reporter, one sequence | no transactions | Reads the queue and the saved results, fills in an Excel template and emails it from Outlook. |

## Running the dispatcher again

It is safe to rerun at any time, including after a crash partway through.

| On a rerun | What happens |
|---|---|
| A PDF was already read | Its saved result in `robot_data\extracted` is reused, so Document Understanding isn't charged again. |
| A line is already in the queue | It is skipped. The reference is `file\|line`, and the queue enforces unique references. |
| The last run stopped partway | The missing lines are added and the rest are skipped. |
| A PDF failed its checks | Nothing was queued or saved, so it is read again, which uses credits. |
| A different PDF has a name that was already used | It goes to a person as a business exception. Rename it and run again. |

Before adding a PDF's lines, the dispatcher looks up which ones are already queued and skips them. If the lookup misses one, Orchestrator rejects the duplicate with a 409 warning and the line is still skipped.

To work a failed line again, use **Retry Item** on it in Orchestrator. There's no need to rerun the dispatcher.

## What each result does

| `work_line.py` says | Queue item | Action Center |
|---|---|---|
| `success`, review `none` | Successful | nothing |
| `success`, review `routine` | Successful | nothing, unless `CreateTaskForRoutineNotes` is TRUE |
| `success`, review `flagged` | Successful | "Fix the note" task |
| `business_exception` | Failed, Business, no retry. This is expected: the reason starts with "Sent to a person". | "Needs a decision" task |
| `system_exception` | Failed, Application, retried by the queue | nothing |

`WorkDenials` starts with `python work_line.py --check`. If Ollama is down or the model is missing, the job stops before it takes a line, and it checks again after every system exception.

## What people decided

Creating a task doesn't make the robot wait. `DenialReviewer` runs later and saves each answer to `robot_data\reviews`, one file per claim line, with the decision, the comment, who answered and when.

- **It only reads from Orchestrator.** Tasks and queue items stay as they are.
- **It is safe to rerun.** An answer that is already saved is skipped.
- **A retried line needs a new answer.** Each task carries the ID of its queue item, so an answer for an earlier try isn't used for a later one. Tasks made before that was added have no ID, so only the newest one for the line counts.
- **The queue item stays Failed.** `reviews` and the report are the record of what was decided.

**Mistakes can become test cases.** The decision task asks "Could the robot have known?" If the reviewer says Yes, the model made the choice and the reviewer picked a different action, the line is added to `robot_data\overrides_to_add.csv`. From the agent repo, this adds those lines to its permanent test cases:

```powershell
cd C:\Users\YourName\Projects\eob-denial-agent
Get-Content ..\uipath-eob-denial-automation\robot_data\overrides_to_add.csv -Encoding UTF8 | Select-Object -Skip 1 | Add-Content overrides.csv -Encoding UTF8
python add_cases.py
```

## The report

The email opens with what needs a person, and why. The workbook has four sheets: Summary, Needs a person, Notes to read, and All lines.

| Outcome | Processed by hand? |
|---|---|
| Needs a decision | Yes, with the task in Action Center |
| Fix the note | Yes, with the task in Action Center |
| Robot could not finish | Yes: use **Retry Item**, or work it by hand |
| PDF not read | Yes: run `DenialDispatcher` again, or enter it by hand. These never reach the queue, so the reporter looks for PDFs with no saved result. |
| Check before use | A quick read. There is a note to send, or the model chose the action. |
| Settled by rules | No review. The action still has to be entered in the billing system. |
| Open from an earlier report | Yes. Nobody has answered the task yet. |
| Closed by a person | No more review. The action still has to be entered in the billing system. |

- **It is safe to rerun.** Each report covers only what earlier emails didn't, so a second run sends nothing. The exception is a task nobody has answered: its line comes back once a day, with how long it has been open. A line put back with **Retry Item** is reported again once it finishes. If the job stops between sending and saving its list, the next run repeats that report.
- **It only reads the queue,** so it never takes work from `WorkDenials`.
- **`SendEmail` starts as FALSE.** The workbook and the email text are saved to `robot_data\reports` and nothing is sent.
- **The look is in `Data\Report_Template.xlsx`.** Change colors and widths there, but keep the sheet names and column order. Excel doesn't have to be installed on the robot's PC.
- **Patient and reviewer names are in the workbook, not in the email text.**

## Status

**The dispatcher, performer and reporter run end to end on an attended robot,** started from Studio 27.0.208, with real Document Understanding, a real Orchestrator queue, the local model, Action Center and Outlook.

**The full set of 14 sample PDFs has been run,** two scans included. `scripts/check_run.py` compared the saved files with the agent repo's answer keys:

| Check | Result |
|---|---|
| Reading the PDFs | 14 of 14 read, 81 of 81 lines found |
| Fields read | 623 checked, 0 differences. Capital letters and extra spaces are ignored. |
| Billed total | $197,234.81, the same as the key |
| Actions | 81 of 81 correct, 0 wrong |
| Sent to a person | 2, both missing their modifier facts, as intended |
| Notes | 16 CO-97 notes, 0 flagged |
| Lines decided by the model | 0. Rules settle every line in these PDFs. |

76 of the 81 lines ran on December 28, 2026, with the current agent. The other 5 ran on December 26, when the model still wrote the notes, so 13 of the 16 notes come from the template and 3 from the model.

| Time | December 28 | December 26 |
|---|---|---|
| Read a PDF | about 30 seconds | up to 53 seconds |
| A line that rules settle | 4 to 7 seconds | 5 seconds |
| A CO-97 line with a note | 4 to 7 seconds | 52 to 63 seconds |
| 73 lines in one run | 6 minutes 19 seconds | not run |

The report for those 76 lines matched the key too: 1 needs a decision, 13 notes to read and 62 settled by rules.

These are fake EOBs in two layouts, so this shows the process works from end to end. It doesn't show how well it would read a real payer's EOBs.

Also run on December 26, with one PDF from each layout:

| Test | Result |
|---|---|
| Run the dispatcher again | 11 seconds for both PDFs. All 5 lines found in the queue, nothing added, no PDF read again. |
| Email the report | 13 seconds. The email arrived with the workbook attached and listed the 1 line of 5 that needs a person. |
| Run the reporter again | 8 seconds. Nothing new, so no email. |
| Creating the task failed (since fixed) | The queue retried the line twice, then stopped. Retry Item put it back. |

The PDFs only contain CO-97 denials. The [Power Automate version](https://github.com/Pityocamptes/powerautomate-eob-denials) has also run the 49 generated denials, which cover the other codes: 48 correct, 1 sent to a person that didn't need to be, and 0 wrong.

Tested outside Studio: all 14 EOBs (81 lines) through the code steps, all 130 test lines through the real `work_line.py` with a stand-in model, and a rerun after stopping at each of the 81 lines in turn.

The report was also tested outside Studio on 130 worked lines, plus failed lines, retries, a lost result and an unread PDF.

**`DenialReviewer` ran once in UiPath, on December 29, 2026.** It took 12 seconds and read 3 tasks and 83 queue items. It saved 1 answer, skipped 1 that was for an earlier try, and left 1 task open. The saved answer was a test entry.

`DenialReviewer` and the report changes that go with it were also tested outside Studio, using real tasks from Action Center plus made-up ones: retried lines, duplicate tasks, unanswered tasks and reruns.

Not run yet in UiPath: a rerun of `DenialReviewer`, saving an override, the updated task form, the updated report, the 49 generated denials, a "Fix the note" task from a flagged note, and an unattended robot.

## Setup

**The folder locations in this repo are from my PC, so nothing will run until you change them (step 5).** `C:\Users\YourName\Projects` below stands for wherever you keep your projects.

**1. Get both repos and the sample PDFs.** Put the two repos side by side:

```
C:\Users\YourName\Projects\eob-denial-agent
C:\Users\YourName\Projects\uipath-eob-denial-automation
```

The PDFs are in `Input\EOB` in [uipath-eob-document-understanding](https://github.com/Pityocamptes/uipath-eob-document-understanding). For the first run, copy one or two into a folder of their own, such as `C:\Users\YourName\Projects\eob_test`.

**2. Set up the agent and try it with the real model.** Its README covers the virtual environment and Ollama. If this fails, nothing below will work.

```powershell
cd C:\Users\YourName\Projects\eob-denial-agent
.venv\Scripts\Activate.ps1
python work_line.py --check
python work_line.py --sample "EOB_01_Acme.pdf|1"
```

**3. Orchestrator.** In the `Shared` folder, add a queue named `DenialLines` with **Enforce unique references** on, **Auto Retry** on and **Max # of retries** 2. Give the robot's account permission to view and create tasks in that folder.

**4. Open each project in Studio** and let it restore packages. Then check it:

```powershell
cd C:\Users\YourName\Projects\uipath-eob-denial-automation
uip login
uip rpa validate --project-dir DenialDispatcher
```

Repeat for `WorkDenials`, `DenialReviewer` and `DenialReporter`. If a package version isn't found, pick the nearest one in Manage Packages.

**5. Change the folder locations.** They are all on the Settings sheet of `Data\Config.xlsx`, one file in each project. None are in the workflows.

If you used the layout in step 1, open each file and use Replace All to swap `C:\Users\Joshua\Projects` for your own folder. Then set `InputFolder` by hand in `DenialDispatcher` and `DenialReporter`, because it points outside that folder and Replace All won't change it. If you used a different layout, set each one:

| Setting | `DenialDispatcher` | `WorkDenials` | `DenialReviewer` | `DenialReporter` | Points to |
|---|---|---|---|---|---|
| `InputFolder` | yes | | | yes | The PDFs to process. Must already exist. |
| `ExtractedFolder` | yes | | | yes | `robot_data\extracted` in this repo |
| `FactsFile` | yes | | | | `denial_test_lines.csv` in the agent repo |
| `AgentFolder` | | yes | yes | | Your copy of the agent repo |
| `PythonExe` | | yes | yes | | `.venv\Scripts\python.exe` in the agent repo |
| `RunFolder` | | yes | | | `robot_data\run` in this repo |
| `ResultsFolder` | | yes | yes | yes | `robot_data\results` in this repo |
| `ReportFolder` | | | | yes | `robot_data\reports` in this repo |

- **A setting used by more than one project must match in all of them.** If `InputFolder` differs, the report lists PDFs as not read when they were.
- The robots create the `robot_data` folders themselves. `reviews` is always next to `results`.
- Save and close each file before you run. An open workbook can block the robot, and unsaved changes aren't used.

**Also change the Document Understanding settings.** These are the only account settings inside a workflow, because UiPath stores them in the activity. Two activities in `DenialDispatcher\Workflows\ReadEOB.xaml` point at my UiPath account:

- **Classify EOB document:** select the Generative Classifier again, so it uses your account.
- **Extract EOB fields and tables:** pick your own published project and version.

Your project needs an Explanation of Benefits group with Claim Number, Member ID, Date of Service, Patient Name and Provider Name, plus Claim Totals and a Service Line Items table inside it.

**6. Run `DenialDispatcher`, then `WorkDenials`.** Start with one or two PDFs in `InputFolder`, because Document Understanding uses your monthly credits.

**7. Close Studio before `WorkDenials`.** The model needs about 7 GB, and memory was already 93% full in earlier runs. Publish the project and start it from Assistant or Orchestrator.

**8. Run `DenialReviewer`, then `DenialReporter`.** Answer a task in Action Center first to see it closed in the report. With `SendEmail` FALSE it needs no mail setup. To send:

- Set up classic Outlook on the robot's PC, signed in to the account that sends the report. The new Outlook app doesn't work with this activity. If classic Outlook opens an old mailbox, make a new profile and set it as the default, because the robot uses the default profile.
- Add a Text asset named `DenialReportTo` to the `Shared` folder with who gets the report. Separate addresses with `;`.
- Set `SendEmail` to TRUE.

**9. Check the run.** This compares what the robots saved with the answer keys in the agent repo. It only works for the 14 sample PDFs.

```powershell
cd C:\Users\YourName\Projects\uipath-eob-denial-automation
..\eob-denial-agent\.venv\Scripts\python.exe scripts\check_run.py
```

It lists every line in `robot_data\run_check.csv`.

## What to expect from the 14 sample PDFs

81 queue items: 63 are payments or patient balances that rules settle, 16 need a CO-97 note, and 2 go to a person because modifier facts are missing. Rules decide all of them and code writes the notes, so none call the model. The performer needs about 7 minutes for all 81. Reading the PDFs takes about 30 seconds each.

The PDFs only contain CO-97 denials. Set `LoadTestLines` to TRUE in the dispatcher's `Config.xlsx` to also load the 49 made-up denials, which cover the other codes. The model decides 26 of those.

## Limits

- **Facts come from a file.** An EOB doesn't say whether an authorization is on file or which modifier was right. The dispatcher reads those from `denial_test_lines.csv` in the agent repo. A real version would get them from the billing system.
- **Answers are saved, not acted on.** Nothing enters the reviewer's decision in a billing system or sends the corrected note.
- **Answers are read on a run, not right away.** `DenialReviewer` has to run before the reporter for the report to show them.
- **Sending needs classic Outlook** and a signed-in user. Without either, the Microsoft 365 activities are the replacement for that one step.
- **The report is a plain email attachment.** With real patient data it would need encryption, or a link to a secured folder.
- **Routine notes are only saved,** in `robot_data\results`. Someone still has to read them before they go out.
- **Ollama has to be running already.** The robot checks for it but won't start it.
- Description text gets one correction: Document Understanding reads "GI" as "Gl" on the Acme layout.

## Credits

The REFramework files come from UiPath's template (MIT, copyright 2019 UiPath), by way of [uipath-ai-skills](https://github.com/marcelocruzrpa/uipath-ai-skills) (MIT, copyright 2026 Marcelo Cruz), whose generators and linter were used to build these projects. Both licenses are in `THIRD_PARTY_LICENSES.md`.
