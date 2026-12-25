# Knowledge Workbench

**A source gets corrected. Which arguments still hold?**

A city tries free weekend buses. Boardings rise from 1,000 to 1,200. The
first report also claims the service reached 100 more people. Then the
transit office finds duplicate rider IDs.

| Evidence available | Mira · More trips are enough | Sam · Reach must grow |
| --- | --- | --- |
| Boardings rose 20%. The rider count is unknown. | Keep the trial | Undecided |
| The register shows 600 riders, up from 500. | Keep the trial | Keep the trial |
| The correction shows 500 riders in both years. | Keep the trial | End the trial |

**The grant report still cites 600.** The workbench flags the copied claim,
shows the old and corrected evidence side by side, and leaves the original
judgment intact. You can trace the same problem through multiple copies.

This is a local Python prototype for exploring how evidence, arguments and
disagreement change over time. Mira and Sam follow fictional decision rules.
The demo records no human votes.

## Try it in a minute

Use Python 3.11 or newer on macOS, Linux or WSL. The demo needs only the
standard library. It runs offline without a database, API key or model.

```sh
git clone https://github.com/rkkansy/knowledge-workbench.git
cd knowledge-workbench
python3 -m apps.consensus --demo
```

The terminal replay includes the grant report and discards its temporary
log. To explore the original bus question in a browser, start the local app.

```sh
python3 -m apps.consensus
```

Open [127.0.0.1:8770](http://127.0.0.1:8770/). Select **Add rider count**
then **Apply correction**. In **History**, compare the two reasons Mira
had before the correction with the one that survives. In **Evidence**,
inspect the exact quote behind the rider count. Use **Questions → Start a
fresh bus trial** to replay it. Press Ctrl+C in the terminal to stop.

Use fictional material only. The browser app saves entries on this computer
in `tmp/consensus/debates.jsonl`. **Export log** includes all local cases,
their history and any optional model responses. Keep logs private.

## Help us find the next failure

Can someone reconstruct a decision more reliably from linked arguments
than from a good set of searchable passages? We have working software
and constructed tests. The benefit to readers remains an open question.

* **Write a counterexample.** Invent a small case where the answer stays
  the same but its original justification disappears.
* **Test the interface.** Can a keyboard user follow a copied premise
  back to its correction and return to the same place?
* **Review the method.** Sketch a fair comparison with a simpler passage
  viewer that gives readers the same sources and history.

[Pick a first task](CONTRIBUTING.md) · [Open an issue](https://github.com/rkkansy/knowledge-workbench/issues/new/choose) · [Read the code map](apps/consensus/README.md)

Contributions can be as small as a few lines of fictional evidence and an
explanation of what the workbench should do. This project is in development.
We are seeking collaborators. No participant study is running.

[MIT License](LICENSE)
