import socket

CSB1_HOST = "194d6409-device-proxy"
CSB1_PORT = 2560


@pyscript_compile
def _sync_send_dcc(cmd: str) -> str:
    with socket.create_connection((CSB1_HOST, CSB1_PORT), timeout=3.0) as sock:
        sock.settimeout(0.5)
        sock.sendall((cmd + "\n").encode("ascii"))
        try:
            data = sock.recv(256)
            return data.decode("ascii", errors="ignore").strip()
        except socket.timeout:
            return "TIMEOUT"


@service
def csb1_command(cmd="<1 MAIN>"):
    if not cmd.startswith("<"):
        cmd = f"<{cmd}>"
    try:
        reply = task.executor(_sync_send_dcc, cmd)
        log.warning(f"CSB1 TX: {cmd} | RX: {reply}")
    except Exception as exc:
        log.error(f"CSB1 Fehler bei '{cmd}': {exc}")


@service
def csb1_loco(addr=3, speed=0, direction=1):
    csb1_command(f"<t 1 {int(addr)} {int(speed)} {int(direction)}>")


@service
def csb1_func(addr=3, func=0, state=1):
    csb1_command(f"<F {int(addr)} {int(func)} {int(state)}>")