import random


def get_weather():
    city = input("Введите название города: ")
    temperature = random.randint(-10, 40)  # Случайная температура от -10 до 40°C
    print(f"Температура в {city}: {temperature}°C")


if __name__ == "__main__":
    get_weather()
