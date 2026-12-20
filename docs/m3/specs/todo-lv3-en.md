# Task Management App (Advanced Level) Specification

> English translation of the Japanese original: [todo-lv3.md](todo-lv3.md).

## Scope

A web application with task state transitions and filters. Tasks can change state according to their progress.

## Screens and Navigation

- List screen (/): Displays the status filter and the task list.
- Task detail screen (/tasks/{id}): Displays the status change button.
- The status filter can switch between all / open / in_progress / done / archived.

## Functional Requirements

- Tasks have a status of open (not started), in_progress (in progress), done (completed), or archived.
- State transitions are allowed only in the order open → in_progress → done → archived.
- At the top of the list, display "Showing {count} tasks."
- When a status change succeeds, display the corresponding message.

## Data Model

- Task: id (integer), title (string), status (open/in_progress/done/archived), priority (high/medium/low), due_date (date), created_at (datetime).

## Validation and Errors

- If the title is empty, display "Please enter a task name."
- If a state transition is not allowed, display "This status cannot be changed."
- For a nonexistent task, display "The specified task was not found."

## Messages on State Transitions

- Change to in_progress: "Task changed to in progress."
- Change to done: "Task completed."
- Change to archived: "Task archived."

## Acceptance Criteria

- State transitions can be performed only in the allowed order.
- An invalid transition displays an error message.
- The status filter displays only the matching tasks.
