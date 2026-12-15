"""Start isolated synthetic demo services on loopback."""

import os, socket, subprocess

for name, port, cmd, cwd in [
    (
        "demo-api",
        8170,
        [
            ".venv/bin/python",
            "-m",
            "uvicorn",
            "api.demo:create",
            "--factory",
            "--no-access-log",
        ],
        ".",
    ),
    (
        "demo-web",
        3170,
        [
            "node",
            "node_modules/next/dist/bin/next",
            "dev",
            "--webpack",
            "-H",
            "127.0.0.1",
        ],
        "web",
    ),
]:
    with socket.socket() as sock:
        if not sock.connect_ex(("127.0.0.1", port)):
            print(port, "occupied")
            continue
    with open("evidence/v11/" + name + ".log", "w") as f:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("JOB_", "AI_", "DEEPSEEK_"))}
        p = subprocess.Popen(
            cmd + ["--port", str(port)],
            cwd=cwd,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=f,
            stderr=f,
            env=dict(env, DEMO="1"),
        )
        print(name, p.pid)
