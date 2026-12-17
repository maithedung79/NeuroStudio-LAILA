"""Privacy-preserving counters for the local browser benchmark."""

from collections import Counter
from math import ceil
from statistics import median
import re
from urllib.parse import urlsplit


def route_key(url):
    path = urlsplit(url).path.removeprefix("/api/v1/")
    if re.fullmatch("runs/[a-f0-9]{32}(/events)?", path):
        return "runs/:id" + ("/events" if path.endswith("/events") else "")
    if path in {
        "projects",
        "runs",
        "runs/history",
        "system/status",
        "curriculum",
        "learning",
        "datasets",
        "local/state",
        "session",
        "templates",
        "catalog/blocks",
    }:
        return path
    return "other"


def summary(values):
    ordered = sorted(values)
    result = dict(median=median(values), minimum=ordered[0], maximum=ordered[-1])
    if len(values) >= 20:
        result["p95"] = ordered[ceil(0.95 * len(values)) - 1]
    return result


class Traffic:
    def __init__(self):
        self.pending = {}
        self.counts = Counter()
        self.sizes = Counter()
        self.peak = 0
        self.failed = 0

    def start(self, request):
        key = route_key(request.url)
        self.pending[request] = key
        self.counts[key] += 1
        self.peak = max(self.peak, len(self.pending))

    def finish(self, request):
        key = self.pending.pop(request, None)
        if key is None:
            return
        if request.failure:
            self.failed += 1
        else:
            self.sizes[key] += max(0, request.sizes()["responseBodySize"])

    def result(self):
        return dict(
            requests=dict(self.counts),
            body_bytes=dict(self.sizes),
            peak=self.peak,
            failed=self.failed,
            pending=len(self.pending),
        )
