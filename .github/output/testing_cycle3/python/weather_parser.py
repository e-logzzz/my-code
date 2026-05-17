"""Парсер погоды: показывает текущую погоду для указанного города.

Использует открытое API wttr.in для получения данных о погоде.
"""

import urllib.request
import urllib.error
import json


def get_weather(city):
    """Получает погоду для города через wttr.in API."""
    url = f"https://wttr.in/{city}?format=j1"
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            data = json.loads(response.read().decode())
            return data
    except (urllib.error.URLError, urllib.error.HTTPError) as e:
        print(f"Ошибка сети: {e}")
        return None
    except json.JSONDecodeError:
        print("Ошибка: не удалось обработать ответ от сервера")
        return None


def display_weather(data, city):
    """Выводит информацию о погоде."""
    if not data or "current_condition" not in data:
        print(f"Не удалось получить погоду для города {city}")
        return

    current = data["current_condition"][0]
    temp = current["temp_C"]
    feels = current["FeelsLikeC"]
    humidity = current["humidity"]
    desc = current["weatherDesc"][0]["value"]
    wind = current["windspeedKmph"]
    country = data["nearest_area"][0]["country"][0]["value"]
    region = data["nearest_area"][0]["region"][0]["value"]

    print(f"\n=== Погода в {city} ({region}, {country}) ===")
    print(f"🌡 Температура: {temp}°C (ощущается как {feels}°C)")
    print(f"☁ Описание: {desc}")
    print(f"💧 Влажность: {humidity}%")
    print(f"💨 Ветер: {wind} км/ч")


def main():
    """Главная функция."""
    print("=== Парсер погоды ===")
    print("Введите название города (или 'exit' для выхода)")

    while True:
        city = input("\nГород: ").strip()
        if city.lower() in ("exit", "quit", "q"):
            print("До свидания!")
            break
        if not city:
            continue
        data = get_weather(city)
        display_weather(data, city)


if __name__ == "__main__":
    main()
