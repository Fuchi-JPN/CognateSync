# Weather Information App (Standard Level) Specification

> English translation of the Japanese original: [weather-lv2.md](weather-lv2.md).

## Scope

A web application that manages weather searches and search history. It does not communicate with external APIs.

## Screens and Navigation

- Search screen (/): Displays the city name input form.
- Result screen (/weather/{city}): Displays the weather for the searched city.
- History screen (/history): Displays the search history list and delete buttons.

## Functional Requirements

- The app holds fixed weather data for multiple cities.
- Searching navigates to the result screen and records the search in the history.
- The history is displayed newest first.
- History entries can be deleted one at a time.

## Data Model

- Weather: city (string), condition (string), temperature (integer), humidity (integer).
- History: id (integer), city (string), searched_at (datetime).

## Validation and Errors

- If the city name is empty, display "Please enter a city name."
- If the city name exceeds 30 characters, display "The city name must be 30 characters or fewer."
- For a nonexistent city, display "Weather information not found."
- When there are 0 history entries, display "There is no search history."
- When a history entry is deleted, display "Search history deleted."

## Acceptance Criteria

- Searching for a city displays the weather on the result screen.
- The search is recorded in the history and displayed on the history screen.
- History entries can be deleted.
- Invalid input displays an error.
