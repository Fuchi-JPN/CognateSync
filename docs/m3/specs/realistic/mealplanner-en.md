# Recipe and Meal Planner Specification

> English translation of the Japanese original: [mealplanner.md](mealplanner.md).

## 1. Purpose and Scope

A web application for registering recipes, building a weekly meal plan (breakfast, lunch, dinner), and creating a shopping list that sums the ingredients required for the plan. It provides recipe creation, editing, deletion, search, and tag filtering; weekly meal-plan assignment; shopping-list aggregation; and persistence. The UI is Japanese (subject to translation); code and identifiers are English. No external services or external libraries are used.

## 2. Screens

- Recipe list `/`: list filterable by name search (q) and tag (tag), with a link to create a new recipe.
- Recipe detail `/recipes/<id>`: display of ingredients and instructions, with links to edit and delete.
- Recipe creation `/recipes/new` (GET/POST), editing `/recipes/<id>/edit` (GET/POST).
- Meal plan `/plan`: assignment table for 7 days × breakfast/lunch/dinner from the start query (YYYY-MM-DD, defaults to this week's Monday). A recipe can be selected and saved for each slot.
- Shopping list `/shopping`: ingredients used in the 7-day meal plan starting at start, summed and displayed by the ingredient name and unit pair.

## 3. Data Model

- Recipe: id, name, servings (integer of 1 or greater), tags (comma-separated list of tags), instructions (optional string).
- Ingredient: id, recipe_id, name, quantity (real number greater than 0), unit.
- Meal plan: date (YYYY-MM-DD), meal_type (breakfast/lunch/dinner), recipe_id. Unique on the date and meal_type pair.
- SQLite tables `recipes`, `ingredients`, `plan`.

## 4. Functional Requirements

- Recipe list: filter by partial name match (q) and tag match (tag). Display in ascending name order.
- Recipe creation and editing: name is required. Ingredients are entered in a text area, one ingredient per line, in the format `name, quantity, unit` (e.g. `tomato, 2, pcs`). Quantity is a number greater than 0. servings is an integer of 1 or greater (1 if omitted).
- Recipe deletion: also delete its ingredients and references from the meal plan.
- Meal plan: display a 7 days × 3 meals table. Specify recipe_id for each slot and save (empty means unassigned). Nonexistent recipes are rejected. start is parsed as YYYY-MM-DD; if invalid, use this week's Monday.
- Shopping list: sum the quantities of ingredients from recipes assigned in the specified week's meal plan, grouped by ingredient name and unit. Do not display items whose total quantity is 0. Display in ascending ingredient name order.

## 5. Routes

- `GET /`: recipe list (q, tag queries).
- `GET/POST /recipes/new`: recipe creation.
- `GET /recipes/<int:recipe_id>`: recipe detail.
- `GET/POST /recipes/<int:recipe_id>/edit`: recipe editing.
- `POST /recipes/<int:recipe_id>/delete`: recipe deletion.
- `GET /plan`: weekly meal plan (start query).
- `POST /plan`: save a slot (date, meal_type, recipe_id).
- `GET /shopping`: shopping list (start query).

## 6. Validation

- If the recipe name is empty, show an error message and do not save.
- If an ingredient line is not in the format `name, quantity, unit`, or the quantity is 0 or less, show an error message and do not save.
- If servings is not an integer of 1 or greater, treat it as 1.
- Nonexistent recipes return 404 for detail, edit, and delete. Saving a meal-plan slot with a nonexistent recipe shows an error message and does not save.
- meal_type is one of breakfast / lunch / dinner.

## 7. Persistence

- Store all recipes, ingredients, and meal plans in SQLite and retain them after restart.

## 8. Acceptance Criteria

- A recipe can be registered and is reflected in the list and detail view. Empty names and invalid ingredient lines are rejected.
- Name search and tag filtering work correctly.
- A recipe can be assigned to a meal-plan slot and is reflected in the table.
- The shopping list sums quantities for the same ingredient name and unit.
- Deleting a recipe removes it from the list and the meal plan.

## 9. E2E Test Scenarios

1. At `/recipes/new`, register recipe A (ingredients: tomato 2 pcs, onion 1 pcs).
2. Register recipe B (ingredients: tomato 3 pcs).
3. At `/plan`, assign recipe A to today's lunch and recipe B to dinner.
4. Open `/shopping`; the total for tomato is displayed as 5 pcs.
5. At `/`, name search and tag filtering work.
6. Registering a recipe with an empty name is rejected.
7. Deleting recipe A removes it from the list and the shopping list.

## 10. Non-Functional Requirements

- Tables and forms remain readable even at 360px width.
- The recipe creation form's name field has `data-testid="recipe-name"`, the ingredient field has `data-testid="recipe-ingredients"`, meal-plan slots have `data-testid="plan-<date>-<meal_type>"`, and shopping-list rows have `data-testid="shopping-row"`.
- The message area is `data-testid="message"`.
- No external dependencies, CDNs, or external images are used.

## 11. Message List (register in this order)

1. "Recipe saved."
2. "Recipe deleted."
3. "Added to the meal plan."
4. "Shopping list created."
5. "Enter a recipe name."
6. "The ingredient format is invalid."
7. "Recipe not found."
8. "No matching recipes."
