# Requirements Document

## Introduction

This feature adds the associated Manager to subsidiary retrieval. Both the subsidiary list and the single-subsidiary get return a `manager` property for each subsidiary. The manager is a summary containing id, name and email. When a subsidiary has no manager, the `manager` property is null.

Subsidiaries and managers are fetched with two separate queries. The subsidiary repository query does not join managers. A separate manager query port, injected into the use cases, supplies the managers, and the application layer combines both results.

## Glossary

- **Subsidiary_API**: The FastAPI service exposing subsidiary endpoints.
- **Subsidiary**: A branch record managed by the Subsidiary_API.
- **Subsidiary_Repository**: The existing repository that fetches Subsidiary records without any manager data.
- **Manager_Query_Port**: A domain port, separate from the Subsidiary_Repository, that fetches Manager_Summary records for a set of subsidiaries.
- **Manager_Query_Adapter**: The Postgres implementation of the Manager_Query_Port.
- **Manager_Summary**: A value object with three fields: id, name and email.
- **Manager**: An employee who is active (not terminated) and holds the role Manager in a given subsidiary.
- **List_Subsidiaries_Use_Case**: The application use case that returns the list of subsidiaries.
- **Get_Subsidiary_Use_Case**: The application use case that returns a single subsidiary by id.
- **Subsidiary_Controller**: The HTTP controller that serializes subsidiary responses.
- **API_Documentation**: The file docs/API.v1.md.

## Requirements

### Requirement 1: Manager in subsidiary responses

**User Story:** As a client application developer, I want each subsidiary to include its manager, so that I can display who runs each subsidiary without making extra requests.

#### Acceptance Criteria

1. THE Subsidiary model SHALL include a `manager` property of type Manager_Summary or null.
2. THE Manager_Summary SHALL contain the fields id, name and email.
3. WHEN the List_Subsidiaries_Use_Case returns subsidiaries, THE List_Subsidiaries_Use_Case SHALL populate the `manager` property of each subsidiary.
4. WHEN the Get_Subsidiary_Use_Case returns a subsidiary, THE Get_Subsidiary_Use_Case SHALL populate the `manager` property of that subsidiary.
5. WHEN a subsidiary has no Manager, THE Subsidiary_API SHALL return null for the `manager` property of that subsidiary.
### Requirement 2: Separate manager query

**User Story:** As a maintainer, I want managers fetched through a separate query and port, so that the subsidiary repository stays simple and the clean architecture boundaries are preserved.

#### Acceptance Criteria

1. THE Manager_Query_Port SHALL be defined in the domain ports layer as an abstract interface separate from the Subsidiary_Repository.
2. THE Manager_Query_Adapter SHALL implement the Manager_Query_Port using Postgres.
3. THE Subsidiary_Repository SHALL fetch subsidiaries without joining employee or manager data.
4. WHEN the List_Subsidiaries_Use_Case runs, THE List_Subsidiaries_Use_Case SHALL fetch subsidiaries with one Subsidiary_Repository query and managers with one Manager_Query_Port query for all returned subsidiaries.
5. WHEN the Get_Subsidiary_Use_Case runs, THE Get_Subsidiary_Use_Case SHALL fetch the subsidiary with one Subsidiary_Repository query and the manager with one Manager_Query_Port query.
6. THE List_Subsidiaries_Use_Case and THE Get_Subsidiary_Use_Case SHALL receive the Manager_Query_Port through constructor injection.
7. THE List_Subsidiaries_Use_Case and THE Get_Subsidiary_Use_Case SHALL combine subsidiaries and managers in the application layer.
### Requirement 3: Manager selection rule

**User Story:** As a product owner, I want a clear rule for who counts as the manager, so that the result is deterministic.

#### Acceptance Criteria

1. THE Manager_Query_Adapter SHALL consider only employees that have the role Manager and are not terminated.
2. THE Manager_Query_Adapter SHALL associate an employee with a subsidiary through the employee's subsidiary assignment.
3. IF several employees qualify as Manager for the same subsidiary, THEN THE Manager_Query_Adapter SHALL select the employee with the lowest id.
4. IF no employee qualifies as Manager for a subsidiary, THEN THE Manager_Query_Adapter SHALL return no Manager_Summary for that subsidiary.
### Requirement 4: HTTP contract and documentation

**User Story:** As a client application developer, I want the HTTP response and documentation to show the manager field, so that I can integrate against a documented contract.

#### Acceptance Criteria

1. WHEN the Subsidiary_Controller serializes a subsidiary with a Manager, THE Subsidiary_Controller SHALL output `manager` as an object with the fields `id`, `name` and `email`.
2. WHEN the Subsidiary_Controller serializes a subsidiary without a Manager, THE Subsidiary_Controller SHALL output `manager` as null.
3. THE Subsidiary_Controller SHALL include the `manager` property in both the list response and the single-subsidiary response.
4. THE API_Documentation SHALL describe the `manager` property, its fields and the null case for the subsidiary list and get endpoints.
### Requirement 5: Preserved behavior

**User Story:** As a maintainer, I want existing behavior preserved, so that the change does not break current clients or tests.

#### Acceptance Criteria

1. THE Subsidiary_API SHALL keep all existing subsidiary response fields unchanged.
2. WHEN the Subsidiary_Repository returns no subsidiaries, THE List_Subsidiaries_Use_Case SHALL return an empty list.
3. IF the Get_Subsidiary_Use_Case finds no subsidiary for the requested id, THEN THE Get_Subsidiary_Use_Case SHALL raise the same not-found error as before and SHALL NOT query the Manager_Query_Port.
4. THE Subsidiary_API SHALL wire the Manager_Query_Adapter into the use cases in the application composition root.
