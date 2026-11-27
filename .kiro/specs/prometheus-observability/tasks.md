# Implementation Plan: Prometheus Observability

## Overview

This plan implements Prometheus metrics collection for the FastAPI application through ASGI middleware instrumentation. The implementation provides automatic request rate, error rate, and latency metrics for all API endpoints while maintaining clean architecture by isolating observability concerns in the infrastructure layer.

## Tasks

- [ ] 1. Set up project structure and dependencies
  - Create the `src/infrastructure/metrics/` directory structure
  - Add `prometheus-client==0.21.1` to `requirements.txt`
  - Create empty `__init__.py` files for the metrics module
  - _Requirements: 1.1, 1.2, 7.1_

- [ ] 2. Implement MetricsCollector component
  - [ ] 2.1 Create `src/infrastructure/metrics/prometheus_metrics.py` with MetricsCollector class
    - Define the three metric objects: `http_requests_total` (Counter), `http_request_duration_seconds` (Histogram), and `http_errors_total` (Counter)
    - Configure histogram buckets: `[0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0]`
    - Set correct metric names and label names according to specification
    - _Requirements: 1.3, 2.2, 2.3, 2.4, 2.5, 3.2, 3.3, 3.4, 4.2, 4.3, 4.4, 4.5, 4.6_

  - [ ] 2.2 Implement `record_request()` method
    - Accept parameters: method (str), endpoint (str), status_code (int), duration (float)
    - Increment `http_requests_total` counter with appropriate labels
    - Observe duration in `http_request_duration_seconds` histogram
    - Conditionally increment `http_errors_total` for status >= 400
    - _Requirements: 2.1, 3.1, 4.1, 10.1, 10.2_

  - [ ] 2.3 Implement `classify_error_type()` method
    - Return "client_error" for status codes 400-499
    - Return "server_error" for status codes >= 500
    - _Requirements: 4.6_

  - [ ] 2.4 Implement `generate_metrics()` method
    - Use `prometheus_client.generate_latest()` to produce metrics in exposition format
    - Return metrics bytes and content type `CONTENT_TYPE_LATEST`
    - _Requirements: 5.2, 5.3, 5.4_

  - [ ]* 2.5 Write unit tests for MetricsCollector
    - Test metric names and label configurations
    - Test `record_request()` increments counters correctly
    - Test `classify_error_type()` returns correct error types
    - Test `generate_metrics()` returns valid Prometheus format
    - _Requirements: 1.3, 2.2, 3.2, 4.2_

- [ ] 3. Implement MetricsMiddleware component
  - [ ] 3.1 Create `src/infrastructure/metrics/metrics_middleware.py` with MetricsMiddleware class
    - Extend `starlette.middleware.base.BaseHTTPMiddleware`
    - Accept `MetricsCollector` instance in constructor
    - Configure excluded paths: `{"/metrics"}`
    - _Requirements: 6.1, 6.4_

  - [ ] 3.2 Implement `dispatch()` method for ASGI middleware
    - Start timer before calling next middleware/handler
    - Extract route template from `request.scope["route"].path`
    - Call next middleware/handler with error handling
    - Calculate duration after response received
    - Call `collector.record_request()` with extracted metrics
    - Return response unchanged
    - _Requirements: 6.2, 6.3, 6.5, 10.3_

  - [ ] 3.3 Implement `extract_route_template()` method
    - Extract route template from FastAPI route matching in `request.scope`
    - Return template path like `/employee/{employee_id}` for parameterized routes
    - Fall back to actual path if route not matched (404 cases)
    - _Requirements: 9.1, 9.2, 9.3, 9.4_

  - [ ] 3.4 Implement `should_record_metrics()` method
    - Return False for `/metrics` endpoint to avoid self-instrumentation
    - Return True for all other paths
    - _Requirements: 6.4_

  - [ ]* 3.5 Write unit tests for MetricsMiddleware
    - Test route template extraction for parameterized routes
    - Test that `/metrics` path is excluded from recording
    - Test duration measurement accuracy
    - Test middleware calls next handler correctly
    - _Requirements: 6.2, 6.3, 6.4, 9.3_

- [ ] 4. Implement metrics endpoint
  - [ ] 4.1 Create `src/infrastructure/routes/metrics.py` with `/metrics` endpoint
    - Define `build_metrics_router()` function accepting MetricsCollector
    - Create APIRouter with tag "observability"
    - Define GET `/metrics` endpoint that calls `collector.generate_metrics()`
    - Return Response with correct content type and metrics body
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

  - [ ]* 4.2 Write unit tests for metrics endpoint
    - Test GET `/metrics` returns 200 status code
    - Test response has correct content type `text/plain; version=0.0.4; charset=utf-8`
    - Test response body contains Prometheus exposition format
    - Test endpoint is accessible without authentication
    - _Requirements: 5.1, 5.3, 5.5_

- [ ] 5. Checkpoint - Ensure core components pass unit tests
  - Run all unit tests for MetricsCollector, MetricsMiddleware, and metrics endpoint
  - Verify all tests pass before proceeding to integration
  - Ask the user if questions arise

