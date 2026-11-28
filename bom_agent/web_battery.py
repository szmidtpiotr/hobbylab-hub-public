"""The battery tester module in the hub (stage 14.2, ADR-041).

* `POST /api/hub/bench/battery/result` — the bench's battery driver sends a
  finished capacity test (bench key in `Authorization: Bearer …`). The hub
  makes it a measurement of the unit: values, the CSV and a chart. A run is
  taken once: sending the same run again answers `duplicate`.
* `GET /api/hub/battery/units` — units the screen can test, with their part
  and last capacity (for "time to the end").
* Stage 14.3 — a test for someone without battery knowledge:
  `GET /api/hub/battery/profiles` (types and known cells for the pickers),
  `PUT /api/hub/battery/parts/{id}/type` (the person's choice of type),
  `GET /api/hub/battery/units/{id}/plan` (type, current, cut-off, % of new and
  what stands in the way, from the DL24's rest voltage),
  `POST /api/hub/battery/units/{id}/quick` (voltage + internal resistance in
  about 10 s, saved with a verdict), `POST /api/hub/battery/units/{id}/start`
  (the full test with the profile's current and cut-off).
  A verdict sets the unit's state; the person can change it on the unit card.
* Stage 14.4 — `POST /api/hub/battery/units/{id}/self-discharge` (`start` /
  `check`: the rest voltage now), `GET /api/hub/battery/due` (checks due,
  the reminders), `GET /api/hub/battery/parts/{id}/packs?series=&parallel=`
  (groups of matched cells).

The screen's calls to the driver (status, start, stop) go through
`/api/hub/modules/battery/call/…` like every bench module.

Registered by `create_app`.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
from typing import Any

from fastapi import FastAPI, HTTPException, Request

import json

from . import battery as bt
from . import battery_assess as ba
from . import battery_packs as bpk
from . import battery_profiles as bp
from . import power_sources as ps
from .bench import BenchUnavailable
from .store import StoreError
from .units import UnitError, is_battery, param


def register(app: FastAPI, settings: Any) -> None:
    def bench_of(request: Request) -> str:
        from .bench import bench_for_token

        auth = request.headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else ""
        bench_id = bench_for_token(token) if token else None
        if bench_id is None:
            raise HTTPException(401, "Nieznany klucz stanowiska")
        return bench_id

    @app.post("/api/hub/bench/battery/result", tags=["hub"])
    async def battery_result(request: Request) -> dict[str, Any]:
        bench_of(request)
        run = await request.json()
        try:
            bt.check(run)
            data = base64.b64decode(run.get("csv_b64") or "", validate=True)
        except (bt.ResultError, binascii.Error, ValueError) as exc:
            raise HTTPException(422, f"Zły wynik testu: {exc}") from exc
        store = app.state.store
        try:
            unit = await store.get_unit(int(run["unit_id"]))
        except StoreError as exc:
            raise HTTPException(404, f"Nie ma sztuki {run['unit_id']}: {exc}") from exc
        for m in unit.get("history") or []:
            if any(p.get("key") == "run_id" and p.get("text") == str(run["id"]) for p in m["params"]):
                return {"ok": True, "duplicate": True, "measurement_id": m["id"]}
        run["unit_label"] = unit["label"]
        files = [(f"{unit['label']}-{run['id']}.csv", "data", data)]
        points = bt.curve(data)
        if points:
            png = await asyncio.to_thread(bt.chart_png, points, bt.title_of(run), float(run["cutoff_v"]))
            files.insert(0, (f"{unit['label']}-{run['id']}.png", "chart", png))
        note = bt.note_of(run)
        verdict = None
        kind, params = "capacity", bt.params_of(run)
        if run.get("kind") == "powerbank":
            # Stage 14.6: a power bank's test ends when it switches off.
            pb = ps.powerbank_result(run, run.get("label_mah"))
            kind, note = "powerbank", pb["text"]
            params = [bt.params_of(run)[0], *pb["params"]]  # run_id first (a run is taken once)
            verdict = {"state": pb["state"], "text": pb["text"]} if pb["state"] else None
        elif run["outcome"] == "cutoff":
            ctx = await ba.context(store, unit["id"])
            verdict = ba.judge(ctx, capacity_mah=(run.get("result") or {}).get("mah"))
            if verdict:
                note = verdict["text"]
        try:
            measurement = await store.add_measurement(
                unit["part_id"], params, unit_id=unit["id"], kind=kind,
                outcome=run["outcome"], note=note,
                taken_at=run.get("started_at"), source="dl24", files=files,
            )
            await apply_verdict(unit, verdict)
        except (StoreError, UnitError) as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"ok": True, "measurement_id": measurement["id"], "result": measurement["result"],
                "verdict": verdict}

    async def apply_verdict(unit: dict[str, Any], verdict: dict[str, Any] | None) -> None:
        """A verdict sets the unit's state (not of a retired unit); undoable."""
        if verdict and verdict.get("state") and unit["status"] != "retired" and unit["status"] != verdict["state"]:
            await app.state.store.update_unit(unit["id"], status=verdict["state"])

    async def driver(method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        try:
            status, _h, chunks = await app.state.benches.relay(
                "battery", method, path, "", {"content-type": "application/json"},
                json.dumps(body).encode() if body is not None else b"",
            )
            raw = b"".join([c async for c in chunks])
        except BenchUnavailable as exc:
            raise HTTPException(502, f"Tester akumulatorów: {exc}") from exc
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, {"error": raw.decode("utf-8", "replace")[:300]}

    async def ctx_of(unit_id: int) -> dict[str, Any]:
        try:
            return await ba.context(app.state.store, unit_id)
        except StoreError as exc:
            raise HTTPException(404, str(exc)) from exc

    def summary(ctx: dict[str, Any]) -> dict[str, Any]:
        u = ctx["unit"]
        return {
            "unit": {"id": u["id"], "label": u["label"], "status": u["status"], "part_id": u["part_id"], "model": u.get("model", "")},
            "part": ctx["part"], "type": ctx["type"], "type_source": ctx["type_source"], "cells": ctx["cells"],
            "model": ctx["model"], "model_source": ctx["model_source"], "model_name": bp.KNOWN_CELLS.get(ctx["model"], {}).get("name", ""),
            "nominal_mah": ctx["nominal_mah"], "best_mah": ctx["best_mah"], "last_mah": ctx["last_mah"],
            "last_ir_mohm": ctx["last_ir_mohm"], "last_quick": ctx["last_quick"], "lead_mohm": ctx["lead_mohm"],
            "percent_new": round(ctx["last_mah"] / ctx["nominal_mah"] * 100) if ctx["last_mah"] and ctx["nominal_mah"] else None,
        }

    @app.get("/api/hub/battery/profiles", tags=["hub"])
    async def battery_profiles() -> dict[str, Any]:
        return {
            "types": [{"key": p.key, "cells": p.cells, "nominal_v": p.nominal_v, "cutoff_v": p.cutoff_v}
                      for p in bp.PROFILES.values()],
            "cells": [{"key": k, "name": c["name"], "type": c["type"], "mah": c["mah"]} for k, c in bp.KNOWN_CELLS.items()],
        }

    @app.put("/api/hub/battery/parts/{part_id}/type", tags=["hub"])
    async def battery_part_type(part_id: int, body: dict[str, Any]) -> dict[str, Any]:
        try:
            await app.state.store.get_part(part_id, full=False)
            return await ba.set_part_type(app.state.store, part_id, body.get("type"), body.get("cells"))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/api/hub/battery/units/{unit_id}/plan", tags=["hub"])
    async def battery_plan(unit_id: int) -> dict[str, Any]:
        ctx = await ctx_of(unit_id)
        out = summary(ctx)
        out["plan"] = ba.plan(ctx)
        out["verdict"] = ba.judge(ctx)
        from datetime import UTC, datetime

        out["self_discharge"] = bpk.self_discharge_state(ctx["unit"].get("history") or [], datetime.now(UTC))
        # What stands in the way, from the DL24's rest voltage (only with the load off).
        rest = None
        try:
            status, data = await driver("GET", "api/status")
            live = data.get("live") or {} if status == 200 else {}
            if not data.get("run") or (data["run"].get("state") != "running"):
                rest = live.get("mv") if not live.get("on") else None
        except HTTPException:
            data = {}
        out["rest_mv"] = rest
        out["precheck"] = bp.precheck(ctx["type"], ctx["cells"], rest) if ctx["type"] else []
        return out

    @app.post("/api/hub/battery/units/{unit_id}/quick", tags=["hub"])
    async def battery_quick(unit_id: int) -> dict[str, Any]:
        ctx = await ctx_of(unit_id)
        if not ctx["type"]:
            raise HTTPException(409, "Najpierw wybierz typ akumulatora")
        plan = ba.plan(ctx)
        cells = ctx["cells"]
        high = min(2.0, max(0.3, round(plan["current_a"] * 2, 1)))
        low = round(max(0.1, high / 5), 2)
        status, data = await driver("POST", "api/quick", {"cutoff_v": plan["cutoff_v"], "low_a": low, "high_a": high})
        if status != 200:
            raise HTTPException(409, data.get("error") or f"tester: {status}")
        unit = ctx["unit"]
        params = [
            param("rest_v", "Napięcie spoczynkowe", data["rest_mv"] / 1000, "V", 3),
            param("ir_mohm", "Opór wewnętrzny (z przewodami)", data["ir_mohm"], "mΩ"),
            param("step", "Skok prądu", None, ""),
        ]
        params[2]["text"] = f"{data['i1_ma']} → {data['i2_ma']} mA, {data['v1_mv']} → {data['v2_mv']} mV"
        params[2]["display"] = params[2]["text"]
        verdict = ba.judge(ctx, ir_mohm=data["ir_mohm"])
        checks = bp.precheck(ctx["type"], cells, data["rest_mv"])
        note = verdict["text"] if verdict else ""
        try:
            await app.state.store.add_measurement(
                unit["part_id"], params, unit_id=unit["id"], kind="resistance", note=note, source="dl24",
            )
            await apply_verdict(unit, verdict)
        except (StoreError, UnitError) as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"ok": True, "quick": data, "verdict": verdict, "precheck": checks}

    @app.post("/api/hub/battery/units/{unit_id}/start", tags=["hub"])
    async def battery_start(unit_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """The full capacity test with the profile's values; `force: true` starts
        a cell that is not fully charged (the result will say less).
        `current_a` / `cutoff_v` override the profile (the "change by hand" fold)."""
        body = body or {}
        ctx = await ctx_of(unit_id)
        if not ctx["type"]:
            raise HTTPException(409, "Najpierw wybierz typ akumulatora")
        plan = ba.plan(ctx)
        status, data = await driver("GET", "api/status")
        live = (data.get("live") or {}) if status == 200 else {}
        checks = bp.precheck(ctx["type"], ctx["cells"], None if live.get("on") else live.get("mv"))
        blocking = [c for c in checks if c["level"] == "block" or (c["level"] == "warn" and not body.get("force"))]
        if blocking:
            raise HTTPException(409, detail={"precheck": checks})
        unit = ctx["unit"]
        spec = {
            "current_a": float(body.get("current_a") or plan["current_a"]),
            "cutoff_v": float(body.get("cutoff_v") or plan["cutoff_v"]),
            "unit_id": unit["id"], "part_id": unit["part_id"], "unit_label": unit["label"],
            "expected_mah": ctx["last_mah"] or ctx["nominal_mah"], "temp_max_c": plan["temp_max_c"],
            "type": ctx["type"], "cells": ctx["cells"],
        }
        status, data = await driver("POST", "api/start", spec)
        if status != 200:
            raise HTTPException(409, data.get("error") or f"tester: {status}")
        return data

    @app.get("/api/hub/battery/units", tags=["hub"])
    async def battery_units() -> dict[str, Any]:
        """Units to pick on the screen (batteries first), and the parts a new unit may go under."""
        store = app.state.store
        units = await store.list_units()
        parts = await store.list_parts()
        by_id = {p.id: p for p in parts}
        out = []
        for u in units:
            if u["status"] == "retired":
                continue
            part = by_id.get(u["part_id"])
            last_cap = None
            full = await store.get_unit(u["id"])
            for m in reversed(full.get("history") or []):
                if m["kind"] == "capacity" and m["outcome"] in ("", "cutoff"):
                    cap = next((p for p in m["params"] if p.get("key") == "capacity_mah"), None)
                    if cap and cap.get("value_num"):
                        last_cap = cap["value_num"]
                        break
            out.append({
                "id": u["id"], "label": u["label"], "status": u["status"], "part_id": u["part_id"],
                "part_name": u["part_name"], "last_mah": last_cap,
                "battery": bool(part and is_battery(part.category.label if part.category else "", part.name)),
            })
        out.sort(key=lambda x: (not x["battery"], x["label"][0], int(x["label"][1:])))
        with_units: dict[int, int] = {}
        for u in units:
            with_units[u["part_id"]] = with_units.get(u["part_id"], 0) + 1
        battery_parts = [
            {"id": p.id, "name": p.name, "units": with_units.get(p.id, 0)}
            for p in parts
            if with_units.get(p.id) or bp.is_battery_part(p.category.label if p.category else "", p.name)
        ]
        battery_parts.sort(key=lambda x: (-x["units"], x["name"]))
        return {"units": out, "parts": battery_parts}

    STALE_S = 20  # the driver reads every 5 s

    # --- stage 14.4: self-discharge and packs --------------------------------------

    def live_age(live: dict[str, Any]) -> float | None:
        from datetime import UTC, datetime

        try:
            return (datetime.now(UTC) - datetime.fromisoformat(live["at"])).total_seconds()
        except (KeyError, TypeError, ValueError):
            return None

    async def rest_voltage() -> int:
        status, data = await driver("GET", "api/status")
        live = (data.get("live") or {}) if status == 200 else {}
        run = data.get("run") or {}
        age = live_age(live)
        if age is None or age > STALE_S:
            # An old reading is no reading (2026-11-19: the DL24 dropped off USB and
            # its last reading, load on, looked like a running test).
            raise HTTPException(409, "Brak świeżego odczytu z DL24"
                                + (f" (ostatni sprzed {round(age)} s)" if age else "")
                                + " — sprawdź kabel USB DL24; program stanowiska łączy się ponownie sam")
        if run.get("state") == "running":
            raise HTTPException(409, "Trwa test — napięcie spoczynkowe da się odczytać po jego końcu")
        if live.get("on"):
            raise HTTPException(409, "Obciążenie DL24 jest włączone — wyłącz je przyciskiem na DL24 albo poczekaj chwilę")
        if live.get("mv") is None:
            raise HTTPException(409, "Brak odczytu z DL24")
        if live["mv"] < 500:
            raise HTTPException(409, "Brak ogniwa albo brak styku (napięcie bliskie zera)")
        return int(live["mv"])

    def worse(a: str, b: str) -> str:
        order = ("good", "weak", "bad")
        return max((x for x in (a, b) if x in order), key=order.index, default=b)

    @app.post("/api/hub/battery/units/{unit_id}/self-discharge", tags=["hub"])
    async def battery_self_discharge(unit_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"phase": "start"}` writes down the charged cell's rest voltage;
        `{"phase": "check"}` reads it again and judges the drop."""
        from datetime import UTC, datetime

        ctx = await ctx_of(unit_id)
        if not ctx["type"]:
            raise HTTPException(409, "Najpierw wybierz typ akumulatora")
        what = body.get("phase")
        mv = await rest_voltage()
        unit = ctx["unit"]
        now = datetime.now(UTC)
        if what == "start":
            checks = bp.precheck(ctx["type"], ctx["cells"], mv)
            if checks:
                raise HTTPException(409, detail={"precheck": checks, "error": "Do sprawdzenia samorozładowania ogniwo musi być naładowane do pełna"})
            params = [param("phase", "faza", None, ""), param("start_v", "Napięcie po naładowaniu", mv / 1000, "V", 3)]
            params[0]["text"] = "start"
            await app.state.store.add_measurement(
                unit["part_id"], params, unit_id=unit["id"], kind="self_discharge", source="dl24",
                note="Początek sprawdzania samorozładowania: kolejne pomiary po 7 i 14 dniach.",
            )
            return {"ok": True, "state": bpk.self_discharge_state((await app.state.store.get_unit(unit["id"]))["history"], now)}
        if what != "check":
            raise HTTPException(422, "phase: start albo check")
        state = bpk.self_discharge_state(unit.get("history") or [], now)
        if not state or not state.get("start_v"):
            raise HTTPException(409, "Ta sztuka nie ma rozpoczętego sprawdzania samorozładowania")
        days = (now - bpk._when(state["started_at"])).total_seconds() / 86400
        values = bpk.check_values(ctx["type"], ctx["cells"], state["start_v"], mv / 1000, days)
        params = [
            param("phase", "faza", None, ""),
            param("now_v", "Napięcie teraz", mv / 1000, "V", 3),
            param("days", "Dni od naładowania", round(days, 1), "dni", 1),
            param("drop_mv", "Spadek", values["drop_mv"], "mV"),
            param("drop_mv_day", "Spadek na dobę (na ogniwo)", values["drop_mv_day"], "mV/dobę", 1),
        ]
        params[0]["text"] = "check"
        await app.state.store.add_measurement(
            unit["part_id"], params, unit_id=unit["id"], kind="self_discharge", source="dl24",
            note=bpk.check_text(values, days),
        )
        if unit["status"] != "retired":
            new = worse(unit["status"], values["state"])
            if new != unit["status"]:
                await app.state.store.update_unit(unit["id"], status=new)
        return {"ok": True, "values": values,
                "state": bpk.self_discharge_state((await app.state.store.get_unit(unit["id"]))["history"], now)}

    async def due_list() -> list[dict[str, Any]]:
        from datetime import UTC, datetime

        now = datetime.now(UTC)
        out = []
        for u in await app.state.store.list_units():
            if u["status"] == "retired" or not u["measurements"]:
                continue
            full = await app.state.store.get_unit(u["id"])
            state = bpk.self_discharge_state(full.get("history") or [], now)
            if state and state["due"]:
                out.append({"unit_id": u["id"], "label": u["label"], "part_name": u["part_name"],
                            "day": state["due"]["day"], "at": state["due"]["at"], "due_now": state["due_now"],
                            "start_v": state["start_v"]})
        out.sort(key=lambda x: x["at"])
        return out

    app.state.battery_due = due_list  # the hub's status counts what is due now

    @app.get("/api/hub/battery/due", tags=["hub"])
    async def battery_due() -> dict[str, Any]:
        return {"due": await due_list()}

    @app.get("/api/hub/battery/units/{unit_id}/self-discharge", tags=["hub"])
    async def battery_self_discharge_state(unit_id: int) -> dict[str, Any]:
        from datetime import UTC, datetime

        ctx = await ctx_of(unit_id)
        return {"state": bpk.self_discharge_state(ctx["unit"].get("history") or [], datetime.now(UTC))}

    @app.get("/api/hub/battery/parts/{part_id}/packs", tags=["hub"])
    async def battery_packs(part_id: int, series: int = 3, parallel: int = 1) -> dict[str, Any]:
        """Groups of matched cells of one part; bad and retired units stay out."""
        if not (1 <= series <= 24 and 1 <= parallel <= 10):
            raise HTTPException(422, "Pakiet: 1–24 ogniw szeregowo, 1–10 równolegle")
        cells, skipped = [], []
        for u in await app.state.store.list_units(part_id):
            full = await app.state.store.get_unit(u["id"])
            history = full.get("history") or []
            cap = next((c for m in reversed(history) if (c := ba.capacity_of(m))), None)
            ir = next((ba._value(m, "ir_mohm") for m in reversed(history)
                       if m.get("kind") == "resistance" and ba._value(m, "ir_mohm") is not None), None)
            if u["status"] in ("bad", "retired") or not cap:
                skipped.append({"label": u["label"], "why": u["status"] if u["status"] in ("bad", "retired") else "no_capacity"})
                continue
            cells.append({"label": u["label"], "mah": cap, "ir": ir})
        out = bpk.packs(cells, series, parallel)
        out["skipped"] = skipped
        return out

    # --- stage 14.6: USB chargers, power banks, cables ---------------------------------

    async def unit_of(unit_id: int) -> dict[str, Any]:
        try:
            return await app.state.store.get_unit(unit_id)
        except StoreError as exc:
            raise HTTPException(404, str(exc)) from exc

    # Charger tests run in the background: a test takes ~25 s and the browser's
    # request goes through the reverse proxy, which gives up after 60 s
    # (2026-11-19: "504" while the result was saved). Unit id → job.
    charger_jobs: dict[int, dict[str, Any]] = {}

    @app.post("/api/hub/battery/units/{unit_id}/charger", tags=["hub"])
    async def battery_charger(unit_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"nominal_v": "auto"|5…20, "max_a"?: 3, "label_a"?: 2, "label_w"?: 65}` —
        checks the voltage, then starts the steps in the background; the screen
        follows `/api/hub/modules/battery/call/api/sweep/progress` and asks
        `GET …/charger` for the result."""
        unit = await unit_of(unit_id)
        try:
            # No voltage (or "auto"): the one the charger gives now (stage 14.6).
            nominal = float(body["nominal_v"]) if body.get("nominal_v") not in (None, "", "auto") else 0.0
            top = float(body["max_a"]) if body.get("max_a") else None
            label = float(body["label_a"]) if body.get("label_a") else None
            label_w = float(body["label_w"]) if body.get("label_w") else None
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, "nominal_v, max_a, label_a, label_w: liczby") from exc
        if nominal not in (0, 5, 9, 12, 15, 20) or (top is not None and not 0.2 <= top <= 5):
            raise HTTPException(422, "Napięcie 5/9/12/15/20 V, prąd do 5 A")
        if (charger_jobs.get(unit_id) or {}).get("state") == "running":
            raise HTTPException(409, "Test tej ładowarki już trwa")
        rest = await rest_voltage()
        if not nominal:
            nominal = ps.nominal_of(rest / 1000)
            if not nominal:
                raise HTTPException(409, f"Ładowarka daje {rest / 1000:.2f} V — to nie jest żadne z napięć USB "
                                         "(5/9/12/15/20 V); sprawdź połączenie")
        if rest < nominal * 1000 * 0.9 or rest > nominal * 1000 * 1.1:
            hint = " — ustaw je przyciskiem na wyzwalaczu USB PD (#139)" if nominal > 5 else ""
            raise HTTPException(409, f"Bez obciążenia ładowarka daje {rest / 1000:.2f} V, a test jest na {nominal:g} V{hint}")
        plan = ps.sweep_plan(nominal, top)
        job: dict[str, Any] = {"state": "running", "nominal_v": nominal, **plan}
        charger_jobs[unit_id] = job

        async def run() -> None:
            try:
                status, data = await driver("POST", "api/sweep", {
                    "start_a": plan["step_a"], "step_a": plan["step_a"], "max_a": plan["max_a"],
                    "min_v": ps.min_voltage(nominal), "dwell_s": plan["dwell_s"],
                })
                if status != 200:
                    raise RuntimeError(data.get("error") or f"tester: {status}")
                res = ps.charger_result(data["points"], data["reason"], nominal, label, label_w)
                curve = [(p[1], p[2]) for p in data["points"]]
                png = await asyncio.to_thread(
                    bt.chart_png, curve, f"{unit['label']} — ładowarka {nominal:g} V", ps.min_voltage(nominal),
                    x_label="Prąd [mA]", line_label="dolna granica",
                )
                csv_text = "set_mA,mA,mV\n" + "".join(f"{a},{b},{c}\n" for a, b, c in data["points"])
                await app.state.store.add_measurement(
                    unit["part_id"], res["params"], unit_id=unit["id"], kind="charger", note=res["text"], source="dl24",
                    files=[(f"{unit['label']}-ladowarka-{nominal:g}V.png", "chart", png),
                           (f"{unit['label']}-ladowarka-{nominal:g}V.csv", "data", csv_text.encode())],
                )
                await apply_verdict(unit, {"state": res["state"]} if res["state"] else None)
                job.update(state="done", result={k: v for k, v in res.items() if k != "params"}, points=data["points"])
            except HTTPException as exc:
                job.update(state="failed", error=str(exc.detail))
            except Exception as exc:  # noqa: BLE001 — the screen shows why
                job.update(state="failed", error=str(exc) or type(exc).__name__)

        job["task"] = asyncio.create_task(run())
        return {"ok": True, "started": True, **{k: v for k, v in job.items() if k != "task"}}

    @app.get("/api/hub/battery/units/{unit_id}/charger", tags=["hub"])
    async def battery_charger_job(unit_id: int) -> dict[str, Any]:
        """The charger test of this unit: running / done (with the result) / failed."""
        job = charger_jobs.get(unit_id)
        return {k: v for k, v in job.items() if k != "task"} if job else {"state": "none"}

    @app.post("/api/hub/battery/units/{unit_id}/powerbank", tags=["hub"])
    async def battery_powerbank(unit_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"current_a": 1.0, "label_mah": 10000}` — discharge at 5 V until the
        bank switches off; the result lands like a capacity test's."""
        unit = await unit_of(unit_id)
        try:
            current = float(body.get("current_a") or 1.0)
            label = float(body["label_mah"]) if body.get("label_mah") else None
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, "current_a, label_mah: liczby") from exc
        if not 0.2 <= current <= 3:
            raise HTTPException(422, "Prąd 0,2–3 A")
        status, data = await driver("POST", "api/start", {
            "current_a": current, "cutoff_v": 4.0, "unit_id": unit["id"], "part_id": unit["part_id"],
            "unit_label": unit["label"], "kind": "powerbank", "label_mah": label, "temp_max_c": 60,
            "expected_mah": label * ps.CELL_V / 5 * 0.75 if label else None,
        })
        if status != 200:
            raise HTTPException(409, data.get("error") or f"tester: {status}")
        return data

    # The reference cable's resistance (with charger and adapter), per bench
    # session — a cable's own resistance is the difference.
    cable_ref: dict[str, Any] = {}

    @app.post("/api/hub/battery/cable", tags=["hub"])
    async def battery_cable(body: dict[str, Any]) -> dict[str, Any]:
        """`{"phase": "reference"}` with a short good cable, then
        `{"phase": "cable", "unit_id": …}` with the tested one (same charger)."""
        from datetime import UTC, datetime

        what = body.get("phase")
        current = float(body.get("current_a") or 1.5)
        if not 0.5 <= current <= 2:
            raise HTTPException(422, "Prąd 0,5–2 A")
        status, data = await driver("POST", "api/quick", {"cutoff_v": 3.0, "low_a": 0.1, "high_a": current})
        if status != 200:
            raise HTTPException(409, data.get("error") or f"tester: {status}")
        r = float(data["ir_mohm"])
        now = datetime.now(UTC)
        if what == "reference":
            cable_ref.update({"r": r, "at": now})
            return {"ok": True, "reference_mohm": round(r)}
        if what != "cable":
            raise HTTPException(422, "phase: reference albo cable")
        unit = await unit_of(int(body.get("unit_id") or 0))
        fresh = cable_ref.get("at") and (now - cable_ref["at"]).total_seconds() < 3600
        res = ps.cable_result(r, cable_ref["r"] if fresh else None)
        await app.state.store.add_measurement(
            unit["part_id"], res["params"], unit_id=unit["id"], kind="cable", note=res["text"], source="dl24",
        )
        await apply_verdict(unit, {"state": res["state"]} if res["state"] else None)
        return {"ok": True, "result": {k: v for k, v in res.items() if k != "params"}}

