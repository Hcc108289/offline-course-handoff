# Offline Course Handoff

Build and verify a **fictional course package** using a fixed, local workflow. Roster and catalog are independent. The summary depends on both, review checks the result, and export waits for explicit local approval.

[中文快速开始](QUICKSTART.zh-CN.md) · [Release notes](RELEASE_NOTES.md) · [MIT License](LICENSE)

## Run the complete example

Unzip the source and use Python 3.12 or 3.13. No installation, dependency download, account or model is required. From the folder containing `prometheus_course`:

```sh
python -B examples/demo.py PROMETHEUS_DEMO
```

Open **PROMETHEUS_DEMO/00-start.html**. Keep the page with its directory so the file links work. The demo creates a fresh directory and will not replace an existing one. It uses only original synthetic data and fixed local commands.

The example completes an initial course package, including a teacher-only catalog entry. During the run, a simulated worker goes offline and another takes over. The initial package is written locally, but an injected interruption leaves the acknowledgement unknown. The tool rejects a blind retry and a goal change until it has checked the existing file. A second explicit goal removes the teacher entry. It keeps the accepted roster, recomputes the dependent work, waits for a new approval and writes a **separate** student package.

SQLite transitions, files and verification are real. Workers, interruptions and approval decisions are part of the example. The output contains the roster and an inventory of titles, not the lesson files themselves. The demo does not send either package or claim it is approved for use outside the simulation.

## Install a local portable copy

The source demo above is the quickest route and does not require installation. To work from a separate directory, build and install the local archive using the included tool:

```sh
python -B tools/portable.py build . Prometheus.pyz
python -B tools/portable.py install Prometheus.pyz SHA_FROM_BUILD LocalInstall
```

Replace SHA_FROM_BUILD with the full SHA-256 printed by the first command; verify it against a value retained separately if using a supplied build. Use new output paths. The installer verifies the digest and does not replace an existing installation. This only copies an app locally; it does not use a registry. The direct source entry is `python -B -m prometheus_course` from the trusted checkout.

## Operate the local workflow

Change into a private local directory outside every Git checkout before placing inputs or creating a workspace. Do not share or sync the directory automatically, and do not rely on `.gitignore` for isolation. Do not use real student records, private files or external actions. The narrow input for this candidate is fiction-only UTF-8 JSON:

```json
{
  "schema": "prometheus.course-input.v1",
  "roster": [{"id": "00008", "name": "Fictional seat A"}],
  "lessons": [{"id": "guide", "title": "Echo Lab · Introduction"}]
}
```

Use distinct nonempty IDs within each list. IDs, names and titles are strings. Leading zeros, spaces, empty names/titles and list order remain unchanged. You cannot pass a script, command, credential or network address to be executed. A synthetic work unit is charged only when a task claim succeeds. Losing or releasing the lease does not restore the unit. Approval and export do not consume claim units. Units are not subscriptions, tokens, money or time.

```sh
python -B "/absolute/path/to/LocalInstall/Prometheus.pyz" init fictional-course.json workspace --budget 12 --workers 2
python -B "/absolute/path/to/LocalInstall/Prometheus.pyz" status workspace
```

Replace the placeholder with the actual path to your installed archive. Use its `--help` for operation names. Use the same workspace when resuming; do not initialize one over it.

| What you see | What to do |
| --- | --- |
| `READY`, with no pause | Use `claim WS WORKER TASK`; use the returned token with `finish WS WORKER TASK TOKEN`. Names are local labels, not external agents. |
| Paused or waiting | Check the task dependencies and pause flag. Pausing blocks new claims and export. Leases already issued can still finish. |
| A worker is known offline | Use `offline WS WORKER` before reassigning the task. This invalidates its old token; a late submission cannot replace the new lease. |
| Review accepted; export `WAITING` | Use `approve WS` only after checking this revision. Then `export WS` writes a new local version directory. |
| Export `UNKNOWN` | Do not retry, overwrite or revise. Use `reconcile WS` to check the specific local artifact. Matching bytes can confirm it; missing or conflicting bytes do not confirm completion or grant permission to retry. Cancel an unresolved attempt only when it is explicitly abandoned and its expected file is absent. |
| User changes the goal | After resolving any unknown export, use `revise WS NEW_INPUT` with the explicitly changed fictional input. Only unchanged accepted independent outputs may carry forward. Dependent work and approval must be revisited. |
| Export `COMPLETED` | Find `export-vREV/course-package.json` in the workspace for the relevant revision, then run `verify WS` and review the contents. Do not send the entire workspace as the deliverable. |

A successful command exit means the requested transition was recorded or returned. **It does not mean export is complete.** Inspect the state. The SQLite workspace keeps parsed inputs from each revision, their source digests, accepted outputs, and a chained event log. It does not reconstruct the original input bytes, quoting or BOM. The demo's visible checkpoints are a readable projection, not a substitute for `verify`. Digests are local integrity checks, not signatures, authentication or redaction. Copy only the deliberately reviewed fictional export, not the entire work directory.

## Verification and publication scope

```sh
python -B -m unittest discover -s tests -v
```

This prototype has fixed jobs for a fictional course. It does not schedule general tasks, start external agents or models, pause unknown outside effects, estimate spend, or publish. The work-unit counter and injected interruptions are not evidence that parallel agents are faster or that a scheduler beats a well-configured baseline. Python checks run on Linux 3.12 and 3.13; no Windows or phone hardware tests are claimed.

The MIT prerelease contains source and original synthetic examples. No private evaluation data is distributed.
