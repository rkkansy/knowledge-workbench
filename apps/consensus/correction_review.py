"""Compare replayed evidence pins without changing any judgment or copy."""

from functools import cache
from itertools import islice

from .engine import PROFILES


class _Incomplete(Exception):
    """A reference cannot be resolved safely in this prefix."""


def _check(valid):
    if not valid:
        raise _Incomplete


def _inventory(case, claim):
    """Validate both directions of every local replacement before following it."""
    sources = {}
    for sid, row in case.sources.items():
        if row.get("claim") != claim:
            continue
        _check(row.get("id") == sid)
        _check(
            all(
                isinstance(row.get(key), str)
                for key in ("title", "text", "quote", "direction")
            )
        )
        prior = row.get("supersedes")
        if prior is not None:
            # Replacements point back to an earlier insertion on this exact claim.
            _check(isinstance(prior, str) and prior in sources)
            _check(sources[prior].get("replaced_by") == sid)
        sources[sid] = row
    for sid, row in sources.items():
        next_id = row.get("replaced_by")
        if next_id is not None:
            _check(isinstance(next_id, str) and next_id in sources)
            _check(sources[next_id].get("supersedes") == sid)
    current = [sid for sid, row in sources.items() if not row.get("replaced_by")]
    return sources, current


def _compare(case_id, claim, case, inventory, snapshot, profile=None):
    sources, current = inventory
    _check(isinstance(snapshot, dict))
    revision, pinned = snapshot.get("revision"), snapshot.get("sources")
    _check(isinstance(revision, str) and revision in case.revision_sizes)
    _check(isinstance(pinned, list))
    _check(all(isinstance(sid, str) and sid in sources for sid in pinned))
    pinned_ids = set(pinned)
    _check(pinned == [sid for sid in sources if sid in pinned_ids])
    if profile is None:
        # Copies see a complete upstream revision. A review nested in a start
        # event instead sees the sources at that entry, before any later entries.
        premises, count = case.revision_sizes[revision]
        _check(claim in islice(case.premises, premises))
        available = set(islice(case.sources, count))
        _check(
            pinned
            == [
                sid
                for sid, row in sources.items()
                if sid in available and row.get("replaced_by") not in available
            ]
        )
    if pinned == current:
        return None

    def excerpt(sid):
        row = sources[sid]
        return dict(
            id=f"{case_id}/{sid}",
            title=row["title"],
            quote=row["quote"],
            direction=row["direction"],
        )

    replacements = []
    for sid in pinned:
        chain = [f"{case_id}/{sid}"]
        while successor := sources[sid].get("replaced_by"):
            _check(successor not in pinned_ids)
            chain.append(f"{case_id}/{successor}")
            sid = successor
        if len(chain) > 1:
            replacements.append(chain)
    return dict(
        kind="assessment" if profile else "upstream",
        case=case_id,
        claim=claim,
        profile=profile,
        revision=revision,
        before=[excerpt(sid) for sid in pinned],
        current=[excerpt(sid) for sid in current],
        replacements=replacements,
        source_paths=[],
    )


def _copies(debates, inventory, active, premise):
    """Walk premise pins even when the active sources no longer use a copy."""
    case_id, claim = active, premise
    path, revisions = [f"{active}/{premise}"], []
    sources, current = inventory(active, premise)
    links = {sid: [f"{active}/{sid}"] for sid in current}
    seen = {(active, premise)}
    while True:
        local = debates[case_id].premises[claim]
        _check(local.get("id") == claim)
        copied = [sid for sid, row in sources.items() if "copied_from" in row]
        if "origin" not in local:
            _check(not copied)
            return
        pin = local["origin"]
        _check(isinstance(pin, dict))
        parent, target = pin.get("case"), pin.get("claim")
        _check(isinstance(parent, str) and parent != case_id and parent in debates)
        upstream = debates[parent]
        _check(isinstance(target, str) and target in upstream.premises)
        _check((parent, target) not in seen)
        _check(local.get("text") == upstream.premises[target].get("text"))
        seen.add((parent, target))

        remote, current = inventory(parent, target)
        notice = _compare(parent, target, upstream, (remote, current), pin)
        _check(len(copied) == len(pin["sources"]))
        # Follow the IDs recorded by reuse, never a passage text match. A local
        # replacement drops a path from links while leaving its pin auditable.
        forwarded = {}
        for sid, original in zip(copied, pin["sources"], strict=True):
            ref = f"{parent}/{original}"
            _check(sources[sid]["copied_from"] == ref)
            _check(
                all(
                    sources[sid][key] == remote[original][key]
                    for key in ("title", "text", "quote", "direction")
                )
            )
            if sid in links:
                forwarded[original] = [*links[sid], ref]
        path.append(f"{parent}/{target}")
        revisions.append(pin["revision"])
        if notice:
            notice["source_paths"] = [
                trail
                for sid, trail in forwarded.items()
                if remote[sid].get("replaced_by")
            ]
            yield dict(notice, paths=[path.copy()], path_revisions=[revisions.copy()])
        case_id, claim = parent, target
        sources, links = remote, forwarded


def review_notices(debates, active):
    """Group changes by upstream inventory, keeping every pinned path.

    The first path supplies premise and revision. Read premises and
    path_revisions for all the affected copies, including copies made at
    different revisions that saw the same evidence.
    """
    case = debates[active]
    grouped = {}

    @cache
    def inventory(case_id, claim):
        return _inventory(debates[case_id], claim)

    for premise in case.premises:
        local = dict(paths=[[f"{active}/{premise}"]], path_revisions=[[]])
        try:
            # Discard a partial traversal if a later reference is inconsistent.
            notices = list(_copies(debates, inventory, active, premise))
            for profile in PROFILES:
                snapshots = case.review_snapshots[profile]
                if premise in snapshots:
                    change = _compare(
                        active,
                        premise,
                        case,
                        inventory(active, premise),
                        snapshots[premise],
                        profile,
                    )
                    if change:
                        notices.append(dict(change, **local))
        except _Incomplete:
            notices = [
                dict(
                    kind="incomplete",
                    case=active,
                    claim=premise,
                    profile=None,
                    revision=None,
                    before=[],
                    current=[],
                    replacements=[],
                    source_paths=[],
                    **local,
                )
            ]
        for notice in notices:
            key = (
                notice["kind"],
                notice["case"],
                notice["claim"],
                tuple(s["id"] for s in notice["before"]),
                notice["profile"],
            )
            if key not in grouped:
                grouped[key] = dict(notice, premise=premise, premises=[premise])
            else:
                prior = grouped[key]
                prior["premises"].append(premise)
                for field in ("paths", "path_revisions", "source_paths"):
                    prior[field].extend(notice[field])
    return list(grouped.values())
