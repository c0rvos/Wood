"""Desktop-only Windows speech. Audio stays in System.Speech, outside the UI and API."""
from queue import Empty, Queue
from threading import Event, Lock, Thread
from time import monotonic
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from backend.model_router import private_text
from backend.providers.models import ModelError

WAKE = ("Hey Wood",)
INTERRUPT = WAKE + ("Stop speaking", "Stop response", "Stop listening", "End conversation")
COMMANDS = INTERRUPT + ("Read last reply", "Read my plan", "Repeat that", "Show my day",
                        "Show my tasks", "Open calendar", "Open computer control","Open workflows") + tuple(
    prefix + mode + " mode" for mode in ("Talk", "Plan", "Build") for prefix in ("", "Switch to ")
)


class VoiceAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    action: Literal["dictate", "listen", "wake", "interrupt", "speak", "poll", "stop"]
    language: str = Field(default="", max_length=32)
    voice: str = Field(default="", max_length=128)
    rate: int = Field(default=0, ge=-5, le=5)
    text: str = Field(default="", max_length=12000)
    barge: StrictBool = False


def load_speech():
    import clr
    clr.AddReference("System.Speech, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35")


def devices():
    load_speech()
    from System.Speech.Recognition import SpeechRecognitionEngine
    from System.Speech.Synthesis import SpeechSynthesizer
    synth = SpeechSynthesizer()
    try:
        return {
            "languages": list(dict.fromkeys(r.Culture.Name for r in SpeechRecognitionEngine.InstalledRecognizers())),
            "voices": [{"name":v.VoiceInfo.Name, "language":v.VoiceInfo.Culture.Name}
                       for v in synth.GetInstalledVoices() if v.Enabled],
        }
    finally:
        synth.Dispose()


def recognizer(language, mode):
    from System import Array, String
    from System.Speech.Recognition import (SpeechRecognitionEngine, Grammar, GrammarBuilder,
                                           Choices, DictationGrammar)
    choices = list(SpeechRecognitionEngine.InstalledRecognizers())
    info = next((r for r in choices if r.Culture.Name == language), None) if language else next(iter(choices), None)
    if info is None:
        raise ValueError("Missing speech recognizer")
    engine = SpeechRecognitionEngine(info)
    try:
        if mode != "dictate":
            phrases = WAKE if mode == "wake" else COMMANDS if mode == "listen" else INTERRUPT
            builder = GrammarBuilder()
            builder.Culture = info.Culture
            builder.Append(Choices(Array[String](phrases)))
            grammar = Grammar(builder)
            grammar.Name = "commands"
            grammar.Priority = 5
            engine.LoadGrammar(grammar)
        if mode in ("listen", "dictate"):
            engine.LoadGrammar(DictationGrammar())
        return engine
    except Exception:
        engine.Dispose()
        raise


class WindowsAudio:
    def __init__(self):
        self.engine = self.synth = self.prompt = None
        self.results = Queue(maxsize=2)

    def start(self, body):
        load_speech()
        if body.action != "speak" or body.barge:
            from System.Speech.Recognition import RecognizeMode
            self.engine = recognizer(body.language, body.action)
            self.engine.SpeechRecognized += self.heard
            self.engine.RecognizeCompleted += self.completed
            self.engine.SetInputToDefaultAudioDevice()
            self.engine.RecognizeAsync(RecognizeMode.Multiple)
        if body.action == "speak":
            from System.Speech.Synthesis import SpeechSynthesizer
            self.synth = SpeechSynthesizer()
            if body.voice:
                self.synth.SelectVoice(body.voice)
            self.synth.Rate = body.rate
            self.synth.SetOutputToDefaultAudioDevice()
            self.prompt = self.synth.SpeakAsync(body.text)

    def heard(self, _, event):
        result = event.Result
        command = result.Grammar.Name == "commands"
        if command and result.Confidence < .76:
            return
        if result.Text and not self.results.full():
            self.results.put_nowait({"state":"heard", "text":str(result.Text)[:8000],
                                     "confidence":float(result.Confidence), "command":command})

    def completed(self, _, event):
        if not event.Cancelled and not self.results.full():
            self.results.put_nowait({"state":"error", "error":"microphone"})

    def check(self):
        try:
            return self.results.get_nowait()
        except Empty:
            if self.prompt is not None and self.prompt.IsCompleted:
                return {"state":"finished"}

    def close(self):
        for obj, cancel in ((self.synth, "SpeakAsyncCancelAll"), (self.engine, "RecognizeAsyncCancel")):
            if obj is not None:
                try:
                    getattr(obj, cancel)()
                except Exception:
                    pass
                try:
                    obj.Dispose()
                except Exception:
                    pass


