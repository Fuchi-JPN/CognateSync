# BBS App (Basic Level) Specification

> English translation of the Japanese original: [bbs-lv1.md](bbs-lv1.md).

## Scope

A single-screen bulletin board web application where users can post a name and a message. User registration is not required.

## Screens and Navigation

- Post list screen (/): Displays the post form and the post list.

## Functional Requirements

- Posts have a name and a message.
- When a post is submitted from the form, it is displayed at the top of the list (newest first).
- When there are 0 posts, display "There are no posts yet."
- When a post succeeds, display "Your post has been submitted."

## Data Model

- Post: id (integer), name (string), message (string), created_at (datetime).

## Validation and Errors

- If the name is empty, display "Please enter a name."
- If the message is empty, display "Please enter a message."

## Acceptance Criteria

- Entering a name and a message and submitting a post displays it at the top of the list.
- Empty input is not submitted, and an error is displayed.
- When there are 0 posts, a guidance message is displayed.
