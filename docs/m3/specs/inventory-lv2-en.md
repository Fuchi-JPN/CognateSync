# Inventory Management App (Standard Level) Specification

> English translation of the Japanese original: [inventory-lv2.md](inventory-lv2.md).

## Scope

A web application for registering, editing, and deleting equipment, and for displaying low-stock warnings.

## Screens and Navigation

- List screen (/): Displays the equipment list and a link to the new registration screen.
- New registration screen (/items/new): Enter the name, stock count, and threshold.
- Edit screen (/items/{id}/edit): Edit an existing equipment item.

## Functional Requirements

- Equipment items have a name, stock count, and threshold.
- If the stock count is at or below the threshold, a warning is displayed in the list.
- The list displays the name, stock count, threshold, and whether a warning is present.

## Data Model

- Equipment: id (integer), name (string), stock (integer), threshold (integer).

## Validation and Errors

- If the name is empty, display "Please enter an equipment name."
- If the name exceeds 50 characters, display "The equipment name must be 50 characters or fewer."
- If the stock count is less than 0, display "Please enter a stock count as an integer of 0 or greater."
- If the threshold is less than 0, display "Please enter a threshold as an integer of 0 or greater."
- When the stock count is at or below the threshold, display "Stock is running low."
- When saving succeeds, display "Equipment saved."

## Acceptance Criteria

- Equipment can be registered and edited.
- A warning is displayed for equipment whose stock count is at or below the threshold.
- Invalid input displays an error and is not saved.
