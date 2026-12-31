"""Local-only server. Keep the limiter single-process and suppress raw URL logs."""
import logging
import uvicorn

if __name__ == "__main__":
    audit = logging.getLogger("cosmos.audit")
    audit.setLevel(logging.INFO)
    audit.addHandler(logging.StreamHandler())
    audit.propagate = False
    uvicorn.run("src.api.main:app", host="127.0.0.1", port=8000, workers=1,
                proxy_headers=False, access_log=False, server_header=False,
                limit_concurrency=50, backlog=128, timeout_keep_alive=5,
                timeout_graceful_shutdown=30)
