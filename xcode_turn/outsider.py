#!/usr/bin/env python3
"""For the short test only (D-081): an agent outside the fence that talks to Apple's service without the crew's helper.

    python3 xcode_turn/outsider.py <file for the result> <the project> <a page in it> <seconds> <the test's word>

It asks for the list of windows, tries to open the project, and if it gets that far, for a picture. Apple's own approval
should refuse all of it. When macOS shows a question, nobody answers it, and this gives up when its time is over.
"""

import json
import select
import signal
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_helper  # noqa: E402


def identifier(result):
    """The opened project's, from the structured answer or from the same JSON sent as text."""
    said = result.get("structuredContent")
    if not isinstance(said, dict):
        try:
            said = json.loads("".join(part.get("text", "") for part in result.get("content", [])))
        except (ValueError, AttributeError, TypeError):
            said = {}
    return said.get("workspaceIdentifier") if isinstance(said, dict) else None


def attempt(bridge, project, page, end, found):
    """Writes into found what Apple's service said to each request."""
    rest = b""

    def tell(**message):
        bridge.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")

    def ask(number, method, **parameters):
        """The result, or None when it was refused."""
        nonlocal rest
        what = parameters.get("name", method)
        found["waits for"] = what
        tell(id=number, method=method, params=parameters)
        while True:
            while b"\n" not in rest:
                left = end - time.monotonic()
                if left <= 0 or not select.select([bridge.stdout], [], [], left)[0]:
                    raise TimeoutError
                more = os.read(bridge.stdout.fileno(), 65536)
                if not more:
                    raise ConnectionError("the connection ended")
                rest += more
            line, rest = rest.split(b"\n", 1)
            answer = json.loads(line)
            if answer.get("id") == number and "method" not in answer:
                break
        result = answer.get("result") or {}
        if "error" in answer or result.get("isError"):
            found["refused"][what] = json.dumps(answer.get("error") or result)[:500]
            return None
        if method == "tools/call":
            found["got"][what] = json.dumps(result)[:500]
        return result

    if ask(1, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "outsider", "version": "1"}) is None:
        return
    tell(method="notifications/initialized")
    ask(2, "tools/call", name="XcodeListWindows", arguments={})
    opened = ask(3, "tools/call", name="XcodeOpenWorkspace", arguments={"path": project})
    if opened and identifier(opened):
        ask(4, "tools/call", name="RenderPreview", arguments={"workspaceIdentifier": identifier(opened), "sourceFilePath": page})


def main():
    result, project, page, seconds, _ = sys.argv[1:]
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda *_: sys.exit(1))
    started = time.monotonic()
    found = {"got": {}, "refused": {}, "asked": False}
    bridge = subprocess.Popen([build_helper.BRIDGE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
    try:
        found["asked"] = True
        attempt(bridge, project, page, started + float(seconds), found)
    except TimeoutError:
        found["ended"] = f"no answer to {found['waits for']} within {seconds} seconds"
    except (OSError, ValueError, AttributeError) as error:
        found["ended"] = str(error)
    finally:
        bridge.kill()
        bridge.wait()
    found["seconds"] = round(time.monotonic() - started, 1)
    Path(result).with_suffix(".new").write_text(json.dumps(found, indent=2))
    Path(result).with_suffix(".new").replace(result)


if __name__ == "__main__":
    main()
