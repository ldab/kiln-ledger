# Changelog

## 0.8.0

- Delete a firing and its photo from its edit screen, with confirmation.
- Remove saved kilns and schedules from Manage without changing previous firings.

## 0.7.1

- Refine the history layout and light/dark styling. Keep cone photos uncropped, group view controls, and make the metadata easier to scan.
- Add Orton cone 05½ and order the filter by cone number rather than text.

## 0.7.0

- Apply history filters as soon as a kiln or cone is selected.
- Select cone numbers from a dropdown. Previously recorded custom labels remain available on those firings.
- Add a small Manage page for renaming kilns and editing saved schedules without rewriting past schedules.

## 0.6.0

- Record an optional cone on new or existing firings, and combine the kiln and cone filters in history.
- Skip Home Assistant’s panel fade on iOS to work around blank panels on load.
- Remove the temporary plain-history test.

## 0.5.2

- Add a temporary, optional plain history test to isolate the iPhone blank screen. The normal history stays unchanged.

## 0.5.1

- Use browser light and dark mode without reading Home Assistant’s parent page, to isolate an iPhone blank-panel issue.

## 0.5.0

- Edit past firings from any history view.
- Save a firing without a cone photo and add it later. Editing other fields keeps the existing photo.

## 0.4.0

- Add List, Cards, and Grid history views.
- Record optional energy usage in kWh. Existing records stay intact and leave energy blank.
- Log the app version and SQLite readiness at startup, without logging firing records.

## 0.3.2

- Move Add kiln and Add schedule to the bottom of their dropdowns. New choices are saved without resetting the firing form.
- Preview cone photos with a Close button that returns to the same place in history.

## 0.3.1

- Add a witness-cone icon and wordmark for the Home Assistant app store.
- Add a browser icon and document installation from the public repository.
- No changes to the database or existing firing records.

## 0.3.0

- Show firing history first, with compact List and larger Photos views.
- Move the firing form behind a Log firing button.

## 0.2.0

- Follow Home Assistant’s theme.
- Add saved kilns and optional schedules, and compress photos before upload when supported.

## 0.1.0

- Log cone photos, dates, kilns, schedules and notes in a local SQLite database.
