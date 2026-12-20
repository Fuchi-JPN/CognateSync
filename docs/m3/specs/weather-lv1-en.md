# Weather Information App (Basic Level) Specification

> English translation of the Japanese original: [weather-lv1.md](weather-lv1.md).

## Scope

A web application that displays weather for a city selected from fixed weather data. It does not communicate with external APIs.

## Screens and Navigation

- Weather display screen (/): Displays the city input form and weather information.

## Functional Requirements

- The app holds fixed data consisting of city name, weather condition, and temperature.
- Entering a city name and pressing the display button shows the corresponding weather information.
- If the city does not exist in the data, a guidance message is displayed.

## Data Model

- Weather: city (string), condition (string), temperature (integer).
- As fixed data, it holds Tokyo (clear, 22°C), Osaka (cloudy, 24°C), and Sapporo (rain, 15°C).

## Validation and Errors

- If the city name is empty, display "Please enter a city name."
- For a nonexistent city, display "No weather information is available for the specified city."
- When display succeeds, display "Weather information displayed."

## Acceptance Criteria

- Entering Tokyo displays clear and 22°C.
- A nonexistent city displays an error message.
- Empty input displays an error message.
