"""Draw the language cards shown in README.md.

Counts non-blank lines in every public repository, then writes
assets/languages-dark.svg and assets/languages-light.svg.

GitHub's own language numbers count bytes, including the outputs saved inside
notebooks, so a few plots can outweigh years of code. Here only the code cells
of a notebook count, under the notebook's language. Standard library only.

    python scripts/language_card.py                 # clone and count
    python scripts/language_card.py --src DIR       # count existing clones
"""
import argparse
import json
import os
import subprocess
import tempfile
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

USER = "mithilmpathak"
OWN_FORKS = {"AI-Synthesized-voice-detection"}  # forks that hold my own work
ASSETS = Path(__file__).resolve().parent.parent / "assets"

LANGUAGES = {
    ".py": "Python", ".cpp": "C++", ".cc": "C++", ".hpp": "C++", ".h": "C++",
    ".c": "C", ".tex": "LaTeX", ".cls": "LaTeX", ".html": "HTML", ".css": "CSS",
    ".js": "JavaScript", ".ts": "TypeScript", ".sh": "Shell", ".java": "Java",
    ".go": "Go", ".rs": "Rust", ".sql": "SQL",
}
KERNELS = {"python": "Python", "c++": "C++", "java": "Java", "javascript": "JavaScript"}
MAX_SOURCE_BYTES = 200_000  # larger source files are exports or generated
SHOWN = 4  # languages drawn separately; the rest become "Other"

THEMES = {
    "dark": dict(bg="#0f1720", border="#2b3a48", ink="#eef3f6", muted="#9fb2c0",
                 other="#5d7284"),
    "light": dict(bg="#f1f5f7", border="#d3dde3", ink="#13212c", muted="#4b6070",
                  other="#8397a5"),
}
# A language keeps its colour whatever its rank. One without a colour goes to "Other".
COLORS = {
    "dark": {"Python": "#3987e5", "C++": "#d95926", "LaTeX": "#199e70", "CSS": "#c98500"},
    "light": {"Python": "#2a78d6", "C++": "#eb6834", "LaTeX": "#1baf7a", "CSS": "#eda100"},
}


def list_repos():
    repos, page = [], 1
    while True:
        request = urllib.request.Request(
            f"https://api.github.com/users/{USER}/repos?per_page=100&page={page}")
        if token := os.environ.get("GITHUB_TOKEN"):
            request.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(request, timeout=30) as response:
            batch = json.load(response)
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    return [r["name"] for r in repos
            if r["name"] != USER and (not r["fork"] or r["name"] in OWN_FORKS)]


def clone(name, root):
    subprocess.run(["git", "clone", "-q", "--depth", "1",
                    f"https://github.com/{USER}/{name}.git", str(root / name)], check=True)


def nonblank(text):
    return sum(1 for line in text.splitlines() if line.strip())


def count_repo(path):
    lines = Counter()
    names = subprocess.run(["git", "-C", str(path), "ls-files", "-z"], check=True,
                           capture_output=True).stdout.decode("utf-8").split("\0")
    for name in filter(None, names):
        file = path / name
        suffix = file.suffix.lower()
        if not file.is_file() or file.is_symlink():
            continue
        if suffix == ".ipynb":
            try:
                book = json.loads(file.read_text(encoding="utf-8"))
            except ValueError:
                print(f"skipped unreadable notebook: {file}")
                continue
            kernel = book.get("metadata", {}).get("kernelspec", {}).get("language", "python")
            language = KERNELS.get(kernel.lower(), "Python")
            for cell in book.get("cells", []):
                if cell.get("cell_type") == "code":
                    lines[language] += nonblank("".join(cell.get("source", [])))
        elif suffix in LANGUAGES and file.stat().st_size <= MAX_SOURCE_BYTES:
            lines[LANGUAGES[suffix]] += nonblank(file.read_text("utf-8", errors="replace"))
    return +lines


def percent(share):
    return "<1%" if share < .01 else f"{share:.0%}"


def draw(theme, lines, repos_using, repo_count):
    t, colors = THEMES[theme], COLORS[theme]
    total = sum(lines.values())
    top = [name for name, _ in lines.most_common() if name in colors][:SHOWN]
    rows = [(n, lines[n], colors[n], f"{repos_using[n]} repo{'s' * (repos_using[n] != 1)}")
            for n in top]
    rest = [n for n, _ in lines.most_common() if n not in top]
    if rest:
        rows.append(("Other", sum(lines[n] for n in rest), t["other"], ", ".join(rest[:3])))

    left, width, gap = 44, 792, 2
    minimum = 4
    usable = width - gap * (len(rows) - 1)
    widths = [max(minimum, usable * n / total) for _, n, _, _ in rows]
    widths[0] -= sum(widths) - usable

    summary = ", ".join(f"{n} {percent(v / total)}" for n, v, _, _ in rows)
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 210" role="img" aria-labelledby="t d">',
        f'<title id="t">Languages in my public repositories</title><desc id="d">{escape(summary)}.</desc>',
        '<style>text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}</style>',
        f'<rect x=".5" y=".5" width="879" height="209" rx="10" fill="{t["bg"]}" stroke="{t["border"]}"/>',
        f'<text x="{left}" y="49" font-size="21" font-weight="700" fill="{t["ink"]}">Languages</text>',
        f'<text x="{left + width}" y="49" font-size="15" text-anchor="end" fill="{t["muted"]}">'
        f'{total:,} lines of code in {repo_count} public repos</text>',
        f'<clipPath id="c"><rect x="{left}" y="70" width="{width}" height="18" rx="4"/></clipPath>',
        '<g clip-path="url(#c)">',
    ]
    x = left
    for (name, _, color, _), w in zip(rows, widths):
        out.append(f'<rect x="{x:.1f}" y="70" width="{w:.1f}" height="18" fill="{color}"/>')
        x += w + gap
    out.append("</g>")
    column = width / len(rows)
    for i, (name, value, color, note) in enumerate(rows):
        x = left + i * column
        out += [
            f'<circle cx="{x + 6:.1f}" cy="119" r="6" fill="{color}"/>',
            f'<text x="{x + 20:.1f}" y="124" font-size="16" fill="{t["ink"]}">{escape(name)}</text>',
            f'<text x="{x:.1f}" y="158" font-size="26" font-weight="700" fill="{t["ink"]}">'
            f'{escape(percent(value / total))}</text>',
            f'<text x="{x:.1f}" y="181" font-size="14" fill="{t["muted"]}">{escape(note)}</text>',
        ]
    out.append("</svg>\n")
    (ASSETS / f"languages-{theme}.svg").write_text("\n".join(out), encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", type=Path, help="folder that already holds the clones")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        root = args.src or Path(temp)
        if args.src:
            names = sorted(p.name for p in root.iterdir() if p.is_dir())
        else:
            names = list_repos()
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda n: clone(n, root), names))
        counts = {n: count_repo(root / n) for n in names}
    counts = {n: c for n, c in counts.items() if c}
    lines, repos_using = Counter(), Counter()
    for name, count in counts.items():
        print(name, dict(count))
        lines += count
        repos_using.update(count.keys())
    if not lines:
        raise SystemExit("No code found; keeping the existing cards.")
    print("Total", dict(lines.most_common()))
    for theme in THEMES:
        draw(theme, lines, repos_using, len(counts))


if __name__ == "__main__":
    main()
