"""Talks to the helper. Whoever uses this has to be outside the fence: inside it, the helper can't start Xcode."""

import json
import os
import select
import subprocess
import time

SEAT_TAKEN = 75


class HelperError(Exception):
    """The helper or Apple's service said no, or didn't answer in time."""


class SeatTaken(HelperError):
    """Somebody else has the seat."""


class Helper:
    """One run of the helper. It has the seat from here until close(), or until this process ends."""

    def __init__(self, program):
        self.process = subprocess.Popen([str(program)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.rest, self.number = b"", 0
        try:
            first = self.line(10)
        except HelperError:
            if self.close() == SEAT_TAKEN:
                raise SeatTaken("somebody else has the seat") from None
            raise
        if not first.get("ready"):
            self.close()
            raise HelperError("the helper didn't start as expected")

    def line(self, seconds):
        """The helper's next line. No answer in time is an error."""
        end = time.monotonic() + seconds
        while b"\n" not in self.rest:
            left = end - time.monotonic()
            if left <= 0 or not select.select([self.process.stdout], [], [], left)[0]:
                raise HelperError(f"no answer within {seconds:.0f} seconds")
            more = os.read(self.process.stdout.fileno(), 65536)
            if not more:
                raise HelperError("the helper ended")
            self.rest += more
        line, self.rest = self.rest.split(b"\n", 1)
        return json.loads(line)

    def ask(self, do, seconds=30, **request):
        """The result, or a HelperError. After "no answer" the old answer may still come, and is dropped then."""
        self.send(do, **request)
        return self.wait(seconds)

    def send(self, do, **request):
        self.number += 1
        try:
            self.process.stdin.write(json.dumps({"id": self.number, "do": do, **request}).encode() + b"\n")
        except OSError:
            raise HelperError("the helper ended") from None

    def wait(self, seconds):
        """The answer to the last request."""
        end = time.monotonic() + seconds
        while True:
            said = self.line(max(0, end - time.monotonic()))
            if said.get("id") == self.number:
                break
        if not said["ok"]:
            raise HelperError(said["error"])
        return said["result"]

    def tool(self, tool, seconds=60, **arguments):
        """What one of Apple's tools answers, as data where it can be."""
        result = self.ask("call", seconds, tool=tool, arguments=arguments)
        said = "\n".join(part.get("text", "") for part in result.get("content", []))
        if result.get("isError"):
            raise HelperError(f"{tool}: {said or 'failed without a reason'}")
        if isinstance(result.get("structuredContent"), dict):
            return result["structuredContent"]
        try:
            data = json.loads(said)
        except ValueError:
            data = None
        return data if isinstance(data, dict) else {"text": said}

    def close(self):
        """Ends the connection and frees the seat. Gives the helper's exit code."""
        self.process.stdin.close()
        try:
            code = self.process.wait(20)        # it gives Apple's connection up to 9 seconds
        except subprocess.TimeoutExpired:
            self.process.kill()
            code = self.process.wait()
        self.process.stdout.close()
        return code
