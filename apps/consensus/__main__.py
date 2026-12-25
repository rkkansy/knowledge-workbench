"""Explore an offline, constructed consensus and argumentation workbench."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .server import make_server
from .workspace import DEFAULT_LOG, Workspace


def demo():
    """Use the same event path as the browser without touching the operator's log."""

    with TemporaryDirectory() as folder:
        workspace = Workspace(Path(folder) / "trial.jsonl")

        def submit(action, **fields):
            return workspace.submit({"type": action, "base": workspace.head, **fields})

        state = workspace.state()
        print(f"{state['question']} (fictional trial)")
        while True:
            step = state["history"][-1]
            print(f"\n{step['label']}")
            for role, name in state["profiles"].items():
                delta = step["arguments"][role]
                reasons = [
                    f"{change} {key.upper()} ({state['arguments'][key]['title']})"
                    for change, keys in delta.items()
                    for key in keys
                ]
                print(
                    f"  {name} · {step['stances'][role]} · {', '.join(reasons) or 'no standing argument'}"
                )
            if step["reopened"]:
                print("  Review the prior agreement. The reasons changed.")
            if not state["next_release"]:
                break
            if state["stage"] == 1:
                trial = state["active"]
                other = submit(
                    "new",
                    question="Can the grant report say we reached more people?",
                    profiles={"A": "Editor", "B": "Reviewer"},
                )
                # Copy the rider premise, never the first case's reviews.
                submit("reuse", case=trial, claim="p2")
                submit("select", id=trial)
            state = submit("advance")
        grant = submit("select", id=other["active"])
        print(f"\n{grant['question']}")
        for key in grant["stale"]:
            print(f"  Review the copied premise “{grant['premises'][key]['text']}”")
            print(
                "  The register changed. No assessment carried over from the bus trial."
            )
        print(
            "\nBoth profiles follow the register by default. Neither assessed the rider count."
        )
        print(
            "Open question — Are extra trips enough if the same number of people travel?"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Replay a fictional inquiry in a temporary log, then exit",
    )
    parser.add_argument("--log", default=DEFAULT_LOG, type=Path)
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--export", action="store_true", help="Print JSON, then exit")
    parser.add_argument(
        "--model", action="append", help="Local Ollama tag. Repeat for more."
    )
    parser.add_argument("--ollama-port", type=int, default=11434)
    args = parser.parse_args()
    if args.demo:
        if args.model or args.export or args.log != DEFAULT_LOG:
            parser.error("--demo uses its own log and does not run models or export")
        demo()
        return
    ws = Workspace(args.log)
    if args.model:
        for record in ws.panel(args.model, args.ollama_port):
            print(
                record["model"],
                record["role"],
                record["error"] or "proposal recorded",
                file=sys.stderr,
            )
    if args.export:
        print(json.dumps(ws.export(), ensure_ascii=False))
        return

    with make_server(ws, args.port) as httpd:
        print(f"Constructed debate · http://127.0.0.1:{httpd.server_port}", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
