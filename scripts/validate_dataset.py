import json

from app.core.config import ROOT
from app.schemas.extraction import Details


def validate():
    lines = (ROOT / "data/training_examples.jsonl").read_text(encoding="utf8").splitlines()
    if len(lines) != 10:
        raise ValueError("Exactly ten records required")
    for i, line in enumerate(lines, 1):
        m = json.loads(line)["messages"]
        if [x["role"] for x in m] != ["system", "user", "assistant"] or not all(
            x["content"].strip() for x in m
        ):
            raise ValueError(f"Invalid roles or text on line {i}")
        d = Details.model_validate_json(m[2]["content"])
        if set(json.loads(m[2]["content"])) != set(Details.model_fields):
            raise ValueError(f"Incomplete schema at line {i}")
        if d.do_not_call and d.intent not in ("cancel", "opt_out"):
            raise ValueError("Invalid opt-out")
    return len(lines)


if __name__ == "__main__":
    print(validate(), "valid training messages")
