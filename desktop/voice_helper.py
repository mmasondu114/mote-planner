"""Offline voice-to-text (Windows winmm PCM capture + sherpa-onnx SenseVoiceSmall)."""

from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from ctypes import byref, c_char_p, c_int, c_size_t, c_uint16, c_uint32, c_void_p, sizeof
from pathlib import Path
from typing import Callable

import httpx
from PySide6.QtCore import QMicrophonePermission, QObject, QThread, Qt, Signal
from PySide6.QtWidgets import QApplication

SAMPLE_RATE = 16000
_HF_BASE = "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main"
_MODEL_FILES = ("model.int8.onnx", "tokens.txt")

_REC_LOCK = threading.Lock()
_RECOGNIZER = None
_RECOGNIZER_DIR: Path | None = None


def model_dir() -> Path:
    override = os.environ.get("MOTE_VOICE_MODEL_DIR")
    if override:
        return Path(override)
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MotePlanner"
    return base / "models" / "sense-voice"


def model_ready() -> bool:
    root = model_dir()
    return all((root / name).is_file() and (root / name).stat().st_size > 0 for name in _MODEL_FILES)


def open_microphone_settings() -> None:
    if sys.platform == "win32":
        try:
            os.startfile("ms-settings:privacy-microphone")  # type: ignore[attr-defined]
        except OSError:
            pass


def _windows_mic_denied() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        for sub in (
            r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone",
            r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone\NonPackaged",
        ):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub) as key:
                    val, _ = winreg.QueryValueEx(key, "Value")
                    if str(val).lower() == "deny":
                        return True
            except OSError:
                continue
    except Exception:
        pass
    return False


def has_microphone_device() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return int(ctypes.windll.winmm.waveInGetNumDevs()) > 0
    except Exception:
        return False


def request_microphone_permission(on_granted: Callable[[], None], on_denied: Callable[[str], None]) -> None:
    """Request OS microphone permission via Qt on demand, then check Windows privacy & device presence."""
    if sys.platform != "win32":
        on_denied("unsupported")
        return
    app = QApplication.instance()
    if app is None:
        on_denied("denied")
        return

    def _finish(status: Qt.PermissionStatus) -> None:
        if status == Qt.PermissionStatus.Denied or _windows_mic_denied():
            on_denied("denied")
        elif not has_microphone_device():
            on_denied("no_device")
        else:
            on_granted()

    perm = QMicrophonePermission()
    status = app.checkPermission(perm)
    if status == Qt.PermissionStatus.Undetermined:
        app.requestPermission(perm, lambda res: _finish(res.status()))
    else:
        _finish(status)


def _ensure_model(on_progress: Callable[[int], None], is_cancelled: Callable[[], bool]) -> Path:
    root = model_dir()
    if model_ready():
        return root
    root.mkdir(parents=True, exist_ok=True)
    for name in _MODEL_FILES:
        target = root / name
        if target.is_file() and target.stat().st_size > 0:
            continue
        part = root / (name + ".part")
        try:
            with httpx.stream("GET", f"{_HF_BASE}/{name}", timeout=httpx.Timeout(30.0, read=120.0),
                              follow_redirects=True, trust_env=True) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("content-length") or 0)
                done = 0
                last_pct = -1
                with part.open("wb") as fh:
                    for chunk in resp.iter_bytes(262144):
                        if is_cancelled():
                            raise RuntimeError("cancelled")
                        fh.write(chunk)
                        done += len(chunk)
                        if name.endswith(".onnx") and total > 0:
                            pct = min(99, int(done * 100 / total))
                            if pct != last_pct:
                                last_pct = pct
                                on_progress(pct)
            if is_cancelled():
                raise RuntimeError("cancelled")
            os.replace(part, target)
        except Exception:
            try:
                if part.exists():
                    part.unlink()
            except OSError:
                pass
            raise
    return root


