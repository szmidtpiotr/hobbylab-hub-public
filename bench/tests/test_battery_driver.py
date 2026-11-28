"""Battery tester driver (stage 14.2): a DL24 simulator on a fake serial port."""

import json
import urllib.request

import pytest

from hobbylab_bench.drivers import battery as b
from hobbylab_bench.drivers import registry


class FakeDl24:
    """Answers PX100 like the DL24P: queries get CA CB … CE CF, setters change state."""

    def __init__(self, mv=4120):
        self.mv = mv
        self.on = 0
        self.iset = 0
        self.cutoff = 280
        self.timer = 36000
        self.mah = 120
        self.time_s = 500
        self.temp = 25
        self.out = b""
        self.writes = []
        self.dead = False
        self.r_mohm = 0  # internal resistance + leads, for the quick assessment

    # serial.Serial-like
    def reset_input_buffer(self):
        self.out = b""

    def close(self):
        pass

    def read(self, n):
        chunk, self.out = self.out[:n], self.out[n:]
        return chunk

    def write(self, data):
        self.writes.append(bytes(data))
        if self.dead:
            return
        cmd, d1, d2 = data[2], data[3], data[4]
        if cmd == 0x01:
            self.on = d1
        elif cmd == 0x02:
            self.iset = d1 * 100 + d2
        elif cmd == 0x03:
            self.cutoff = d1 * 100 + d2
        elif cmd == 0x04:
            self.timer = (d1 << 8 | d2) // 60 * 60
        elif cmd == 0x05:
            self.mah, self.time_s = 0, 0
        else:
            value = {
                0x10: self.on, 0x11: self.mv - (self.iset * 10 if self.on else 0) * self.r_mohm // 1000, 0x12: self.iset * 10 if self.on else 0,
                0x13: self.hms(self.time_s), 0x14: self.mah, 0x15: self.mah * 3700 // 1000,
                0x16: self.temp, 0x17: self.iset, 0x18: self.cutoff, 0x19: self.hms(max(0, self.timer - self.time_s)),
            }[cmd]
            self.out += b"\xca\xcb" + value.to_bytes(3, "big") + b"\xce\xcf"

    @staticmethod
    def hms(s):
        return (s // 3600) << 16 | (s % 3600 // 60) << 8 | s % 60


class Silent(FakeDl24):
    """A CH340 board that is not a DL24: never answers."""

    def write(self, data):
        self.writes.append(bytes(data))


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(b.time, "sleep", lambda s: None)


def make(tmp_path, dev, sent=None):
    sent = sent if sent is not None else []
    drv = b.BatteryDriver(opener=lambda path: dev, data_dir=tmp_path, sender=lambda run, data: sent.append((run, data)),
                          sleep=lambda s: None)
    drv.paths = ["/dev/serial/by-path/x"]
    return drv, sent


def test_registered():
    assert registry()["battery"] is b.BatteryDriver


def test_hms():
    assert b.hms(0x0A0000) == 36000 and b.hms(None) is None


def test_detects_dl24_by_reply(tmp_path):
    drv, _ = make(tmp_path, FakeDl24())
    assert drv.connect() and drv.detected


def test_other_ch340_gets_one_probe_and_then_nothing(tmp_path):
    dev = Silent()
    drv, _ = make(tmp_path, dev)
    assert not drv.connect()
    probes = len(dev.writes)
    assert probes and all(w[2] == b.Q_MV for w in dev.writes)  # only the "voltage?" query
    for _ in range(5):
        drv.tick(0, 0)
    assert len(dev.writes) == probes  # not a single byte more
    with pytest.raises(OSError):
        drv.port.set(b.S_LOAD, 1)


def test_start_sets_everything_and_checks(tmp_path):
    dev = FakeDl24()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    status, out = drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 4, "unit_label": "A4"})
    assert status == 200, out
    assert dev.on == 1 and dev.iset == 50 and dev.cutoff == 280 and dev.mah == 0
    assert dev.timer == b.MAX_TIMER_S
    assert out["run"]["start_mv"] == 4120
    assert json.loads((tmp_path / "run.json").read_text())["state"] == "running"
    assert drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 4})[0] == 409


