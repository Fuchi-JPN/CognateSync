# Weather Information App (Advanced Level) Specification

> English translation of the Japanese original: [weather-lv3.md](weather-lv3.md).

## Scope

A web application with favorite city management and search history. It does not communicate with external APIs.

## Screens and Navigation

- Search screen (/): Displays the city name input form and the favorites list.
- Result screen (/weather/{city}): Displays weather information and the add-to-favorites button.
- Favorites screen (/favorites): Displays the registered favorites.

## Functional Requirements

- The app holds fixed weather data for multiple cities.
- A city whose weather has been displayed can be added to or removed from favorites.
- The favorites screen displays "{count} favorites."
- When there are 0 favorites, display "There are no favorites yet."

## Data Model

- Weather: city (string), condition (string), temperature (integer), humidity (integer).
- Favorite: city (string).

## Validation and Errors

- If the city name is empty, display "Please enter a city name."
- For a nonexistent city, display "Weather information not found."
- When adding to favorites succeeds, display "Added to favorites."; when removing, display "Removed from favorites."

## Acceptance Criteria

- A city whose weather has been displayed can be added to favorites.
- Favorites can be removed.
- The favorite count is displayed correctly.
- A nonexistent city displays an error.