def _load_recognizer(root: Path):
    global _RECOGNIZER, _RECOGNIZER_DIR
    with _REC_LOCK:
        if _RECOGNIZER is not None and _RECOGNIZER_DIR == root:
            return _RECOGNIZER
        if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                lib_dir = Path(meipass) / "sherpa_onnx" / "lib"
                if lib_dir.is_dir():
                    os.add_dll_directory(str(lib_dir))
        import sherpa_onnx

        threads = max(2, min(6, (os.cpu_count() or 4) // 2))
        rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(root / "model.int8.onnx"),
            tokens=str(root / "tokens.txt"),
            num_threads=threads,
            sample_rate=SAMPLE_RATE,
            use_itn=True,
            language="auto",
            provider="cpu",
        )
        _RECOGNIZER = rec
        _RECOGNIZER_DIR = root
        return rec


class _WaveFormatEx(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("wFormatTag", c_uint16),
        ("nChannels", c_uint16),
        ("nSamplesPerSec", c_uint32),
        ("nAvgBytesPerSec", c_uint32),
        ("nBlockAlign", c_uint16),
        ("wBitsPerSample", c_uint16),
        ("cbSize", c_uint16),
    ]


class _WaveHdr(ctypes.Structure):
    _fields_ = [
        ("lpData", c_char_p),
        ("dwBufferLength", c_uint32),
        ("dwBytesRecorded", c_uint32),
        ("dwUser", c_size_t),
        ("dwFlags", c_uint32),
        ("dwLoops", c_uint32),
        ("lpNext", c_void_p),
        ("reserved", c_size_t),
    ]


def _record_winmm(stop_event: threading.Event, max_seconds: float = 60.0) -> bytes:
    """Capture 16 kHz mono 16-bit PCM from the default Windows input device using winmm.dll."""
    winmm = ctypes.WinDLL("winmm")
    k32 = ctypes.WinDLL("kernel32")

    k32.CreateEventW.argtypes = [c_void_p, c_int, c_int, c_void_p]
    k32.CreateEventW.restype = c_void_p
    k32.WaitForSingleObject.argtypes = [c_void_p, c_uint32]
    k32.WaitForSingleObject.restype = c_uint32
    k32.CloseHandle.argtypes = [c_void_p]
    k32.CloseHandle.restype = c_int

    winmm.waveInOpen.argtypes = [ctypes.POINTER(c_void_p), c_uint32, ctypes.POINTER(_WaveFormatEx), c_size_t, c_size_t, c_uint32]
    winmm.waveInOpen.restype = c_uint32
    for fn in (winmm.waveInPrepareHeader, winmm.waveInAddBuffer, winmm.waveInUnprepareHeader):
        fn.argtypes = [c_void_p, ctypes.POINTER(_WaveHdr), c_uint32]
        fn.restype = c_uint32
    for fn in (winmm.waveInStart, winmm.waveInStop, winmm.waveInReset, winmm.waveInClose):
        fn.argtypes = [c_void_p]
        fn.restype = c_uint32

    fmt = _WaveFormatEx(1, 1, SAMPLE_RATE, SAMPLE_RATE * 2, 2, 16, 0)
    ev = k32.CreateEventW(None, 0, 0, None)
    if not ev:
        raise RuntimeError("Failed to create audio event.")
    hwi = c_void_p()
    buf_bytes = SAMPLE_RATE * 2 // 10  # 100 ms per buffer
    raw_bufs = [ctypes.create_string_buffer(buf_bytes) for _ in range(4)]
    hdrs = [_WaveHdr(lpData=ctypes.cast(b, c_char_p), dwBufferLength=buf_bytes) for b in raw_bufs]
    prepared = False
    chunks: list[bytes] = []
    try:
        rc = winmm.waveInOpen(byref(hwi), 0xFFFFFFFF, byref(fmt), int(ev), 0, 0x00050000)  # WAVE_MAPPER, CALLBACK_EVENT
        if rc != 0:
            raise RuntimeError(f"waveInOpen failed ({rc})")
        for hdr in hdrs:
            if winmm.waveInPrepareHeader(hwi, byref(hdr), sizeof(hdr)) != 0:
                raise RuntimeError("waveInPrepareHeader failed")
            prepared = True
            if winmm.waveInAddBuffer(hwi, byref(hdr), sizeof(hdr)) != 0:
                raise RuntimeError("waveInAddBuffer failed")
        if winmm.waveInStart(hwi) != 0:
            raise RuntimeError("waveInStart failed")
        deadline = time.monotonic() + max_seconds
        while not stop_event.is_set() and time.monotonic() < deadline:
            k32.WaitForSingleObject(ev, 100)
            for buf, hdr in zip(raw_bufs, hdrs):
                if hdr.dwFlags & 0x1:  # WHDR_DONE
                    if hdr.dwBytesRecorded:
                        chunks.append(buf.raw[:hdr.dwBytesRecorded])
                    if not stop_event.is_set() and time.monotonic() < deadline:
                        hdr.dwFlags &= ~0x1
                        winmm.waveInAddBuffer(hwi, byref(hdr), sizeof(hdr))
        winmm.waveInStop(hwi)
        winmm.waveInReset(hwi)
        for buf, hdr in zip(raw_bufs, hdrs):
            if (hdr.dwFlags & 0x1) and hdr.dwBytesRecorded:
                chunks.append(buf.raw[:hdr.dwBytesRecorded])
    finally:
        if hwi.value:
            if prepared:
                for hdr in hdrs:
                    if hdr.dwFlags & 0x2:  # WHDR_PREPARED
                        winmm.waveInUnprepareHeader(hwi, byref(hdr), sizeof(hdr))
            winmm.waveInClose(hwi)
        k32.CloseHandle(ev)
    return b"".join(chunks)


def _transcribe_pcm(pcm: bytes, root: Path) -> str:
    import numpy as np

    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    rec = _load_recognizer(root)
    stream = rec.create_stream()
    stream.accept_waveform(SAMPLE_RATE, samples)
    rec.decode_stream(stream)
    return str(stream.result.text or "").strip()


class VoiceDictationWorker(QThread):
    """Downloads SenseVoiceSmall on first use, captures mic PCM until stopped, and transcribes offline."""

    status_changed = Signal(str)
    transcribed = Signal(str, float)
    failed = Signal(str)
    fallback_ready = Signal(str)  # kept for legacy signal disconnect cleanup

    def __init__(self, lang: str = "zh", max_sec: int = 60, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.lang = lang
        self.max_sec = max_sec
        self._cancel = False
        self._stop_event = threading.Event()
        self.stage = "init"  # "downloading" | "recording" | "loading" | "transcribing"

    def _msg(self, zh: str, en: str) -> str:
        return en if self.lang == "en" else zh

    def stop_and_transcribe(self) -> None:
        """Finish recording and run offline transcription (cancels if still downloading)."""
        if self.stage == "downloading":
            self.stop_listening()
            return
        self._stop_event.set()

    def stop_listening(self) -> None:
        """Abort recording or download without emitting results."""
        self._cancel = True
        self._stop_event.set()

    def run(self) -> None:
        try:
            if not model_ready():
                self.stage = "downloading"
                self.status_changed.emit(self._msg("首次使用，正在下载离线语音模型 0%…", "Downloading offline speech model 0%…"))
                root = _ensure_model(
                    lambda pct: self.status_changed.emit(
                        self._msg(f"首次使用，正在下载离线语音模型 {pct}%…", f"Downloading offline speech model {pct}%…")
                    ),
                    lambda: self._cancel,
                )
            else:
                root = model_dir()
            if self._cancel:
                return

            self.stage = "recording"
            self.status_changed.emit(self._msg("正在聆听… 再点一次结束并转写", "Listening… click again to transcribe"))
            t0 = time.monotonic()
            pcm = _record_winmm(self._stop_event, max_seconds=self.max_sec)
            elapsed = max(0.1, round(time.monotonic() - t0, 1))
            if self._cancel:
                return
            if len(pcm) < SAMPLE_RATE // 2:  # < 0.25 s
                self.failed.emit(self._msg("录音时间太短，请再试一次。", "Recording too short. Please try again."))
                return

            if _RECOGNIZER is None or _RECOGNIZER_DIR != root:
                self.stage = "loading"
                self.status_changed.emit(self._msg("正在加载语音模型…", "Loading speech model…"))
            else:
                self.stage = "transcribing"
                self.status_changed.emit(self._msg("正在识别…", "Transcribing…"))
            text = _transcribe_pcm(pcm, root)
            if self._cancel:
                return
            if text:
                self.transcribed.emit(text, elapsed)
            else:
                self.failed.emit(self._msg("未检测到清晰语音，请再试一次。", "No speech detected. Please try again."))
        except RuntimeError as exc:
            if str(exc) != "cancelled" and not self._cancel:
                self.failed.emit(self._msg(f"语音录音失败：{exc}", f"Voice capture failed: {exc}"))
        except httpx.HTTPError as exc:
            if not self._cancel:
                self.failed.emit(self._msg(f"语音模型下载失败，请检查网络：{exc}", f"Failed to download speech model: {exc}"))
        except Exception as exc:
            if not self._cancel:
                self.failed.emit(self._msg(f"语音识别失败：{exc}", f"Speech recognition failed: {exc}"))


SAMPLE_VOICE_TRANSCRIPTS = {
    "zh": "周五晚上前要交统计实验报告大概需要两小时，周日下午前写完英语论文1500字大概一个半小时，明天下午四点还要练琴一小时不能改时间",
    "en": "Submit statistics lab report by Friday evening taking 2 hours, finish 1500-word English essay by Sunday afternoon taking 90 minutes, and keep piano practice tomorrow at 4pm locked for 1 hour",
}
