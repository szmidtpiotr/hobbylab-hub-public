"""Battery tester driver: an Atorch DL24P electronic load on USB serial
(stage 14.2 of the HobbyLab Hub plan, ADR-041).

The DL24P talks the PX100 protocol over a CH340 serial port (9600 8N1):

  request  B1 B2 <cmd> <d1> <d2> B6
  reply    CA CB <3 bytes big-endian> CE CF   (queries only; setters do not reply)

Setters: 01 load on/off (d1), 02 current (d1 A, d2 hundredths), 03 cut-off
voltage (d1 V, d2 hundredths), 04 time limit (d1 d2 = seconds big-endian,
rounded down to minutes by the load — checked on the bench PC 2026-11-18), 05 reset
counters. Queries: 10 on, 11 mV, 12 mA, 13 time (hh mm ss bytes), 14 mAh,
15 energy (Wh × 1000), 16 temperature °C, 17 set current (hundredths A),
18 cut-off (hundredths V), 19 time LEFT of the limit (hh mm ss bytes;
equals the limit while the time counter is zero).

Many boards at the bench are CH340 too (Riden on USB, ESP, Arduino), and their
by-id names are the same. The driver only opens the port the hub assigned to
it, recognises the DL24 by its `CA CB` reply, and sends nothing more to a port
that did not answer like one.

A capacity test takes hours. The run lives in the driver's data folder
(`battery/run.json` + CSV), not in the browser and not in the hub: closing the
screen or restarting this program does not stop it, and the DL24 discharges on
its own anyway. When the load switches off, the driver works out why, keeps
the result and sends it to the hub (retrying until the hub takes it).

Loopback HTTP API (the hub calls it through the bench link):

  GET  /api/status        {ok, port, detected, error, live{...}, run{...}|null}
  GET  /api/run/samples   {samples: [[t_s, mV, mA, mAh], ...]}
  GET  /api/run/csv       the run's CSV
  POST /api/start         {current_a, cutoff_v, unit_id, part_id, unit_label} → {ok, run} | 409 {error}
  POST /api/stop          load off now → {ok, run}
  POST /api/quick         {cutoff_v, low_a?, high_a?} → {rest_mv, v1_mv, i1_ma, v2_mv, i2_ma, ir_mohm} (about 10 s)
  POST /api/clear         forget a finished run (after the hub has its result)
  POST /api/sweep         {max_a, min_v, start_a?, step_a?, dwell_s?} → {rest_mv, points[[set mA, mA, mV]], reason}
  GET  /api/sweep/progress  {active, rest_mv, points} of the sweep running now (the live chart)
  POST /api/detect        try the port again (after a "not a DL24" answer)
"""

from __future__ import annotations

import csv
import json
import logging
import threading
import time
import urllib.parse
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import Driver, free_port

log = logging.getLogger("hobbylab-bench")

Q_ON, Q_MV, Q_MA, Q_TIME, Q_MAH, Q_ENERGY, Q_TEMP, Q_ISET, Q_CUTOFF, Q_TIMER = (
    0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19)
S_LOAD, S_CURRENT, S_CUTOFF, S_TIMER, S_RESET = 0x01, 0x02, 0x03, 0x04, 0x05

SAMPLE_EVERY_S = 5
OFF_READS_TO_END = 3  # a single "off" reply is not trusted (the logger learned that)
MAX_TIMER_S = 65520  # 18:12:00 — the longest limit the load takes (whole minutes)
REMOVED_MV = 500  # below this at the end: the cell was taken out
CUTOFF_MARGIN_MV = 60  # the last voltage under load this close to the cut-off: ended at the cut-off
HOT_C = 80  # the load's own over-temperature protection is around here
CURRENT_TOLERANCE = 0.10
LIMITS = {"current_a": (0.05, 5.0), "cutoff_v": (0.8, 30.0)}
RESULT_RETRY_S = 30
QUICK_MAX_A = 2.0  # the current step of the quick assessment stays gentle
QUICK_SETTLE_S = 2.0
SWEEP_MAX_A = 5.0
SWEEP_MAX_W = 65.0  # a charger test stays within what the load and the leads take easily


