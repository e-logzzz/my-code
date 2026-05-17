"""
Конвертер валют
Хранит курсы относительно USD и конвертирует между любыми валютами
"""

exchange_rates = {
    "USD": 1.0,
    "EUR": 0.85,
    "RUB": 74.5,
    "GBP": 0.73,
    "CNY": 6.45
}


def convert(amount, from_cur, to_cur):
    """Конвертирует сумму из одной валюты в другую через USD."""
    usd_amount = amount / exchange_rates[from_cur]
    return usd_amount * exchange_rates[to_cur]


def main():
    print("=== Конвертер валют ===")
    while True:
        print("\nДоступные валюты:", ", ".join(exchange_rates.keys()))
        from_cur = input("Из какой валюты? (или 'exit'): ").upper().strip()
        if from_cur == "EXIT":
            print("До свидания!")
            break
        if from_cur not in exchange_rates:
            print("Ошибка: неизвестная валюта.")
            continue

        to_cur = input("В какую валюту?: ").upper().strip()
        if to_cur not in exchange_rates:
            print("Ошибка: неизвестная валюта.")
            continue

        try:
            amount = float(input("Сумма: "))
        except ValueError:
            print("Ошибка: введите число.")
            continue

        result = convert(amount, from_cur, to_cur)
        print(f"{amount:.2f} {from_cur} = {result:.2f} {to_cur}")


if __name__ == "__main__":
    main()
