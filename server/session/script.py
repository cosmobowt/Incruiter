import pathlib

import yaml

QUESTIONS_PATH = pathlib.Path(__file__).resolve().parents[2] / "questions.yaml"


def load_questions() -> list[dict]:
    with open(QUESTIONS_PATH, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data["questions"]
