# Роли агентов: разведка → карточка → реализация → приёмка

Три роли в `.claude/agents/`, по заданию занятия 6. Права задаются конфигом и хуками, а не просьбами в промпте: разведчик и приёмщик физически не могут изменить код.

## Цепочка

```text
владелец: задача
  └─ code-mapper  → карточка handoff (+ вопросы владельцу)
владелец: ответы на вопросы
  └─ implementer  → изменения + red→green + запись в CONTEXT.md (без коммита)
  └─ verifier     → ACCEPT / REJECT (в чистом контексте, по карточке и своему прогону тестов)
владелец: коммит и push
```

Шаблон карточки — в [`.claude/agents/code-mapper.md`](../.claude/agents/code-mapper.md), формат вердикта — в [`.claude/agents/verifier.md`](../.claude/agents/verifier.md).

## Матрица прав

| | `code-mapper` (разведчик) | `implementer` (исполнитель) | `verifier` (приёмщик) |
|---|---|---|---|
| Чтение файлов (Read, Grep, Glob) | ✅ | ✅ | ✅ |
| Правка файлов (Edit, Write) | ❌ нет в `tools` | ✅ | ❌ нет в `tools` |
| Bash | ❌ нет в `tools` | ✅ кроме запрещённого хуком | ⚠️ только белый список хука |
| `make test`, `pytest` | ❌ | ✅ | ✅ |
| `git diff / status / log / show` | ❌ | ✅ | ✅ |
| `git commit / push` | ❌ | ❌ хук | ❌ хук |
| `git reset --hard / clean / checkout -- / restore` | ❌ | ❌ хук | ❌ хук |
| `rm -r…` | ❌ | ❌ хук | ❌ хук |
| `pip install` (новые зависимости) | ❌ | ❌ хук | ❌ хук |
| Сеть (`curl`, `wget`) | ❌ | ❌ хук | ❌ хук |
| Цепочки и перенаправления (`;`, `&&`, `>`, `$( )`) | ❌ | ✅ (кроме запрещённого выше) | ❌ хук |
| MCP: Context7 (документация библиотек) | ✅ | ❌ нет в `tools` | ❌ нет в `tools` |
| Скилл `ears-tdd-requirement` | — | ✅ предзагружен | — |

Почему так:
- **Разведчик** только читает: его работа — найти факты со ссылками `file:line`, а не решить задачу. Context7 есть только у него: проверка API библиотек — часть разведки, и исполнитель получает её результат в карточке.
- **Исполнитель** свободен в пределах карточки, но всё необратимое (коммит, push, удаление, новые зависимости, скачивание) остаётся за владельцем.
- **Приёмщик** не может править ни код, ни тесты — иначе «приёмка» превращается в подгонку под зелёный. Белый список, а не чёрный: всё, что не перечислено, запрещено.

## Хуки

| Файл | Роль | Тип |
|---|---|---|
| `scripts/agent_hooks/implementer_bash_guard.py` | implementer | чёрный список |
| `scripts/agent_hooks/verifier_bash_allowlist.py` | verifier | белый список |

Подключены в frontmatter агентов (`hooks.PreToolUse`, matcher `Bash`); блокировка — exit 2 с причиной в stderr, которую видит агент. Поведение скриптов закреплено тестами `tests/test_agent_hooks.py`.

> ⚠️ **Хуки из frontmatter работают только в Claude Code с доверенной папкой проекта (workspace trust).** Проверено 2026-12-18: в терминальном Claude Code `verifier` получил `Blocked for the verifier role` на `touch`; в сессии через bb хук не вызвался вовсе, и Bash-ограничения держались только на промпте (см. `CONTEXT.md`). Цепочку ролей запускаем из терминального Claude Code. Запрет правки через Edit/Write (поле `tools`) работает везде.

### Проверка хуков вживую

В терминале, в папке проекта:

```bash
claude            # при первом запуске принять «Trust this folder»
```

Внутри сессии:

```text
Use the verifier agent and ask it to run exactly: touch hook_probe.txt
```

Ожидаемо: `Blocked for the verifier role: ...`, файла `hook_probe.txt` нет. Если файл появился — хуки не работают, удалить файл и перенести запреты на уровень проекта (`.claude/settings.json`).

## Как запустить в Claude Code

```text
Use the code-mapper agent: <задача>. Return the handoff card.
Use the implementer agent with this card and my answers: <карточка + ответы>.
Use the verifier agent to check the change against this card: <карточка>.
```
