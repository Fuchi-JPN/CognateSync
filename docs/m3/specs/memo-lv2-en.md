# Markdown Memo App (Standard Level) Specification

> English translation of the Japanese original: [memo-lv2.md](memo-lv2.md).

## Scope

A web application that allows memos to be created, viewed, edited, and searched across multiple screens.

## Screens and Navigation

- List screen (/): Displays the memo list, the search form, and a link to the new memo creation screen.
- New memo creation screen (/memos/new): Enter a title and a body to create a memo.
- Detail screen (/memos/{id}): Displays the memo content and a link to the edit screen.
- Edit screen (/memos/{id}/edit): Edit an existing memo.

## Functional Requirements

- Memos have a title, a body, a creation date/time, and an update date/time.
- The search form filters memos by partial match on the title.
- The list is displayed in descending order of update date/time (newest first).
- The edit screen can be navigated to from the detail screen.

## Data Model

- Memo: id (integer), title (string), body (string), created_at (datetime), updated_at (datetime).

## Validation and Errors

- If the title is empty, display "Please enter a title."
- If the title exceeds 60 characters, display "The title must be 60 characters or fewer."
- If the body is empty, display "Please enter a body."
- If the body exceeds 5000 characters, display "The body must be 5000 characters or fewer."
- When a memo is updated, display "Memo updated."
- For a nonexistent memo, display "Memo not found."

## Acceptance Criteria

- Memos can be created, viewed, and edited.
- Memos can be searched by partial match on the title.
- Invalid input displays an error and is not saved.
- Accessing a nonexistent memo displays an error.
