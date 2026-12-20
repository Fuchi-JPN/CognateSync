# Inventory Management App (Advanced Level) Specification

> English translation of the Japanese original: [inventory-lv3.md](inventory-lv3.md).

## Scope

A web application with stock-in and stock-out operations and insufficient-stock detection.

## Screens and Navigation

- List screen (/): Displays the equipment list and stock status.
- Detail screen (/items/{id}): Displays the stock-in and stock-out forms.
- The results of stock-in and stock-out are displayed on the detail screen.

## Functional Requirements

- Equipment items have a name, stock count, and threshold.
- Stock-in increases the stock count by the specified quantity, and stock-out decreases it by the specified quantity.
- At the top of the list, display "Showing {count} equipment items."
- Equipment with a stock count of 0 is displayed as "Out of stock."

## Data Model

- Equipment: id (integer), name (string), stock (integer), threshold (integer).

## Validation and Errors

- If the quantity is less than 1, display "Please enter a quantity as an integer of 1 or greater."
- If a stock-out exceeds the available stock, display "Insufficient stock."
- For a nonexistent equipment item, display "The specified equipment was not found."
- When stock-in succeeds, display "Stock received."; when stock-out succeeds, display "Stock shipped."

## Acceptance Criteria

- Stock-in increases the stock count.
- Stock-out decreases the stock count.
- A stock-out with insufficient stock results in an error.
- Equipment with a stock count of 0 is displayed as "Out of stock."
