# Learning Flashcard (SRS) Specification

> English translation of the Japanese original: [flashcards.md](flashcards.md).

## 1. Purpose and Scope

A learning application for reviewing cards with spaced repetition (SM-2 family). It provides deck and card management, review sessions (front → show answer → 4-level grading), next-due-date calculation, review status display, and persistence. The UI is Japanese (subject to translation); code and identifiers are English. No external services or external libraries are used.

## 2. Screens

- Deck list `/`: list of decks (card count, review-due count), form to create a new deck.
- Deck detail `/decks/<id>`: card list, add-card form, card deletion, link to review, statistics (total cards, due today, reviews today).
- Review `/decks/<id>/review`: show the front of a card due for review. Show the answer and grade with Again / Hard / Good / Easy. If nothing is due, show a completion message.

## 3. Data Model

- Deck: id, name.
- Card: id, deck_id, front, back, ease (initial value 2.5), interval_days (initial value 0), repetitions (initial value 0), due (YYYY-MM-DD, initial value is the creation date), created_at.
- Review log: id, card_id, grade, reviewed_at (for statistics).
- SQLite tables `decks`, `cards`, `reviews`.

## 4. Algorithm (SM-2 Family)

The grading grade is one of again / hard / good / easy.

- again: set repetitions to 0, set interval_days to 0, and decrease ease by 0.2 (lower bound 1.3). due is today.
- hard: increment repetitions by 1 and set interval_days to max(1, round(interval_days × 1.2)) (1 on the first review). Do not change ease. due is today + interval_days.
- good: increment repetitions by 1; interval_days is 1 if repetitions is 1, 6 if 2, and round(interval_days × ease) thereafter. Do not change ease. due is today + interval_days.
- easy: increment repetitions by 1 and set interval_days to max(1, round(interval_days × ease × 1.3)) (4 on the first review). Increase ease by 0.15. due is today + interval_days.
- Cards due for review are those whose due is today or earlier. Review order is ascending due, then ascending id for ties.
- Record a review log for each grading.

## 5. Routes

- `GET /`: deck list.
- `POST /decks`: create a deck (name).
- `POST /decks/<int:deck_id>/delete`: delete a deck (also delete its cards and logs).
- `GET /decks/<int:deck_id>`: deck detail.
- `POST /decks/<int:deck_id>/cards`: add a card (front, back).
- `POST /cards/<int:card_id>/delete`: delete a card.
- `GET /decks/<int:deck_id>/review`: review screen.
- `POST /decks/<int:deck_id>/review/show`: show the answer (card_id).
- `POST /decks/<int:deck_id>/review/grade`: grade (card_id, grade). After grading, redirect to the review screen.

## 6. Validation

- Deck names must not be empty.
- Card front and back must not be empty.
- grade is one of again / hard / good / easy. Otherwise return 400.
- Nonexistent decks or cards return 404.
- Attempting to grade when nothing is due returns 400.

## 7. Persistence

- Store all decks, cards, and review logs in SQLite and retain them after restart.

## 8. Acceptance Criteria

- A deck can be created, and an empty name is rejected.
- A card can be added, and empty front/back values are rejected.
- A new card is due on its creation date, so it is due for review. The review screen allows front → answer → grading, and due and interval are updated after grading.
- Grading logs are recorded and reflected in the deck detail statistics.
- When nothing remains due, a completion message is displayed.
- Card and deck deletions are reflected.

## 9. E2E Test Scenarios

1. Create a deck at `/`. It appears in the list.
2. Add a card on the deck detail page. It appears in the card list.
3. Open review. The front is shown. Showing the answer reveals the back and displays the grading buttons.
4. Grade with Good. The review-due count decreases and a completion message is displayed.
5. The deck detail statistics (total cards, reviews today) are updated.
6. Creating a deck with an empty name or adding a card with an empty front is rejected.

## 10. Non-Functional Requirements

- Forms and lists remain readable even at 360px width.
- The deck creation form's name field has `data-testid="deck-name"`, the card addition form's front/back fields have `data-testid="card-front"` / `data-testid="card-back"`, and the grading buttons have `data-testid="grade-good"`, etc.
- The message area is `data-testid="message"`.
- No external dependencies, CDNs, or external images are used.

## 11. Message List (register in this order)

1. "Deck created."
2. "Card added."
3. "Card deleted."
4. "Enter both front and back."
5. "Enter a deck name."
6. "There are no cards to review."
7. "Graded."
8. "Deck deleted."
