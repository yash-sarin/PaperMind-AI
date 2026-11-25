import sys

from app.api.v1.chat import select_top_flashcards

out = []

try:
    candidates = [
        {"question": "Q%d" % i, "answer": "A%d" % i, "page": (i // 2) + 1}
        for i in range(20)
    ]
    sel = select_top_flashcards(candidates, 10)
    out.append("sel_len=%d" % len(sel))
    pages = {c["page"] for c in sel}
    out.append("distinct_pages=%d" % len(pages))
    assert len(sel) == 10, len(sel)
    sel2 = select_top_flashcards(candidates[:3], 10)
    out.append("cap_sel=%d" % len(sel2))
    assert len(sel2) == 3
    out.append("RESULT=PASS")
except Exception as e:
    out.append("RESULT=FAIL %s: %s" % (type(e).__name__, e))

with open("sel_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))