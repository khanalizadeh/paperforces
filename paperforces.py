#!/usr/bin/env python3
"""Export Codeforces statements as a typeset PDF."""

import argparse
from pathlib import Path
import re
import sys


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problems", nargs="*", metavar="PROBLEM", help="problem IDs or URLs, in print order")
    parser.add_argument("--contest", metavar="CONTEST", help="export a full contest by ID or Codeforces URL")
    parser.add_argument("-o", "--output", type=Path, help="output PDF path")
    parser.add_argument("-p", "--paper", type=str.lower, choices=("a4", "letter"), default="a4")
    parser.add_argument("--lang", choices=("en", "ru"), help="statement language (default: URL locale or en)")
    parser.add_argument("--html", action="append", type=Path, metavar="FILE",
                        help="saved statement HTML, once per problem, or one Complete problemset page")
    parser.add_argument("--channel", choices=("chrome", "msedge"), help="use an installed browser")
    args = parser.parse_args()
    if bool(args.problems) == bool(args.contest):
        parser.error("provide one or more problems, or use --contest")
    if args.html and len(args.html) != (1 if args.contest else len(args.problems)):
        parser.error("--html requires one file per problem in order, or one Complete problemset page")
    return args


def main():
    args = parse_args()
    try:
        from playwright.sync_api import Error as BrowserError
        from statements import load_contest, load_group
        from typesetting import render_pdf
    except ModuleNotFoundError as error:
        print(f"paperforces: {error}. Run python -m pip install -r requirements.txt.", file=sys.stderr)
        return 1

    try:
        if args.contest:
            packet = load_contest(args.contest, args.lang, args.html[0] if args.html else None)
        else:
            packet = load_group(args.problems, args.lang, args.html)
        output = args.output or Path(packet.filename + ".pdf")
        if output.suffix.lower() != ".pdf":
            raise ValueError("the output filename must end in .pdf")
        if output.exists():
            raise FileExistsError(f"output already exists: {output}")
        data = render_pdf(packet, args.paper, args.channel)
        with output.open("xb") as file:
            file.write(data)
        print(output.resolve())
        return 0
    except BrowserError as error:
        message = re.split(r"\n|╔", str(error), maxsplit=1)[0].strip()
        print(f"paperforces: {message}", file=sys.stderr)
        if "Executable doesn't exist" in message:
            print("Run python -m playwright install chromium or choose --channel chrome or msedge.", file=sys.stderr)
    except (OSError, ValueError) as error:
        print(f"paperforces: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
