# Inventory Management App (Basic Level) Specification

> English translation of the Japanese original: [inventory-lv1.md](inventory-lv1.md).

## Scope

A single-screen web application for managing the stock count of equipment.

## Screens and Navigation

- Equipment list screen (/): Displays the equipment list, the new registration form, and delete buttons.

## Functional Requirements

- Equipment items have a name and a stock count.
- Equipment can be registered by entering a name and a stock count.
- The list displays the name and stock count.
- When there are 0 equipment items, display "There is no equipment to display."

## Data Model

- Equipment: id (integer), name (string), stock (integer).

## Validation and Errors

- If the name is empty, display "Please enter an equipment name."
- If the stock count is less than 0 or is not an integer, display "Please enter a stock count as an integer of 0 or greater."
- When registration succeeds, display "Equipment registered."

## Acceptance Criteria

- Registering equipment displays it in the list.
- An invalid stock count is not registered, and an error is displayed.
- Deleting an item removes it from the list.
