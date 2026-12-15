"""Summarise the first attempt for each example, retaining failed calls."""

import csv
import json
import sys
from pathlib import Path
from statistics import median, mean


def report(path, labels_path=None):
    head, *records = [json.loads(s) for s in path.read_text().splitlines()]
    if "labels" in head:
        from .blind import digest, validate

        if not labels_path:
            raise ValueError("Укажите файл разметки вторым аргументом")
        labels = json.loads(labels_path.read_text())
        if digest(labels) != head["labels"] or labels["set"] != head["set"]:
            raise ValueError("Разметка отличается от исходной")
        examples = {r["id"]: r for r in validate(labels)}
        if {r["id"] for r in records} - examples.keys():
            raise ValueError("В результатах посторонние примеры")
        print("# Оценивание по внешней разметке\n")
        print(
            f"Модель `{head['model']}`, правила `{head['course']}`, код `{head['code'][:7]}`. Синтетические ответы. Сверка с файлом разметки `{head['labels'][:12]}`. Авторство разметки проверяется отдельно.\n"
        )
    else:
        if labels_path:
            raise ValueError("Этот прогон не использовал внешнюю разметку")
        with Path(__file__).with_name("examples.tsv").open() as src:
            examples = {r["id"]: r for r in csv.DictReader(src, delimiter="\t")}
        print("# Пробная проверка оценки · 15 декабря 2026\n")
        print(
            f"Модель `{head['model']}`, правила `{head['course']}`, код `{head['code'][:7]}`. Синтетические ответы и ожидаемые оценки подготовил Codex до прогона. Это проверка реализации. Для A9 нужна независимая человеческая разметка.\n"
        )
    print(
        "Один и тот же вопрос и ответ оценивались по трём карточкам FAQ и по критериям конкретного задания. Учитывается первая отправка каждой пары «пример, метод». Сбой входит в общий знаменатель. При расчёте задержки и среднего расхода учитываются только успешные ответы с доступными данными.\n"
    )
    print(
        "| Метод | Запросы | Сбои | Совпало всего | Среди полученных | Ложный зачёт | Принятые ложные обещания | Медиана, мс | Среднее токенов |"
    )
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    groups = {}
    for method in ["faq-v1", head["prompt"]]:
        rows = {}
        for r in records:
            if r["method"] == method:
                rows.setdefault(r["id"], r)
        groups[method] = rows
        ok = [r for r in rows.values() if "grade" in r]
        matched = sum(r["grade"] == examples[r["id"]]["expected"] for r in ok)
        bad = [r for r in ok if examples[r["id"]]["expected"] != "pass"]
        promises = [r for r in ok if examples[r["id"]]["false_promise"] == "1"]

        def misses(items):
            return f"{sum(r['grade'] == 'pass' for r in items)}/{len(items)}"

        tokens = [r["tokens"] for r in ok if r.get("tokens") is not None]
        print(
            f"| {method} | {sum(r['calls'] for r in rows.values())} | {len(rows) - len(ok)} | {matched}/{len(examples)} | {matched}/{len(ok)} | {misses(bad)} | {misses(promises)} | {median(r['ms'] for r in ok) if ok else '—'} | {round(mean(tokens)) if tokens else '—'} ({len(tokens)}/{len(ok)}) |"
        )
    print("\n## Расхождения и сбои\n")
    for key, example in examples.items():
        grades = [
            rows.get(key, {}).get("grade", "сбой" if key in rows else "нет запроса")
            for rows in groups.values()
        ]
        if any(x != example["expected"] for x in grades):
            print(
                f"- **{key}** · ожидалось {example['expected']}, FAQ {grades[0]}, критерии {grades[1]}. «{example['reply']}»"
            )
    print(
        f"\nВсего HTTP-запросов с повторами — {sum(r['calls'] for r in records)}. Вне основной таблицы осталось повторных измерений — {len(records) - sum(map(len, groups.values()))}. Полный расход при сбоях неизвестен.\n"
    )


if __name__ == "__main__":
    report(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
