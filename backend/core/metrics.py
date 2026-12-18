from prometheus_client import Counter, Histogram

REQUEST_COUNT = Counter(
    "buddy_http_requests_total",
    "Completed HTTP requests.",
    ("method", "route", "status"),
)
REQUEST_DURATION = Histogram(
    "buddy_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "route"),
)
