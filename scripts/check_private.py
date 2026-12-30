#!/usr/bin/env python3
"""Blocks keys, home addresses and personal details from being committed.

Runs before every commit (.githooks/pre-commit) and on GitHub. Use --staged to check only
what is about to be committed. If something is a harmless example, use the addresses set
aside for documentation (192.0.2.x, example.com) or end the line with: private-ok
"""
import re
import subprocess
import sys

RULES = [
    ("a sign-in token", r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    ("a key", r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16}|xox[abpr]-[\w-]{10,}|tskey-[\w-]{10,})"),
    ("a private key", r"-----BEGIN [A-Z ]*PRIVATE KEY"),
    ("a password or key", r"(?i)\b\w*(?:password|passwd|secret|token|api_?key)\"?\s*[:=]\s*[\"'][^\"'\s<>{}%]{12,}[\"']"),
    ("a home network address", r"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01])|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d{1,3}(?:\.\d{1,3})?(?![\d.]*/\d)(?![\d.])"),
    ("a private network name", r"(?i)\b[\w-]+\.ts\.net\b"),
    ("a device's hardware address", r"(?i)(?<![\w:-])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![\w:-])"),
    ("an email address", r"[\w.+-]+@(?!example\.|users\.noreply\.github\.com|noreply)[\w-]+\.[a-z]{2,}"),
    ("a personal folder", r"(?:/Users/|/home/|C:\\Users\\)(?!you\b|pi\b|<)[A-Za-z][\w.-]+"),
]
BANNED = re.compile(r"(^|/)(\.env(\..*)?|config\.json|sessions\.json|secrets\.yaml|.*\.db|NOTES\.md|id_(rsa|ed25519).*|.*\.(pem|key))$")
SKIP = re.compile(r"\.(woff2|png|ico|jpg)$|-OFL\.txt$")


def git(*args):
    return subprocess.run(("git",) + args, stdout=subprocess.PIPE, check=True).stdout


def problems_in(name, text):
    for number, line in enumerate(text.splitlines(), 1):
        if "private-ok" in line:
            continue
        for what, pattern in RULES:
            if re.search(pattern, line):
                yield "%s:%d looks like %s" % (name, number, what)


def main():
    staged = "--staged" in sys.argv
    listing = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z") if staged else git("ls-files", "-z")
    found = []
    for name in filter(None, listing.decode("utf-8").split("\0")):
        if BANNED.search(name):
            found.append("%s is a private file and shouldn't be shared" % name)
        elif not SKIP.search(name):
            found += problems_in(name, git("show", ":" + name).decode("utf-8", "replace"))
    if found:
        print("Stopped: this would share something private.\n  " + "\n  ".join(found), file=sys.stderr)
        print("\nMove it to ~/.outpost, or see the note at the top of scripts/check_private.py.", file=sys.stderr)
        return 1
    print("No private details found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
