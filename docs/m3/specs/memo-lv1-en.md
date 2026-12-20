# Markdown Memo App (Basic Level) Specification

> English translation of the Japanese original: [memo-lv1.md](memo-lv1.md).

## Scope

A single-screen web application for saving and listing memos. Memo bodies are displayed as plain text.

## Screens and Navigation

- Memo list screen (/): Displays the new memo input form and the memo list.

## Functional Requirements

- Memos have a title and a body.
- A memo can be saved by entering a title and a body.
- The list is displayed in descending order of save date/time (newest first).
- When there are 0 memos, display "There are no memos."

## Data Model

- Memo: id (integer), title (string), body (string), created_at (datetime).

## Validation and Errors

- If the title is empty, display "Please enter a title."
- If the body is empty, display "Please enter a body."
- When saving succeeds, display "Memo saved."

## Acceptance Criteria

- Saving a memo displays it at the top of the list.
- An empty title or body is not saved, and an error is displayed.
- When there are 0 memos, a guidance message is displayed.
