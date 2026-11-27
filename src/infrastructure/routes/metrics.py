"""
Metrics endpoint for Prometheus scraping.

This module exposes the /metrics HTTP endpoint that returns metrics in
Prometheus exposition format for scraping by Prometheus servers.
"""

from fastapi import APIRouter, Response

from src.infrastructure.metrics.prometheus_metrics import MetricsCollector


def build_metrics_router(collector: MetricsCollector) -> APIRouter:
    """Build the /metrics endpoint router.
    
    Creates a FastAPI router with a GET /metrics endpoint that exposes
    Prometheus metrics in the standard exposition format for scraping.
    
    Args:
        collector: MetricsCollector instance to generate metrics from
        
    Returns:
        APIRouter configured with the /metrics endpoint
    """
    router = APIRouter(tags=["observability"])
    
    @router.get("/metrics")
    def metrics_endpoint():
        """Prometheus metrics endpoint in exposition format.
        
        Returns metrics collected by the MetricsCollector in Prometheus
        text exposition format. This endpoint is designed to be scraped
        by Prometheus servers at regular intervals.
        
        Returns:
            Response with Prometheus metrics in text/plain format
        """
        metrics_bytes, content_type = collector.generate_metrics()
        return Response(
            content=metrics_bytes,
            media_type=content_type
        )
    
    return router
