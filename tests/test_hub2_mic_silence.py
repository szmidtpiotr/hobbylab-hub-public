"""Chat microphone: automatic stop after silence (port of AI-GM's level monitor), no-speech cancel, level meter.

Browser tests against the throw-away server of stage 1. getUserMedia, MediaRecorder and AudioContext are faked;
the fake analyser reads `window.__micLevel` (an RMS value), time runs on Playwright's fake clock."""

import json
from pathlib import Path

from tests.test_hub2_chat import ChatMock, go, open_chat
from tests.test_hub2_chat_stage9 import MIC_STUB, make_page, transcribe_route
from tests.test_hub2_stage1 import browser, server  # noqa: F401  (fixtures are used by name)

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"
KEYS = ["chat.mic.nospeech", "chat.mic.listening", "chat.mic.hearing"]

AUDIO_STUB = """
(() => {
  window.__micLevel = 0;
  window.__audio = {made: 0, closed: 0};
  class FakeCtx {
    constructor() { window.__audio.made += 1; this.state = window.__ctxState || 'running'; window.__ctx = this; }
    resume() { window.__audio.resumed = (window.__audio.resumed || 0) + 1; return Promise.resolve(); }
    close() { window.__audio.closed += 1; return Promise.resolve(); }
    createMediaStreamSource() { return {connect() {}, disconnect() {}}; }
    createAnalyser() {
      return {fftSize: 2048, disconnect() {},
        getFloatTimeDomainData(buf) { buf.fill(window.__micLevel); }};
    }
  }
  window.AudioContext = FakeCtx;
})();
"""

SPEECH, QUIET = 0.2, 0.001


def start(browser, server, audio=True):  # noqa: F811
    page = make_page(browser, server)
    page.add_init_script(MIC_STUB)
    if audio:
        page.add_init_script(AUDIO_STUB)
    else:
        page.add_init_script("delete window.AudioContext; delete window.webkitAudioContext;")
    calls = []
    go(page, "#/find", ChatMock(state={"stt": True}))
    transcribe_route(page, calls)
    open_chat(page)
    page.locator("#chat-mic").wait_for()
    page.clock.install()
    page.locator("#chat-mic").click()
    page.wait_for_selector("#chat-mic.rec")
    return page, calls


def level(page, value):
    page.evaluate("(v) => { window.__micLevel = v; }", value)


def test_texts_are_in_both_languages():
    pl = json.loads((HUB2 / "i18n" / "pl.json").read_text(encoding="utf-8"))
    en = json.loads((HUB2 / "i18n" / "en.json").read_text(encoding="utf-8"))
    for key in KEYS:
        assert pl[key] and en[key], key
    assert pl["chat.mic.nospeech"] == "Nie usłyszałem mowy — nagrywanie anulowane."
    assert en["chat.mic.nospeech"] == "No speech heard — recording cancelled."


def test_decision_function_is_pure_and_follows_the_ai_gm_rules(browser, server):  # noqa: F811
    page = make_page(browser, server)
    go(page, "#/find", ChatMock(state={"stt": True}))
    out = page.evaluate(
        """async () => {
          const url = performance.getEntriesByType('resource').map((e) => e.name).find((n) => /\\/chat\\.js/.test(n));
          const {micVadStep} = await import(url);
          const T = {silenceMs: 1500, noSpeechMs: 8000, graceMs: 800, minRms: 0.01, noiseMul: 2};
          const s0 = {t0: 0, floor: 0.004, hadSpeech: false, lastVoice: 0};
          const r = {};
          r.quiet = micVadStep(s0, 0.001, 100, T);
          r.floorMoved = r.quiet.state.floor;
          r.speech = micVadStep(s0, 0.2, 100, T);
          r.noSpeech = micVadStep(s0, 0.001, 8000, T).action;
          r.beforeNoSpeech = micVadStep(s0, 0.001, 7999, T).action;
          const spoke = {...s0, hadSpeech: true, lastVoice: 1000};
          r.stopAt = micVadStep(spoke, 0.001, 2500, T).action;
          r.notYet = micVadStep(spoke, 0.001, 2499, T).action;
          r.stillTalking = micVadStep(spoke, 0.2, 9000, T).action;
          r.noiseyFloor = micVadStep({...spoke, floor: 0.02}, 0.03, 9000, T).state.speech; // 0.03 < 2*0.02
          r.frozen = JSON.stringify(s0);
          return r;
        }""")
    assert out["quiet"]["action"] == "none" and out["quiet"]["state"]["hadSpeech"] is False
    assert abs(out["floorMoved"] - (0.004 * 0.92 + 0.001 * 0.08)) < 1e-9
    assert out["speech"]["state"]["hadSpeech"] is True and out["speech"]["state"]["speech"] is True
    assert out["speech"]["state"]["floor"] == 0.004  # the floor follows non-speech frames only
    assert out["noSpeech"] == "cancel" and out["beforeNoSpeech"] == "none"
    assert out["stopAt"] == "stop" and out["notYet"] == "none" and out["stillTalking"] == "none"
    assert out["noiseyFloor"] is False
    assert json.loads(out["frozen"]) == {"t0": 0, "floor": 0.004, "hadSpeech": False, "lastVoice": 0}
    page.context.close()


