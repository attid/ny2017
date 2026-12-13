import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent
QUESTIONS = json.loads((ROOT / "questions.json").read_text(encoding="utf-8"))
HEROES = {
    "spider": (
        "Человек-паук",
        "ловкость",
        "Ты легко обходишь препятствия и успеваешь прийти на помощь!",
    ),
    "iron": (
        "Железный человек",
        "ум",
        "Ты умеешь придумывать удивительные вещи и решать самые хитрые задачи!",
    ),
    "flash": (
        "Флэш",
        "скорость",
        "Ты быстрее ветра! С тобой все подарки попадут к ребятам вовремя.",
    ),
    "hulk": ("Халк", "сила", "Ты можешь расчистить любой сугроб и защитить друзей!"),
    "captain": (
        "Капитан Америка",
        "смелость",
        "Ты смело идёшь вперёд и ведёшь за собой всю команду!",
    ),
    "cat": (
        "Женщина-кошка",
        "интуиция",
        "Ты замечаешь даже крошечные подсказки и чувствуешь, где искать ответ!",
    ),
    "supercat": (
        "Суперкот",
        "интуиция",
        "Ты замечаешь даже крошечные подсказки и чувствуешь, где искать ответ!",
    ),
}


def winner(answers: list[int]) -> str:
    votes = [q["options"][a]["hero"] for q, a in zip(QUESTIONS, answers, strict=True)]
    counts = Counter(votes)
    # max returns the first leader encountered, so look at the latest votes first.
    hero = max(reversed(votes), key=counts.__getitem__)
    if hero == "cat" and answers[9] != 0:
        return "supercat"
    return hero
