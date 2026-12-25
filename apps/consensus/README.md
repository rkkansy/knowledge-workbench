# Read the workbench from source to decision

1. [example.py](example.py) sets up the fictional bus routes, two perspectives
   and two scheduled releases. Change the fixture in a local copy to try a
   different case.
2. [engine.py](engine.py) checks source quotes and premises, applies the
   decision rules and recomputes which arguments still stand. An argument
   can require several premises together. See the [domain types](../../knowledge/arguments/model.py).
3. [workspace.py](workspace.py) appends each action to the local log.
   Replaying the log reconstructs the evidence available at each step.
4. [correction_review.py](correction_review.py) follows direct and indirect
   copies, compares pinned evidence with current evidence and flags old
   assessments. [The tests](../../tests/consensus/test_correction_review.py)
   include a direct and indirect path to the same corrected source.
5. [server.py](server.py) serves the [interface](static/) on loopback.
   [The command line](__main__.py) runs the same workspace in a temporary
   directory for the demo.

The optional [model adapter](argument_panel.py) runs only when the operator
requests a local model. Its proposals are stored separately and require
review. Keep it disabled for the default demo and tests.

## Inspect a private local export

From a second terminal at the repository root, use
`python3 -m apps.consensus --export` to print the workspace as JSON.
Compare `current.review_notices` with `current.review_snapshots` to see
which sources changed since a review. For a separate workspace, pass
`--log tmp/another-trial.jsonl` to both the server and export commands.

The log can contain everything you entered. Share a small invented
reproduction in an issue and keep the original export on your machine.
