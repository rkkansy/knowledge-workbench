"""Keep the application downstream of the graph and separate from experiments."""

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def imports(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            for item in node.names:
                yield item.name.split(".")[0]
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            yield node.module.split(".")[0]


def test_application_uses_domain_without_research_or_reverse_dependencies():
    for package, forbidden in (
        ("knowledge", {"apps", "scripts", "experiments"}),
        ("apps/consensus", {"scripts", "experiments"}),
    ):
        for path in (ROOT / package).rglob("*.py"):
            assert not forbidden.intersection(imports(path)), path


def test_legacy_and_module_entry_points_replay_the_same_trial():
    outputs = []
    for args in (["scripts/consensus.py"], ["-m", "apps.consensus"]):
        result = subprocess.run(
            [sys.executable, *args, "--demo"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=True,
        )
        outputs.append(result.stdout)
    assert outputs[0] == outputs[1]
    assert "Sam · against" in outputs[0]


def test_the_server_can_read_the_packaged_template_and_assets():
    from apps.consensus.server import ASSETS, FILES

    page = (ASSETS / FILES["/"][0]).read_text()
    assert page.count("{{TOKEN}}") == 1
    for route, (name, _) in FILES.items():
        assert (ASSETS / name).is_file()
        if route != "/":
            assert route in page
