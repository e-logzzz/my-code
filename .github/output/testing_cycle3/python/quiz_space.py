"""Викторина: вопросы о космосе."""

import random


QUESTIONS = [
    {
        "question": "Какая планета самая большая в Солнечной системе?",
        "options": ["a) Земля", "b) Юпитер", "c) Сатурн", "d) Нептун"],
        "answer": "b"
    },
    {
        "question": "Сколько планет в Солнечной системе?",
        "options": ["a) 7", "b) 8", "c) 9", "d) 10"],
        "answer": "b"
    },
    {
        "question": "Как называется ближайшая к Солнцу планета?",
        "options": ["a) Венера", "b) Меркурий", "c) Марс", "d) Земля"],
        "answer": "b"
    },
    {
        "question": "Что такое Млечный Путь?",
        "options": ["a) Планета", "b) Звезда", "c) Галактика", "d) Астероид"],
        "answer": "c"
    },
    {
        "question": "У какой планеты есть кольца?",
        "options": ["a) Марс", "b) Юпитер", "c) Сатурн", "d) Уран"],
        "answer": "c"
    },
]


def run_quiz():
    """Проводит викторину."""
    random.shuffle(QUESTIONS)
    score = 0

    print("=== Космическая викторина ===")
    print("Ответь на 5 вопросов! (выбери a, b, c или d)")
    print()

    for i, q in enumerate(QUESTIONS, 1):
        print(f"Вопрос {i}: {q['question']}")
        for option in q["options"]:
            print(f"   {option}")

        answer = input("Твой ответ: ").strip().lower()
        if answer == q["answer"]:
            print("✅ Верно!\n")
            score += 1
        else:
            correct_text = next(
                (o for o in q["options"] if o.startswith(q["answer"])),
                q["answer"]
            )
            print(f"❌ Неверно! Правильный ответ: {correct_text}\n")

    print(f"Твой результат: {score} из {len(QUESTIONS)}")
    if score == len(QUESTIONS):
        print("Идеально! Ты настоящий космический эксперт! 🚀")
    elif score >= 3:
        print("Хороший результат! Есть куда расти. 🌟")
    else:
        print("Попробуй ещё раз, космос ждёт! 🌌")


if __name__ == "__main__":
    run_quiz()
