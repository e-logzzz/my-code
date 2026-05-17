import datetime

while True:
    user_input = input("Ваш запрос: ").lower()

    if user_input == "погода":
        print("Сегодня ясно, +22°")
    elif user_input == "время":
        print(f"Текущее время: {datetime.datetime.now().strftime('%H:%M:%S')}")
    elif user_input == "имя":\n        print("Меня зовут Алиса")
        print("Меня зовут Ассистент")
    elif user_input == "пока":
        print("До свидания!")
        break
    else:
        print("Пожалуйста, уточните ваш запрос")
