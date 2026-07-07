---
name: todo-management
description: Break an approved implementation plan into tracked todo items, work through them one at a time, and report progress via askUser.
---

# Todo Management Skill

Use this skill after the implementation plan is approved. Break the plan into concrete todo items and work through them interactively.

## Todo File Format

Save the todo list to `/workspace/artifacts/todos-{issue-number}.md`:

```markdown
# Todos — Issue #{number}: {title}

## T001: {short description}
Status: pending
Files: [file paths]
Verify: [command to verify]
AC: [acceptance criteria reference]

## T002: {short description}
...
```

## Workflow

1. **Create todos** — After plan approval, break the plan into 3-10 discrete todo items. Each todo should be:
   - Small enough to complete in one coding session
   - Independently verifiable (has a test command or manual check)
   - Mapped to specific acceptance criteria

2. **Work through each todo** — For each todo:
   - Set its status to `in_progress` in the file
   - Implement the code
   - Verify it works
   - Set its status to `completed` in the file

3. **Report progress** — After each todo, call `askUser`:
   - Question: *"Completed {T00X}: {description}. Ready for the next todo?"*
   - Options: `["Yes, next todo", "Need to review this one"]`
   - Set `recommended: 0`

4. **Handle blocks** — If a todo is blocked (can't proceed without input), set its status to `blocked` with a reason in the file, then use `askUser` to ask for what you need.

5. **All done** — When all todos are complete, proceed to validation and commit.
