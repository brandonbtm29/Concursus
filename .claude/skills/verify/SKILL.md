---
name: verify
description: Prove that a change to Concursus still gives right answers. Use before calling a change done, opening a pull request or merging, and when asked whether Concursus works on a computer.
---

# Verify Concursus

The real check is the verification suite plus the tests. A model that runs and draws a plausible picture proves nothing: the
damage this program can do is a wrong number that looks right.

Run from the top folder of the repository, with its own `.venv`. On Windows write `.venv\Scripts\` for `.venv/bin/`, and
set the variable of step 1 first (`$env:QT_QPA_PLATFORM = "offscreen"`).

## The full check

All three steps have to pass.

1. The tests. They also solve the fast verification cases, and the models printed in the manual.

       QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q

2. Every verification case, the slow ones included.

       .venv/bin/concursus verify

3. The problems without a closed-form answer, solved again by scikit-fem.

       .venv/bin/concursus crosscheck

If a module is missing: `.venv/bin/python -m pip install -e ".[dev]"`.

Steps 1 and 2 take about 4 and 5 minutes on a recent laptop, step 3 a few seconds. Give them a long time limit or run them in the background, and wait for the
end. On Windows every process can reserve 7 to 12 GB of memory, so do not start more than three at once unless the computer has plenty.

## While working

- One case: `.venv/bin/concursus verify <name> --detail` prints each number, its reference and the allowed error.
  `concursus verify --json` gives the same for a script. The names are in `docs/reference/verification.md`.
- After a failure, run only what failed until it passes, then the full check once.
- Text only, no program change: `.venv/bin/python -m pytest -q tests/test_manual.py` is enough.

## Reading the result

- Pass means exit code 0, no failed test, and equal counts in the last line of steps 2 and 3, such as "134 of 134 cases pass". The number of cases has
  to match README.md. Fewer cases than before is a failure, not a pass.
- A line from UMFPACK about a singular matrix after the test summary is normal: a test provokes it.
- Skipped tests are normal: some belong to another operating system or need the 3D extras. `pytest -rs` gives the reasons.
- Never widen an allowed error, drop a comparison or coarsen a reference to get a pass. Find the cause first: refine the mesh
  (`concursus refine`), lower `tol`, raise the order. If the reference is wrong, say so and name the better source.
- A case that solves the same equations another way shows that they are solved right. It does not show that they describe the
  real thing. Do not call a physics compared with measurements unless `docs/verification.md` says so.

## A change is not covered by old cases

- New physics or a new setting needs its own case with an outside answer, and a line in
  `concursus/verification/references.py`. Undo the change, or plant an error in it, and see that the case fails.
- Then run `.venv/bin/python docs/generate.py`, and correct the counts in `README.md`, `docs/verification.md` and
  `docs/install.md`. No test checks those counts.
- If an old model file now gives another answer, add a row to `docs/changes.md`.

## Before anything leaves the computer

This repository is public, branches and pull request text included. Read the whole diff, and keep out measured data that is not published, personal
paths, names of computers and email addresses. Numbers in examples and cases are made up or come from a named source.
[docs/SECURITY.md](../../../docs/SECURITY.md) says why.

## Report

Give the commit, the operating system, the summary line of each step and the time it took. Name every failure and every step
that was not run. GitHub runs step 1 on Linux, macOS and Windows for each pull request. It does not run steps 2 and 3.
