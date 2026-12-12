"""assemble_paper.py — concatenate the section drafts into paper/paper.md in the outline's order.

    python eval/assemble_paper.py --drafts <dir with draft_*.md> --out paper/paper.md
"""
import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def part(text, start, end=None):
    i = text.index(start)
    j = text.index(end, i) if end else len(text)
    return text[i:j].rstrip() + "\n\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--drafts", required=True)
    ap.add_argument("--out", default="paper/paper.md")
    a = ap.parse_args()
    D = Path(a.drafts)
    intro = (D / "draft_intro_related.md").read_text()
    methods = (D / "draft_methods.md").read_text()
    results = (D / "draft_results.md").read_text()
    disc = (D / "draft_discussion.md").read_text()
    body = disc[disc.index("**The draft and the prompt, not the loop.**"):].rstrip() + "\n\n"
    out = [
        re.sub(r"^## Title[^\n]*\n\n", "# ", part(intro, "## Title", "## Abstract")),
        re.sub(r"^## Abstract[^\n]*", "## Abstract", part(intro, "## Abstract", "## 1. Introduction")),
        part(intro, "## 1. Introduction", "## 2. Background"),
        part(intro, "## 2. Background", "## 8. Related work"),
        part(methods, "## 3. Approach", "## 4. Experimental design"),
        part(methods, "## 4. Experimental design", "## 7. Threats to validity"),
        part(results, "## 5. Results", "## 6. Mechanism"),
        part(results, "## 6. Mechanism"),
        "## 7. Discussion\n\n" + body,
        part(methods, "## 7. Threats to validity").replace("## 7. Threats to validity", "## 8. Threats to validity", 1),
        part(intro, "## 8. Related work", "## 9. Conclusion").replace("## 8. Related work", "## 9. Related work", 1),
        part(intro, "## 9. Conclusion", "## Statements and Declarations").replace("## 9. Conclusion", "## 10. Conclusion", 1),
        part(intro, "## Statements and Declarations", "## References"),
        part(intro, "## References"),
    ]
    text = "".join(out)
    tables = (ROOT / "eval" / "matrix" / "tables.md").read_text() if (ROOT / "eval" / "matrix" / "tables.md").exists() else ""
    def table(name, num):
        i = tables.find(f"## {name}.")
        if i < 0:
            return f"[{name} not generated yet]"
        j = tables.find("\n## ", i + 3)
        block = tables[i:j if j > 0 else None].strip()
        first, _, rest = block.partition("\n")
        return "**Table " + str(num) + first[len("## T") + 1:].strip() + "**\n" + rest + "\n"
    # Every table in the built paper is numbered in order of appearance. The
    # hand-written captions carry their numbers in the drafts; the generated
    # ones are numbered here, so this map must match their position among them.
    GENERATED_NUMBER = {"T1": 2, "T2": 3, "T5": 4, "T3": 6, "T4": 9, "T6": 11}
    import re as _re
    order = [m.group(1) for m in _re.finditer(r"<!-- TABLE:(T\d) -->", text)]
    for name in order:
        text = text.replace(f"<!-- TABLE:{name} -->", table(name, GENERATED_NUMBER[name]))
    Path(a.out).write_text(text)
    words = len(re.findall(r"\b\w+\b", text))
    ph = re.findall(r"(?<!!)\[(?![−+0-9])[^\]]*\]", text)   # image captions are not placeholders
    print(f"{a.out}: {words} words, {text.count(chr(10) + '## ')} sections, em-dashes {text.count('—')}, placeholders {len(ph)}: {ph}")
    for m in re.finditer(r"^## .*", text, re.M):
        print("  ", m.group(0)[:72])


if __name__ == "__main__":
    main()