- [ ] 6. Integrate metrics into application
  - [ ] 6.1 Update `src/main.py` to integrate metrics collection
    - Load `METRICS_ENABLED` environment variable (default "true")
    - Conditionally instantiate MetricsCollector when enabled
    - Register MetricsMiddleware with FastAPI app when enabled
    - Include metrics router when enabled
    - Ensure middleware is registered LAST (executes first)
    - _Requirements: 7.4, 8.1, 8.2, 8.3, 11.1, 11.2, 11.3_

  - [ ] 6.2 Update `.env.sample` with METRICS_ENABLED configuration
    - Add documentation comment explaining the variable
    - Set default value to "true"
    - Include example usage
    - _Requirements: 8.4_

  - [ ] 6.3 Update `.env` file (if exists) with METRICS_ENABLED
    - Add `METRICS_ENABLED=true` to local `.env` file
    - _Requirements: 8.1_

  - [ ]* 6.4 Write integration tests for application startup
    - Test application starts successfully with METRICS_ENABLED=true
    - Test application starts successfully with METRICS_ENABLED=false
    - Test middleware is registered when enabled
    - Test `/metrics` endpoint exists when enabled
    - Test `/metrics` endpoint does not exist when disabled
    - _Requirements: 8.2, 8.3, 11.1, 11.3, 11.4_

- [ ] 7. Property-based tests for correctness properties
  - [ ]* 7.1 Write property test for Request Recording Universality (Property 1)
    - **Property 1: Request Recording Universality**
    - **Validates: Requirements 2.1, 2.6, 6.5**
    - Use Hypothesis to generate random HTTP requests (method, endpoint, status code)
    - Verify each request recorded exactly once in `http_requests_total`
    - Verify labels match request attributes (uppercase method, route template, status code)
    - Minimum 100 test iterations

  - [ ]* 7.2 Write property test for Metric Counter Accuracy (Property 2)
    - **Property 2: Metric Counter Accuracy**
    - **Validates: Requirements 10.1, 10.2**
    - Generate random sequence of N requests
    - Verify `http_requests_total` increases by exactly N
    - For error responses (status >= 400), verify `http_errors_total` increases correctly
    - Minimum 100 test iterations

  - [ ]* 7.3 Write property test for Duration Recording Accuracy (Property 3)
    - **Property 3: Duration Recording Accuracy**
    - **Validates: Requirements 3.1, 10.3**
    - Generate requests with configurable processing delays
    - Verify recorded duration is positive and within reasonable bounds (< 60 seconds)
    - Verify duration approximately matches actual processing time (within tolerance)
    - Minimum 100 test iterations

  - [ ]* 7.4 Write property test for Path Template Normalization (Property 4)
    - **Property 4: Path Template Normalization**
    - **Validates: Requirements 9.1, 9.2, 9.3, 9.4**
    - Generate multiple requests to same parameterized route with different parameter values
    - Verify all recorded with identical endpoint label (route template)
    - Test with `/employee/{employee_id}` and varied IDs
    - Minimum 100 test iterations

  - [ ]* 7.5 Write property test for Concurrent Request Safety (Property 5)
    - **Property 5: Concurrent Request Safety**
    - **Validates: Requirements 10.4**
    - Generate N concurrent requests using asyncio.gather
    - Verify counter increases by exactly N without race conditions
    - Test with varying concurrency levels (5-50 concurrent requests)
    - Minimum 100 test iterations

  - [ ]* 7.6 Write property test for Error Classification Correctness (Property 6)
    - **Property 6: Error Classification Correctness**
    - **Validates: Requirements 4.1, 4.6**
    - Generate requests with error status codes (400-599)
    - Verify `http_errors_total` increments exactly once per error
    - Verify error_type="client_error" for 4xx, "server_error" for 5xx
    - Minimum 100 test iterations

  - [ ]* 7.7 Write property test for Label Format Consistency (Property 7)
    - **Property 7: Label Format Consistency**
    - **Validates: Requirements 12.1, 12.2, 12.3**
    - Generate requests with varied methods (mixed case), endpoints, status codes
    - Verify method label is always uppercase
    - Verify endpoint label starts with "/"
    - Verify status_code label is numeric string
    - Verify error_type (when present) is "client_error" or "server_error"
    - Minimum 100 test iterations

- [ ] 8. Final integration and verification
  - [ ] 8.1 Run complete test suite
    - Execute all unit tests and property-based tests
    - Verify test coverage for infrastructure/metrics module
    - Ensure all tests pass
    - _Requirements: All_

  - [ ] 8.2 Manual verification with test application
    - Start the application with METRICS_ENABLED=true
    - Send test requests to various endpoints
    - Access `/metrics` endpoint and verify Prometheus format
    - Verify metrics reflect actual requests
    - Test with concurrent requests
    - _Requirements: 5.1, 5.2, 10.4_

  - [ ] 8.3 Verify infrastructure layer isolation
    - Scan `src/domain/` for any prometheus_client imports (should be none)
    - Scan `src/application/` for any prometheus_client imports (should be none)
    - Verify all metrics code is in `src/infrastructure/`
    - _Requirements: 7.1, 7.2, 7.3_

- [ ] 9. Final checkpoint - Complete testing verification
  - Ensure all tests pass, ask the user if questions arise

## Notes

- Tasks marked with `*` are optional testing tasks and can be skipped for faster MVP delivery
- Property-based tests (7.1-7.7) validate universal correctness properties using Hypothesis
- Unit tests verify specific configuration and example scenarios
- Core implementation tasks (1-4, 6) must be completed in order
- Testing tasks can be executed in parallel with implementation
- The middleware must be registered LAST in main.py to ensure it executes first
- Route template extraction relies on FastAPI's route matching storing template in `request.scope["route"].path`
- All metrics are thread-safe by default through prometheus_client's atomic operations

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1", "3.1", "4.1"] },
    { "id": 2, "tasks": ["2.2", "2.3", "2.4", "3.2", "3.3", "3.4"] },
    { "id": 3, "tasks": ["2.5", "3.5", "4.2"] },
    { "id": 4, "tasks": ["6.1", "6.2", "6.3"] },
    { "id": 5, "tasks": ["6.4", "7.1", "7.2", "7.3", "7.4", "7.5", "7.6", "7.7"] },
    { "id": 6, "tasks": ["8.1", "8.2", "8.3"] }
  ]
}
```
