package agent

type nudgeMessage struct {
	message  string
	minIter  int
	loopOnly bool
}

type NudgeStrategy struct {
	nudges []nudgeMessage
}

func NewNudgeStrategy() *NudgeStrategy {
	return &NudgeStrategy{
		nudges: []nudgeMessage{
			{message: "Продолжай. Если нужно больше информации — используй инструменты.", minIter: 3, loopOnly: false},
			{message: "Подумай, достаточно ли у тебя информации для ответа.", minIter: 5, loopOnly: false},
			{message: "Постарайся дать ответ на основе имеющейся информации.", minIter: 7, loopOnly: false},
			{message: "Похоже на цикл. Остановись и дай ответ.", minIter: 10, loopOnly: true},
			{message: "Дай финальный ответ сейчас.", minIter: 15, loopOnly: true},
			{message: "⚠️ Превышен лимит. НЕМЕДЛЕННО заверши.", minIter: 20, loopOnly: true},
		},
	}
}

func (s *NudgeStrategy) GetNudge(iteration int, loopDetected bool) string {
	for i := len(s.nudges) - 1; i >= 0; i-- {
		n := s.nudges[i]
		if iteration >= n.minIter && (!n.loopOnly || loopDetected) {
			return n.message
		}
	}
	return ""
}
