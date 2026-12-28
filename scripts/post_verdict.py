#!/usr/bin/env python3
"""Post the Codex judge's complete comment from standard input as the Claude Reviewer (D-102)."""

import argparse
import json
import subprocess
import sys
import tempfile

from codex_worker import allowed, check_fence, isolated
import crewcontrol as cc
import ledger
import projects
import snapshot


VERDICT_QUERY = """query($owner:String!,$name:String!,$number:Int!){
  repository(owner:$owner,name:$name){
    pullRequest(number:$number){state headRefOid baseRef{target{oid}}}
  }
}"""


def post(args, body, options, repo):
    """Check both commits around the write. The merge policy checks them independently."""
    def github(*flags, text=""):
        command = allowed(["gh", *flags])
        result = subprocess.run(command, **options, text=True, input=text, capture_output=True, timeout=60)
        if result.returncode:
            raise cc.PolicyError("GitHub did not confirm the request. Check the pull request before retrying")
        return result.stdout.strip()

    def verify():
        # As in snapshot, baseRefOid can lag behind the target branch.
        owner, name = repo.split("/")
        current = json.loads(github("api", "graphql", "-f", f"query={VERDICT_QUERY}",
                                    "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={args.pr}"))
        expected = {"state": "OPEN", "headRefOid": args.head, "baseRef": {"target": {"oid": args.base}}}
        if current != {"data": {"repository": {"pullRequest": expected}}}:
            raise cc.PolicyError("The pull request changed. Check GitHub and record no verdict")

    for label, sha in (("Head", args.head), ("Tested with base at", args.base)):
        marker = f"**{label}:**"
        if not cc.SHA.fullmatch(sha) or body.count(marker) != 1 or f"{marker} `{sha}`" not in body:
            raise cc.PolicyError("The verdict needs the exact head and tested base from the template")
    verify()
    link = github("pr", "comment", str(args.pr), "--repo", repo, "--body-file", "-", text=body)
    verify()
    return link


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile")
    parser.add_argument("ticket")
    parser.add_argument("pr", type=int)
    parser.add_argument("round", type=int)
    parser.add_argument("head")
    parser.add_argument("base")
    args = parser.parse_args()
    try:
        check_fence(publishing=True)
        profile = cc.load_profile(args.profile)
        app = projects.folder_of(args.profile)
        events = snapshot.read_ledger(app / ".crewcontrol/ledger.jsonl")
        start = next((e for e in reversed(events) if e["event"] == "review_started"
                      and e.get("pr") == args.pr and "round" in e), {})
        if (not profile.repository or not profile.codex_without_xcode or profile.paused or not profile.crews["review"]
                or snapshot.crew_state(events) not in ("working", "wrapping_up") or start.get("provider") != "codex"
                or any(start.get(k) != vars(args)[k] for k in ("ticket", "round", "head"))
                or ledger.seat_needs(events).get(args.ticket) is not False or not ledger.codex_checker(events, args.ticket)):
            raise cc.PolicyError("No matching Codex review for this ticket, round and head")
        if any(e["event"] == "verdict" and e.get("pr") == args.pr and e.get("round") == args.round
               and e.get("head") == args.head for e in events):
            raise cc.PolicyError("This head already has a verdict for the round")
        with tempfile.TemporaryDirectory() as folder:
            print(post(args, sys.stdin.read(), isolated(folder, app), profile.repository))
    except (ValueError, OSError, subprocess.TimeoutExpired, snapshot.SourceError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
