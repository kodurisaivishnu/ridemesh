"""Check that a request through Traefik shows up in Tempo as one trace across services.

Sends GET <path> to Traefik with a traceparent header made here, so the trace id is known
before Tempo has it. Then asks Tempo (through Grafana) for that trace until every link of the
expected chain is there: a server span of each service whose parent is a span of the one
before it. Exits 1 otherwise.

    make hello-up && make trace-check        # /fastapi/hello: traefik -> hello-fastapi
    make trace-check path=/django/hello      # another route
    make exit-check                          # /django/chain: traefik -> django -> flask -> fastapi

Without --chain, the service is named after the path's first segment: /fastapi/... ->
hello-fastapi, and the chain is traefik -> that service. With --chain, it also checks that
every service after Traefik wrote a log line to Loki with the same trace id.
"""

import argparse
import itertools
import os
import secrets
import time
import urllib.request
from typing import Any
from urllib.error import HTTPError, URLError

from otel_smoke import GRAFANA, query, wait_for

GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:8080")

Spans = dict[str, list[dict[str, Any]]]


def spans_by_service(trace: dict[str, Any]) -> Spans:
    """Tempo's OTLP JSON flattened to {service.name: [span, ...]}."""
    result: Spans = {}
    for resource_spans in trace.get("resourceSpans", []):
        attributes = resource_spans["resource"]["attributes"]
        service = next(a["value"]["stringValue"] for a in attributes if a["key"] == "service.name")
        for scope_spans in resource_spans.get("scopeSpans", []):
            result.setdefault(service, []).extend(scope_spans.get("spans", []))
    return result


def joined(spans: Spans, caller: str, callee: str) -> bool:
    """True when a server span of `callee` is the child of a span of `caller`.

    That link exists only if the caller passed its traceparent on and the callee used it.
    Two separate traces, or one trace without the link, both fail. The parent is the caller's
    CLIENT span (Traefik's ReverseProxy, or the urllib span of a service calling the next).
    """
    caller_span_ids = {span["spanId"] for span in spans.get(caller, [])}
    return any(
        span.get("kind") == "SPAN_KIND_SERVER" and span.get("parentSpanId") in caller_span_ids
        for span in spans.get(callee, [])
    )


def logged(trace_id: str, services: list[str]) -> set[str]:
    """The services, among `services`, that sent Loki a log line carrying `trace_id`."""
    now = time.time_ns()
    selector = "|".join(services)
    response = query(
        "loki/loki/api/v1/query_range",
        # trace_id is structured metadata on each OTLP log line, filtered after the stream match.
        {"query": f'{{service_name=~"{selector}"}} | trace_id="{trace_id}"',
         "start": str(now - 15 * 60 * 10**9), "end": str(now)},
    )  # fmt: skip
    streams = response["data"]["result"] if response else []
    return {stream["stream"]["service_name"] for stream in streams}


def check(path: str, chain: list[str] | None = None) -> bool:
    check_logs = chain is not None
    chain = chain or ["traefik", "hello-" + path.strip("/").split("/")[0]]
    trace_id = secrets.token_hex(16)
    # W3C trace context: version-traceid-parentid-flags. Flags 01 = sampled: record this one.
    headers = {"traceparent": f"00-{trace_id}-{secrets.token_hex(8)}-01"}
    request_ok = True
    try:
        request = urllib.request.Request(GATEWAY + path, headers=headers)  # noqa: S310 (http URL)
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            print(f"GET {path} -> {response.status}, trace id {trace_id}")
    except HTTPError as error:
        # 404 unknown route, 502 a service down, ... Still look at the trace: it shows which
        # link is missing. The check fails either way.
        print(f"GET {path} -> {error.code}, trace id {trace_id}")
        request_ok = False
    except URLError as error:  # Traefik itself not reachable: no trace to look at
        print(f"GET {path} -> {error.reason}")
        return False

    spans: Spans = {}

    def found() -> bool:
        nonlocal spans
        # Tempo answers 200 with an empty trace until the spans arrive (batched every few s).
        response = query(f"tempo/api/v2/traces/{trace_id}") or {}
        spans = spans_by_service(response.get("trace", {}))
        # pairwise([a, b, c]) -> (a, b), (b, c): each service and the one it calls.
        return all(joined(spans, caller, callee) for caller, callee in itertools.pairwise(chain))

    traced = wait_for(" -> ".join(chain), found)
    if not traced:  # say which link is missing, not only that one is
        for caller, callee in itertools.pairwise(chain):
            status = "ok" if joined(spans, caller, callee) else "MISSING"
            print(f"    {caller} -> {callee}: {status}")
    counts = ", ".join(f"{name} {len(s)}" for name, s in sorted(spans.items())) or "none"
    print(f"  spans per service: {counts}")

    logs_ok = True
    if check_logs:
        services = chain[1:]  # Traefik's access log goes to stdout, not Loki
        logs_ok = wait_for("logs", lambda: logged(trace_id, services) == set(services))
        if not logs_ok:
            missing = set(services) - logged(trace_id, services)
            print(f"    no log line with this trace id from: {missing}")
    return request_ok and traced and logs_ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("paths", nargs="*", default=["/fastapi/hello"])
    parser.add_argument(
        "--chain",
        help="expected services in call order, comma-separated, e.g. traefik,hello-django,...",
    )
    args = parser.parse_args()
    chain = args.chain.split(",") if args.chain else None

    print(f"Through Traefik at {GATEWAY}; Tempo and Loki through Grafana at {GRAFANA}")
    results = [check(path, chain) for path in args.paths]
    print("\nTo see one: Grafana → Explore → Tempo → paste the trace id")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
