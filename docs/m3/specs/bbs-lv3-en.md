# BBS App (Advanced Level) Specification

> English translation of the Japanese original: [bbs-lv3.md](bbs-lv3.md).

## Scope

A bulletin board web application with thread open/closed state and reply count display.

## Screens and Navigation

- Thread list screen (/): Displays thread status and reply count.
- Thread detail screen (/threads/{id}): Displays the reply list, the reply form, and the open/close button.

## Functional Requirements

- Threads have a status of open (accepting replies) or closed (no longer accepting replies).
- Replies can be posted only to open threads.
- The thread detail screen displays "{count} replies."
- Threads can be closed and reopened.

## Data Model

- Thread: id (integer), title (string), status (open/closed), created_at (datetime).
- Reply: id (integer), thread_id (integer), name (string), message (string), created_at (datetime).

## Validation and Errors

- Replying to a closed thread displays "This thread is closed, so you cannot reply."
- If the reply message is empty, display "Please enter the reply content."
- For a nonexistent thread, display "Thread not found."
- When a thread is closed, display "Thread closed."; when it is reopened, display "Thread reopened."

## Acceptance Criteria

- Closing a thread prevents replies.
- Reopening a thread allows replies again.
- The reply count is displayed correctly.
- Accessing a nonexistent thread displays an error.
