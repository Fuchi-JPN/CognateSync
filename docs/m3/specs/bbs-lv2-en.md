# BBS App (Standard Level) Specification

> English translation of the Japanese original: [bbs-lv2.md](bbs-lv2.md).

## Scope

A bulletin board web application with threads and replies. Threads are created, viewed, and replied to across multiple screens.

## Screens and Navigation

- Thread list screen (/): Displays the list of threads and a link to the new thread creation screen.
- Thread detail screen (/threads/{id}): Displays the thread content, the reply list, and the reply form.
- New thread creation screen (/threads/new): Enter a title to create a thread.

## Functional Requirements

- Threads have a title and a creation date/time.
- Replies have a name, a message, and a creation date/time.
- The thread list is displayed in descending order of creation date/time (newest first).
- On the thread detail screen, replies are displayed in ascending order (oldest first).

## Data Model

- Thread: id (integer), title (string), created_at (datetime).
- Reply: id (integer), thread_id (integer), name (string), message (string), created_at (datetime).

## Validation and Errors

- If the thread title is empty, display "Please enter a thread title."
- If the title exceeds 80 characters, display "The title must be 80 characters or fewer."
- If the reply name is empty, display "Please enter a name."
- If the reply message is empty, display "Please enter the reply content."
- When thread creation succeeds, display "Thread created."
- When a reply succeeds, display "Reply posted."

## Acceptance Criteria

- Creating a thread displays it in the list, and the detail screen can be navigated to.
- Posting a reply from the detail screen adds it to the reply list.
- Invalid input displays an error and is not saved.