def test_no_speech_for_8_seconds_cancels_without_transcribing(browser, server):  # noqa: F811
    page, calls = start(browser, server)
    page.wait_for_selector("#chat-mic.listening")
    page.clock.run_for(7_000)
    assert page.locator("#chat-mic.rec").count() == 1
    page.clock.run_for(1_500)
    page.wait_for_selector("#chat-mic:not(.rec)")
    page.wait_for_selector("#chat-micerr:not([hidden])")
    assert page.locator("#chat-micerr").inner_text() == "Nie usłyszałem mowy — nagrywanie anulowane."
    assert calls == [] and page.locator("#chat-input").input_value() == ""
    assert page.evaluate("window.__mic.tracksStopped") == 1
    assert page.evaluate("window.__audio.closed") == page.evaluate("window.__audio.made") == 1
    page.context.close()


def test_a_suspended_context_never_invents_silence(browser, server):  # noqa: F811
    """iOS Safari may keep the context suspended (zeros from the analyser): no cancel then, and the
    8 s no-speech clock starts only once audio flows."""
    page = make_page(browser, server)
    page.add_init_script(MIC_STUB)
    page.add_init_script(AUDIO_STUB)
    page.add_init_script("window.__ctxState = 'suspended';")
    calls = []
    go(page, "#/find", ChatMock(state={"stt": True}))
    transcribe_route(page, calls)
    open_chat(page)
    page.locator("#chat-mic").wait_for()
    page.clock.install()
    page.locator("#chat-mic").click()
    page.wait_for_selector("#chat-mic.rec")
    page.clock.run_for(12_000)
    assert page.locator("#chat-mic.rec").count() == 1
    assert page.evaluate("window.__audio.resumed") >= 1
    page.evaluate("window.__ctx.state = 'running'")
    page.clock.run_for(7_000)
    assert page.locator("#chat-mic.rec").count() == 1
    page.clock.run_for(1_500)
    page.wait_for_selector("#chat-mic:not(.rec)")
    assert calls == []
    page.context.close()


def test_speech_then_silence_stops_by_itself_and_does_not_send(browser, server):  # noqa: F811
    page, calls = start(browser, server)
    level(page, SPEECH)
    page.clock.run_for(1_000)
    level(page, QUIET)
    page.clock.run_for(1_200)
    assert page.locator("#chat-mic.rec").count() == 1  # 1.2 s of silence is not enough
    page.clock.run_for(600)
    page.wait_for_function("document.querySelector('#chat-input').value === 'wpisz to'")
    assert len(calls) == 1
    assert page.locator("#chat-micerr").is_hidden()
    assert page.evaluate("window.__mic.tracksStopped") == 1
    assert page.evaluate("window.__audio.closed") == 1
    # nothing was sent to the assistant: the log has no user bubble with that text
    assert "wpisz to" not in page.locator("#chat-log").inner_text()
    page.context.close()


def test_continuing_speech_does_not_stop_the_recording(browser, server):  # noqa: F811
    page, calls = start(browser, server)
    level(page, SPEECH)
    page.clock.run_for(20_000)
    assert page.locator("#chat-mic.rec").count() == 1 and calls == []
    page.context.close()


def test_a_manual_tap_still_stops_at_once(browser, server):  # noqa: F811
    page, calls = start(browser, server)
    level(page, SPEECH)
    page.clock.run_for(300)
    page.locator("#chat-mic").click()
    page.wait_for_function("document.querySelector('#chat-input').value === 'wpisz to'")
    assert len(calls) == 1 and page.evaluate("window.__audio.closed") == 1
    page.context.close()


def test_without_audio_context_the_old_manual_behaviour_stays(browser, server):  # noqa: F811
    page, calls = start(browser, server, audio=False)
    page.clock.run_for(30_000)  # no cancel, no auto stop
    assert page.locator("#chat-mic.rec").count() == 1 and calls == []
    assert page.locator("#chat-mic.listening").count() == 0 and page.locator("#chat-micerr").is_hidden()
    page.locator("#chat-mic").click()
    page.wait_for_function("document.querySelector('#chat-input').value === 'wpisz to'")
    assert len(calls) == 1
    page.context.close()


def test_level_indicator_follows_speech(browser, server):  # noqa: F811
    page, _ = start(browser, server)
    mic = page.locator("#chat-mic")
    page.wait_for_selector("#chat-mic.listening")
    listening = mic.get_attribute("aria-label")
    assert listening.startswith("Słucham…")
    level(page, SPEECH)
    page.clock.run_for(300)
    page.wait_for_selector("#chat-mic.speaking")
    assert float(mic.evaluate("(e) => e.style.getPropertyValue('--mic-level')")) >= 0.9
    assert mic.get_attribute("aria-label").startswith("Słyszę Cię…")
    level(page, QUIET)
    page.clock.run_for(300)
    assert float(mic.evaluate("(e) => e.style.getPropertyValue('--mic-level')")) <= 0.05
    page.context.close()
