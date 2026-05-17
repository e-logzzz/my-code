"""Простой чат-бот, отвечающий на приветствия и вопросы о погоде."""

import random


def get_greeting():
    """Возвращает случайное приветствие."""
    greetings = [
        "Привет! Как дела?",
        "Здравствуй! Чем могу помочь?",
        "Хай! Как настроение?",
        "Приветствую! Рассказывай, что случилось?",
    ]
    return random.choice(greetings)


def get_weather_answer():
    """Отвечает на вопросы о погоде."""
    answers = [
        "На улице сегодня солнечно и тепло!",
        "Ожидается дождь, лучше взять зонт.",
        "Прохладно, одевайся теплее.",
        "Отличная погода для прогулки!",
    ]
    return random.choice(answers)


def get_default_answer():
    """Отвечает, если не понял вопрос."""
    answers = [
        "Интересный вопрос. Расскажи подробнее!",
        "Я пока учусь, но обязательно узнаю ответ!",
        "Хм, дай подумать... Спроси что-нибудь ещё.",
        "Я простой бот. Задай вопрос о погоде или просто поздоровайся.",
    ]
    return random.choice(answers)


def main():
    """Главный цикл бота."""
    print("=== Чат-бот v1.0 ===")
    print("(напиши 'exit' чтобы выйти)")
    print()

    while True:
        user_input = input("Ты: ").strip().lower()
        if user_input in ("exit", "quit", "пока"):
            print("Бот: Пока! Заходи ещё!")
            break
        elif not user_input:
            continue
        elif any(word in user_input for word in ["привет", "здравствуй", "хай", "здаров"]):
            print(f"Бот: {get_greeting()}")
        elif any(word in user_input for word in ["погод", "дожд", "солнц", "тепл"]):
            print(f"Бот: {get_weather_answer()}")
        else:
            print(f"Бот: {get_default_answer()}")


if __name__ == "__main__":
    main()
