"""Local preview only. Run from repository root after building web."""

import socket, subprocess

for name, port, cmd, cwd in [
    (
        "api",
        8168,
        [".venv/bin/python", "-m", "uvicorn", "api.main:app", "--no-access-log"],
        ".",
    ),
    (
        "main-web",
        3168,
        ["node", "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1"],
        "web",
    ),
    (
        "web",
        3169,
        ["node", "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1"],
        "web",
    ),
]:
    with socket.socket() as sock:
        if not sock.connect_ex(("127.0.0.1", port)):
            print(port, "occupied")
            continue
    with open(f"evidence/v11/{name}-preview.log", "w") as f:
        p = subprocess.Popen(
            cmd + ["--port", str(port)],
            cwd=cwd,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=f,
            stderr=f,
        )
        print(name, p.pid)
