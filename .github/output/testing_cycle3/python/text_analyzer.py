"""Анализатор текста: подсчитывает частоту слов в тексте."""

import re
from collections import Counter


def analyze_text(text):
    """Анализирует текст и выводит топ-10 слов."""
    words = re.findall(r'\b[а-яёa-z]+\b', text.lower())
    filtered = [w for w in words if len(w) >= 3]
    counts = Counter(filtered)

    print("Топ-10 самых частых слов:")
    print("-" * 30)
    for word, freq in counts.most_common(10):
        print(f"{word:15} — {freq} раз(а)")


def main():
    """Главная функция."""
    print("=== Анализатор текста ===")
    print("Введи текст (или 'exit' для выхода):")
    print()

    while True:
        try:
            text = input("Текст: ").strip()
            if text.lower() == "exit":
                break
            if not text:
                continue
            analyze_text(text)
            print()
        except EOFError:
            break


if __name__ == "__main__":
    main()
