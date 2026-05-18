# Analysis: Prompts & UI Patterns — Claude Code

**Source:** `codeaashu-claude-code/prompts/` + `src/`
**Agent:** @prompt-engineer
**Date:** 2026-05-12

---

## 1. System Prompt Comparison

| Аспект | my-code | Claude Code |
|--------|---------|-------------|
| System prompt размер | ~350 символов | ~915 строк |
| Структура | 1 блок | 10 секций |
| Few-shot | Нет | Есть |
| CoT | Нет | В описаниях инструментов |
| Tool descriptions | Простые | `prompt()` метод ~100+ строк |
| Environment context | Нет | `<env>` XML |
| Negative constraints | Нет | "DO NOT use X when Y" |

---

## 2. Prompt Assembly Architecture

### Static/Dynamic Split
- **STATIC (cache):** Identity, capabilities, tool rules, guidelines
- **DYNAMIC (per-query):** History, files, environment, tools, custom instructions

### Tool Description Pattern
Каждый инструмент описывает: When to use, When NOT to use, Parameters, Output

---

## 3. 17 Build-Out Prompts (core value)

Пошаговые инструкции для AI по воссозданию Claude Code:
- Phase Setup: 01-05
- Phase Core: 06-10 (Tools, Commands, QueryEngine, Context)
- Phase Extensions: 11-13 (MCP, Services, Bridge)
- Phase Polish: 14-16

### Design Principles
1. Самодостаточность
2. Верифицируемость
3. Ordered by dependency
4. Конкретные действия

---

## 4. Recommendations for my-code

### Немедленно
1. Увеличить system prompt с 350 до 5000+ символов
2. Добавить `<env>` блок
3. Каждый tool → `prompt_description()` с When to/When NOT to
4. ToolName enum вместо magic strings
5. Static/dynamic split для кэширования

### UI
6. Streaming tool execution
7. Permission prompt racing
8. Collapsible tool results
9. Progress spinner с контекстом
