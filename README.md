# EOB Denial Automation (UiPath)

A UiPath dispatcher and performer that take EOB PDFs to worked denials. The dispatcher reads each PDF with Document Understanding and queues its claim lines. The performer has a local AI agent decide each line and draft the note, and sends whatever needs a person to Action Center. All data is fake.

It builds on two other repos:

- [uipath-eob-document-understanding](https://github.com/Pityocamptes/uipath-eob-document-understanding): the EOB extraction, its Document Understanding project and the sample PDFs.
- [eob-denial-agent](https://github.com/Pityocamptes/eob-denial-agent): the denial agent. `WorkDenials` runs its `work_line.py`, so you need a copy of that repo on the same PC. The rules, prompts and checker stay there.

| Project | Role | One transaction is | What it does |
|---|---|---|---|
| `DenialDispatcher` | dispatcher, REFramework | one PDF | Document Understanding reads the EOB. Code cleans the values, checks that the lines add up to the claim totals, and adds one `DenialLines` queue item per claim line. |
| `WorkDenials` | performer, REFramework | one queue item (one claim line) | Runs `work_line.py` on the line and acts on the result. |

## Running the dispatcher again

It is safe to rerun at any time, including after a crash partway through.

| On a rerun | What happens |
|---|---|
| A PDF was already read | Its saved result in `robot_data\extracted` is reused, so Document Understanding isn't charged again. |
| A line is already in the queue | It is skipped. The reference is `file\|line`, and the queue enforces unique references. |
| The last run stopped partway | The missing lines are added and the rest are skipped. |
| A PDF failed its checks | Nothing was queued or saved, so it is read again, which uses credits. |
| A different PDF has a name that was already used | It goes to a person as a business exception. Rename it and run again. |

To requeue a line on purpose, delete its item in Orchestrator and run the dispatcher. UiPath leaves deleted items out of the duplicate check, but still checks against items its retention policy has cleaned up.

## What each result does

| `work_line.py` says | Queue item | Action Center |
|---|---|---|
| `success`, review `none` | Successful | nothing |
| `success`, review `routine` | Successful | nothing, unless `CreateTaskForRoutineNotes` is TRUE |
| `success`, review `flagged` | Successful | "Fix the note" task |
| `business_exception` | Failed, Business, no retry | "Needs a decision" task |
| `system_exception` | Failed, Application, retried by the queue | nothing |

`WorkDenials` starts with `python work_line.py --check`. If Ollama is down or the model is missing, the job stops before it takes a line, and it checks again after every system exception.

## Status

**Neither project has been run on a robot yet.** An earlier version, with extraction and dispatching as separate projects, built in Studio. This merged dispatcher has not been opened there yet.

Tested outside Studio:

- The code steps, compiled and run on the saved Document Understanding output: 14 EOBs, 81 lines, all totals match. All 130 test lines then went through the real `work_line.py` with a stand-in model, and 130 of 130 came out as expected.
- Reruns, against a stand-in queue: a second run adds nothing and reads no PDF again. Stopping after each of the 81 lines in turn and rerunning always ends with the same 81.
- Failures: wrong totals, missing fields, a reused file name, a hung script, a missing result, and a result for the wrong line.
- Every VB expression in the new workflows compiles against stand-ins for the UiPath types.

Tested on the PC: one line through `work_line.py` with the real model, in 49 seconds.

Not tested: the activities themselves, the real queue's duplicate error, and Action Center.

## Setup

**1. Put both repos side by side** in your `Projects` folder:

```
C:\Users\Joshua\Projects\eob-denial-agent
C:\Users\Joshua\Projects\uipath-eob-denial-automation
```

**2. Try the agent with the real model first.** If this fails, nothing below will work.

```powershell
cd C:\Users\Joshua\Projects\eob-denial-agent
.venv\Scripts\Activate.ps1
python work_line.py --check
python work_line.py --sample "EOB_01_Acme.pdf|1"
```

**3. Orchestrator.** In the `Shared` folder, add a queue named `DenialLines` with **Enforce unique references** on, **Auto Retry** on and **Max # of retries** 2. Give the robot's account permission to create tasks in that folder.

**4. Open each project in Studio** and let it restore packages. Then check it:

```powershell
cd C:\Users\Joshua\Projects\uipath-eob-denial-automation
uip login
uip rpa validate --project-dir DenialDispatcher
```

Repeat for `WorkDenials`. If a package version isn't found, pick the nearest one in Manage Packages.

**5. Check the paths** on the Settings sheet of `Data\Config.xlsx` in both projects.

**6. Run `DenialDispatcher`, then `WorkDenials`.** For the first run, point the dispatcher's `InputFolder` at a folder with one PDF, because Document Understanding uses your monthly credits.

**7. Close Studio before `WorkDenials`.** The model needs about 7 GB, and memory was already 93% full in earlier runs. Publish the project and start it from Assistant or Orchestrator.

## What to expect from the 14 sample PDFs

81 queue items: 63 are payments or patient balances that rules settle, 16 need a CO-97 note, and 2 go to a person because modifier facts are missing. At about 30 seconds a note, allow 10 to 15 minutes.

The PDFs only contain CO-97 denials. Set `LoadTestLines` to TRUE in the dispatcher's `Config.xlsx` to also load the 49 made-up denials, which cover the other codes.

## Limits

- **Facts come from a file.** An EOB doesn't say whether an authorization is on file or which modifier was right. The dispatcher reads those from `denial_test_lines.csv` in the agent repo. A real version would get them from the billing system.
- **Nothing collects the reviewer's answer.** Tasks are created and the robot moves on. Edits stay in Action Center.
- **Routine notes are only saved,** in `robot_data\results`. Someone still has to read them before they go out.
- **Ollama has to be running already.** The robot checks for it but won't start it.
- Description text gets one correction: Document Understanding reads "GI" as "Gl" on the Acme layout.

## Credits

The REFramework files come from UiPath's template (MIT, copyright 2019 UiPath), by way of [uipath-ai-skills](https://github.com/marcelocruzrpa/uipath-ai-skills) (MIT, copyright 2026 Marcelo Cruz), whose generators and linter were used to build these projects. Both licenses are in `THIRD_PARTY_LICENSES.md`.