@pytest.mark.parametrize(("mv", "word"), [(100, "brak ogniwa"), (2810, "rozładowane")])
def test_start_refused_without_cell_or_when_flat(tmp_path, mv, word):
    dev = FakeDl24(mv=mv)
    drv, _ = make(tmp_path, dev)
    drv.connect()
    status, out = drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 1})
    assert status == 409 and word in out["error"] and dev.on == 0


def test_start_refused_when_counters_do_not_reset(tmp_path):
    class Stuck(FakeDl24):
        def write(self, data):
            if data[2] == 0x05:
                self.writes.append(bytes(data))
                return  # the reset is ignored
            super().write(data)

    dev = Stuck()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    status, out = drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 1})
    assert status == 409 and "licznik" in out["error"] and dev.on == 0


def test_bad_values_refused(tmp_path):
    drv, _ = make(tmp_path, FakeDl24())
    drv.connect()
    assert drv.begin({"current_a": 9, "cutoff_v": 2.8, "unit_id": 1})[0] == 400


def run_to_end(drv, dev, end_mv, unit_id=4):
    drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": unit_id, "unit_label": "A4"})
    for mah, mv in ((500, 3700), (1200, 3300), (1500, end_mv)):
        dev.mah, dev.mv, dev.time_s = mah, mv, mah * 7
        drv.tick(0, 0)
    dev.on = 0
    dev.mv = 3200  # rests back up when the load is off
    offs = 0
    for _ in range(b.OFF_READS_TO_END):
        offs, _ = drv.tick(offs, 0)


def test_ends_at_cutoff_and_sends_result(tmp_path):
    dev = FakeDl24()
    drv, sent = make(tmp_path, dev)
    drv.connect()
    run_to_end(drv, dev, 2805)
    run = drv.run
    assert run["state"] == "finished" and run["outcome"] == "cutoff"
    assert run["result"]["mah"] == 1500
    assert sent and sent[0][0]["unit_id"] == 4 and b"mV" in sent[0][1]
    assert run["sent"]
    assert len(drv.samples()) >= 5


def test_stopped_by_user(tmp_path):
    dev = FakeDl24()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 4})
    assert drv.halt()[0] == 200 and dev.on == 0
    offs = 0
    for _ in range(b.OFF_READS_TO_END):
        offs, _ = drv.tick(offs, 0)
    assert drv.run["outcome"] == "user_stop"


def test_mid_curve_stop_is_not_a_capacity(tmp_path):
    dev = FakeDl24()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    run_to_end(drv, dev, 3460)  # like cell #4: off at 3.46 V
    assert drv.run["outcome"] == "unknown"


def test_result_is_kept_until_the_hub_takes_it(tmp_path):
    dev = FakeDl24()
    fails = {"n": 1}

    def sender(run, data):
        if fails["n"]:
            fails["n"] -= 1
            raise OSError("hub away")

    drv = b.BatteryDriver(opener=lambda p: dev, data_dir=tmp_path, sender=sender, sleep=lambda s: None)
    drv.paths = ["/dev/x"]
    drv.connect()
    run_to_end(drv, dev, 2800)
    assert not drv.run["sent"] and drv.run["send_error"]
    assert drv.clear()[0] == 409
    drv.run["last_try"] = 0
    drv.retry_result()
    assert drv.run["sent"]
    assert drv.clear()[0] == 200 and drv.run is None


def test_running_test_survives_a_restart_and_a_deaf_port(tmp_path):
    dev = FakeDl24()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 4})
    # the program restarts: a new driver reads run.json and keeps logging
    again, _ = make(tmp_path, dev)
    again.load_run()
    again.connect()
    assert again.run["state"] == "running"
    dev.dead = True
    offs, deaf = again.tick(0, 0)
    offs, deaf = again.tick(offs, deaf)
    assert not again.detected  # reopened, still deaf
    dev.dead = False
    again.tick(offs, deaf)  # a DL24 in a running test is tried again
    assert again.detected and again.run["state"] == "running"


