"""
ASGI middleware for recording Prometheus metrics on HTTP requests.

This module implements MetricsMiddleware which extends BaseHTTPMiddleware to
intercept all HTTP requests and responses, extract route templates from FastAPI's
routing system, measure request duration, and delegate metric recording to the
MetricsCollector instance.
"""

import time
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from src.infrastructure.metrics.prometheus_metrics import MetricsCollector


class MetricsMiddleware(BaseHTTPMiddleware):
    """ASGI middleware that records Prometheus metrics for HTTP requests.
    
    This middleware intercepts all HTTP requests, measures their duration from
    start to finish, extracts the route template from FastAPI's route matching
    system, and records metrics via the MetricsCollector instance.
    
    Key behaviors:
    - Uses time.perf_counter() for high-precision duration measurement
    - Extracts route templates (e.g., /employee/{employee_id}) not actual paths
    - Excludes /metrics endpoint from recording to avoid self-instrumentation
    - Handles errors gracefully - metrics collection never prevents request processing
    
    Attributes:
        collector: MetricsCollector instance for recording metrics
        exclude_paths: Set of paths to exclude from metrics recording
    """
    
    def __init__(self, app, collector: MetricsCollector):
        """Initialize the middleware with app and metrics collector.
        
        Args:
            app: ASGI application (FastAPI instance)
            collector: MetricsCollector instance for recording metrics
        """
        super().__init__(app)
        self.collector = collector
        self.exclude_paths = {"/metrics"}
    
    async def dispatch(self, request: Request, call_next) -> Response:
        """Intercept request, measure duration, record metrics.
        
        This method is called for every HTTP request. It:
        1. Checks if metrics should be recorded for this path
        2. Starts a timer using time.perf_counter()
        3. Calls the next middleware/handler (route matching happens here)
        4. Extracts the route template from FastAPI's route matching
        5. Calculates duration after response is received
        6. Records metrics via collector.record_request()
        7. Returns the response unchanged
        
        Error handling: If metric recording fails, the error is caught and
        the request continues. Observability must not impact availability.
        
        Args:
            request: Starlette Request object
            call_next: Callable to invoke next middleware/handler
            
        Returns:
            Response object from downstream handlers
        """
        # Check if we should record metrics for this path
        if not self.should_record_metrics(request.url.path):
            return await call_next(request)
        
        # Start timer for duration measurement
        start_time = time.perf_counter()
        
        # Call next middleware/handler with error handling
        # Note: Route matching happens during call_next, so we extract route after
        try:
            response = await call_next(request)
        except Exception as exc:
            # If an unhandled exception occurs, record it as 500 error
            # and re-raise to let FastAPI's error handlers process it
            duration = time.perf_counter() - start_time
            # Extract route template after call (even on exception, route may be matched)
            endpoint = self.extract_route_template(request)
            try:
                self.collector.record_request(
                    method=request.method.upper(),
                    endpoint=endpoint,
                    status_code=500,
                    duration=duration
                )
            except Exception:
                # Metric recording failure must not prevent exception propagation
                pass
            raise exc
        
        # Calculate duration after response received
        duration = time.perf_counter() - start_time
        
        # Extract route template after call_next (route matching is complete)
        endpoint = self.extract_route_template(request)
        
        # Record metrics via collector
        try:
            self.collector.record_request(
                method=request.method.upper(),
                endpoint=endpoint,
                status_code=response.status_code,
                duration=duration
            )
        except Exception:
            # Metric recording failure must not prevent response from being returned
            # Silently ignore metric recording errors to maintain availability
            pass
        
        # Return response unchanged
        return response
    
    def extract_route_template(self, request: Request) -> str:
        """Extract route template from Starlette/FastAPI route matching in request.scope.
        
        After routing completes (after call_next), Starlette stores the router,
        endpoint, and path_params in request.scope. We need to find the route
        that matches the current endpoint to get its path template.
        
        For requests that don't match any route (404 cases), there may be no
        endpoint in scope. In these cases, we fall back to the actual request path.
        
        This normalization is crucial for controlling metric cardinality - using
        actual paths would create unbounded time series as each unique parameter
        value generates new metrics.
        
        Args:
            request: Starlette Request object
            
        Returns:
            Route template string (e.g., "/employee/{employee_id}") or
            actual path if route template cannot be determined
        """
        try:
            # Try to extract route template from router and endpoint
            router = request.scope.get("router")
            endpoint = request.scope.get("endpoint")
            
            if router and endpoint:
                # Find the route that matches this endpoint
                for route in router.routes:
                    if hasattr(route, "endpoint") and route.endpoint == endpoint:
                        # Found matching route, return its path template
                        if hasattr(route, "path"):
                            return route.path
        except Exception:
            # If extraction fails for any reason, fall back to actual path
            pass
        
        # Fall back to actual path if route not matched (404 cases)
        return request.url.path
    
    def should_record_metrics(self, path: str) -> bool:
        """Determine if metrics should be recorded for this path.
        
        Returns False for paths in the exclude_paths set to avoid
        self-instrumentation. The /metrics endpoint is excluded because
        recording metrics about metrics scraping would be recursive and
        not useful for monitoring.
        
        Args:
            path: Request URL path
            
        Returns:
            True if metrics should be recorded, False otherwise
        """
        return path not in self.exclude_paths
