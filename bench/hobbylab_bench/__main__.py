"""hobbylab-bench — the program at the bench PC.

  hobbylab-bench pair <hub address> <code> [name]   pair with the hub (code from the hub's Settings)
  hobbylab-bench run                                 connect and serve (the systemd service runs this)
  hobbylab-bench tray                                the tray icon (started with the desktop)
  hobbylab-bench window                              open the program's window in the browser
  hobbylab-bench desktop                             Windows: link + window + icon in one process
  hobbylab-bench open                                start the icon if needed and open the window (menu entry)
  hobbylab-bench devices                             what is plugged in
  hobbylab-bench migrate-ictester                    copy the old ic-tester service's history once
"""

import asyncio
import json
import logging
import os
import shutil
import sys

from . import config, discover


def pair(hub: str, code: str, name: str = "") -> int:
    from .pairing import PairError
    from .pairing import pair as do_pair

    try:
        cfg = do_pair(hub, code, name)
    except PairError as exc:
        print("Nie sparowano:", exc)
        return 1
    print(f"Sparowano ze {cfg['hub_url']} jako stanowisko {cfg['bench_id']}. Uruchom: systemctl --user restart hobbylab-bench")
    return 0


async def serve() -> None:
    """The link to the hub and the program's window, in one process."""
    from .link import Link
    from .local import serve as serve_window

    link = Link(config.load())
    if not link.cfg.get("token"):
        logging.getLogger("hobbylab-bench").warning("niesparowane — kod z huba wpisz w oknie programu")
    await asyncio.gather(link.run_forever(), serve_window(link))


def migrate_ictester(src: str = "/var/lib/ic-tester") -> int:
    dst = config.DATA / "ictester"
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("history.db", "chips", "i18n", "settings.json"):
        s = __import__("pathlib").Path(src) / name
        if not s.exists():
            continue
        d = dst / name
        if s.is_dir():
            shutil.copytree(s, d, dirs_exist_ok=True)
        else:
            shutil.copy2(s, d)
    st = dst / "settings.json"
    if st.exists():  # the bench talks to the hub itself; the old announcer must stay off
        data = json.loads(st.read_text())
        data.update(hub_url="", hub_key="")
        st.write_text(json.dumps(data, indent=1))
    print("Skopiowano do", dst)
    return 0


def desktop() -> int:
    """One process for a desktop without systemd (Windows): the link to the hub
    and the window in a background thread, the tray icon in the main thread.
    A second start only opens the window of the one already running."""
    import logging.handlers
    import socket
    import threading
    import webbrowser

    from .local import port

    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port())) == 0:
            webbrowser.open(f"http://127.0.0.1:{port()}/")
            return 0
    config.DATA.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(config.DATA / "bench.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    # pythonw has no console: anything that writes to it must not fail.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")  # noqa: SIM115

    def link_thread() -> None:
        try:
            asyncio.run(serve())
        except BaseException:  # noqa: BLE001 — without a console this is the only trace
            logging.getLogger("hobbylab-bench").exception("połączenie z hubem i okno programu padły")

    threading.Thread(target=link_thread, daemon=True, name="hub-link").start()
    from .tray import Tray

    return Tray(own_service=True).run()


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per relayed call is noise
    cmd = argv[0] if argv else "run"
    if cmd == "pair" and len(argv) >= 3:
        return pair(argv[1], argv[2], argv[3] if len(argv) > 3 else "")
    if cmd == "devices":
        print(json.dumps(discover.devices(), indent=1, ensure_ascii=False))
        return 0
    if cmd == "migrate-ictester":
        return migrate_ictester(*(argv[1:2]))
    if cmd == "run":
        asyncio.run(serve())
        return 0
    if cmd == "tray":
        from .tray import main as tray

        return tray()
    if cmd == "desktop":  # Windows: link, window and icon in one process (step 9.4)
        return desktop()
    if cmd == "open":  # the applications-menu entry
        from .tray import open_program

        return open_program()
    if cmd == "window":
        import webbrowser

        from .local import port

        webbrowser.open(f"http://127.0.0.1:{port()}/")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
