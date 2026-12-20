# Task Management App (Standard Level) Specification

> English translation of the Japanese original: [todo-lv2.md](todo-lv2.md).

## Scope

A web application for managing tasks across multiple screens. It supports listing, creating, editing, and deleting tasks, as well as managing priority and due date.

## Screens and Navigation

- List screen (/): Displays the task list and a link to the new task creation screen.
- New task creation screen (/tasks/new): Enter the title, priority, and due date to create a task.
- Edit screen (/tasks/{id}/edit): Edit an existing task.
- Delete confirmation: Tasks can be deleted from the list screen.

## Functional Requirements

- Tasks have a title, priority (high/medium/low), due date, and completion state.
- The list is displayed in ascending order of due date.
- After a successful creation or edit, navigate to the list screen.
- If an attempt is made to edit a nonexistent task, an error is displayed.

## Data Model

- Task: id (integer), title (string), priority (high/medium/low), due_date (date), done (boolean), created_at (datetime).

## Validation and Errors

- The title is required and must be 100 characters or fewer. If it is empty, display "Please enter a task name."
- If the title exceeds 100 characters, display "The task name must be 100 characters or fewer."
- The due date is required, and a past date displays "Please enter a due date of today or later."
- When saving succeeds, display "Task saved."
- For a nonexistent task, display "The specified task was not found."

## Acceptance Criteria

- Creating a task displays it in the list in ascending order of due date.
- The title, priority, and due date can be changed through editing.
- Invalid input displays an error message and is not saved.
- Accessing a nonexistent task displays an error.
