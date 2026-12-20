# Household Budget and Expense Management Specification

> English translation of the Japanese original: [budget.md](budget.md).

## 1. Purpose and Scope

A household budget application for recording daily income and expenses and viewing monthly totals, category breakdowns, and over-budget warnings. It provides transaction creation, editing, and deletion; filtering by month, category, and kind; monthly budget settings; CSV export and import; and persistence. The UI is Japanese (subject to translation); code and identifiers are English. No external services or external libraries are used.

## 2. Screens

- Dashboard `/`: income total, expense total, and balance for the target month (query month=YYYY-MM, defaults to the current month), spending by category, over-budget warnings, and recent transactions.
- Transaction list `/transactions`: transaction list filtered by month, category, and kind, with links to create, edit, and delete.
- Transaction creation `/transactions/new` (GET/POST), transaction editing `/transactions/<id>/edit` (GET/POST).
- Budgets `/budgets`: list of category budgets for the target month and a setting form.
- CSV export `GET /export.csv`, CSV import `POST /import` (the multipart file field name is `file`).

## 3. Data Model

- Transaction: id, date (YYYY-MM-DD), category (one of food/transport/housing/entertainment/other), amount (integer of 1 or greater, in yen), kind (income/expense), note (optional string).
- Budget: month (YYYY-MM), category, amount (integer of 0 or greater). Unique on the month and category pair.
- SQLite tables `transactions` and `budgets`.

## 4. Functional Requirements

- Dashboard: calculate the income total, expense total, and balance (income − expense) from the target month's transactions. Display the spending total for each category. For categories with a budget set, display an over-budget warning if the spending total exceeds the budget.
- Transaction list: filter by the month (YYYY-MM), category, and kind queries. Display in descending date order, and descending id order for the same date.
- Transaction creation and editing: save only if validation passes. On edit, return 404 if the target does not exist.
- Deletion: no confirmation page; delete via POST and return to the list.
- Budgets: create or update the budget for a target month and category. amount is 0 or greater.
- CSV export: return the header `date,category,amount,kind,note` and all transactions as CSV (UTF-8).
- CSV import: accept CSV with the same header. Register all rows only if every row is valid; if even one row is invalid, register nothing and show an error message.

## 5. Routes

- `GET /`: dashboard (month query).
- `GET /transactions`: transaction list (month, category, kind queries).
- `GET/POST /transactions/new`: transaction creation.
- `GET/POST /transactions/<int:tx_id>/edit`: transaction editing.
- `POST /transactions/<int:tx_id>/delete`: transaction deletion.
- `GET/POST /budgets`: budget list and settings (month, category, amount).
- `GET /export.csv`: CSV export.
- `POST /import`: CSV import.

## 6. Validation

- amount is an integer of 1 or greater. If invalid, show an error message and do not save.
- date is a real date in YYYY-MM-DD format. If invalid, show an error message and do not save.
- category is one of food / transport / housing / entertainment / other.
- kind is one of income / expense.
- Budget amount is an integer of 0 or greater.
- Editing or deleting a nonexistent transaction returns 404.

## 7. Persistence

- Store all transactions and budgets in SQLite and retain them after restart.

## 8. Acceptance Criteria

- Registering a transaction is reflected in the list and in the dashboard totals.
- Invalid amounts, dates, and categories are rejected.
- Edits and deletions are reflected.
- Setting a budget and spending exceeding it displays an over-budget warning.
- CSV export includes registered transactions, and they can be imported. Invalid CSV is not imported.
- Filtering by target month, category, and kind works correctly.

## 9. E2E Test Scenarios

1. Open `/transactions/new` and register an expense of 500, category food, with today's date for the current month. It appears in the list.
2. The dashboard `/` reflects 500 in the expense total.
3. At `/budgets`, set the current month's food budget to 300. The dashboard displays an over-budget warning.
4. Fetching `/export.csv` includes the row for the registered transaction.
5. Uploading a CSV file (2 rows) to `/import` shows an import message and increases the count.
6. Registering a transaction with an invalid amount is rejected and the count does not change.
7. Editing and deleting a transaction is reflected in the list and totals.

## 10. Non-Functional Requirements

- Lists and forms remain readable even at 360px width.
- Form fields have a `name` attribute (date, category, amount, kind, note) and a `data-testid` for testing (e.g. `summary-income`, `summary-expense`, `summary-balance`, `budget-warning`, `transaction-row`).
- The message area is `data-testid="message"`.
- No external dependencies, CDNs, or external images are used.

## 11. Message List (register in this order)

1. "Transaction created."
2. "Transaction updated."
3. "Transaction deleted."
4. "Enter an amount as an integer of 1 or greater."
5. "Enter a date."
6. "Select a category."
7. "Budget saved."
8. "Budget exceeded."
9. "No transactions."
10. "CSV loaded."
11. "CSV format is invalid."
