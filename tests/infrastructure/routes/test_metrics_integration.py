"""
Integration test for metrics endpoint with full application context.

This test demonstrates how the metrics endpoint integrates with a FastAPI
application and verifies it works correctly in a more realistic scenario.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry

from src.infrastructure.metrics.prometheus_metrics import MetricsCollector
from src.infrastructure.routes.metrics import build_metrics_router


@pytest.fixture
def app_with_metrics():
    """Create a test app with metrics router and a sample endpoint."""
    registry = CollectorRegistry()
    collector = MetricsCollector(registry=registry)
    
    app = FastAPI()
    
    # Add a sample endpoint for testing
    @app.get("/test-endpoint")
    def test_endpoint():
        return {"message": "test"}
    
    # Include the metrics router
    app.include_router(build_metrics_router(collector))
    
    # Store collector for test access
    app.state.metrics_collector = collector
    
    return app


def test_metrics_router_integration(app_with_metrics):
    """Test that metrics router integrates correctly with FastAPI app."""
    client = TestClient(app_with_metrics)
    collector = app_with_metrics.state.metrics_collector
    
    # Record a sample metric
    collector.record_request("GET", "/test-endpoint", 200, 0.123)
    
    # Access the /metrics endpoint
    response = client.get("/metrics")
    
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "http_requests_total" in response.text


def test_metrics_endpoint_separate_from_other_routes(app_with_metrics):
    """Test that /metrics endpoint doesn't interfere with other routes."""
    client = TestClient(app_with_metrics)
    
    # Access the sample endpoint
    response = client.get("/test-endpoint")
    assert response.status_code == 200
    assert response.json() == {"message": "test"}
    
    # Access the metrics endpoint
    metrics_response = client.get("/metrics")
    assert metrics_response.status_code == 200
    assert "http_requests_total" in metrics_response.text


def test_metrics_router_has_observability_tag(app_with_metrics):
    """Test that metrics router is tagged with 'observability' for OpenAPI."""
    # Check OpenAPI schema contains observability tag
    openapi_schema = app_with_metrics.openapi()
    
    # Find the /metrics endpoint in paths
    assert "/metrics" in openapi_schema["paths"]
    
    # Verify it has the observability tag
    metrics_path = openapi_schema["paths"]["/metrics"]
    assert "get" in metrics_path
    assert "observability" in metrics_path["get"]["tags"]
