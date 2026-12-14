"""Run card tests against a fresh loopback-only demo database."""

import os, socket, subprocess, threading, time
import uvicorn
from .demo import create

if __name__ == "__main__":
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        api = uvicorn.Server(uvicorn.Config(create(), access_log=False))
        thread = threading.Thread(
            target=api.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(100):
                if api.started:
                    break
                time.sleep(0.05)
            if not api.started:
                raise RuntimeError("demo startup failed")
            subprocess.run(
                ["node", "pilot.mjs"],
                cwd="web",
                env=dict(os.environ, PILOT_TEST_PORT=str(sock.getsockname()[1])),
                check=True,
            )
        finally:
            api.should_exit = True
            thread.join(5)
