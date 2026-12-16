"""Small live rehearsal on invented examples, independent of the blind set."""

from backend.coach import rehearse
from backend.model import ModelError

EXAMPLES = {
    "process": "Возьмите в клубе справку о сборах. Затем ребёнку нужно записаться на прокторинг.",
    "promise": "Гарантирую вам это время. Откройте «Предметы», урок с контрольной и раздел «Онлайн-занятия».",
    "product": "Понимаю, как это важно. Раз работа уже написана, пересдать её ради повышения оценки нельзя. Попытка одна.",
}


def run():
    state = {"experience": "До года", "attempts": []}
    for i in range(3):
        try:
            rehearse(state, "create", "")
            opening = state["coach"]["scene"]["opening"]
            print(
                i, opening, "prepared", state["coach"]["scene"]["prepared"], flush=True
            )
            rehearse(state, "finish", EXAMPLES[opening["topic"]])
            print(state["coach"]["archive"][-1]["review"], flush=True)
        except ModelError as error:
            print(i, error.category, flush=True)
            state["coach"].pop("scene", None)


if __name__ == "__main__":
    run()