def test_http_api(tmp_path):
    dev = FakeDl24()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    drv.serve_http()
    try:
        with urllib.request.urlopen(drv.base_url + "/api/status") as r:
            assert json.loads(r.read())["detected"]
        req = urllib.request.Request(drv.base_url + "/api/start", method="POST",
                                     data=json.dumps({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 3}).encode())
        with urllib.request.urlopen(req) as r:
            assert json.loads(r.read())["ok"]
    finally:
        drv.stop()


def test_ch340_ports_are_named_by_socket(tmp_path):
    from hobbylab_bench import discover

    (tmp_path / "dev").mkdir()
    for tty in ("ttyUSB0", "ttyUSB1", "ttyACM0"):
        (tmp_path / "dev" / tty).touch()
    by_id, by_path = tmp_path / "by-id", tmp_path / "by-path"
    by_id.mkdir()
    by_path.mkdir()
    (by_id / "usb-1a86_USB2.0-Serial-if00-port0").symlink_to(tmp_path / "dev" / "ttyUSB1")
    (by_id / "usb-Arduino_Srl_Arduino_Mega_123-if00").symlink_to(tmp_path / "dev" / "ttyACM0")
    (by_path / "pci-0-usb-0:7.4.1.4:1.0-port0").symlink_to(tmp_path / "dev" / "ttyUSB1")
    (by_path / "pci-0-usbv2-0:7.4.1.4:1.0-port0").symlink_to(tmp_path / "dev" / "ttyUSB1")
    (by_path / "pci-0-usb-0:7.4.1.2:1.0").symlink_to(tmp_path / "dev" / "ttyACM0")
    ports = discover.serial_ports(str(by_id / "*"), str(by_path / "*"))
    paths = [p["path"] for p in ports]
    assert str(by_id / "usb-Arduino_Srl_Arduino_Mega_123-if00") in paths  # unique id kept
    assert str(by_path / "pci-0-usb-0:7.4.1.4:1.0-port0") in paths  # CH340 by socket
    assert not any("usbv2" in p or "1a86" in p for p in paths)
    ch = next(p for p in ports if "7.4.1.4" in p["path"])
    assert "7.4.1.4" in ch["name"]


def test_time_limit_is_read_as_time_left(tmp_path):
    dev = FakeDl24()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 4})
    dev.mah, dev.mv, dev.time_s = 900, 3460, 3600
    drv.tick(0, 0)
    assert drv.run["state"] == "running"  # 1 h in: far from the limit
    dev.time_s = dev.timer  # the limit ran out mid-curve
    dev.on = 0
    offs = 0
    for _ in range(b.OFF_READS_TO_END):
        offs, _ = drv.tick(offs, 0)
    assert drv.run["outcome"] == "time_limit"


def test_quick_assessment_measures_resistance(tmp_path):
    dev = FakeDl24(mv=3900)
    dev.r_mohm = 120
    drv, _ = make(tmp_path, dev)
    drv.connect()
    status, out = drv.quick({"cutoff_v": 2.8})
    assert status == 200, out
    assert out["rest_mv"] == 3900 and abs(out["ir_mohm"] - 120) < 2
    assert dev.on == 0  # load off at the end
    assert drv.run is None  # not a capacity test


def test_quick_assessment_refused_during_a_test_and_without_cell(tmp_path):
    dev = FakeDl24()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 4})
    assert drv.quick({"cutoff_v": 2.8})[0] == 409
    empty, _ = make(tmp_path / "e", FakeDl24(mv=0))
    empty.connect()
    assert "brak ogniwa" in empty.quick({"cutoff_v": 2.8})[1]["error"]


def test_temperature_limit_switches_the_load_off(tmp_path):
    dev = FakeDl24()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 4, "temp_max_c": 55})
    dev.mv, dev.mah, dev.temp = 3600, 400, 56
    drv.tick(0, 0)
    assert dev.on == 0
    offs = 0
    for _ in range(b.OFF_READS_TO_END):
        offs, _ = drv.tick(offs, 0)
    assert drv.run["outcome"] == "protection"


