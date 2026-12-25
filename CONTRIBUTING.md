# Contributing to Knowledge Workbench

A short, reproducible example is a useful first contribution. Start with
[an issue](https://github.com/rkkansy/knowledge-workbench/issues/new/choose)
if you want to discuss a change before writing code.

## Three ways to help

### Write a case where the decision survives

Imagine a library that extends its hours if either evening visits or unique
visitors increase. Both counts initially rise. A correction removes the
increase in unique visitors. Write down the two original source sentences,
the corrected one and the reason that should survive. What should a report
that copied the visitor count display?

A good issue names the exact claim, the decision rule and what should
change. A regression test can follow the existing
[correction cases](tests/consensus/test_correction_review.py). Try one extra
copy or a second correction. Keep the original text recoverable.

### Check the interface using only the keyboard

Run the [browser demo](README.md#try-it-in-a-minute). Navigate from an
argument to its evidence and back. Try the same steps after a correction.
Record the first control that loses focus or gives too little context.
Include the keys pressed, the expected focus target and the actual result.
Inspect [the interface](apps/consensus/static/debate.js) for a small fix.

### Design a simpler baseline

Sketch a view that uses search, direct links and revision history to
answer the same question as the graph. Use the same source text, release
order and time allowance. Describe one error that would count against
each view. A written proposal is enough. Keep this to study design and
fictional examples. Please do not recruit people or collect responses.

## Run the checks

Python 3.11+ on a POSIX system is required for file locking. From the
repository root, use a virtual environment for the development tools.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check apps scripts knowledge tests
```

With the environment active, `make check` runs both checks. For interface
changes, also try the browser steps above. Describe what you checked
and any limitations in your pull request.

## Keep the evidence traceable

- Preserve exact quotes, byte offsets and the versions available at review time.
- Keep a source, a rule and a person's explicit assessment distinct. A copy
  carries its evidence. It never inherits another person's judgment.
- Preserve earlier decisions on replay. Flag a stale reference for review
  without rewriting the copy.
- Use only original fictional passages in public examples. Keep personal
  information, raw logs, exports and credentials out of issues and commits.

Please keep changes focused and include a regression test when behavior
changes. This project uses the [MIT License](LICENSE).