def hms(value: int | None) -> int | None:
    """Time replies are three bytes hh mm ss — seconds."""
    if value is None:
        return None
    return ((value >> 16) & 0xFF) * 3600 + ((value >> 8) & 0xFF) * 60 + (value & 0xFF)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Dl24Port:
    """One serial port that should be a DL24. `opener` makes the serial object
    (tests hand in a simulator)."""

    def __init__(self, path: str, opener=None) -> None:
        self.path = path
        self.opener = opener or self._serial
        self.s = None
        self.lock = threading.Lock()

    @staticmethod
    def _serial(path: str):
        import serial

        return serial.Serial(path, 9600, timeout=0.2)

    def open(self) -> None:
        self.close()
        self.s = self.opener(self.path)
        time.sleep(0.3)

    def close(self) -> None:
        if self.s is not None:
            try:
                self.s.close()
            except Exception:  # noqa: BLE001 — closing a dead port
                pass
            self.s = None

    def _send(self, cmd: int, a: int = 0, b: int = 0) -> None:
        self.s.reset_input_buffer()
        self.s.write(bytes([0xB1, 0xB2, cmd, a & 0xFF, b & 0xFF, 0xB6]))

    def query(self, cmd: int, tries: int = 3) -> int | None:
        with self.lock:
            if self.s is None:
                return None
            try:
                for _ in range(tries):
                    self._send(cmd)
                    buf, end = b"", time.monotonic() + 0.8
                    while time.monotonic() < end:
                        buf += self.s.read(32)
                        i = buf.find(b"\xca\xcb")
                        if i >= 0 and len(buf) >= i + 7 and buf[i + 5:i + 7] == b"\xce\xcf":
                            return int.from_bytes(buf[i + 2:i + 5], "big")
            except (OSError, ValueError) as exc:
                # The USB device went away (seen 2026-11-19: the DL24 dropped off
                # USB for 7 s under a 1.9 A load). Deaf: the loop reopens the port.
                log.warning("battery: port %s: %s", self.path, exc)
            except Exception as exc:  # noqa: BLE001 — serial.SerialException and kin
                log.warning("battery: port %s: %s", self.path, exc)
            return None

    def set(self, cmd: int, a: int = 0, b: int = 0) -> None:
        with self.lock:
            if self.s is None:
                raise OSError("port zamknięty")
            self._send(cmd, a, b)
        time.sleep(0.5)

    def is_dl24(self) -> bool:
        return self.query(Q_MV) is not None

    def live(self) -> dict | None:
        """Everything the screen shows; None when the load does not answer."""
        names = (("on", Q_ON), ("mv", Q_MV), ("ma", Q_MA), ("time", Q_TIME), ("mah", Q_MAH),
                 ("energy", Q_ENERGY), ("temp", Q_TEMP), ("iset", Q_ISET), ("cutoff", Q_CUTOFF),
                 ("timer", Q_TIMER))
        first = self.query(Q_ON)
        if first is None:  # deaf or gone: do not spend 30 s asking the rest
            return None
        out = {"on": first, **{name: self.query(cmd) for name, cmd in names[1:]}}
        out["time_s"], out["timer_s"] = hms(out.pop("time")), hms(out.pop("timer"))
        return out


