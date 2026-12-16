# Prometheus Course: commands
Run from the public checkout with Python 3.12 or 3.13:
    python -B -m prometheus_course --help
    python -B -m unittest discover -s tests -v

Commands below follow python -B -m prometheus_course:
    init INPUT.json NEW_WORKSPACE --budget N [--workers N]
    status WORKSPACE
    verify WORKSPACE
    claim WORKSPACE WORKER TASK
    finish WORKSPACE WORKER TASK TOKEN
    offline WORKSPACE WORKER
    pause WORKSPACE
    resume WORKSPACE
    revise WORKSPACE INPUT.json
    approve WORKSPACE
    export WORKSPACE [--interrupt before|after]
    reconcile WORKSPACE
    cancel-export WORKSPACE

INPUT.json is UTF-8 with optional BOM, with exact object keys schema ("prometheus.course-input.v1"), roster (ordered array of objects with id/name), and lessons (ordered array of objects with id/title). Values are strings, preserved without type inference. IDs must be unique/nonempty in their branch. Input limit 1 MiB. Use only fictional data in walkthroughs and avoid public copies of a working workspace. The database stores parsed input and an original source byte digest; it does not reconstruct original input whitespace, BOM, or encoding.

Independent tasks roster and inventory feed report; review depends on report. export is separate: explicit approval binds the current reviewed bytes. claim returns a lease token; finish requires the same worker, task, and token. offline releases an uncommitted lease without refund. pause blocks new claims and exports, but accepted work and the ability to finish existing claims remain. revise creates a new logical revision and invalidates leases and approvals; unchanged accepted branches may be reused, and old accepted results remain in history. New exports are stored as WORKSPACE/export-vREV/course-package.json. Nothing overwrites an older export.

Each successful claim costs one synthetic unit, including a claim later released after interruption. Export intent, approval, reconciliation, and blocked commands do not consume claim units; export intent and its receipt are recorded separately. An approved export can complete with zero remaining claim units. No fee, real model invocation, or network action occurs; scheduling units are not money or measured human time.
- Exit 0 is a successfully recorded command, not necessarily a completed export. In particular, export --interrupt before|after returns 0 with UNKNOWN; reconciliation can return UNKNOWN/MISSING or UNKNOWN/CONFLICT without writing or completing anything.
- Exit 2 indicates a blocked/invalid request or a local failure. Inspect status before deciding what to do next.
- UNKNOWN cannot be retried or revised automatically. reconcile checks the exact existing bytes; a matching digest completes the intent without another write. A missing output can be explicitly abandoned by cancel-export if you know that no output was written. Conflicting bytes never get overwritten or silently cleared. A new goal after explicit cancellation requires a fresh revision and approval.
- verify checks the stored event digest chain, current/old accepted results, and completed exports. Local digests are integrity checks, not proof of actor identity. Use a trusted local workspace.
