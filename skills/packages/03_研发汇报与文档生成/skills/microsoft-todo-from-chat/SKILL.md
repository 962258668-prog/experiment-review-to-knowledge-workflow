---
name: microsoft-todo-from-chat
description: Summarize conversations, user instructions, meeting notes, plans, or free-form chat into structured Microsoft To Do tasks and write them to the user's Microsoft To Do lists through the already-authorized Microsoft Graph token. Use when the user asks to add tasks to Microsoft To Do, turn a conversation into a to-do list, summarize action items, create reminders or deadlines in To Do, or place tasks into named Microsoft To Do lists such as AI implementation work.
---

# Microsoft To Do From Chat

Turn user instructions or conversation context into Microsoft To Do tasks.

## Workflow

1. Extract actionable tasks from the user's message or conversation.
2. For each task, infer:
   - `Title`: concise task title.
   - `Body`: useful context, source notes, assumptions, and any reminder limitations.
   - `ListName`: the target Microsoft To Do list. Use an explicitly named list when present; otherwise use `Codex Inbox`.
   - `Importance`: map urgent/high priority to `high`, low priority to `low`, otherwise `normal`.
   - `DueDate`: parse relative dates using the current date and the user's timezone. Use ISO-like local strings such as `2026-06-22T09:00:00`.
   - `ReminderDateTime`: set a single reminder when the user asks for one.
3. If the user asks for repeated reminders on a non-repeating task, create the task with the next reminder and note the repeated-reminder request in `Body`. Microsoft Graph To Do supports a single reminder reliably through this script.
4. Run `scripts/Add-MicrosoftToDoTask.ps1` once per task.
5. Report what was created, including the list, title, due date, reminder, and any assumptions.

## Script

Use PowerShell:

```powershell
PowerShell -ExecutionPolicy Bypass -File "<skill-dir>\scripts\Add-MicrosoftToDoTask.ps1" `
  -ListName "Codex Inbox" `
  -Title "Task title" `
  -Body "Task notes" `
  -Importance normal `
  -DueDate "2026-06-22T09:00:00" `
  -ReminderDateTime "2026-06-16T09:00:00"
```

Omit optional parameters when unknown.

The script reads the Microsoft Graph token from `MICROSOFT_TODO_TOKEN_PATH` if set, otherwise from:

```text
${USER_HOME}\Documents\Codex\2026-06-15\to-do\work\microsoft-graph-token.json
```

## Existing User Lists

Known useful list names from this environment:

- `Codex Inbox`
- `🤖‏AI的落地与使用`

The AI list contains an invisible direction-control character after the emoji. If exact matching is unreliable, list all To Do lists or use the visible name copied from Microsoft To Do.

## Date Rules

- Interpret relative dates against the current date in `Asia/Shanghai` unless the user says otherwise.
- For Chinese requests:
  - `下周1` / `下周一` means the Monday of the next calendar week.
  - `明天早上9点` means next day's `09:00:00`.
  - If only a date is given, use `09:00:00` for due/reminder only when it matches the user's intent; otherwise omit time or state the assumption.

## Safety

This skill writes to the user's live Microsoft To Do account. Before creating many tasks or modifying existing tasks, state the interpretation and proceed only when the request is clear. Do not delete or overwrite tasks unless the user explicitly asks.
