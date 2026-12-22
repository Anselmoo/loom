"""POC — not production code, may be deleted.

argparse wiring for scripts/loom.py.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .beads import cmd_bead
from .box import cmd_box_check, cmd_box_open, cmd_box_pack
from .claims import cmd_claim, cmd_release
from .common import LoomError, repo_root
from .config import loom_root
from .coordination import cmd_coordination
from .evidence import VERDICTS, cmd_amend, cmd_check, cmd_close, cmd_open, cmd_park, cmd_seal, cmd_verdict
from .guard import cmd_guard
from .metrics import cmd_metrics
from .overrides import cmd_override
from .pages import cmd_clusters, cmd_morning, cmd_questions
from .pm import cmd_pm_check, cmd_pm_new
from .progress import cmd_statusline
from .resume import cmd_checkpoint, cmd_resume
from .review import cmd_confirm, cmd_question, cmd_snapshot, cmd_snapshot_compare
from .setup import cmd_setup
from .status import cmd_status
from .trace import cmd_trace
from .waiting import cmd_waiting

USAGE = """\
    loom.py claim <bead> [--run CMD] [--neighbour CMD] [--predict P ...] [--spike] [--beads A,B]
    loom.py open <bead> --run CMD [--neighbour CMD] [--predict PATH ...] [--expect-pass]
    loom.py amend <bead> --run CMD [--why TEXT] [--expect-pass]
    loom.py close <bead> [--ci URL --sha SHA --exit N]
    loom.py seal <bead>
    loom.py park <bead> --reason TEXT [--owner]
    loom.py bead dep <later> <earlier> | bead note <id> TEXT
    loom.py release <bead>
    loom.py verdict <bead> PASS|CONCERNS|BLOCKING --report FILE
    loom.py check [--bead ID] [--base REF] [--paths src/] [--types bug,feature]
    loom.py trace [--json] [--html] [--strict] [--ignore-in-progress]
    loom.py override --who W --why Y (--expires ISO | --hours N) (--paths P ... | --branch B | --all)
    loom.py box pack <id> --answer FILE --question Q --rule R --holder WHO --recipient age1...
    loom.py box open <id> --result FILE --identity FILE|- --by WHO --why Y --out FILE
    loom.py box check
    loom.py guard session-start|user-prompt-submit|pre-tool-use|stop   (hook JSON on stdin)
    loom.py pm new --trigger fix-on-fix --beads ID[,ID] [--observation TEXT]
    loom.py pm check
    loom.py status [--brief] [--days 14]
    loom.py metrics [--bead ID] [--json | --html]
    loom.py statusline   (Claude Code statusLine JSON on stdin)
    loom.py setup [--statusline]
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="loom.py",
        description="loom: claimed beads, evidence, trace and post-mortems, enforced by hooks.",
        epilog=USAGE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--root", help="loom folder (default: config, then 'loom')")
    sub = parser.add_subparsers(dest="command", required=True)

    coordination = sub.add_parser("coordination", help="manage commit-pinned shared documents")
    actions = coordination.add_subparsers(dest="action", required=True)
    q = actions.add_parser("sync")
    q.add_argument("--checkout", required=True)
    q.add_argument("--revision", required=True)
    q = actions.add_parser("verify")
    q.add_argument("--checkout")
    actions.add_parser("status")
    coordination.set_defaults(func=cmd_coordination)

    p = sub.add_parser("claim", help="claim a bead on this branch and open its evidence")
    p.add_argument("bead")
    p.add_argument("--run", help="acceptance command (default: the bead's acceptance)")
    p.add_argument("--neighbour", help="command for one neighbouring behaviour")
    p.add_argument("--predict", nargs="*", help="files the change is expected to touch")
    p.add_argument("--expect-pass", action="store_true", help="characterization: before must pass")
    p.add_argument("--spike", action="store_true", help="mechanism-first probe: edit, never commit")
    p.add_argument("--beads", help="more beads this branch integrates (merge train), comma separated")
    p.add_argument("--no-bd", action="store_true", help="do not call `bd update --claim`")
    p.set_defaults(func=cmd_claim)

    p = sub.add_parser("release", help="drop this branch's claim without closing")
    p.add_argument("bead")
    p.set_defaults(func=cmd_release)

    p = sub.add_parser("open", help="record the failing before state of a bead")
    p.add_argument("bead")
    p.add_argument("--run", required=True, help="acceptance command, as the user would type it")
    p.add_argument("--neighbour", help="command for one neighbouring behaviour")
    p.add_argument("--predict", nargs="*", help="files the change is expected to touch")
    p.add_argument("--expect-pass", action="store_true", help="characterization: before must pass")
    p.set_defaults(func=cmd_open)

    p = sub.add_parser("amend", help="append an acceptance criterion found mid-bead")
    p.add_argument("bead")
    p.add_argument("--run", required=True)
    p.add_argument("--why")
    p.add_argument("--expect-pass", action="store_true")
    p.set_defaults(func=cmd_amend)

    p = sub.add_parser("close", help="record the after state at HEAD, or from an external CI run")
    p.add_argument("bead")
    p.add_argument("--ci", help="pipeline or job URL/id whose result is the after state")
    p.add_argument("--sha", help="commit the external run tested (with --ci)")
    p.add_argument("--exit", type=int, help="result of the external run (with --ci)")
    p.add_argument("--off-scope", metavar="REASON", help="accept changed files outside the bead's paths")
    p.set_defaults(func=cmd_close)

    p = sub.add_parser("seal", help="after committing what close saw, move after.sha to HEAD")
    p.add_argument("bead")
    p.set_defaults(func=cmd_seal)

    p = sub.add_parser("park", help="stop work on a bead with a reason; releases the claim")
    p.add_argument("bead")
    p.add_argument("--reason", required=True)
    p.add_argument("--owner", action="store_true", help="a question for the owner: label owner, status blocked")
    p.set_defaults(func=cmd_park)

    p = sub.add_parser("verdict", help="store the verifier's report verbatim")
    p.add_argument("bead")
    p.add_argument("value", choices=VERDICTS)
    p.add_argument("--report", required=True)
    p.set_defaults(func=cmd_verdict)

    p = sub.add_parser("check", help="CI gate for one bead's evidence")
    p.add_argument("--bead")
    p.add_argument(
        "--base",
        help="ref to diff against (default: $CI_MERGE_REQUEST_DIFF_BASE_SHA, then [tool.loom] base, "
        "then the remote HEAD, then <remote>/main or /master, then the local main or master)",
    )
    p.add_argument("--paths", default="src/")
    p.add_argument("--types", default="bug,feature")
    p.add_argument("--require-verdict", action="store_true")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("trace", help="the chain graph and its loose ends")
    p.add_argument("--json", action="store_true")
    p.add_argument("--html", action="store_true", help="write <root>/reports/TRACE.html")
    p.add_argument("--strict", action="store_true", help="exit 1 when a loose end exists")
    p.add_argument(
        "--ignore-in-progress",
        action="store_true",
        help="do not count the record of the bead claimed on this branch nor parked records",
    )
    p.set_defaults(func=cmd_trace)

    p = sub.add_parser("override", help="record a logged, scoped, expiring override")
    p.add_argument("--who", required=True)
    p.add_argument("--why", required=True)
    p.add_argument("--expires")
    p.add_argument("--hours", type=float)
    p.add_argument("--paths", nargs="*")
    p.add_argument("--branch")
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_override)

    box = sub.add_parser("box", help="blind boxes: an answer packed before the work, opened after the result")
    box = box.add_subparsers(dest="action", required=True)
    p = box.add_parser("pack", help="encrypt an answer for its holder and record its hash and rule")
    p.add_argument("box")
    p.add_argument("--answer", required=True, help="the readable answer, a file outside the repo")
    p.add_argument("--question", required=True, help="what the blind run answers")
    p.add_argument("--rule", required=True, help="when a result passes, fixed now")
    p.add_argument("--holder", required=True, help="who keeps the private key")
    p.add_argument("--recipient", required=True, help="the holder's public key (age1...)")
    p.set_defaults(func=cmd_box_pack)
    p = box.add_parser("open", help="decrypt a box once the result is committed, and log it")
    p.add_argument("box")
    p.add_argument("--result", required=True, help="the committed result file")
    p.add_argument("--identity", required=True, help="the holder's key file, or - to read it from stdin")
    p.add_argument("--by", required=True)
    p.add_argument("--why", required=True)
    p.add_argument("--out", required=True, help="where the readable answer goes; a file that does not exist yet")
    p.set_defaults(func=cmd_box_open)
    p = box.add_parser("check", help="CI gate: boxes unchanged, and every result committed before its opening")
    p.set_defaults(func=cmd_box_check)

    p = sub.add_parser("guard", help="hook entry point; reads the hook JSON on stdin")
    p.add_argument("event", choices=("session-start", "user-prompt-submit", "pre-tool-use", "stop"))
    p.set_defaults(func=cmd_guard, no_repo=True)

    pm = sub.add_parser("pm", help="post-mortems").add_subparsers(dest="pm_command", required=True)
    p = pm.add_parser("new")
    p.add_argument("--trigger", required=True)
    p.add_argument("--beads", required=True)
    p.add_argument("--observation")
    p.set_defaults(func=cmd_pm_new)
    p = pm.add_parser("check")
    p.set_defaults(func=cmd_pm_check)

    p = sub.add_parser("status", help="one screen of state and the next command")
    p.add_argument("--brief", action="store_true")
    p.add_argument("--days", type=int, default=14)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("bead", help="new, claim, close, show, list: the same on bd and the file store")
    bead = p.add_subparsers(dest="action", required=True)
    q = bead.add_parser("new")
    q.add_argument("--title", required=True)
    q.add_argument("--type", default="task")
    q.add_argument("--spec-id")
    q.add_argument("--acceptance")
    q.add_argument("--description")
    q.add_argument("--paths", nargs="+", help="folders the bead may change; close flags files outside them")
    q = bead.add_parser("claim")
    q.add_argument("id")
    q = bead.add_parser("close")
    q.add_argument("id")
    q.add_argument("--reason")
    q = bead.add_parser("show", help="print one bead: fields, deps, labels, notes, description")
    q.add_argument("id")
    q = bead.add_parser("update")
    q.add_argument("id")
    q.add_argument("--acceptance")
    q.add_argument("--spec-id")
    q.add_argument("--paths", nargs="+")
    q = bead.add_parser("dep", help="record that <later> is blocked by <earlier>")
    q.add_argument("later")
    q.add_argument("earlier")
    q = bead.add_parser("note", help="append one note to a bead")
    q.add_argument("id")
    q.add_argument("text")
    q = bead.add_parser("list")
    q.add_argument("--status", help="open, in_progress, closed")
    q.add_argument("--label", help="e.g. owner (questions for the next decide round)")
    q.add_argument(
        "--order",
        choices=["dgraph"],
        help="dgraph: parent decisions' beads first, so a bead never waits on a later one",
    )
    p.set_defaults(func=cmd_bead)

    p = sub.add_parser("metrics", help="lines per category and pace for a bead and the run")
    p.add_argument("--bead", help="default: the bead claimed on this branch")
    p.add_argument("--json", action="store_true")
    p.add_argument("--html", action="store_true", help="write <root>/reports/METRICS.html")
    p.set_defaults(func=cmd_metrics)

    p = sub.add_parser("questions", help="write <root>/reports/QUESTIONS.html for more than five open questions")
    p.add_argument("--force", action="store_true", help="write the page for any number of questions")
    p.set_defaults(func=cmd_questions)

    p = sub.add_parser("clusters", help="group new D-entries for one decision-critic per cluster")
    p.add_argument("decisions", nargs="+")
    p.set_defaults(func=cmd_clusters)

    p = sub.add_parser("morning", help="write <root>/reports/MORNING.html: the overnight decisions to review")
    p.set_defaults(func=cmd_morning)

    p = sub.add_parser("checkpoint", help="save the active bead's local recovery checkpoint")
    p.set_defaults(func=cmd_checkpoint)
    p = sub.add_parser("resume", help="inspect the current bead and recovery checkpoint without running acceptance")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_resume)

    p = sub.add_parser("waiting", help="everything waiting for the owner, as direct questions in bundles")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_waiting)

    p = sub.add_parser("decision-question", help="the confirmation question, quoted from the D-entry itself")
    p.add_argument("decision")
    p.set_defaults(func=cmd_question)

    p = sub.add_parser("decision-confirm", help="bind owner confirmation to the current decision text")
    p.add_argument("decision")
    p.add_argument("--by", required=True)
    p.set_defaults(func=cmd_confirm)

    p = sub.add_parser("review-snapshot", help="capture the current tree before a verifier round")
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("review-compare", help="check whether a verifier round saw a stable tree")
    p.add_argument("snapshot")
    p.set_defaults(func=cmd_snapshot_compare)

    p = sub.add_parser("setup", help="loom section in CLAUDE.md/AGENTS.md, PRIME.md, bd init advice")
    p.add_argument("--statusline", action="store_true", help="print the settings.json statusLine snippet only")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("statusline", help="one progress line for Claude Code's statusLine (JSON on stdin)")
    p.set_defaults(func=cmd_statusline, no_repo=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "no_repo", False):
        return args.func(args, None, None)
    try:
        repo = repo_root(Path.cwd())
        return args.func(args, repo, loom_root(repo, args.root))
    except LoomError as error:
        print(f"loom: {error}", file=sys.stderr)
        return 1
