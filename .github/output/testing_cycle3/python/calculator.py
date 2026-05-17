import sys


def calculate():
    print("=== Калькулятор ===")
    while True:
        try:
            operation = input("\nВыбери операцию (+, -, *, /) или 'exit': ").strip()
            if operation == "exit":
                print("До свидания!")
                break
            if operation not in ["+", "-", "*", "/"]:
                print("Неверная операция. Попробуй снова.")
                continue
            try:
                num1 = float(input("Введи первое число: "))
                num2 = float(input("Введи второе число: "))
            except ValueError:
                print("Ошибка: введи числа, а не текст.")
                continue
            if operation == "/" and num2 == 0:
                print("Ошибка: деление на ноль невозможно!")
                continue
            if operation == "+":
                result = num1 + num2
            elif operation == "-":
                result = num1 - num2
            elif operation == "*":
                result = num1 * num2
            elif operation == "/":
                if num2 == 0:
                    print("Ошибка: делить на ноль нельзя!")
                    continue
                result = num1 / num2
            print(f"Результат: {num1} {operation} {num2} = {result}")
        except EOFError:
            print("\nДо свидания!")
            break
        except KeyboardInterrupt:
            print("\nДо свидания!")
            break


if __name__ == "__main__":
    calculate()
    sys.exit(0)
