"""Render demo states from the synthetic rehearsal. Never export arbitrary user data."""

import json
import sqlite3
import sys
from pathlib import Path
from backend.app import present

source = Path(sys.argv[1])
with sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True) as db:
    [(raw,)] = db.execute("SELECT data FROM learners").fetchall()
s = json.loads(raw)
attempts = s["attempts"]
assert s["name"] == "Лена" and s["stage"] == "result" and s["answers"] == [1, 1, 2]
assert [a["grade"] for a in attempts] == ["revise", "pass", "pass", "pass", "pass"]
frames = []


def frame(stem, stage, script="", **fields):
    state = present(0, dict(s, stage=stage, index=0, attempts=[]) | fields)
    frames.append((stem, state, script))


frame(
    "start",
    "intro",
    """$('name').value='Лена';document.querySelectorAll('input[type=radio]')[1].checked=true;""",
)
for i, answer in enumerate(s["answers"]):
    frame(
        f"quiz{i}",
        "quiz",
        f"document.querySelectorAll('input[type=radio]')[{answer}].checked=true;",
        answers=s["answers"][:i],
    )
frame(
    "sasha",
    "plan",
    name="Саша",
    plan=["product"],
    practice_order=["product", "process", "promise"],
    answers=[0, 0, 2],
)
frame("plan", "plan")
frame("lesson", "lesson")
frame(
    "workshop",
    "lesson",
    """document.querySelector('.workshop').open=true;document.querySelector('.workshop input').click();""",
)
x = attempts[0]["exchange"]


def fill(value):
    return "$('message').value=" + json.dumps(value) + ";"


frame("parent", "practice")
frame("first", "practice", fill(x["first_reply"]))
frame("follow", "practice", exchange=x)
frame("second", "practice", fill(attempts[0]["reply"]), exchange=x)
frame("review", "review", attempts=attempts[:1])
frame(
    "source",
    "review",
    "document.querySelectorAll('#view details')[1].open=true;",
    attempts=attempts[:1],
)
for i in range(1, 5):
    frame(f"answer{i}", "practice", fill(attempts[i]["reply"]), attempts=attempts[:i])
    frame(f"grade{i}", "review", attempts=attempts[: i + 1])
frame("result", "result", attempts=attempts)
frame(
    "history",
    "result",
    "document.querySelector('.skill').open=true;",
    attempts=attempts,
)
app = Path(sys.argv[2])
html = (app / "index.html").read_text()
html = html.replace(
    '<link rel="stylesheet" href="/style.css">',
    "<style>" + (app / "style.css").read_text() + "</style>",
)
html = html.replace('<script defer src="/evidence.js"></script>', "").replace(
    '<script defer src="/app.js"></script>', ""
)
js = (
    (app / "evidence.js").read_text()
    + "\n"
    + (app / "app.js").read_text().rsplit("run(async()=>render(await api('state'", 1)[0]
)
for name, state, script in frames:
    code = (
        js
        + "\nrender("
        + json.dumps(state, ensure_ascii=False).replace("<", "\\u003c")
        + ");"
        + script
    )
    Path(name + ".html").write_text(
        html.replace("</body>", "<script>" + code + "</script></body>")
    )
for i in range(0, len(frames), 4):
    items = "".join(f'<iframe src="{n}.html"></iframe>' for n, *_ in frames[i : i + 4])
    Path(f"sheet{i // 4}.html").write_text(
        "<!doctype html><style>body{margin:0}iframe{display:block;width:1200px;height:1600px;border:none}main{transform-origin:top left;transform:scale(1.6)}</style><main>"
        + items
        + "</main>"
    )
Path("frames.txt").write_text("\n".join(x[0] for x in frames) + "\n")
art = html.split('<div class="art"><svg ', 1)[1].split("</svg>", 1)[0]
Path("hill.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" ' + art + "</svg>")
