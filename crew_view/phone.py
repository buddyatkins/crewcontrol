"""Watching from a phone: the private link, and the page on this Mac that shows it as a code to scan.

The link holds a long random key, and without it the phone's port answers nothing. The key is in
.local/crew-view/<app>.phone, never in a command or a chat. Deleting that file is what "phone off" does.
"""
import html
import json
import os
import re
import secrets
import socket
import subprocess
from pathlib import Path

KEY = re.compile(r"[\w-]{22,}")
TAILSCALE = ("tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale")
# macOS draws the code itself, so nothing has to be installed and the link goes nowhere.
DRAW = """
ObjC.import('AppKit'); ObjC.import('CoreImage');
const said = $.NSString.alloc.initWithDataEncoding($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile, 4);
const code = $.CIFilter.filterWithName('CIQRCodeGenerator');
code.setValueForKey(said.dataUsingEncoding(4), 'inputMessage');
code.setValueForKey($('M'), 'inputCorrectionLevel');
const big = code.valueForKey('outputImage').imageByApplyingTransform($.CGAffineTransformMakeScale(8, 8));
const png = $.NSBitmapImageRep.alloc.initWithCIImage(big).representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $());
ObjC.unwrap(png.base64EncodedStringWithOptions(0));
"""
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Crew view on your iPhone</title>
<style>
:root{{color-scheme:light dark}}
body{{font:500 18px/1.5 "Avenir Next",system-ui,sans-serif;max-width:760px;margin:48px auto;padding:0 24px}}
h1{{font-size:34px;line-height:1.2;margin:0 0 8px}} h2{{font-size:20px;margin:0}} p{{margin:4px 0 12px}} li{{margin:6px 0}}
.ways{{display:flex;flex-wrap:wrap;gap:40px;margin:28px 0}} .way{{width:300px}}
img{{display:block;width:260px;padding:20px;background:#fff;border-radius:8px;image-rendering:pixelated}} a{{font-size:14px;overflow-wrap:anywhere}}
</style></head><body>
<h1>Crew view on your iPhone</h1>
<div class="ways">{ways}</div>
<ol><li>Open the iPhone's Camera and point it at the code. Tap the link that appears.</li>
<li>To keep it: in Safari, tap the button left of the address, then Share, View More and Add to Home Screen.</li></ol>
<p>It only shows what the crew is doing. Questions are answered on this Mac, which has to be on and awake.</p>
<p>Anyone who has this link and can reach this Mac can watch too, so don't share it.</p>
</body></html>"""


def read(path):
    """{"key", "port"}, or None when watching from a phone is off."""
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
        if KEY.fullmatch(found["key"]) and type(found["port"]) is int:
            return found
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def write(path, port, key=None):
    """Only this user may read it. The key stays the same, so that an icon on the phone keeps working."""
    made = {"key": key or secrets.token_urlsafe(16), "port": port}
    fresh = path.with_name(path.name + ".new")
    fresh.unlink(missing_ok=True)
    with open(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        json.dump(made, file)
    fresh.replace(path)
    return made


def said(*command, **options):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=10, **options)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def addresses():
    """[(where it works, what this Mac is called there)]. Names, because this Mac's number at home changes."""
    name = said("/usr/sbin/scutil", "--get", "LocalHostName") or socket.gethostname().partition(".")[0]
    found = [("At home", "On the same Wi-Fi as this Mac", f"{name}.local")]
    for program in TAILSCALE:
        number = said(program, "ip", "-4", env={**os.environ, "TAILSCALE_BE_CLI": "1"}).partition("\n")[0]
        if re.fullmatch(r"[\d.]+", number):
            return [*found, ("Anywhere", "With Tailscale switched on, on both this Mac and the iPhone", number)]
    return found


def page(settings):
    ways = []
    for where, needs, host in addresses():
        link = f"http://{host}:{settings['port']}/{settings['key']}/"
        code = said("/usr/bin/osascript", "-l", "JavaScript", "-e", DRAW, input=link)
        picture = f'<img alt="Code to scan" src="data:image/png;base64,{html.escape(code)}">' if code else ""
        ways.append(f'<div class="way"><h2>{where}</h2><p>{needs}</p>{picture}<p><a href="{html.escape(link)}">'
                    f"{html.escape(link)}</a></p></div>")
    return PAGE.format(ways="".join(ways)).encode()
