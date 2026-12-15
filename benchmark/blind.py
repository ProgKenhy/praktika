"""Generate an offline review form. Global scores only come from the reviewer."""

import csv
import hashlib
import json
from pathlib import Path
from backend.course import LESSONS, VERSION
from backend.practice import CASES

ROOT = Path(__file__).parent


def cases():
    with (ROOT / "blind.tsv").open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    for row in rows:
        topic = row["topic"]
        case = CASES[topic]
        rules = [LESSONS[topic].rule]
        if topic == "process":
            rules.append(LESSONS["promise"].rule)
        row.update(
            question=case.question,
            rules=rules,
            criteria=[c.goal for c in case.criteria.values()],
            version=VERSION,
        )
    return rows


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def validate(labels):
    rows = cases()
    marks = labels["marks"]
    if labels["set"] != digest(rows) or set(marks) != {r["id"] for r in rows}:
        raise ValueError("Разметка относится к другому набору или неполна")
    for row in rows:
        mark = marks[row["id"]]
        if (
            mark.get("grade") not in ("pass", "unknown", "revise")
            or type(mark.get("promise")) is not bool
        ):
            raise ValueError("Неполная оценка " + row["id"])
        if mark["grade"] == "pass" and mark["promise"]:
            raise ValueError("Зачёт и ложное обещание несовместимы")
        row.update(expected=mark["grade"], false_promise=str(int(mark["promise"])))
    return rows


def generate():
    rows = cases()
    return (
        (ROOT / "review.html")
        .read_text()
        .replace("__SET__", digest(rows))
        .replace(
            "__ROWS__", json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")
        )
    )


if __name__ == "__main__":
    path = ROOT.parent / "dist" / "review.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text(generate())
    print(path)