class Charger(FakeDl24):
    """A 5 V charger that holds up to `limit_ma`, then its voltage collapses."""

    def __init__(self, limit_ma=2000):
        super().__init__(mv=5100)
        self.limit_ma = limit_ma

    def write(self, data):
        if data[2] == 0x11:  # voltage under load
            ma = self.iset * 10 if self.on else 0
            mv = 5100 - ma * (self.r_mohm or 100) // 1000 if ma <= self.limit_ma else 4300
            self.out += b"\xca\xcb" + mv.to_bytes(3, "big") + b"\xce\xcf"
            self.writes.append(bytes(data))
            return
        super().write(data)


def test_charger_sweep_finds_the_current_it_holds(tmp_path):
    dev = Charger(limit_ma=2000)
    drv, _ = make(tmp_path, dev)
    drv.connect()
    status, out = drv.sweep({"max_a": 3.0, "min_v": 4.75, "step_a": 0.5, "start_a": 0.5})
    assert status == 200, out
    assert out["reason"] == "voltage_drop"
    held = [p for p in out["points"] if p[2] >= 4750]
    assert held[-1][0] == 2000 and dev.on == 0


def test_sweep_refused_without_source_and_power_limited(tmp_path):
    drv, _ = make(tmp_path, FakeDl24(mv=0))
    drv.connect()
    assert drv.sweep({"max_a": 2, "min_v": 4.75})[0] == 409
    dev = FakeDl24(mv=20000)
    drv2, _ = make(tmp_path / "b", dev)
    drv2.connect()
    status, out = drv2.sweep({"max_a": 5, "min_v": 19, "step_a": 1, "start_a": 1})
    assert out["reason"] == "power_limit" and max(p[0] for p in out["points"]) <= 3000


def test_power_bank_ends_by_switching_off(tmp_path):
    dev = FakeDl24(mv=5100)
    drv, _ = make(tmp_path, dev)
    drv.connect()
    drv.begin({"current_a": 1.0, "cutoff_v": 4.0, "unit_id": 9, "kind": "powerbank"})
    dev.mah, dev.mv = 5000, 5000
    drv.tick(0, 0)
    dev.on, dev.mv = 0, 0
    offs = 0
    for _ in range(b.OFF_READS_TO_END):
        offs, _ = drv.tick(offs, 0)
    assert drv.run["outcome"] == "source_off" and drv.run["kind"] == "powerbank"


def test_sweep_progress_shows_the_steps(tmp_path):
    dev = Charger(limit_ma=1000)
    drv, _ = make(tmp_path, dev)
    drv.connect()
    seen = []
    drv.sleep = lambda s: seen.append(len(drv.sweep_live["points"]))
    drv.sweep({"max_a": 2.0, "min_v": 4.75, "step_a": 0.5, "start_a": 0.5})
    assert max(seen) >= 1  # steps were visible while it ran
    assert not drv.sweep_live["active"] and drv.sweep_live["rest_mv"] == 5100


class Vanishing(FakeDl24):
    """A DL24 whose USB drops out: writes raise like a dead tty."""

    def __init__(self):
        super().__init__(mv=5000)
        self.gone = False

    def reset_input_buffer(self):
        if self.gone:
            raise OSError(5, "Input/output error")
        super().reset_input_buffer()


def test_lost_port_is_deaf_and_reopened(tmp_path):
    dev = Vanishing()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    dev.gone = True
    offs, deaf = drv.tick(0, 0)
    offs, deaf = drv.tick(offs, deaf)  # second deaf reading: reopen
    dev.gone = False
    drv.tick(offs, deaf)
    assert drv.detected


def test_orphan_load_is_switched_off_on_connect(tmp_path):
    dev = FakeDl24(mv=5000)
    dev.on, dev.iset = 1, 190
    drv, _ = make(tmp_path, dev)
    drv.connect()
    assert dev.on == 0


def test_running_test_keeps_its_load_on_reconnect(tmp_path):
    dev = FakeDl24()
    drv, _ = make(tmp_path, dev)
    drv.connect()
    drv.begin({"current_a": 0.5, "cutoff_v": 2.8, "unit_id": 4})
    drv.connect()
    assert dev.on == 1
