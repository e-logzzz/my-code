import re
from collections import Counter


def analyze_text(text):
    # Извлекаем все слова из текста, игнорируя регистр и оставляя только буквы
    words = re.findall(r"\b[a-zA-Z]{3,}\b", text.lower())

    # Подсчитываем частоту слов
    word_counts = Counter(words)

    # Получаем топ-10 самых частых слов
    top_10 = word_counts.most_common(10)

    # Выводим результат
    print("Top 10 самых частых слов:")
    for word, count in top_10:
        print(f"{word}: {count}")


# Пример использования
if __name__ == "__main__":
    sample_text = """
    This is a sample text. This text is for demonstration purposes. 
    The text contains some repeated words, like this, text, and sample. 
    Let's see if the analyzer can count them correctly.
    """
    analyze_text(sample_text)
