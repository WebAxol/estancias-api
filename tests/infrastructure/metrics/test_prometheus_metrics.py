"""
Unit tests for MetricsCollector component.

Tests verify:
- Metric names and label configurations
- record_request() increments counters correctly
- classify_error_type() returns correct error types
- generate_metrics() returns valid Prometheus format
"""

import pytest
from prometheus_client import Counter, Histogram, CONTENT_TYPE_LATEST, CollectorRegistry
from src.infrastructure.metrics.prometheus_metrics import MetricsCollector


@pytest.fixture
def collector():
    """Create a fresh MetricsCollector for each test with isolated registry."""
    # Create collector with custom registry for test isolation
    registry = CollectorRegistry()
    return MetricsCollector(registry=registry)


class TestMetricsCollectorConfiguration:
    """Test metric names and label configurations."""
    
    def test_metrics_collector_has_correct_metric_names(self, collector):
        """Verify metric objects have correct names per specification."""
        # Note: prometheus_client strips _total suffix from counter names internally
        # It's added back during exposition format generation
        assert collector.requests_total._name == 'http_requests'
        assert collector.request_duration._name == 'http_request_duration_seconds'
        assert collector.errors_total._name == 'http_errors'
    
    def test_metrics_collector_uses_correct_metric_types(self, collector):
        """Verify metrics use Counter and Histogram types from prometheus_client."""
        # Verify metric types
        assert isinstance(collector.requests_total, Counter)
        assert isinstance(collector.request_duration, Histogram)
        assert isinstance(collector.errors_total, Counter)
    
    def test_requests_total_has_correct_labels(self, collector):
        """Verify http_requests_total has method, endpoint, status_code labels."""
        expected_labels = ['method', 'endpoint', 'status_code']
        assert collector.requests_total._labelnames == tuple(expected_labels)
    
    def test_request_duration_has_correct_labels(self, collector):
        """Verify http_request_duration_seconds has method, endpoint, status_code labels."""
        expected_labels = ['method', 'endpoint', 'status_code']
        assert collector.request_duration._labelnames == tuple(expected_labels)
    
    def test_errors_total_has_correct_labels(self, collector):
        """Verify http_errors_total has method, endpoint, status_code, error_type labels."""
        expected_labels = ['method', 'endpoint', 'status_code', 'error_type']
        assert collector.errors_total._labelnames == tuple(expected_labels)
    
    def test_request_duration_has_correct_buckets(self, collector):
        """Verify histogram buckets match specification."""
        expected_buckets = (0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 
                          0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0, float('inf'))
        
        # prometheus_client adds +Inf automatically and stores in _upper_bounds as a list
        assert tuple(collector.request_duration._upper_bounds) == expected_buckets


class TestRecordRequest:
    """Test record_request() method."""
    
    def test_record_request_increments_requests_total(self, collector):
        """Verify record_request increments http_requests_total counter."""
        # Record a request
        collector.record_request(
            method="GET",
            endpoint="/employee",
            status_code=200,
            duration=0.05
        )
        
        # Verify counter incremented
        metric_value = collector.requests_total.labels(
            method="GET",
            endpoint="/employee",
            status_code="200"
        )._value.get()
        
        assert metric_value == 1.0
    
    def test_record_request_observes_duration(self, collector):
        """Verify record_request records duration in histogram."""
        # Record a request with specific duration
        collector.record_request(
            method="POST",
            endpoint="/session",
            status_code=201,
            duration=0.123
        )
        
        # Verify histogram recorded the observation by checking samples
        samples = list(collector.request_duration.collect())[0].samples
        
        # Find the _count and _sum samples for our labels
        count_sample = [s for s in samples if s.name == 'http_request_duration_seconds_count' 
                       and s.labels.get('method') == 'POST' 
                       and s.labels.get('endpoint') == '/session'
                       and s.labels.get('status_code') == '201'][0]
        sum_sample = [s for s in samples if s.name == 'http_request_duration_seconds_sum'
                     and s.labels.get('method') == 'POST'
                     and s.labels.get('endpoint') == '/session'
                     and s.labels.get('status_code') == '201'][0]
        
        # Check count increased
        assert count_sample.value == 1.0
        # Check sum reflects the duration
        assert sum_sample.value == pytest.approx(0.123)
    
    def test_record_request_increments_errors_total_for_4xx(self, collector):
        """Verify record_request increments errors_total for 4xx status codes."""
        # Record a 404 error
        collector.record_request(
            method="GET",
            endpoint="/employee/{employee_id}",
            status_code=404,
            duration=0.01
        )
        
        # Verify error counter incremented with correct error_type
        error_value = collector.errors_total.labels(
            method="GET",
            endpoint="/employee/{employee_id}",
            status_code="404",
            error_type="client_error"
        )._value.get()
        
        assert error_value == 1.0
    
    def test_record_request_increments_errors_total_for_5xx(self, collector):
        """Verify record_request increments errors_total for 5xx status codes."""
        # Record a 500 error
        collector.record_request(
            method="POST",
            endpoint="/employee",
            status_code=500,
            duration=0.5
        )
        
        # Verify error counter incremented with correct error_type
        error_value = collector.errors_total.labels(
            method="POST",
            endpoint="/employee",
            status_code="500",
            error_type="server_error"
        )._value.get()
        
        assert error_value == 1.0
    
    def test_record_request_does_not_increment_errors_for_success(self, collector):
        """Verify record_request does NOT increment errors_total for 2xx status codes."""
        # Record a successful request
        collector.record_request(
            method="GET",
            endpoint="/employee",
            status_code=200,
            duration=0.05
        )
        
        # Verify no error metrics exist for this request
        # errors_total should not have any metrics with status_code=200
        all_error_metrics = list(collector.errors_total._metrics.keys())
        status_200_errors = [m for m in all_error_metrics if '200' in str(m)]
        
        assert len(status_200_errors) == 0
    
    def test_record_request_handles_multiple_requests(self, collector):
        """Verify record_request correctly handles multiple requests to same endpoint."""
        # Record multiple requests
        collector.record_request("GET", "/employee", 200, 0.05)
        collector.record_request("GET", "/employee", 200, 0.03)
        collector.record_request("GET", "/employee", 200, 0.07)
        
        # Verify counter shows 3 requests
        metric_value = collector.requests_total.labels(
            method="GET",
            endpoint="/employee",
            status_code="200"
        )._value.get()
        
        assert metric_value == 3.0


