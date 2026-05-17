"""To-Do список с файловым хранилищем."""

import os


TODO_FILE = "todos.txt"


def load_tasks():
    """Загружает задачи из файла."""
    tasks = []
    try:
        with open(TODO_FILE, "r", encoding="utf-8") as f:
            tasks = [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        pass
    return tasks


def save_tasks(tasks):
    """Сохраняет задачи в файл."""
    with open(TODO_FILE, "w", encoding="utf-8") as f:
        for task in tasks:
            f.write(task + "\n")


def show_tasks(tasks):
    """Показывает список задач."""
    if not tasks:
        print("Список дел пуст!")
        return
    print("\n=== Твои дела ===")
    for i, task in enumerate(tasks, 1):
        print(f"{i}. {task}")
    print()


def main():
    """Главный цикл программы."""
    print("=== To-Do список ===")
    tasks = load_tasks()

    while True:
        show_tasks(tasks)
        print("Команды: add <дело>, del <номер>, exit")
        cmd = input("> ").strip()

        if cmd == "exit":
            print("До свидания!")
            break

        if cmd.startswith("add "):
            task = cmd[4:]
            if task:
                tasks.append(task)
                save_tasks(tasks)
                print(f"Добавлено: {task}")
            else:
                print("Ошибка: напиши дело после 'add'")
        elif cmd.startswith("del "):
            try:
                idx = int(cmd[4:]) - 1
                if 0 <= idx < len(tasks):
                    removed = tasks.pop(idx)
                    save_tasks(tasks)
                    print(f"Удалено: {removed}")
                else:
                    print("Ошибка: неверный номер")
            except ValueError:
                print("Ошибка: введи номер задачи")
        else:
            print("Неизвестная команда. Используй: add, del, exit")


if __name__ == "__main__":
    main()
