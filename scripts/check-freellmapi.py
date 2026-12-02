#!/usr/bin/env python3
"""Read-only FreeLLMAPI listener and protected catalog probe; never sends inference."""
import http.client
import json
import socket

port = 3001
try:
    socket.create_connection(("127.0.0.1", port), timeout=2).close()
except OSError as error:
    print(f"FreeLLMAPI listener: unavailable ({type(error).__name__}); no inference requested.")
    raise SystemExit(0)
connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
try:
    connection.request("GET", "/v1/models", headers={"Connection": "close"})
    response = connection.getresponse()
    if response.status in (401, 403):
        print(f"FreeLLMAPI listener: HTTP {response.status}; catalog is protected; no inference requested.")
    elif response.status == 200:
        body = json.loads(response.read(2 * 1024 * 1024))
        models = body.get("data") if isinstance(body, dict) else None
        if not isinstance(models, list):
            raise SystemExit("FreeLLMAPI HTTP 200 but model catalog shape is invalid.")
        print(f"FreeLLMAPI catalog: HTTP 200; {len(models)} model entries; no inference requested.")
    else:
        raise SystemExit(f"FreeLLMAPI returned HTTP {response.status}; no changes made.")
except (OSError, ValueError, http.client.HTTPException) as error:
    raise SystemExit(f"FreeLLMAPI read-only check failed: {type(error).__name__}; no changes made.")
finally:
    connection.close()