class TestClassifyErrorType:
    """Test classify_error_type() method."""
    
    def test_classify_error_type_returns_client_error_for_400(self, collector):
        """Verify 400 status code classified as client_error."""
        assert collector.classify_error_type(400) == "client_error"
    
    def test_classify_error_type_returns_client_error_for_404(self, collector):
        """Verify 404 status code classified as client_error."""
        assert collector.classify_error_type(404) == "client_error"
    
    def test_classify_error_type_returns_client_error_for_499(self, collector):
        """Verify 499 status code classified as client_error."""
        assert collector.classify_error_type(499) == "client_error"
    
    def test_classify_error_type_returns_server_error_for_500(self, collector):
        """Verify 500 status code classified as server_error."""
        assert collector.classify_error_type(500) == "server_error"
    
    def test_classify_error_type_returns_server_error_for_503(self, collector):
        """Verify 503 status code classified as server_error."""
        assert collector.classify_error_type(503) == "server_error"
    
    def test_classify_error_type_returns_server_error_for_599(self, collector):
        """Verify 599 status code classified as server_error."""
        assert collector.classify_error_type(599) == "server_error"


class TestGenerateMetrics:
    """Test generate_metrics() method."""
    
    def test_generate_metrics_returns_tuple(self, collector):
        """Verify generate_metrics returns a tuple."""
        result = collector.generate_metrics()
        
        assert isinstance(result, tuple)
        assert len(result) == 2
    
    def test_generate_metrics_returns_bytes_and_content_type(self, collector):
        """Verify generate_metrics returns bytes and correct content type."""
        metrics_bytes, content_type = collector.generate_metrics()
        
        assert isinstance(metrics_bytes, bytes)
        assert content_type == CONTENT_TYPE_LATEST
    
    def test_generate_metrics_contains_prometheus_format(self, collector):
        """Verify generate_metrics returns valid Prometheus exposition format."""
        # Record some metrics first
        collector.record_request("GET", "/employee", 200, 0.05)
        
        metrics_bytes, _ = collector.generate_metrics()
        metrics_text = metrics_bytes.decode('utf-8')
        
        # Verify Prometheus format elements are present
        assert 'http_requests_total' in metrics_text
        assert 'http_request_duration_seconds' in metrics_text
        assert '# HELP' in metrics_text
        assert '# TYPE' in metrics_text
    
    def test_generate_metrics_includes_recorded_metrics(self, collector):
        """Verify generate_metrics includes all recorded metric values."""
        # Record specific metrics
        collector.record_request("POST", "/session", 201, 0.1)
        
        metrics_bytes, _ = collector.generate_metrics()
        metrics_text = metrics_bytes.decode('utf-8')
        
        # Verify our recorded metrics appear in output
        assert 'method="POST"' in metrics_text
        assert 'endpoint="/session"' in metrics_text
        assert 'status_code="201"' in metrics_text
    
    def test_generate_metrics_content_type_is_prometheus_standard(self, collector):
        """Verify content type matches Prometheus standard."""
        _, content_type = collector.generate_metrics()
        
        # CONTENT_TYPE_LATEST should be "text/plain; version=0.0.4; charset=utf-8"
        assert content_type == "text/plain; version=0.0.4; charset=utf-8"
