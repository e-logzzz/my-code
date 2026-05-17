import random

questions = [
    {
        'question': 'Какая планета является самой большой в Солнечной системе?',
        'options': ['Земля', 'Юпитер', 'Марс', 'Венера'],
        'answer': 'Юпитер'
    },
    {
        'question': 'Какая звезда находится ближе всего к Земле?',
        'options': ['Солнце', 'Сириус', 'Альтаир', 'Полярная звезда'],
        'answer': 'Солнце'
    },
    {
        'question': 'Как называется спутник Земли?',
        'options': ['Луна', 'Марс', 'Венера', 'Меркурий'],
        'answer': 'Луна'
    },
    {
        'question': 'Какая галактика содержит нашу Солнечную систему?',
        'options': ['Млечный Путь', 'Туманность Андромеды', 'Туманность Трилобит', 'Галактика Туманность Магеллан'],
        'answer': 'Млечный Путь'
    },
    {
        'question': 'Как называется явление, при котором Луна проходит через тень Земли?',
        'options': ['Солнечное затмение', 'Лунное затмение', 'Звездное затмение', 'Планетное затмение'],
        'answer': 'Лунное затмение'
    }
]

correct_answers = 0

for q in questions:
    print(q['question'])
    for i, option in enumerate(q['options']):
        print(f"{i+1}. {option}")
    while True:
        user_answer = input("Ваш ответ (введите номер): ")
        if user_answer.isdigit() and 1 <= int(user_answer) <= len(q["options"]):
            break
        print("Неверный ввод. Пожалуйста, введите номер из предложенных вариантов.")
    if q['options'][int(user_answer)-1] == q['answer']:
        print("Правильно!")
        correct_answers += 1
    else:
        print(f"Неправильно. Правильный ответ: {q['answer']}")
    print()

print(f"Вы правильно ответили на {correct_answers} из {len(questions)} вопросов.")
