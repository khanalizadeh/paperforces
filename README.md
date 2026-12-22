# Paperforces

Export one Codeforces problem, a hand-picked collection, or a full contest as a print-ready PDF. The layout uses Latin Modern fonts, typeset equations, and numbered pages. Each statement keeps its limits, input and output specifications, samples, diagrams, tables, and notes. Collections and contests add a linked contents page and start each problem on a fresh page.

## Setup

Install Python 3.10 or later, then run these commands from this directory.

```sh
python -m pip install -r requirements.txt
python -m playwright install chromium
```

You can use an installed Chrome or Edge with `--channel chrome` or `--channel msedge` instead of downloading Chromium. On Linux, if Playwright reports missing system libraries, run `python -m playwright install --with-deps chromium`.

## Export

```sh
# One problem
python paperforces.py 4A -o watermelon.pdf

# Mixed problems in the order listed
python paperforces.py 4A 71A https://codeforces.com/contest/1700/problem/A -o practice.pdf

# Full contest in contest order
python paperforces.py --contest 1700 --paper Letter
python paperforces.py --contest https://codeforces.com/gym/100000
```

The default paper size is A4. Default filenames include `4A.pdf`, `problems.pdf`, and `contest-1700.pdf`. Existing files are left in place. Pass `--lang ru` for Russian statements or run `python paperforces.py --help` for all options.

## Export from saved pages

If Codeforces returns HTTP 403 or asks you to sign in, save the page in your regular browser as **Webpage, HTML Only**. For a collection, pass one `--html` in the same order as each problem. For a contest, save the **Complete problemset** page and pass it once.

```sh
python paperforces.py 4A --html watermelon.html
python paperforces.py 4A 71A --html watermelon.html --html words.html
python paperforces.py --contest 1700 --html complete-problemset.html
```

Diagrams referenced by a saved page may still require an internet connection.

Latin Modern fonts are distributed under the [GUST Font License](fonts/GUST-FONT-LICENSE.TXT).