class Voice:
    """One active job per desktop. Discard stale audio when a newer job replaces it."""
    def __init__(self, factory=WindowsAudio):
        self.factory = factory
        self.lock = Lock()
        self.job = self.worker = None
        self.result = {"state":"off"}
        self.changed = Event()
        self.attention = Event()
        self.closing = False
        self.deadline = 0

    def control(self, body: VoiceAction):
        with self.lock:
            if self.closing:
                raise ModelError("voice_unavailable", 503)
            if body.action in ("stop", "poll"):
                if not self.job or self.job.id != body.id:
                    return {"state":"off"}
                if body.action == "poll" and monotonic() < self.deadline:
                    self.deadline = monotonic()+12
                    result = self.result
                    if result["state"] in ("starting", "active"):
                        return result
                else:
                    result = {"state":"off"}
                self.job = None
                self.result = {"state":"off"}
                self.changed.set()
                return result
            if body.action == "speak" and (not body.text.strip() or private_text(body.text)):
                raise ModelError("voice_private")
            self.job = body
            self.result = {"state":"starting"}
            self.deadline = monotonic()+12
            if not self.worker:
                self.worker = Thread(target=self._run, name="WOOD-Voice", daemon=True)
                self.worker.start()
            self.changed.set()
            return self.result

    def _run(self):
        while True:
            with self.lock:
                if self.closing:
                    return
                self.changed.clear()
                if monotonic() >= self.deadline:
                    self.job = None
                    self.result = {"state":"off"}
                job = self.job if self.result["state"] == "starting" else None
            if job is None:
                self.changed.wait(1)
                continue
            audio = self.factory()
            result = {"state":"off"}
            try:
                audio.start(job)
                with self.lock:
                    if self.job is job:
                        self.result = {"state":"active"}
                timeout = monotonic()+25 if job.action in ("listen","dictate") else None
                while not self.changed.wait(.05) and monotonic() < self.deadline:
                    event = audio.check()
                    if event:
                        result = event
                        break
                    if timeout and monotonic() >= timeout:
                        result = {"state":"timeout"}
                        break
            except Exception:
                result = {"state":"error", "error":"output" if job.action=="speak" else "microphone"}
            finally:
                audio.close()
            with self.lock:
                if self.job is job:
                    self.result = result
                    if result.get("text","").casefold() == "hey wood" and job.action != "dictate":
                        self.attention.set()
            event = None
            del audio, result, job

    def stop(self):
        with self.lock:
            self.job = None
            self.result = {"state":"off"}
            self.attention.clear()
            self.changed.set()

    def shutdown(self):
        with self.lock:
            self.closing = True
            self.job = None
            self.changed.set()
        if self.worker:
            self.worker.join(4)


def voice_routes(voice):
    router = APIRouter(prefix="/api/v1")

    @router.get("/voice")
    def options():
        if voice is None:
            raise ModelError("voice_unavailable", 503)
        try:
            return devices()
        except Exception:
            raise ModelError("voice_unavailable", 503) from None

    @router.post("/voice")
    def act(body: VoiceAction):
        if voice is None:
            raise ModelError("voice_unavailable", 503)
        return voice.control(body)

    return router
