"""The tray icon (ADR-031): state and numbers at a glance, the few buttons worth a click.

A separate small process started with the desktop; the link to the hub is the
service (`hobbylab-bench run`) and works without a desktop. The icon only
reads the service's window API on 127.0.0.1 and sends its buttons there.

The menu opens with what matters (Piotr, 2026-11-16): is it ready, how much
waits per kind, how many rounds today out of the daily limit — so nobody
presses "run" on 100 000 items blind and the subscription goes with it.
There is no "hide the icon": a hidden icon cannot be found again.

Colour of the whole square (seen on a dark and a light bar): green = ready,
amber = the assistant is working, grey = paused or another computer runs the
assistant, red = no link to the hub, Claude Code not ready, or the service down.
"""

import json
import locale
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime

from . import config as _config
from . import local

PL = (str(_config.load().get("language") or "") or os.environ.get("LANG") or locale.getlocale()[0] or "").lower().startswith("pl")
TXT = {
    "title": ("HobbyLab Bench", "Stanowisko HobbyLab"),
    "window": ("Program window…", "Okno programu…"),
    "hub": ("Open the hub", "Otwórz hub"),
    "run_recognize": ("Check new parts ({n} waiting)", "Sprawdź nowe części (czeka {n})"),
    "run_datasheets": ("Fetch missing datasheets ({n} waiting, {per} per round)",
                       "Pobierz brakujące datasheety (czeka {n}, {per} na przebieg)"),
    "pause": ("Pause the assistant", "Wstrzymaj asystenta"),
    "quit_all": ("Close the program (back from the Start menu)", "Zamknij program (wraca z menu Start)"),
    "no_service": ("The bench program is not running", "Program stanowiska nie działa"),
    "unpaired": ("Not paired with a hub — open the program window", "Niesparowane z hubem — otwórz okno programu"),
    "offline": ("No connection to the hub", "Brak połączenia z hubem"),
    "no_claude": ("Claude Code not ready", "Claude Code nie jest gotowy"),
    "working": ("Working: {k}", "Pracuje: {k}"),
    "paused": ("Assistant paused", "Asystent wstrzymany"),
    "other": ("Another computer runs the assistant", "Asystenta uruchamia inny komputer"),
    "ready": ("Ready · Claude Code {v}", "Gotowy · Claude Code {v}"),
    "count": ("{k}: {n} waiting · today {d}/{of} rounds", "{k}: czeka {n} · dziś {d}/{of} przebiegów"),
    "next": ("Next round: {at} ({k})", "Następny przebieg: {at} ({k})"),
    "last": ("Last: {s}", "Ostatnio: {s}"),
    "done": ("Assistant finished: {s}", "Asystent skończył: {s}"),
    "k_recognize": ("Photos to recognise", "Zdjęcia do rozpoznania"),
    "k_rate": ("Usefulness ratings", "Oceny przydatności"),
    "k_enrich": ("Supplier data, datasheets", "Dane od dostawców, datasheety"),
    "k_pinout": ("Module descriptions", "Opisy modułów"),
    "k_project_draft": ("Project drafts", "Szkice projektów"),
    "k_review": ("Parts to analyse again", "Części do ponownej analizy"),
    "w_started": ("The assistant has started.", "Asystent ruszył."),
    "w_after_current": ("After the current round.", "Po bieżącym przebiegu."),
    "w_nothing": ("Nothing waits.", "Nic nie czeka."),
    "w_paused": ("The assistant is paused.", "Asystent jest wstrzymany."),
    "w_daily_limit": ("Today's limit of rounds is used up — the jobs wait for tomorrow.",
                      "Dzisiejszy limit przebiegów wyczerpany — zlecenia czekają do jutra."),
    "w_no_bench": ("No computer runs the assistant — tick it in the program window.",
                   "Żaden komputer nie uruchamia asystenta — zaznacz to w oknie programu."),
    "w_no_agent": ("Claude Code is not ready.", "Claude Code nie jest gotowy."),
    "w_offline": ("The assistant computer is offline.", "Komputer asystenta jest offline."),
    "created": ("Asked for {n} parts. ", "Zlecone dla {n} części. "),
}
COLOURS = {"green": (36, 150, 100), "amber": (226, 150, 30), "grey": (128, 124, 116), "red": (205, 70, 45)}
ORDER = ("recognize", "rate", "enrich", "pinout", "project_draft", "review")


def t(key: str, **values) -> str:
    text = TXT.get(key, (key, key))[1 if PL else 0]
    return text.format(**values) if values else text


def base() -> str:
    return f"http://127.0.0.1:{local.port()}"


