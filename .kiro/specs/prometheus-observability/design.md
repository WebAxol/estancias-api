# Design Document: Prometheus Observability

## Overview

This design implements Prometheus metrics collection for the FastAPI application through ASGI middleware instrumentation. The implementation provides request rate, error rate, and latency metrics for all API endpoints while maintaining clean architecture principles by isolating all observability concerns in the infrastructure layer.

### Design Goals

1. **Automatic instrumentation** - All HTTP endpoints instrumented without per-route changes
2. **Low overhead** - Minimal performance impact through efficient metric collection
3. **Standard compliance** - Use official Prometheus client library and exposition format
4. **Clean architecture** - Complete isolation in infrastructure layer
5. **Cardinality control** - Use route templates instead of actual paths to prevent metric explosion
6. **Configurability** - Runtime control through environment variables

### Key Design Decisions

**Decision 1: ASGI Middleware Pattern**  
*Rationale:* FastAPI is built on Starlette's ASGI framework. ASGI middleware can intercept requests before they reach route handlers and responses after handlers complete, providing comprehensive visibility into request lifecycle without modifying individual routes. This approach ensures automatic instrumentation of all endpoints including future additions.

**Decision 2: Official prometheus_client Library**  
*Rationale:* The [prometheus_client](https://github.com/prometheus/client_python) library is the official Python client maintained by the Prometheus project. It handles thread safety, metric exposition format, and provides the standard Counter and Histogram types required by the requirements. Using the official library ensures compatibility with Prometheus servers and follows community best practices.

**Decision 3: Route Template Extraction via FastAPI**  
*Rationale:* Using actual request paths (e.g., `/employee/123`, `/employee/456`) as metric labels would create unbounded cardinality as each unique ID generates new time series. FastAPI's request matching exposes the route template (e.g., `/employee/{employee_id}`), allowing metrics to be grouped by logical endpoint rather than specific requests. This keeps cardinality bounded and metrics meaningful.

**Decision 4: Histogram Buckets for API Latency**  
*Rationale:* Based on Prometheus [histogram guidance](https://prometheus.io/docs/practices/histograms/), API latency buckets should cover the expected range from fast requests (5ms) through acceptable latency (1s) to degraded performance (10s). The chosen buckets `[0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0]` enable calculation of percentiles (p50, p95, p99) through `histogram_quantile` queries while maintaining reasonable series count.

## Architecture

### Component Diagram

```mermaid
graph TB
    subgraph "External"
        PROM[Prometheus Server]
    end
    
    subgraph "Infrastructure Layer"
        MW[MetricsMiddleware]
        MC[MetricsCollector]
        ME[MetricsEndpoint]
        ENV[EnvironmentConfig]
    end
    
    subgraph "FastAPI"
        APP[FastAPI Application]
        ROUTES[Route Handlers]
    end
    
    PROM -->|GET /metrics| ME
    ME -->|generate_latest| MC
    APP -->|intercept request| MW
    MW -->|extract route| APP
    MW -->|record metrics| MC
    MW -->|call next| ROUTES
    ROUTES -->|response| MW
    ENV -->|METRICS_ENABLED| APP
    
    style MW fill:#e1f5ff
    style MC fill:#e1f5ff
    style ME fill:#e1f5ff
    style ENV fill:#fff4e1
```

### Request Flow Diagram

```mermaid
sequenceDiagram
    participant Client
    participant Middleware as MetricsMiddleware
    participant Collector as MetricsCollector
    participant Route as Route Handler
    participant Response
    
    Client->>Middleware: HTTP Request
    activate Middleware
    
    Note over Middleware: Start timer
    Note over Middleware: Extract method, route template
    
    Middleware->>Route: Forward request
    activate Route
    
    Route->>Route: Process request
    Route-->>Middleware: HTTP Response
    deactivate Route
    
    Note over Middleware: Stop timer
    Note over Middleware: Calculate duration
    
    Middleware->>Collector: Record metrics
    activate Collector
    Note over Collector: http_requests_total.inc()
    Note over Collector: http_request_duration_seconds.observe()
    
    alt Status >= 400
        Note over Collector: http_errors_total.inc()
    end
    deactivate Collector
    
    Middleware-->>Client: HTTP Response
    deactivate Middleware
```

### Metrics Scraping Flow

```mermaid
sequenceDiagram
    participant Prometheus as Prometheus Server
    participant Endpoint as /metrics Endpoint
    participant Registry as Prometheus Registry
    
    loop Every scrape_interval
        Prometheus->>Endpoint: GET /metrics
        activate Endpoint
        
        Endpoint->>Registry: generate_latest()
        activate Registry
        
        Note over Registry: Collect all metrics
        Note over Registry: Format as Prometheus text
        
        Registry-->>Endpoint: Formatted metrics
        deactivate Registry
        
        Endpoint-->>Prometheus: 200 OK (text/plain)
        deactivate Endpoint
    end
```

## Components and Interfaces

### Module Structure

```
src/infrastructure/metrics/
├── __init__.py
├── prometheus_metrics.py    # Metric definitions and collection logic
└── metrics_middleware.py    # ASGI middleware implementation

src/infrastructure/routes/
└── metrics.py               # /metrics endpoint definition
```

### MetricsCollector (prometheus_metrics.py)

**Responsibility:** Define and manage Prometheus metric objects, provide recording interface.

```python
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

class MetricsCollector:
    """Collects HTTP metrics using prometheus_client."""
    
    def __init__(self):
        # Counter: http_requests_total
        self.requests_total = Counter(
            name='http_requests_total',
            documentation='Total count of HTTP requests by method, endpoint and status',
            labelnames=['method', 'endpoint', 'status_code']
        )
        
        # Histogram: http_request_duration_seconds
        self.request_duration = Histogram(
            name='http_request_duration_seconds',
            documentation='HTTP request duration in seconds',
            labelnames=['method', 'endpoint', 'status_code'],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 
                    0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0)
        )
        
        # Counter: http_errors_total
        self.errors_total = Counter(
            name='http_errors_total',
            documentation='Total count of HTTP errors by method, endpoint, status and type',
            labelnames=['method', 'endpoint', 'status_code', 'error_type']
        )
    
    def record_request(
        self, 
        method: str, 
        endpoint: str, 
        status_code: int, 
        duration: float
    ) -> None:
        """Record a completed HTTP request with its metrics."""
        pass
    
    def classify_error_type(self, status_code: int) -> str:
        """Classify error status codes into error types."""
        pass
    
    def generate_metrics(self) -> tuple[bytes, str]:
        """Generate Prometheus exposition format metrics."""
        pass
```

**Interface Contract:**

- `record_request(method, endpoint, status_code, duration)` - Records all metrics for a completed request
- `classify_error_type(status_code)` - Maps status codes to error types ("client_error" for 4xx, "server_error" for 5xx)
- `generate_metrics()` - Returns metrics in Prometheus format and content type

**Thread Safety:** prometheus_client Counter and Histogram are thread-safe by default using atomic operations.

### MetricsMiddleware (metrics_middleware.py)

**Responsibility:** Intercept HTTP requests/responses, extract route information, measure duration, delegate recording to MetricsCollector.

```python
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
import time

class MetricsMiddleware(BaseHTTPMiddleware):
    """ASGI middleware that records Prometheus metrics for HTTP requests."""
    
    def __init__(self, app, collector: MetricsCollector):
        super().__init__(app)
        self.collector = collector
        self.exclude_paths = {"/metrics"}
    
    async def dispatch(self, request: Request, call_next) -> Response:
        """Intercept request, measure duration, record metrics."""
        pass
    
    def extract_route_template(self, request: Request) -> str:
        """Extract route template from request (e.g., /employee/{employee_id})."""
        pass
    
    def should_record_metrics(self, path: str) -> bool:
        """Determine if metrics should be recorded for this path."""
        pass
```

**Interface Contract:**

- `dispatch(request, call_next)` - ASGI middleware entry point, measures and records metrics
- `extract_route_template(request)` - Extracts parameterized route template from FastAPI
- `should_record_metrics(path)` - Returns False for `/metrics` to avoid self-instrumentation

**Route Template Extraction:**  
FastAPI stores matched route information in `request.scope["route"]` after routing. The route object has a `path` attribute containing the template (e.g., `/employee/{employee_id}`). For requests that don't match any route (404s), use the actual path as fallback.

### MetricsEndpoint (routes/metrics.py)

**Responsibility:** Expose `/metrics` HTTP endpoint for Prometheus scraping.

```python
from fastapi import APIRouter, Response

def build_metrics_router(collector: MetricsCollector) -> APIRouter:
    """Build the /metrics endpoint router."""
    router = APIRouter(tags=["observability"])
    
    @router.get("/metrics")
    def metrics_endpoint():
        """Prometheus metrics endpoint in exposition format."""
        pass
    
    return router
```

**Interface Contract:**

- Returns HTTP 200 with Content-Type: `text/plain; version=0.0.4; charset=utf-8`
- Body contains Prometheus exposition format text
- No authentication required (Prometheus server needs access)

## Data Models

### Metric Definitions

**Counter: http_requests_total**
```
# HELP http_requests_total Total count of HTTP requests by method, endpoint and status
# TYPE http_requests_total counter
http_requests_total{method="GET",endpoint="/employee",status_code="200"} 1523
http_requests_total{method="POST",endpoint="/session",status_code="200"} 342
http_requests_total{method="GET",endpoint="/employee/{employee_id}",status_code="404"} 15
```

Labels:
- `method`: HTTP method (GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD)
- `endpoint`: Route template path
- `status_code`: HTTP status code as string

**Histogram: http_request_duration_seconds**
```
# HELP http_request_duration_seconds HTTP request duration in seconds
# TYPE http_request_duration_seconds histogram
http_request_duration_seconds_bucket{method="GET",endpoint="/employee",status_code="200",le="0.005"} 234
http_request_duration_seconds_bucket{method="GET",endpoint="/employee",status_code="200",le="0.01"} 456
...
http_request_duration_seconds_bucket{method="GET",endpoint="/employee",status_code="200",le="+Inf"} 1523
http_request_duration_seconds_sum{method="GET",endpoint="/employee",status_code="200"} 123.45
http_request_duration_seconds_count{method="GET",endpoint="/employee",status_code="200"} 1523
```

Labels: Same as `http_requests_total`  
Buckets: `[0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0, +Inf]`

**Counter: http_errors_total**
```
# HELP http_errors_total Total count of HTTP errors by method, endpoint, status and type
# TYPE http_errors_total counter
http_errors_total{method="POST",endpoint="/session",status_code="401",error_type="client_error"} 23
http_errors_total{method="GET",endpoint="/employee/{employee_id}",status_code="404",error_type="client_error"} 15
http_errors_total{method="POST",endpoint="/employee",status_code="500",error_type="server_error"} 2
```

Labels: Same as `http_requests_total` plus:
- `error_type`: "client_error" (4xx) or "server_error" (5xx)

### Label Value Rules

| Label | Format | Example Values | Notes |
|-------|--------|----------------|-------|
| method | Uppercase | GET, POST, PUT, PATCH, DELETE | From `request.method.upper()` |
| endpoint | Route template | /employee/{employee_id} | From FastAPI route matching |
| status_code | String number | "200", "404", "500" | From `str(response.status_code)` |
| error_type | Lowercase | client_error, server_error | Only for status >= 400 |

**Unknown Value Handling:**  
If route template cannot be determined (should not occur in normal operation), use the literal path. If status code is unavailable (middleware error), use "unknown".

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Acceptance Criteria Testing Prework

1.1. THE API SHALL use the prometheus_client library for metrics collection
  Thoughts: This is a dependency requirement. We verify it exists in requirements.txt and is imported correctly. This is an example-based test, not a property.
  Classification: EXAMPLE
  Test Strategy: Check that prometheus_client is in requirements.txt and can be imported

1.2. THE API SHALL expose prometheus_client version in requirements.txt
  Thoughts: This is verifying a specific file contains a specific entry. Single verification, not varying inputs.
  Classification: EXAMPLE
  Test Strategy: Parse requirements.txt and verify prometheus-client entry exists

1.3. THE Metrics_Collector SHALL use Counter and Histogram metric types from prometheus_client
  Thoughts: This is verifying the types of metric objects. Single verification of object types.
  Classification: EXAMPLE
  Test Strategy: Check that metric attributes are instances of Counter and Histogram

2.1. WHEN an HTTP request is received, THE Metrics_Collector SHALL increment a request counter with labels for method, path, and status code
  Thoughts: This should hold for all HTTP requests. For any request with any method/path/status, the counter should increment.
  Classification: PROPERTY
  Test Strategy: Generate random HTTP requests with various methods, paths, and status codes. Verify counter increases for each.

2.2-2.5. [Counter naming and label requirements]
  Thoughts: These are specific assertions about counter configuration. Single verification.
  Classification: EXAMPLE
  Test Strategy: Check counter name and labelnames attributes

2.6. FOR ALL requests to any route, THE Metrics_Collector SHALL record the request with appropriate labels
  Thoughts: Explicitly universal - "for all requests to any route". This is a property.
  Classification: PROPERTY
  Test Strategy: Generate requests to different routes, verify all are recorded with correct labels

3.1. WHEN an HTTP request completes, THE Metrics_Collector SHALL record the request duration in seconds
  Thoughts: This should hold for all requests. For any request, duration should be recorded.
  Classification: PROPERTY
  Test Strategy: Generate random requests, verify histogram observes duration for each

3.2-3.4. [Histogram naming, labels, and bucket requirements]
  Thoughts: These are specific assertions about histogram configuration.
  Classification: EXAMPLE
  Test Strategy: Check histogram attributes

4.1-4.6. [Error counter requirements]
  Thoughts: 4.1 is universal (when any error response is returned). Others are configuration checks.
  Classification: 4.1 is PROPERTY, others are EXAMPLE
  Test Strategy: Generate requests with error status codes, verify error counter increments

5.1-5.5. [Metrics endpoint requirements]
  Thoughts: These test the /metrics endpoint behavior. Single endpoint, specific behavior.
  Classification: EXAMPLE
  Test Strategy: Make GET request to /metrics, verify response format and content

6.1-6.5. [Middleware integration requirements]
  Thoughts: These test that middleware is properly registered and executes for all routes. Universal behavior.
  Classification: 6.4 and 6.5 are PROPERTY (all routes behavior), others are EXAMPLE
  Test Strategy: Verify middleware executes for randomly generated routes

7.1-7.4. [Infrastructure layer isolation]
  Thoughts: These test code organization and imports. Static analysis, not runtime properties.
  Classification: EXAMPLE
  Test Strategy: Scan imports in domain and application layers

8.1-8.4. [Environment configuration]
  Thoughts: Testing configuration loading and conditional behavior. Specific scenarios.
  Classification: EXAMPLE
  Test Strategy: Set environment variables and verify middleware registration

9.1-9.4. [Path template normalization]
  Thoughts: This is crucial - for any parameterized route, template should be used not actual values. Universal behavior.
  Classification: PROPERTY
  Test Strategy: Generate requests with different parameter values to same route template, verify all recorded with same endpoint label

10.1-10.4. [Metrics accuracy]
  Thoughts: Universal correctness - counters should increment exactly once per request, duration should be accurate, concurrent requests handled correctly.
  Classification: PROPERTY
  Test Strategy: Send requests and verify exact counter values, verify duration is reasonable, test concurrent requests

11.1-11.4. [Application startup]
  Thoughts: Testing initialization behavior at startup. Single execution scenario.
  Classification: SMOKE
  Test Strategy: Start application and verify metrics are initialized

12.1-12.4. [Label consistency]
  Thoughts: For any recorded metric, labels should follow consistent format rules. Universal property.
  Classification: PROPERTY
  Test Strategy: Generate various requests, verify all labels match format specifications

### Reflection on Properties and Consolidation

After reviewing all identified properties, I've found several areas of consolidation:

**Consolidation 1:** Properties 2.1 and 2.6 both verify that requests are recorded with appropriate labels. Property 2.6 is more comprehensive and subsumes 2.1.

**Consolidation 2:** Properties 3.1 (duration recording) and 10.3 (duration accuracy) can be combined into a single property that verifies duration is both recorded and accurate.

**Consolidation 3:** Properties 10.1 (counter increments exactly once) and 10.2 (error counter increments for errors) can be combined into a property about request counting accuracy.

**Consolidation 4:** Properties 6.4, 6.5, 9.1-9.4, and 12.1-12.4 all relate to correct metric recording for all routes. These can be consolidated into properties about universal metric recording correctness.

### Property 1: Request Recording Universality

*For any* HTTP request to any route with any method and status code, the system SHALL record exactly one entry in http_requests_total with labels matching the request method (uppercase), route template, and status code.

**Validates: Requirements 2.1, 2.6, 6.5**

### Property 2: Metric Counter Accuracy

*For any* sequence of N HTTP requests, the http_requests_total counter SHALL increase by exactly N, and for any subset of those requests that result in error responses (status >= 400), the http_errors_total counter SHALL increase by exactly the size of that subset.

**Validates: Requirements 10.1, 10.2**

### Property 3: Duration Recording Accuracy

*For any* HTTP request, the duration recorded in http_request_duration_seconds SHALL be a positive floating-point value within reasonable bounds (>= 0 and < 60 seconds for typical API requests), and the recorded duration SHALL reflect the actual time from request receipt to response completion within measurement precision tolerance.

**Validates: Requirements 3.1, 10.3**

### Property 4: Path Template Normalization

*For any* parameterized route template and any two requests to that route with different parameter values, both requests SHALL be recorded with the identical endpoint label equal to the route template, not the actual paths.

**Validates: Requirements 9.1, 9.2, 9.3, 9.4**

### Property 5: Concurrent Request Safety

*For any* set of concurrent HTTP requests, the system SHALL record metrics for each request independently such that the final counter values equal the total number of requests without data races or missing increments.

**Validates: Requirements 10.4**

### Property 6: Error Classification Correctness

*For any* HTTP response with status code S where S >= 400, the http_errors_total counter SHALL increment exactly once with error_type label equal to "client_error" if 400 <= S < 500, or "server_error" if S >= 500.

**Validates: Requirements 4.1, 4.6**

### Property 7: Label Format Consistency

*For any* recorded metric, the method label SHALL contain only uppercase HTTP method names, the endpoint label SHALL start with "/" and represent a route template, the status_code label SHALL be a numeric string, and the error_type label (when present) SHALL be either "client_error" or "server_error".

**Validates: Requirements 12.1, 12.2, 12.3**

## Error Handling

### Middleware Error Scenarios

**Scenario 1: Route Template Extraction Failure**
- **Condition:** FastAPI route matching fails or route object missing
- **Handling:** Fall back to actual request path as endpoint label
- **Rationale:** Metric recording should never prevent request processing

**Scenario 2: Metric Recording Exception**
- **Condition:** prometheus_client raises exception during metric recording
- **Handling:** Log error, allow request to proceed without recording metrics
- **Rationale:** Observability failure must not impact application availability

**Scenario 3: Middleware Initialization Failure**
- **Condition:** MetricsCollector initialization fails (e.g., duplicate metric registration)
- **Handling:** Raise exception during application startup, fail fast
- **Rationale:** Misconfiguration should be detected before serving traffic

### Error Response Handling

**4xx Client Errors:**
- Record in http_requests_total with actual status code
- Record in http_errors_total with error_type="client_error"
- Record duration in http_request_duration_seconds
- Example: 404 Not Found, 401 Unauthorized, 400 Bad Request

**5xx Server Errors:**
- Record in http_requests_total with actual status code
- Record in http_errors_total with error_type="server_error"
- Record duration in http_request_duration_seconds
- Example: 500 Internal Server Error, 503 Service Unavailable

**Exception in Route Handler:**
- If exception propagates to middleware, record 500 status code
- If FastAPI error handler converts to specific error, record that status
- Duration reflects time until exception, not full error handling time

### Metrics Endpoint Error Handling

**Prometheus Client Exception:**
- If `generate_latest()` raises exception, return HTTP 500
- Log the exception for debugging
- Include minimal error message in response body

## Testing Strategy

### Dual Testing Approach

This feature will use **both unit tests and property-based tests** to achieve comprehensive coverage:

- **Unit tests**: Verify specific configuration, initialization, example scenarios
- **Property tests**: Verify universal correctness properties across input spaces

### Unit Testing

**Unit tests focus on:**

1. **Configuration Verification**
   - Metric names match specification
   - Label names are correct
   - Histogram buckets are configured correctly
   - prometheus_client library is used

2. **Specific Scenarios**
   - GET request to /employee returns 200 → metrics recorded correctly
   - POST request to /session returns 401 → error metrics recorded
   - Request to /metrics excluded from metric recording
   - METRICS_ENABLED=false disables middleware

3. **Integration Points**
   - Middleware registered in application
   - MetricsCollector initialized at startup
   - /metrics endpoint accessible

4. **Error Conditions**
   - Route template extraction fallback
   - Middleware exception handling
   - Invalid metric recording attempt

**Example Unit Tests:**

```python
def test_metrics_collector_has_correct_metric_names():
    collector = MetricsCollector()
    assert collector.requests_total._name == 'http_requests_total'
    assert collector.request_duration._name == 'http_request_duration_seconds'
    assert collector.errors_total._name == 'http_errors_total'

def test_get_employee_records_metrics(client, metrics_collector):
    response = client.get("/employee")
    assert response.status_code == 200
    # Verify metrics recorded with correct labels
    assert metrics_collector.requests_total._metrics[('GET', '/employee', '200')]._value == 1

def test_metrics_endpoint_excluded_from_recording(client, metrics_collector):
    client.get("/metrics")
    # Verify /metrics not in recorded metrics
    assert ('/metrics' not in [labels[1] for labels in metrics_collector.requests_total._metrics.keys()])
```

### Property-Based Testing

**Property tests use Hypothesis to generate random inputs and verify universal properties.**

The testing strategy uses the `pytest` framework with `hypothesis` for property-based testing (already in requirements.txt). Each property test will:
- Run minimum 100 iterations (Hypothesis default)
- Generate random HTTP requests with varied methods, paths, status codes
- Assert the correctness property holds for all generated inputs

**Property Test Library:** Hypothesis (already in requirements.txt)

**Test Configuration:**
```python
from hypothesis import given, strategies as st, settings

@settings(max_examples=100)  # Minimum iterations
```

**Property Test 1: Request Recording Universality**

*Feature: prometheus-observability, Property 1: For any HTTP request to any route with any method and status code, the system SHALL record exactly one entry in http_requests_total with labels matching the request method (uppercase), route template, and status code.*

```python
@given(
    method=st.sampled_from(['GET', 'POST', 'PUT', 'PATCH', 'DELETE']),
    endpoint=st.sampled_from(['/employee', '/session', '/employee/{employee_id}']),
    status_code=st.integers(min_value=200, max_value=599)
)
@settings(max_examples=100)
def test_property_all_requests_recorded(method, endpoint, status_code):
    """Property: All HTTP requests are recorded in http_requests_total"""
    # Setup: Create app with metrics middleware and mock route
    # Execute: Send HTTP request with generated method, endpoint, status
    # Assert: Verify metric recorded with correct labels
```

**Property Test 2: Metric Counter Accuracy**

*Feature: prometheus-observability, Property 2: For any sequence of N HTTP requests, the http_requests_total counter SHALL increase by exactly N.*

```python
@given(
    request_count=st.integers(min_value=1, max_value=50),
    methods=st.lists(st.sampled_from(['GET', 'POST', 'PUT']), min_size=1)
)
@settings(max_examples=100)
def test_property_counter_accuracy(request_count, methods):
    """Property: Counter increments exactly once per request"""
    # Setup: Record initial counter value
    # Execute: Send request_count requests with random methods
    # Assert: Counter increased by exactly request_count
```

**Property Test 3: Duration Recording Accuracy**

*Feature: prometheus-observability, Property 3: For any HTTP request, the duration recorded SHALL be a positive value reflecting actual request time.*

```python
@given(
    delay_ms=st.integers(min_value=0, max_value=1000)
)
@settings(max_examples=100)
def test_property_duration_accuracy(delay_ms):
    """Property: Recorded duration matches actual request time"""
    # Setup: Create route with configurable delay
    # Execute: Send request with delay_ms processing time
    # Assert: Recorded duration approximately equals delay (within tolerance)
```

**Property Test 4: Path Template Normalization**

*Feature: prometheus-observability, Property 4: For any parameterized route and any parameter values, all requests SHALL record the same template.*

```python
@given(
    employee_ids=st.lists(st.integers(min_value=1, max_value=10000), min_size=2, max_size=10, unique=True)
)
@settings(max_examples=100)
def test_property_path_normalization(employee_ids):
    """Property: Parameterized paths normalized to templates"""
    # Setup: Create app with /employee/{employee_id} route
    # Execute: Send requests to /employee/ID for each ID in employee_ids
    # Assert: All recorded with endpoint="/employee/{employee_id}"
```

**Property Test 5: Concurrent Request Safety**

*Feature: prometheus-observability, Property 5: For any concurrent requests, metrics recorded without race conditions.*

```python
@given(
    concurrent_count=st.integers(min_value=5, max_value=50)
)
@settings(max_examples=100)
def test_property_concurrent_safety(concurrent_count):
    """Property: Concurrent requests recorded safely"""
    # Setup: Record initial counter
    # Execute: Send concurrent_count requests concurrently using asyncio.gather
    # Assert: Counter increased by exactly concurrent_count
```

**Property Test 6: Error Classification Correctness**

*Feature: prometheus-observability, Property 6: For any error status code, error_type label is correct.*

```python
@given(
    status_code=st.integers(min_value=400, max_value=599)
)
@settings(max_examples=100)
def test_property_error_classification(status_code):
    """Property: Error responses classified correctly"""
    # Setup: Create route that returns given status_code
    # Execute: Send request receiving status_code
    # Assert: error_type="client_error" if 400<=code<500, else "server_error"
```

**Property Test 7: Label Format Consistency**

*Feature: prometheus-observability, Property 7: For any metric, labels follow format specifications.*

```python
@given(
    method=st.sampled_from(['get', 'post', 'PUT', 'delete']),  # Mixed case
    status_code=st.integers(min_value=200, max_value=599)
)
@settings(max_examples=100)
def test_property_label_format_consistency(method, status_code):
    """Property: All labels follow consistent format"""
    # Execute: Send request with given method and status
    # Assert: Recorded method is uppercase
    # Assert: status_code is string
    # Assert: endpoint starts with "/"
```

### Testing Considerations

**Edge Cases Covered by Property Tests:**
- Empty/unusual HTTP methods
- Very long endpoint paths
- Status codes at boundaries (199, 200, 399, 400, 499, 500)
- Concurrent requests
- Requests to non-existent routes (404)

**Mock Configuration:**
- Use TestClient from fastapi.testclient for integration-style tests
- Mock FastAPI application with real middleware but controlled routes
- Access prometheus_client registry directly to read metric values

**Test Isolation:**
- Reset Prometheus registry between tests to avoid metric collisions
- Use separate MetricsCollector instance per test
- Clear any recorded metrics in teardown

### Performance Testing

While not part of the correctness properties, performance characteristics should be verified:

**Overhead Measurement:**
- Measure request latency with and without metrics middleware
- Target: < 1ms overhead per request (p99)
- Run with realistic request load (100 req/s)

**Memory Usage:**
- Monitor memory growth under sustained load
- Verify no memory leaks from metric accumulation
- Check cardinality stays bounded (no parameter values in labels)

## Configuration Management

### Environment Variables

**METRICS_ENABLED**
- **Type:** String boolean ("true" or "false")
- **Default:** "true"
- **Purpose:** Enable/disable metrics collection
- **Validation:** Parse with `env.get("METRICS_ENABLED", "true").lower() == "true"`

### Configuration Loading

Configuration loading occurs in `src/main.py` during application creation:

```python
def create_app(env: dict[str, str] | None = None) -> FastAPI:
    env = dict(os.environ) if env is None else env
    
    # ... existing config ...
    
    # Metrics configuration
    metrics_enabled = env.get("METRICS_ENABLED", "true").lower() == "true"
    
    app = FastAPI(title="Reto API", version="1", lifespan=lifespan)
    register_error_handlers(app)
    
    if metrics_enabled:
        from src.infrastructure.metrics.prometheus_metrics import MetricsCollector
        from src.infrastructure.metrics.metrics_middleware import MetricsMiddleware
        from src.infrastructure.routes.metrics import build_metrics_router
        
        metrics_collector = MetricsCollector()
        app.add_middleware(MetricsMiddleware, collector=metrics_collector)
        app.include_router(build_metrics_router(metrics_collector))
    
    # ... existing router registration ...
    
    return app
```

### .env.sample Documentation

Add to `.env.sample`:

```bash
# Metrics Configuration
# Enable/disable Prometheus metrics collection and /metrics endpoint
# Default: true
METRICS_ENABLED=true
```

### Runtime Reconfiguration

Metrics collection can only be enabled/disabled at application startup. Runtime reconfiguration is not supported because:
1. ASGI middleware is registered during app initialization
2. Prometheus metrics are global singletons in prometheus_client
3. Changing middleware after startup requires app restart

**Deployment Pattern:**
- Development: METRICS_ENABLED=true (default)
- Testing: METRICS_ENABLED=false (for tests that don't need metrics)
- Production: METRICS_ENABLED=true (always collect metrics)

## Implementation Notes

### Dependency Addition

Add to `requirements.txt`:
```
prometheus-client==0.21.1
```

Version rationale: 0.21.1 is the latest stable version as of January 2025, with support for both classic and native histograms.

### ASGI Middleware Registration Order

Middleware executes in reverse registration order in FastAPI. MetricsMiddleware should be registered **last** (called first) to ensure it measures the complete request lifecycle including other middleware:

```python
# Other middleware first
app.add_middleware(SomethingElse)

# Metrics middleware last (executes first)
if metrics_enabled:
    app.add_middleware(MetricsMiddleware, collector=metrics_collector)
```

### Thread Safety Considerations

prometheus_client Counter and Histogram are thread-safe using atomic operations. No additional locking required in MetricsCollector or MetricsMiddleware. FastAPI may process requests across multiple threads/workers with uvicorn, but each metric operation is atomic.

### Cardinality Management

**Bounded Labels:**
- `method`: Limited to HTTP methods (~10 values)
- `endpoint`: Limited to route templates (bounded by application routes)
- `status_code`: Limited to HTTP status codes (~60 common values)
- `error_type`: Limited to 2 values

**Expected Cardinality:**  
~20 routes × 7 methods × 10 status codes = ~1,400 time series per metric type  
Total: ~4,200 time series (acceptable for Prometheus)

**Cardinality Explosion Prevention:**
- Never use request parameters in labels
- Never use user IDs, emails, tokens in labels
- Never use timestamps in labels
- Always use route templates, not actual paths

### Prometheus Server Configuration

Minimal Prometheus configuration for scraping:

```yaml
scrape_configs:
  - job_name: 'reto-api'
    scrape_interval: 15s
    static_configs:
      - targets: ['localhost:8000']
    metrics_path: '/metrics'
```

### Example Queries

**Request rate by endpoint:**
```promql
rate(http_requests_total[5m])
```

**Error rate:**
```promql
rate(http_errors_total[5m])
```

**95th percentile latency:**
```promql
histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))
```

**Availability (non-5xx responses):**
```promql
sum(rate(http_requests_total{status_code!~"5.."}[5m])) 
/ 
sum(rate(http_requests_total[5m]))
```
