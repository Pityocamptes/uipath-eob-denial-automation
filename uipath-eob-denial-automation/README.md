# EOB Denial Automation (UiPath)

Three UiPath projects that take EOB PDFs to worked denials. Document Understanding reads the PDFs, an Orchestrator queue holds the claim lines, a local AI agent decides each one and drafts the note, and Action Center gets whatever needs a person. All data is fake.

It builds on two other repos:

- [uipath-eob-document-understanding](https://github.com/Pityocamptes/uipath-eob-document-understanding): the EOB extraction, its Document Understanding project and the sample PDFs.
- [eob-denial-agent](https://github.com/Pityocamptes/eob-denial-agent): the denial agent. `WorkDenials` runs its `work_line.py`, so you need a copy of that repo on the same PC. The rules, prompts and checker stay there.

| Project | Type | One transaction is | What it does |
|---|---|---|---|
| `ExtractEOBs` | REFramework | one PDF | Document Understanding reads the EOB. Code cleans the values, checks that the lines add up to the claim totals, and writes one JSON file. |
| `DenialDispatcher` | plain workflow | not applicable | Adds the facts each line needs and loads the `DenialLines` queue. The reference is `file\|line`. |
| `WorkDenials` | REFramework | one claim line | Runs `work_line.py` on the line and acts on the result. |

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

Built and tested outside Studio, so **the projects have not been opened in Studio or run on a robot yet**.

Tested:

- The code steps, compiled and run on the saved Document Understanding output (14 EOBs, 81 lines, all totals match) and then on all 130 test lines through the real `work_line.py`. The model was a stand-in, and 130 of 130 lines came out as expected.
- Failures: wrong totals, missing fields, a hung script, a missing result, and a result for the wrong line.
- Every VB expression in the new workflows compiles against stand-ins for the UiPath types.

Not tested: package restore, the activities themselves, Orchestrator, Action Center, and the real model through `work_line.py`.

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
uip rpa validate --project-dir ExtractEOBs
```

Repeat for `DenialDispatcher` and `WorkDenials`. If a package version isn't found, pick the nearest one in Manage Packages.

**5. Check the paths** on the Settings sheet of `Data\Config.xlsx` in `ExtractEOBs` and `WorkDenials`. If you move either folder, also set `in_AgentFolder` and `in_DataFolder` on the dispatcher.

**6. Run in order.** For the first `ExtractEOBs` run, point `InputFolder` at a folder with one PDF. Document Understanding uses your monthly credits, and files already extracted are skipped.

**7. Close Studio before `WorkDenials`.** The model needs about 7 GB, and memory was already 93% full in earlier runs. Publish the project and start it from Assistant or Orchestrator.

## What to expect from the 14 sample PDFs

81 queue items: 63 are payments or patient balances that rules settle, 16 need a CO-97 note, and 2 go to a person because modifier facts are missing. At about 30 seconds a note, allow 10 to 15 minutes.

The PDFs only contain CO-97 denials. Set `in_LoadTestLines` to True on the dispatcher to also load the 49 made-up denials, which cover the other codes.

## Limits

- **Facts come from a file.** An EOB doesn't say whether an authorization is on file or which modifier was right. The dispatcher reads those from `denial_test_lines.csv` in the agent repo. A real version would get them from the billing system.
- **Nothing collects the reviewer's answer.** Tasks are created and the robot moves on. Edits stay in Action Center.
- **Routine notes are only saved,** in `robot_data\results`. Someone still has to read them before they go out.
- **Ollama has to be running already.** The robot checks for it but won't start it.
- Description text gets one correction: Document Understanding reads "GI" as "Gl" on the Acme layout.

## Credits

The REFramework files come from UiPath's template (MIT, copyright 2019 UiPath), by way of [uipath-ai-skills](https://github.com/marcelocruzrpa/uipath-ai-skills) (MIT, copyright 2026 Marcelo Cruz), whose generators and linter were used to build these projects. Both licenses are in `THIRD_PARTY_LICENSES.md`.
