"""
Prometheus metrics collection for HTTP requests.

This module defines the MetricsCollector class which manages Prometheus metric
objects and provides methods to record HTTP request metrics including request
counts, durations, and errors.
"""

from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST, CollectorRegistry, REGISTRY


class MetricsCollector:
    """Collects HTTP metrics using prometheus_client.
    
    This class defines and manages three Prometheus metrics:
    - http_requests_total: Counter for total HTTP requests
    - http_request_duration_seconds: Histogram for request durations
    - http_errors_total: Counter for HTTP errors
    
    All metrics are thread-safe through prometheus_client's atomic operations.
    """
    
    def __init__(self, registry: CollectorRegistry = REGISTRY):
        """Initialize Prometheus metric objects with proper configuration.
        
        Args:
            registry: Prometheus registry to use. Defaults to global REGISTRY.
                     Use a custom registry for testing to avoid conflicts.
        """
        self.registry = registry
        
        # Counter: http_requests_total
        # Tracks total count of HTTP requests by method, endpoint and status
        self.requests_total = Counter(
            name='http_requests_total',
            documentation='Total count of HTTP requests by method, endpoint and status',
            labelnames=['method', 'endpoint', 'status_code'],
            registry=registry
        )
        
        # Histogram: http_request_duration_seconds
        # Tracks HTTP request duration in seconds with appropriate buckets for API latency
        # Buckets cover range from fast requests (5ms) to degraded performance (10s)
        self.request_duration = Histogram(
            name='http_request_duration_seconds',
            documentation='HTTP request duration in seconds',
            labelnames=['method', 'endpoint', 'status_code'],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 
                    0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0),
            registry=registry
        )
        
        # Counter: http_errors_total
        # Tracks total count of HTTP errors by method, endpoint, status and error type
        self.errors_total = Counter(
            name='http_errors_total',
            documentation='Total count of HTTP errors by method, endpoint, status and type',
            labelnames=['method', 'endpoint', 'status_code', 'error_type'],
            registry=registry
        )
    
    def record_request(
        self, 
        method: str, 
        endpoint: str, 
        status_code: int, 
        duration: float
    ) -> None:
        """Record a completed HTTP request with its metrics.
        
        This method records three metrics for each request:
        1. Increments the requests_total counter
        2. Observes the duration in the request_duration histogram
        3. Conditionally increments errors_total if status_code >= 400
        
        Args:
            method: HTTP method (e.g., "GET", "POST"). Should be uppercase.
            endpoint: Route template path (e.g., "/employee/{employee_id}")
            status_code: HTTP response status code (e.g., 200, 404, 500)
            duration: Request duration in seconds (float)
        """
        # Convert status_code to string for labels
        status_str = str(status_code)
        
        # Record request count
        self.requests_total.labels(
            method=method,
            endpoint=endpoint,
            status_code=status_str
        ).inc()
        
        # Record request duration
        self.request_duration.labels(
            method=method,
            endpoint=endpoint,
            status_code=status_str
        ).observe(duration)
        
        # Record error if status code indicates an error (>= 400)
        if status_code >= 400:
            error_type = self.classify_error_type(status_code)
            self.errors_total.labels(
                method=method,
                endpoint=endpoint,
                status_code=status_str,
                error_type=error_type
            ).inc()
    
    def classify_error_type(self, status_code: int) -> str:
        """Classify error status codes into error types.
        
        Maps HTTP error status codes to error type categories:
        - 400-499: "client_error" (client-side errors)
        - 500-599: "server_error" (server-side errors)
        
        Args:
            status_code: HTTP status code
            
        Returns:
            Error type string: "client_error" or "server_error"
        """
        if 400 <= status_code < 500:
            return "client_error"
        else:  # status_code >= 500
            return "server_error"
    
    def generate_metrics(self) -> tuple[bytes, str]:
        """Generate Prometheus exposition format metrics.
        
        Uses prometheus_client.generate_latest() to produce metrics in the
        standard Prometheus text exposition format that can be scraped by
        Prometheus servers.
        
        Returns:
            A tuple of (metrics_bytes, content_type) where:
            - metrics_bytes: The metrics data in Prometheus exposition format
            - content_type: The MIME type for Prometheus metrics
        """
        metrics_bytes = generate_latest(self.registry)
        return metrics_bytes, CONTENT_TYPE_LATEST
