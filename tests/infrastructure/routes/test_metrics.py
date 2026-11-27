"""
Unit tests for the metrics endpoint router.

Tests verify that the /metrics endpoint correctly returns Prometheus metrics
in the exposition format with appropriate content type.
"""

import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI
from prometheus_client import CollectorRegistry

from src.infrastructure.metrics.prometheus_metrics import MetricsCollector
from src.infrastructure.routes.metrics import build_metrics_router


@pytest.fixture
def test_registry():
    """Create a fresh Prometheus registry for testing."""
    return CollectorRegistry()


@pytest.fixture
def test_collector(test_registry):
    """Create a MetricsCollector with test registry."""
    return MetricsCollector(registry=test_registry)


@pytest.fixture
def test_app(test_collector):
    """Create a test FastAPI app with metrics router."""
    app = FastAPI()
    app.include_router(build_metrics_router(test_collector))
    return app


@pytest.fixture
def client(test_app):
    """Create a test client for the app."""
    return TestClient(test_app)


def test_metrics_endpoint_returns_200(client):
    """Test that GET /metrics returns 200 status code."""
    response = client.get("/metrics")
    assert response.status_code == 200


def test_metrics_endpoint_content_type(client):
    """Test that /metrics returns correct Prometheus content type."""
    response = client.get("/metrics")
    # Prometheus content type is text/plain with version and charset
    assert response.headers["content-type"].startswith("text/plain")
    assert "version=0.0.4" in response.headers["content-type"]
    assert "charset=utf-8" in response.headers["content-type"]


def test_metrics_endpoint_contains_prometheus_format(client, test_collector):
    """Test that /metrics returns Prometheus exposition format."""
    # Record some test metrics
    test_collector.record_request("GET", "/test", 200, 0.123)
    
    response = client.get("/metrics")
    content = response.text
    
    # Verify Prometheus exposition format elements are present
    assert "# HELP" in content
    assert "# TYPE" in content
    assert "http_requests_total" in content
    assert "http_request_duration_seconds" in content


def test_metrics_endpoint_includes_recorded_metrics(client, test_collector):
    """Test that /metrics includes metrics that were recorded."""
    # Record a specific request
    test_collector.record_request("POST", "/employee", 201, 0.456)
    
    response = client.get("/metrics")
    content = response.text
    
    # Verify the recorded metric appears in the output
    assert "http_requests_total" in content
    assert 'method="POST"' in content
    assert 'endpoint="/employee"' in content
    assert 'status_code="201"' in content


def test_metrics_endpoint_no_authentication_required(client):
    """Test that /metrics endpoint is accessible without authentication.
    
    Prometheus servers need unauthenticated access to scrape metrics.
    """
    # No Authorization header provided
    response = client.get("/metrics")
    # Should succeed without authentication
    assert response.status_code == 200


def test_metrics_endpoint_multiple_requests(client, test_collector):
    """Test that metrics accumulate across multiple requests."""
    # Record multiple requests
    test_collector.record_request("GET", "/employee", 200, 0.1)
    test_collector.record_request("GET", "/employee", 200, 0.2)
    test_collector.record_request("GET", "/employee", 404, 0.05)
    
    response = client.get("/metrics")
    content = response.text
    
    # Verify metrics contain data from all requests
    assert "http_requests_total" in content
    assert "http_errors_total" in content  # Should appear due to 404
