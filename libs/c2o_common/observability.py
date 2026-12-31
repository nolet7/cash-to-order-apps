"""Correlation IDs, Prometheus metrics and the /metrics endpoint for FastAPI services."""
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from c2o_common.context import CORRELATION_HEADER, accept_correlation_id, correlation_id_var

HTTP_REQUESTS = Counter(
    "c2o_http_requests_total", "HTTP requests handled", ["service", "method", "route", "status"]
)
HTTP_LATENCY = Histogram(
    "c2o_http_request_duration_seconds", "HTTP request latency in seconds", ["service", "method", "route"]
)
AUTH_FAILURES = Counter("c2o_auth_failures_total", "Rejected authentication attempts", ["service", "reason"])


def install_observability(app: FastAPI, service: str) -> None:
    @app.middleware("http")
    async def correlate_and_measure(request: Request, call_next):
        correlation = accept_correlation_id(request.headers.get(CORRELATION_HEADER))
        token = correlation_id_var.set(correlation)
        started = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            route_path = getattr(request.scope.get("route"), "path", "unmatched")
            HTTP_REQUESTS.labels(service, request.method, route_path, str(status)).inc()
            HTTP_LATENCY.labels(service, request.method, route_path).observe(perf_counter() - started)
            correlation_id_var.reset(token)
        response.headers[CORRELATION_HEADER] = correlation
        return response

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
