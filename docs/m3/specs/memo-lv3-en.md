# Markdown Memo App (Advanced Level) Specification

> English translation of the Japanese original: [memo-lv3.md](memo-lv3.md).

## Scope

A web application with draft/published state management and tagging.

## Screens and Navigation

- List screen (/): Displays the list of published memos and the tag filter.
- Detail screen (/memos/{id}): Displays the memo content and the status change button.
- Edit screen (/memos/{id}/edit): Edit the title, body, and tags.

## Functional Requirements

- Memos have a status of draft or published.
- Only published memos are displayed in the list.
- A memo can have multiple tags.
- At the top of the list, display "{count} memos."
- Drafts can be published, and published memos can be reverted to draft.

## Data Model

- Memo: id (integer), title (string), body (string), status (draft/published), tags (array of strings), created_at (datetime), updated_at (datetime).

## Validation and Errors

- If the title is empty, display "Please enter a title."
- When a memo is published, display "Memo published."
- When a memo is reverted to draft, display "Memo moved back to draft."
- For a nonexistent memo, display "Memo not found."

## Acceptance Criteria

- Draft memos are not displayed in the list.
- Publishing a memo displays it in the list.
- Memos can be filtered by tag.
- Published memos can be reverted to draft.
