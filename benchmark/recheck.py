"""Non-independent regression checks. Issue one primary request per example."""

from .run import EXAMPLES, measure, model, csv, json, patch, PROMPT_VERSION


def main():
    cfg = model.config()
    if "openrouter.ai" in cfg["OPENAI_BASE_URL"]:
        raise SystemExit("Use primary provider only")
    cfg["OPENROUTER_API_KEY"] = None
    with EXAMPLES.open() as file, patch.object(model, "config", return_value=cfg):
        for row in csv.DictReader(file, delimiter="\t"):
            if row["id"] in {"A1", "A2", "A6", "A7", "B6", "B7", "C7"}:
                print(json.dumps(measure(row, PROMPT_VERSION)), flush=True)


if __name__ == "__main__":
    main()
