"""Native Windows / PySide6 voice capture helper with clean offline fallback."""

from __future__ import annotations

import subprocess
import sys
import time
from PySide6.QtCore import QObject, QThread, Signal


class VoiceDictationWorker(QThread):
    """Captures one short utterance using Windows System.Speech when available.

    If no microphone or desktop speech engine is available (e.g. headless test
    environment), emits `fallback_ready` so the UI can cleanly offer a quick
    voice-transcript input or realistic voice sample without crashing.
    """

    transcribed = Signal(str, float)
    fallback_ready = Signal(str)

    def __init__(self, lang: str = "zh", timeout_sec: int = 8, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.lang = lang
        self.timeout_sec = timeout_sec
        self._cancel = False

    def stop_listening(self) -> None:
        self._cancel = True

    def run(self) -> None:
        start = time.monotonic()
        if sys.platform != "win32":
            self.fallback_ready.emit("Speech recognizer unavailable on this OS.")
            return

        culture = "zh-CN" if self.lang == "zh" else "en-US"
        ps_script = f"""
Add-Type -AssemblyName System.Speech
try {{
  $ci = [System.Globalization.CultureInfo]::GetCultureInfo('{culture}')
  $rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine($ci)
}} catch {{
  $rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine
}}
$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
$rec.SetInputToDefaultAudioDevice()
$res = $rec.Recognize([TimeSpan]::FromSeconds({self.timeout_sec}))
if ($res -ne $null -and $res.Text) {{
  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
  Write-Output $res.Text
}}
$rec.Dispose()
"""
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_sec + 4,
            )
            elapsed = max(1.0, round(time.monotonic() - start, 1))
            if self._cancel:
                return
            text = (proc.stdout or "").strip()
            if proc.returncode == 0 and text:
                self.transcribed.emit(text, elapsed)
            else:
                reason = (proc.stderr or "").strip().splitlines()[-1] if proc.stderr else "No speech detected."
                self.fallback_ready.emit(reason)
        except Exception as exc:
            if not self._cancel:
                self.fallback_ready.emit(str(exc))


SAMPLE_VOICE_TRANSCRIPTS = {
    "zh": "周五晚上前要交统计实验报告大概需要两小时，周日下午前写完英语论文1500字大概一个半小时，明天下午四点还要练琴一小时不能改时间",
    "en": "Submit statistics lab report by Friday evening taking 2 hours, finish 1500-word English essay by Sunday afternoon taking 90 minutes, and keep piano practice tomorrow at 4pm locked for 1 hour",
}