class BatteryDriver(Driver):
    name = "battery"

    def __init__(self, opener=None, data_dir: Path | None = None, sender=None, sleep=time.sleep) -> None:
        super().__init__()
        from .. import config

        self.opener = opener
        self.dir = Path(data_dir or config.DATA / "battery")
        self.sender = sender or self._send_result
        self.sleep = sleep
        self.port: Dl24Port | None = None
        self.detected = False
        self.rejected = False  # the port answered, but not like a DL24
        self.known_dl24 = False  # this port has been a DL24 (a lost one is retried)
        self.server = None
        self.run: dict | None = None
        self.sweep_live: dict = {"active": False, "points": [], "rest_mv": None}
        self.last: dict | None = None
        self.stop_flag = threading.Event()
        self.thread: threading.Thread | None = None
        self.state_lock = threading.Lock()

    # --- run file -----------------------------------------------------------------

    @property
    def run_file(self) -> Path:
        return self.dir / "run.json"

    def save_run(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.run_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.run, ensure_ascii=False, indent=1))
        tmp.replace(self.run_file)

    def load_run(self) -> None:
        try:
            self.run = json.loads(self.run_file.read_text())
        except (OSError, ValueError):
            self.run = None

    def csv_path(self, run: dict) -> Path:
        return self.dir / f"{run['id']}.csv"

    def append_sample(self, live: dict) -> None:
        path = self.csv_path(self.run)
        new = not path.exists()
        with path.open("a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "on", "mV", "mA", "mAh", "energy_raw", "temp_C"])
            w.writerow([_now(), live["on"], live["mv"], live["ma"], live["mah"], live["energy"], live["temp"]])

    def samples(self) -> list[list]:
        if not self.run or not self.csv_path(self.run).exists():
            return []
        out = []
        start = None
        with self.csv_path(self.run).open() as f:
            for row in csv.DictReader(f):
                try:
                    at = datetime.fromisoformat(row["time"]).timestamp()
                except ValueError:
                    continue
                start = start or at
                out.append([round(at - start), int(row["mV"] or 0), int(row["mA"] or 0), int(row["mAh"] or 0)])
        return out

    # --- device -------------------------------------------------------------------

    def connect(self) -> bool:
        """Open the assigned port and check it is a DL24. A port that does not
        answer like one is closed and left alone."""
        if not self.paths:
            self.error = "nie wybrano portu DL24 w hubie"
            return False
        self.port = self.port or Dl24Port(self.paths[0], self.opener)
        try:
            self.port.open()
        except Exception as exc:  # noqa: BLE001 — unplugged, no permission
            self.port.close()
            self.detected = False
            self.error = f"nie da się otworzyć portu: {exc}"
            return False
        if self.port.is_dl24():
            self.detected, self.error = True, ""
            self.known_dl24 = True
            running = bool(self.run and self.run.get("state") == "running")
            if not running and not self.sweep_live.get("active") and self.port.query(Q_ON) == 1:
                # Load on with no test of ours (a test cut off by a lost port):
                # nobody watches it, so it goes off.
                log.warning("battery: obciążenie włączone bez testu — wyłączam")
                try:
                    self.port.set(S_LOAD, 0)
                except Exception:  # noqa: BLE001
                    pass
            return True
        self.port.close()
        self.detected = False
        if self.known_dl24:
            # It was a DL24 on this port: it dropped off USB or is restarting.
            # Keep trying every 5 s (bytes go only to a port that was a DL24).
            self.error = "DL24 przestał odpowiadać — próbuję połączyć się ponownie"
            return False
        # Not a DL24 (or switched off): leave the port alone until the person
        # asks again ("Check again" → /api/detect) or picks another port.
        self.rejected = True
        self.error = "na tym porcie nie odpowiada DL24 (brak odpowiedzi CA CB) — włącz DL24 i kliknij „Sprawdź ponownie”"
        return False

    def load_off_hard(self) -> None:
        """Switch the load off, reopening the port when the old one died."""
        for attempt in range(3):
            try:
                if attempt:
                    self.sleep(2)
                    self.port.open()
                self.port.set(S_LOAD, 0)
                if self.port.query(Q_ON) == 0:
                    return
            except Exception as exc:  # noqa: BLE001 — try again with a fresh port
                log.warning("battery: wyłączanie obciążenia, próba %d: %s", attempt + 1, exc)
        log.error("battery: NIE udało się potwierdzić wyłączenia obciążenia")

    def start(self, paths) -> None:
        self.paths = list(paths)
        self.load_run()
        self.connect()
        self.serve_http()
        self.thread = threading.Thread(target=self.loop, daemon=True, name="battery-loop")
        self.thread.start()

    def update(self, paths) -> None:
        if list(paths) != self.paths:
            self.paths = list(paths)
            if self.port:
                self.port.close()
            self.port = None
            self.detected = False
            self.rejected = False
            self.known_dl24 = False
            self.connect()

    def state(self) -> dict:
        return {"ok": self.ok, "error": self.error, "paths": self.paths}

    @property
    def ok(self) -> bool:
        return bool(self.base_url) and self.detected

    # --- the loop: sample, notice the end, send the result ------------------------

    def loop(self) -> None:
        offs = 0
        deaf = 0
        while not self.stop_flag.is_set():
            try:
                offs, deaf = self.tick(offs, deaf)
            except Exception:  # noqa: BLE001 — the loop must not die mid-test
                log.exception("battery: błąd pętli")
            self.sleep(SAMPLE_EVERY_S)

    def tick(self, offs: int, deaf: int) -> tuple[int, int]:
        running = bool(self.run and self.run.get("state") == "running")
        if not self.detected:
            # A port that was a DL24 in a running test is reopened; one that never
            # answered like a DL24 gets no more bytes.
            if (self.rejected and not running) or not self.connect():
                self.retry_result()
                return offs, deaf
        live = self.port.live()
        if live is None:
            # Deaf port (seen 2026-11-18): reopen it; the load keeps discharging.
            deaf += 1
            if deaf >= 2:
                log.warning("battery: DL24 nie odpowiada, otwieram port od nowa")
                self.detected = False
                self.connect()
                deaf = 0
            return offs, deaf
        self.last = {**live, "at": _now()}
        with self.state_lock:
            run = self.run
            if run and run.get("state") == "running":
                self.append_sample(live)
                limit = run.get("temp_max_c")
                if live["on"] and limit and (live["temp"] or 0) >= limit and not run.get("hot_stop"):
                    # The type's temperature limit (stage 14.3): load off, reason kept.
                    run["hot_stop"] = True
                    log.warning("battery: %s °C ≥ %s °C — wyłączam obciążenie", live["temp"], limit)
                    try:
                        self.port.set(S_LOAD, 0)
                    except Exception:  # noqa: BLE001 — the next reading tries again
                        run["hot_stop"] = False
                if live["on"]:
                    run["min_loaded_mv"] = min(run.get("min_loaded_mv") or live["mv"], live["mv"])
                    run["last_loaded_mv"] = live["mv"]
                    run["max_temp"] = max(run.get("max_temp") or 0, live["temp"] or 0)
                    offs = 0
                else:
                    offs += 1
                    if offs >= OFF_READS_TO_END:
                        self.finish(live)
                        offs = 0
                run["live"] = self.last
                self.save_run()
        self.retry_result()
        return offs, 0

    def outcome(self, live: dict) -> str:
        run = self.run
        if run.get("hot_stop"):
            return "protection"
        if run.get("stop_requested"):
            return "user_stop"
        if (live.get("mv") or 0) < REMOVED_MV:
            # A power bank ends by switching its output off: that is its result.
            return "source_off" if run.get("kind") == "powerbank" else "removed"
        loaded = run.get("last_loaded_mv")
        if loaded is not None and loaded <= run["cutoff_v"] * 1000 + CUTOFF_MARGIN_MV:
            return "cutoff"
        # Query 19 gives the time LEFT of the limit (checked on the bench PC 2026-11-18:
        # 18:01 left after 11 min of a 18:12 limit), not the limit itself.
        if live.get("timer_s") is not None and live["timer_s"] <= 60:
            return "time_limit"
        if (run.get("max_temp") or 0) >= HOT_C:
            return "protection"
        return "unknown"

    def finish(self, live: dict) -> None:
        run = self.run
        run["state"] = "finished"
        run["finished_at"] = _now()
        run["outcome"] = self.outcome(live)
        run["result"] = {
            "mah": live.get("mah"),
            "wh": (live.get("energy") or 0) / 1000,
            "duration_s": live.get("time_s"),
            "max_temp": run.get("max_temp"),
        }
        run["sent"] = False
        log.info("battery: koniec testu %s — %s, %s mAh", run.get("unit_label"), run["outcome"], live.get("mah"))

    def retry_result(self) -> None:
        run = self.run
        if not run or run.get("state") != "finished" or run.get("sent"):
            return
        if time.time() - (run.get("last_try") or 0) < RESULT_RETRY_S:
            return
        run["last_try"] = time.time()
        try:
            data = self.csv_path(run).read_bytes() if self.csv_path(run).exists() else b""
            self.sender(run, data)
            run["sent"] = True
            run["sent_at"] = _now()
            run["send_error"] = ""
        except Exception as exc:  # noqa: BLE001 — the hub may be away: try later
            run["send_error"] = str(exc) or type(exc).__name__
        self.save_run()

    def _send_result(self, run: dict, data: bytes) -> None:
        import base64

        import httpx

        from .. import config

        cfg = config.load()
        url = cfg["hub_url"].rstrip("/") + "/api/hub/bench/battery/result"
        body = {k: v for k, v in run.items() if k not in ("live", "last_try", "send_error")}
        body["csv_b64"] = base64.b64encode(data).decode()
        resp = httpx.post(url, json=body, headers={"Authorization": f"Bearer {cfg['token']}"}, timeout=30)
        if resp.status_code >= 400:
            raise RuntimeError(f"hub {resp.status_code}: {resp.text[:200]}")

    # --- start and stop -------------------------------------------------------------

    def begin(self, spec: dict) -> tuple[int, dict]:
        """Start a capacity test. Any doubt: load off, refuse, say why."""
        with self.state_lock:
            if self.run and self.run.get("state") == "running":
                return 409, {"error": "test już trwa — najpierw go zatrzymaj"}
            if self.run and self.run.get("state") == "finished" and not self.run.get("sent"):
                return 409, {"error": "poprzedni wynik nie dotarł jeszcze do huba — spróbuj za chwilę"}
            if not self.detected:
                return 409, {"error": self.error or "DL24 nie jest podłączony"}
            try:
                current = float(spec["current_a"])
                cutoff = float(spec["cutoff_v"])
                unit_id = int(spec["unit_id"])
            except (KeyError, TypeError, ValueError):
                return 400, {"error": "potrzebne: current_a, cutoff_v, unit_id"}
            for key, value in (("current_a", current), ("cutoff_v", cutoff)):
                low, high = LIMITS[key]
                if not low <= value <= high:
                    return 400, {"error": f"{key} poza zakresem {low}–{high}"}
            port = self.port
            try:
                port.set(S_LOAD, 0)
                rest = port.query(Q_MV)
                if rest is None:
                    return 409, {"error": "DL24 nie odpowiada"}
                if rest < REMOVED_MV:
                    return 409, {"error": "brak ogniwa albo brak styku (napięcie bliskie zera)", "mv": rest}
                if rest <= cutoff * 1000 + 50:
                    return 409, {"error": "napięcie ogniwa jest już przy progu odcięcia — ogniwo rozładowane, najpierw je naładuj", "mv": rest}
                port.set(S_RESET)
                port.set(S_CURRENT, int(current), round(current * 100) % 100)
                port.set(S_CUTOFF, int(cutoff), round(cutoff * 100) % 100)
                port.set(S_TIMER, MAX_TIMER_S >> 8, MAX_TIMER_S & 0xFF)
                checks = {
                    "prąd zadany": (port.query(Q_ISET), round(current * 100)),
                    "próg odcięcia": (port.query(Q_CUTOFF), round(cutoff * 100)),
                    "licznik mAh": (port.query(Q_MAH), 0),
                    "licznik czasu": (hms(port.query(Q_TIME)), 0),
                    "limit czasu": (hms(port.query(Q_TIMER)), MAX_TIMER_S),
                }
                wrong = [f"{name}: {got} zamiast {want}" for name, (got, want) in checks.items() if got != want]
                if wrong:
                    port.set(S_LOAD, 0)
                    return 409, {"error": "DL24 nie przyjął ustawień — " + "; ".join(wrong)}
                port.set(S_LOAD, 1)
                self.sleep(2)
                on, ma = port.query(Q_ON), port.query(Q_MA)
                if on != 1 or ma is None or abs(ma - current * 1000) > current * 1000 * CURRENT_TOLERANCE:
                    port.set(S_LOAD, 0)
                    return 409, {"error": f"obciążenie nie płynie jak trzeba (wł.={on}, prąd={ma} mA zamiast {round(current * 1000)}) — wyłączone"}
            except Exception as exc:  # noqa: BLE001 — anything odd: load off
                self.load_off_hard()
                return 409, {"error": f"start przerwany: {exc}"}
            run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
            self.run = {
                "id": run_id, "state": "running", "started_at": _now(),
                "unit_id": unit_id, "part_id": spec.get("part_id"), "unit_label": spec.get("unit_label") or "",
                "current_a": current, "cutoff_v": cutoff, "start_mv": rest,
                "timer_s": MAX_TIMER_S, "expected_mah": spec.get("expected_mah"),
                "temp_max_c": spec.get("temp_max_c"), "type": spec.get("type"), "kind": spec.get("kind") or "capacity", "cells": spec.get("cells"),
                "label_mah": spec.get("label_mah"),
            }
            self.save_run()
            log.info("battery: start testu %s, %.2f A do %.2f V, start %d mV", self.run["unit_label"], current, cutoff, rest)
            return 200, {"ok": True, "run": self.run}

    def quick(self, spec: dict) -> tuple[int, dict]:
        """Quick assessment (stage 14.3): rest voltage and internal resistance from
        a current step — `low_a` for a few seconds, then `high_a`, load off.
        R = ΔV / ΔI. The voltage is read at the DL24's terminals, so R includes
        the leads and the holder. Takes about 10 s; any doubt: load off."""
        with self.state_lock:
            if self.run and self.run.get("state") == "running":
                return 409, {"error": "trwa test pojemności — szybka ocena po jego końcu"}
            if not self.detected:
                return 409, {"error": self.error or "DL24 nie jest podłączony"}
            try:
                low = float(spec.get("low_a", 0.2))
                high = float(spec.get("high_a", 1.0))
                cutoff = float(spec["cutoff_v"])
            except (KeyError, TypeError, ValueError):
                return 400, {"error": "potrzebne: cutoff_v (i opcjonalnie low_a, high_a)"}
            if not (0.05 <= low < high <= QUICK_MAX_A) or not LIMITS["cutoff_v"][0] <= cutoff <= LIMITS["cutoff_v"][1]:
                return 400, {"error": f"prądy 0,05 ≤ niski < wysoki ≤ {QUICK_MAX_A} A, odcięcie w zakresie"}
            port = self.port

            def steady(n: int = 3) -> tuple[float, float]:
                vs, is_ = [], []
                for _ in range(n):
                    mv, ma = port.query(Q_MV), port.query(Q_MA)
                    if mv is None or ma is None:
                        raise OSError("DL24 przestał odpowiadać")
                    vs.append(mv)
                    is_.append(ma)
                    self.sleep(0.3)
                return sum(vs) / n, sum(is_) / n

            try:
                port.set(S_LOAD, 0)
                self.sleep(QUICK_SETTLE_S)
                rest = port.query(Q_MV)
                if rest is None:
                    return 409, {"error": "DL24 nie odpowiada"}
                if rest < REMOVED_MV:
                    return 409, {"error": "brak ogniwa albo brak styku (napięcie bliskie zera)", "mv": rest}
                if rest <= cutoff * 1000 + 50:
                    return 409, {"error": "napięcie ogniwa jest przy progu odcięcia — ogniwo rozładowane", "mv": rest}
                port.set(S_CUTOFF, int(cutoff), round(cutoff * 100) % 100)
                port.set(S_CURRENT, int(low), round(low * 100) % 100)
                port.set(S_LOAD, 1)
                self.sleep(QUICK_SETTLE_S)
                v1, i1 = steady()
                port.set(S_CURRENT, int(high), round(high * 100) % 100)
                self.sleep(QUICK_SETTLE_S)
                v2, i2 = steady()
                port.set(S_LOAD, 0)
            except Exception as exc:  # noqa: BLE001 — anything odd: load off
                self.load_off_hard()
                return 409, {"error": f"szybka ocena przerwana: {exc}"}
            if i2 - i1 < (high - low) * 1000 * 0.5:
                return 409, {"error": f"prąd nie wzrósł jak trzeba ({round(i1)} → {round(i2)} mA) — sprawdź styk ogniwa"}
            ir = (v1 - v2) / (i2 - i1) * 1000
            return 200, {"ok": True, "rest_mv": rest, "v1_mv": round(v1), "i1_ma": round(i1),
                         "v2_mv": round(v2), "i2_ma": round(i2), "ir_mohm": round(ir, 1)}

    def sweep(self, spec: dict) -> tuple[int, dict]:
        """`_sweep` with its steps visible while it runs (`/api/sweep/progress`)."""
        self.sweep_live = {"active": True, "points": [], "rest_mv": None}
        try:
            return self._sweep(spec)
        finally:
            self.sweep_live["active"] = False

    def _sweep(self, spec: dict) -> tuple[int, dict]:
        """Charger test (stage 14.6): the current rises in steps until the
        voltage falls below `min_v`, the current stops following (the source
        gave up), `max_a` or the power limit is reached. Load off at the end.
        Returns every step [set mA, measured mA, mV] and why it stopped."""
        with self.state_lock:
            if self.run and self.run.get("state") == "running":
                return 409, {"error": "trwa test pojemności"}
            if not self.detected:
                return 409, {"error": self.error or "DL24 nie jest podłączony"}
            try:
                start = float(spec.get("start_a", 0.1))
                step = float(spec.get("step_a", 0.1))
                top = float(spec["max_a"])
                min_v = float(spec["min_v"])
                dwell = float(spec.get("dwell_s", 2.0))
            except (KeyError, TypeError, ValueError):
                return 400, {"error": "potrzebne: max_a, min_v (i opcjonalnie start_a, step_a, dwell_s)"}
            if not (0.05 <= start <= top <= SWEEP_MAX_A and 0.05 <= step <= 1.0 and 0.8 <= min_v <= 30 and 0.5 <= dwell <= 10):
                return 400, {"error": f"prąd 0,05–{SWEEP_MAX_A} A, krok 0,05–1 A, napięcie 0,8–30 V, postój 0,5–10 s"}
            port = self.port
            points: list[list[int]] = self.sweep_live["points"]  # shared: the screen draws it live
            reason = "max_current"
            try:
                port.set(S_LOAD, 0)
                self.sleep(QUICK_SETTLE_S)
                rest = port.query(Q_MV)
                self.sweep_live["rest_mv"] = rest
                if rest is None:
                    return 409, {"error": "DL24 nie odpowiada"}
                if rest < REMOVED_MV:
                    return 409, {"error": "brak napięcia — źródło nie jest podłączone albo wyłączone", "mv": rest}
                if rest < min_v * 1000:
                    return 409, {"error": f"bez obciążenia jest tylko {rest} mV, mniej niż {min_v} V", "mv": rest}
                # The DL24's own cut-off well below ours: our rule decides the end.
                low_cut = max(0.8, min_v - 0.5)
                port.set(S_CUTOFF, int(low_cut), round(low_cut * 100) % 100)
                current = start
                first = True
                while current <= top + 1e-9:
                    if current * rest / 1000 > SWEEP_MAX_W:
                        reason = "power_limit"
                        break
                    port.set(S_CURRENT, int(current), round(current * 100) % 100)
                    if first:
                        port.set(S_LOAD, 1)
                        first = False
                    self.sleep(dwell)
                    mv, ma = port.query(Q_MV), port.query(Q_MA)
                    if mv is None or ma is None:
                        raise OSError("DL24 przestał odpowiadać")
                    points.append([round(current * 1000), ma, mv])
                    if mv < REMOVED_MV:
                        reason = "source_off"
                        break
                    if mv < min_v * 1000:
                        reason = "voltage_drop"
                        break
                    if ma < current * 1000 * 0.8:
                        reason = "current_limit"
                        break
                    current = round(current + step, 3)
                port.set(S_LOAD, 0)
            except Exception as exc:  # noqa: BLE001 — anything odd: load off
                self.load_off_hard()
                return 409, {"error": f"test przerwany: {exc}", "points": points}
            return 200, {"ok": True, "rest_mv": rest, "points": points, "reason": reason}

    def halt(self) -> tuple[int, dict]:
        with self.state_lock:
            if not self.run or self.run.get("state") != "running":
                return 409, {"error": "żaden test nie trwa"}
            self.run["stop_requested"] = True
            self.save_run()
        try:
            self.port.set(S_LOAD, 0)
        except Exception as exc:  # noqa: BLE001
            return 502, {"error": f"nie udało się wyłączyć obciążenia: {exc} — wyłącz je przyciskiem na DL24"}
        return 200, {"ok": True, "run": self.run}

    def clear(self) -> tuple[int, dict]:
        with self.state_lock:
            if self.run and self.run.get("state") == "running":
                return 409, {"error": "test trwa"}
            if self.run and self.run.get("state") == "finished" and not self.run.get("sent"):
                return 409, {"error": "wynik nie dotarł jeszcze do huba"}
            self.run = None
            try:
                self.run_file.unlink()
            except OSError:
                pass
        return 200, {"ok": True}

    def status(self) -> dict:
        live = self.last
        return {
            "ok": self.detected, "port": self.paths[0] if self.paths else "", "detected": self.detected,
            "error": self.error, "live": live, "run": self.run,
        }

    # --- HTTP -------------------------------------------------------------------------

    def serve_http(self) -> None:
        driver = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def answer(self, status: int, data, ctype: str = "application/json; charset=utf-8") -> None:
                raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                path = urllib.parse.urlsplit(self.path).path.rstrip("/")
                if path == "/api/status":
                    return self.answer(200, driver.status())
                if path == "/api/sweep/progress":
                    return self.answer(200, driver.sweep_live)
                if path == "/api/run/samples":
                    return self.answer(200, {"samples": driver.samples()})
                if path == "/api/run/csv" and driver.run and driver.csv_path(driver.run).exists():
                    return self.answer(200, driver.csv_path(driver.run).read_bytes(), "text/csv")
                self.answer(404, {"error": "nie ma takiej ścieżki"})

            def do_POST(self):
                path = urllib.parse.urlsplit(self.path).path.rstrip("/")
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    body = json.loads(raw) if raw else {}
                except ValueError:
                    return self.answer(400, {"error": "zły JSON"})
                if path == "/api/start":
                    return self.answer(*driver.begin(body))
                if path == "/api/sweep":
                    return self.answer(*driver.sweep(body))
                if path == "/api/quick":
                    return self.answer(*driver.quick(body))
                if path == "/api/stop":
                    return self.answer(*driver.halt())
                if path == "/api/clear":
                    return self.answer(*driver.clear())
                if path == "/api/detect":
                    driver.rejected = False
                    driver.connect()
                    return self.answer(200, driver.status())
                self.answer(404, {"error": "nie ma takiej ścieżki"})

        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", free_port()), Handler)
            threading.Thread(target=self.server.serve_forever, daemon=True, name="battery-http").start()
            self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"

    def stop(self) -> None:
        self.stop_flag.set()
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        if self.port:
            self.port.close()

