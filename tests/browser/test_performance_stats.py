from performance_stats import Traffic, route_key, summary


def test_quantiles():
    assert summary([8, 2, 4, 1]) == dict(minimum=1, maximum=8, median=3)
    assert "p95" not in summary(range(19))
    assert summary(range(20, 0, -1))["p95"] == 19


def test_counters():
    class Request:
        url = "http://localhost/api/v1/runs/" + "a" * 32 + "/events?token=secret"
        failure = None

        def sizes(self):
            return {"responseBodySize": 17}

    assert route_key("http://localhost/api/v1/projects/private-name") == "other"
    t = Traffic()
    a, b = Request(), Request()
    b.failure = "private"
    t.start(a)
    t.start(b)
    t.finish(b)
    t.finish(a)
    assert t.result() == dict(
        requests={"runs/:id/events": 2},
        body_bytes={"runs/:id/events": 17},
        peak=2,
        failed=1,
        pending=0,
    )