def call(method: str, path: str, body: dict | None = None, timeout: float = 8) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base() + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=timeout).read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read()).get("detail")
        except ValueError:
            detail = ""
        raise RuntimeError(detail or str(exc)) from exc


ICON = None  # the running pystray icon, for notifications on Windows


def notify(text: str) -> None:
    if shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", t("title"), t("title"), text])
    elif ICON is not None and getattr(ICON, "HAS_NOTIFICATION", False):
        try:
            ICON.notify(text, t("title"))
        except Exception:  # noqa: BLE001 — a missed balloon is not worth a crash
            pass


def picture(colour: str):
    """The whole square in the state colour with a white H: visible on a dark
    GNOME bar and on a light Windows taskbar alike."""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, 62, 62), radius=14, fill=(*COLOURS[colour], 255))
    white = (255, 255, 255, 255)
    d.rectangle((15, 13, 24, 51), fill=white)
    d.rectangle((40, 13, 49, 51), fill=white)
    d.rectangle((15, 28, 49, 36), fill=white)
    return img


def short_time(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%H:%M")
    except (TypeError, ValueError):
        return ""


# --- the program in the applications menu -----------------------------------------

def install_menu_entry() -> None:
    """Linux: an entry in the applications menu (opens the window and starts the
    icon if it is not running) and the icon file it shows."""
    if os.name == "nt":
        ico = _config.DATA / "hobbylab-bench.ico"
        _config.DATA.mkdir(parents=True, exist_ok=True)
        picture("green").save(ico, sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
        return
    if not sys.platform.startswith("linux"):
        return
    data = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local" / "share")
    icon = data / "icons" / "hobbylab-bench.png"
    icon.parent.mkdir(parents=True, exist_ok=True)
    picture("green").resize((128, 128)).save(icon)
    workdir = pathlib.Path(__file__).resolve().parent.parent
    entry = data / "applications" / "hobbylab-bench.desktop"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(
        "[Desktop Entry]\nType=Application\nName=HobbyLab Bench\n"
        f"Name[pl]=Stanowisko HobbyLab\nComment=HobbyLab Hub: bench and assistant\n"
        f"Exec=sh -c 'cd {workdir} && exec {sys.executable} -m hobbylab_bench open'\n"
        f"Icon={icon}\nTerminal=false\nCategories=Utility;Electronics;\n"
    )


def tray_running() -> bool:
    lock = _config.DATA / "tray.lock"
    if not sys.platform.startswith("linux"):
        return False
    import fcntl

    lock.parent.mkdir(parents=True, exist_ok=True)
    with open(lock, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
    return False


def open_program() -> int:
    """The applications-menu entry: start the icon if it is not there, open the window."""
    if not tray_running():
        workdir = pathlib.Path(__file__).resolve().parent.parent
        subprocess.Popen([sys.executable, "-m", "hobbylab_bench", "tray"], cwd=workdir,
                         start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    webbrowser.open(base() + "/")
    return 0


class Tray:
    def __init__(self, own_service: bool = False) -> None:
        self.own_service = own_service  # Windows: the link runs in this process
        self.status: dict | None = None
        self.colour = ""
        self.seen = ""
        self.was_running = None
        self.opened_window = False
        self.icon = None
        self.lock = None

    # --- state ---------------------------------------------------------------------

    def read(self) -> None:
        try:
            self.status = call("GET", "/api/status")
        except (OSError, RuntimeError, ValueError):
            self.status = None
        running = (self.status or {}).get("running")
        if self.was_running and not running:
            last = ((self.status or {}).get("hub") or {}).get("last") or {}
            notify(t("done", s=last.get("summary") or last.get("state") or "—"))
        self.was_running = running
        if self.status and not self.status.get("paired") and not self.opened_window:
            self.opened_window = True
            self.open_window()
        colour, _ = self.describe(self.status)
        seen = json.dumps([colour, self.lines()], ensure_ascii=False)
        if seen != self.seen and self.icon is not None:
            self.seen = seen
            if colour != self.colour:
                self.colour = colour
                self.icon.icon = picture(colour)
            self.icon.title = f"{t('title')} — {self.describe(self.status)[1]}"
            self.icon.update_menu()

    @staticmethod
    def describe(s: dict | None) -> tuple[str, str]:
        if s is None:
            return "red", t("no_service")
        if not s.get("paired") or s.get("link_error") == "unpaired":
            return "red", t("unpaired")
        if not s.get("connected"):
            return "red", t("offline")
        hub = s.get("hub") or {}
        if s.get("running"):
            return "amber", t("working", k=t("k_" + s["running"]["kind"]))
        if not hub.get("is_assistant"):
            return "grey", t("other")
        if not (s.get("assistant") or {}).get("ok"):
            return "red", t("no_claude")
        if hub.get("paused"):
            return "grey", t("paused")
        return "green", t("ready", v=(s.get("assistant") or {}).get("version") or "")

    def lines(self) -> list[str]:
        """The information block at the top of the menu."""
        s = self.status
        out = [("● " if s and s.get("connected") else "○ ") + self.describe(s)[1]]
        hub = (s or {}).get("hub") or {}
        pending = hub.get("pending") or {}
        today = hub.get("today") or {}
        per_day = hub.get("per_day") or {}
        for kind in ORDER:
            if kind not in pending:
                continue
            if kind in ("pinout", "project_draft", "review") and not pending[kind]:
                continue  # asked for one at a time — shown only when something waits
            out.append(t("count", k=t("k_" + kind), n=pending[kind], d=today.get(kind, 0), of=per_day.get(kind, "—")))
        nexts = [(short_time(at), kind) for kind, at in (hub.get("next") or {}).items() if at and pending.get(kind)]
        if nexts:
            at, kind = min(nexts, key=lambda x: (hub["next"][x[1]]))
            out.append(t("next", at=at, k=t("k_" + kind)))
        last = hub.get("last") or {}
        if last.get("summary"):
            text = last["summary"].replace("\n", " ")
            out.append(t("last", s=text[:70] + ("…" if len(text) > 70 else "")))
        return out

    def loop(self) -> None:
        while True:
            self.read()
            time.sleep(5)

    # --- buttons -------------------------------------------------------------------

    def open_window(self, *_):
        webbrowser.open(base() + "/")

    def open_hub(self, *_):
        url = (self.status or {}).get("hub_url")
        if url:
            webbrowser.open(url.rstrip("/") + "/hub/")

    def hub_op(self, op: str, **fields) -> None:
        def go():
            try:
                out = call("POST", "/api/hub", {"op": op, **fields}, timeout=40)
                head = t("created", n=out["created"]) if "created" in out else ""
                if "status" in out:
                    notify(head + t("w_" + out["status"]))
            except (OSError, RuntimeError, ValueError) as exc:
                notify(str(exc))
            self.read()

        threading.Thread(target=go, daemon=True).start()

    def pending(self, kind: str) -> int:
        return int((((self.status or {}).get("hub") or {}).get("pending") or {}).get(kind) or 0)

    def is_assistant(self) -> bool:
        return bool(((self.status or {}).get("hub") or {}).get("is_assistant"))

    def paused(self, *_) -> bool:
        return bool(((self.status or {}).get("hub") or {}).get("paused"))

    def toggle_pause(self, *_):
        self.hub_op("pause", paused=not self.paused())

    def menu_items(self):
        from pystray import Menu, MenuItem

        connected = bool((self.status or {}).get("connected"))
        hub = (self.status or {}).get("hub") or {}
        per = (hub.get("limit") or {}).get("enrich", "—")
        info = [MenuItem(line, None, enabled=False) for line in self.lines()]
        return [
            *info,
            Menu.SEPARATOR,
            MenuItem(t("run_recognize", n=self.pending("recognize")),
                     lambda *_: self.hub_op("run", kind="recognize"),
                     enabled=connected and self.pending("recognize") > 0),
            MenuItem(t("run_datasheets", n=self.pending("enrich"), per=per),
                     lambda *_: self.hub_op("datasheets"), enabled=connected),
            MenuItem(t("pause"), self.toggle_pause, checked=lambda *_: self.paused(),
                     enabled=connected and self.is_assistant()),
            Menu.SEPARATOR,
            MenuItem(t("window"), self.open_window, default=True),
            MenuItem(t("hub"), self.open_hub, enabled=connected),
            # Windows: the icon is the program — closing it stops the link too, so it
            # says so; the Start menu entry brings it back. Linux has no such item.
            *([Menu.SEPARATOR, MenuItem(t("quit_all"), lambda icon, *_: icon.stop())] if self.own_service else []),
        ]

    def run(self) -> int:
        if sys.platform.startswith("linux"):
            import fcntl

            _config.DATA.mkdir(parents=True, exist_ok=True)
            self.lock = open(_config.DATA / "tray.lock", "a")  # noqa: SIM115 — held for the life of the icon
            try:
                fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return 0  # one icon is enough
            os.environ.setdefault("PYSTRAY_BACKEND", "appindicator")
        try:
            install_menu_entry()
        except OSError:
            pass
        import pystray
        from pystray import Menu

        global ICON
        self.colour = self.describe(None)[0]
        self.icon = pystray.Icon("hobbylab-bench", picture(self.colour), t("title"), Menu(self.menu_items))
        ICON = self.icon
        threading.Thread(target=self.loop, daemon=True).start()
        self.icon.run()
        return 0


def main() -> int:
    return Tray().run()
