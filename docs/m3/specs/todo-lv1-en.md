# Task Management App (Basic Level) Specification

> English translation of the Japanese original: [todo-lv1.md](todo-lv1.md).

## Scope

A web application for personal task management. Tasks can be added, toggled between complete and incomplete, and deleted on a single screen. User authentication is out of scope.

## Screens and Navigation

- Task list screen (/): Displays the task list, the new task form, completion checkboxes, and delete buttons.

## Functional Requirements

- Tasks have a title and a completion state.
- A task can be added by entering a title in the add form. After being added, it is displayed at the end of the list.
- The completion state can be toggled with the checkbox.
- A task can be deleted with the delete button.
- When there are 0 tasks, display "There are no tasks to display."

## Data Model

- Task: id (integer), title (string), done (boolean).

## Validation and Errors

- If the title is empty, do not add the task and display "Please enter a task name."
- The title must be 100 characters or fewer.

## Acceptance Criteria

- Adding a task displays it in the list.
- Toggling the completion checkbox saves the state.
- Deleting a task removes it from the list.
- An empty title is not added, and an error message is displayed.
