#!/bin/sh
# Behaviour check for assets/review-page.html: renders QUESTIONS.html from fixture/BRIEF.md
# (three open questions) in a throwaway repo, runs probe.js in headless Chrome, and exits 0
# only when every probe line is ok. Needs python3 and Google Chrome (override with $CHROME).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
chrome=${CHROME:-"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/toy/loom"
cp "$here/fixture/BRIEF.md" "$tmp/toy/loom/BRIEF.md"
(cd "$tmp/toy" && git init -q && python3 "$repo/scripts/loom.py" questions --force >/dev/null)
{ sed 's#</body>##; s#</html>##' "$tmp/toy/loom/reports/QUESTIONS.html"
  printf '<script>\n'; cat "$here/probe.js"; printf '</script>\n</body>\n</html>\n'; } > "$tmp/page.html"
"$chrome" --headless=new --disable-gpu --no-first-run --user-data-dir="$tmp/profile" \
  --window-size=1200,800 --virtual-time-budget=3000 --dump-dom "file://$tmp/page.html" 2>/dev/null > "$tmp/dom.html"
python3 -c 'import html,re,sys; m=re.search(r"<pre id=\"check-result\">(.*?)</pre>", open(sys.argv[1]).read(), re.S); print(html.unescape(m.group(1)) if m else "CHECK FAIL: probe did not run")' "$tmp/dom.html" | tee "$tmp/result.txt"
grep -qx "CHECK PASS" "$tmp/result.txt"
