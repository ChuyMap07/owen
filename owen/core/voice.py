"""Voz: leer respuestas en voz alta y dictar peticiones, sin Internet.

- Leer: voces instaladas en Windows (System.Speech, por PowerShell); en Linux, spd-say o espeak-ng.
- Dictar: micrófono con `sounddevice` y reconocimiento con Whisper (`faster-whisper`, modelo «base» o
  «small» en español). El modelo se descarga una sola vez a la carpeta de Owen.
"""

import os
import re
import shutil
import subprocess  # nosec B404 - voz del sistema (SAPI, say, spd-say, espeak)
import sys
import threading

SAMPLE_RATE = 16000
VOICE_PACKAGES = {"faster-whisper": "faster_whisper", "sounddevice": "sounddevice"}
WHISPER_SIZES = {"base": "Rápido (base, ~145 MB)", "small": "Más preciso (small, ~480 MB)"}
# Palabras que Whisper suele escribir mal en dictado de SIG: se le dan como contexto.
GIS_PROMPT = ("QGIS, capa, capas, shapefile, GeoPackage, ráster, MDE, buffer, SRC, EPSG, UTM, ITRF2008, NAD27, "
              "layout, simbología, categorizada, graduada, etiquetas, geoproceso, Processing, PyQGIS, INEGI, SGM, "
              "municipios, polígonos, NDVI, curvas de nivel, pendiente.")

_FLAGS = 0x08000000 if os.name == "nt" else 0   # sin ventana de consola en Windows


# ------------------------------------------------------------------ leer en voz alta
def plain(text):
    """Quita markdown, enlaces y símbolos para que la voz no los lea."""
    t = re.sub(r"```.*?```", " (código) ", text or "", flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"[*_`#>|]+", " ", t)
    t = re.sub(r"https?://\S+", "", t)
    t = t.replace("•", ",").replace("›", ",")
    return re.sub(r"\s+", " ", t).strip()


class Speaker:
    def __init__(self):
        self._proc = None

    def available(self):
        return os.name == "nt" or bool(shutil.which("say") or shutil.which("spd-say") or
                                        shutil.which("espeak-ng") or shutil.which("espeak"))

    def voices(self):
        if sys.platform == "darwin" and shutil.which("say"):
            try:
                out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=20).stdout  # nosec
            except (OSError, subprocess.SubprocessError):
                return []
            voices = []
            for line in out.splitlines():
                m = re.match(r"^(.+?)\s{2,}([a-z]{2}[_-][A-Za-z]{2})\b", line)
                if m:
                    voices.append((m.group(1).strip(), m.group(2).replace("_", "-")))
            voices.sort(key=lambda v: (not v[1].lower().startswith("es"), v[0]))
            return voices
        if os.name != "nt":
            return []
        ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              "$s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name + '|' + $_.VoiceInfo.Culture.Name }")
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                                 timeout=20, creationflags=_FLAGS).stdout
        except (OSError, subprocess.SubprocessError):
            return []
        voices = []
        for line in out.splitlines():
            if "|" in line:
                name, culture = line.strip().split("|", 1)
                voices.append((name, culture))
        voices.sort(key=lambda v: (not v[1].lower().startswith("es"), v[0]))
        return voices

    def speak(self, text, speed=1.0, voice=None):
        self.stop()
        t = plain(text)
        if not t:
            return
        if os.name == "nt":
            rate = max(-10, min(10, int(round((float(speed) - 1.0) * 6))))
            sel = ("try { $s.SelectVoice('%s') } catch {}; " % voice.replace("'", "''")) if voice else (
                "foreach ($v in $s.GetInstalledVoices()) { if ($v.VoiceInfo.Culture.Name -like 'es*') "
                "{ $s.SelectVoice($v.VoiceInfo.Name); break } }; ")
            ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "%s$s.Rate=%d; $t=[Console]::In.ReadToEnd(); $s.Speak($t)" % (sel, rate))
            try:
                self._proc = subprocess.Popen(["powershell", "-NoProfile", "-Command", ps], stdin=subprocess.PIPE,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                              creationflags=_FLAGS)
                self._proc.stdin.write(t.encode("utf-8"))
                self._proc.stdin.close()
            except OSError:
                self._proc = None
            return
        if sys.platform == "darwin" and shutil.which("say"):
            if not voice:
                es = [n for n, c in self.voices() if c.lower().startswith("es")]
                voice = es[0] if es else None
            args = ["say", "-r", str(int(180 * float(speed)))] + (["-v", voice] if voice else []) + [t]
            self._proc = subprocess.Popen(args)  # nosec B603
            return
        exe = shutil.which("spd-say")
        if exe:
            self._proc = subprocess.Popen([exe, "-l", "es", "-r", str(int((float(speed) - 1) * 60)), "-w", t])
            return
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if exe:
            self._proc = subprocess.Popen([exe, "-v", "es", "-s", str(int(170 * float(speed))), t])

    def speaking(self):
        return self._proc is not None and self._proc.poll() is None

    def stop(self):
        if self.speaking():
            try:
                self._proc.kill()
            except OSError:
                pass
        self._proc = None


SPEAKER = Speaker()


# ------------------------------------------------------------------ dictado
def dictation_ready():
    import importlib.util
    return all(importlib.util.find_spec(m) is not None for m in VOICE_PACKAGES.values())


def models_dir():
    from . import settings
    path = os.path.join(settings.data_dir(), "voz")
    os.makedirs(path, exist_ok=True)
    return path


def model_downloaded(size):
    d = os.path.join(models_dir(), "models--Systran--faster-whisper-%s" % size)
    return os.path.isdir(d) and any(f.endswith(".bin") for _r, _d, fs in os.walk(d) for f in fs)


class Recorder:
    """Graba del micrófono (16 kHz, mono). Avisa cuando hay un silencio de `pause` segundos después de haber
    hablado (para enviar solo, como en ArcGIS Pro)."""

    def __init__(self, pause=None, on_level=None, on_pause=None):
        self.pause = pause
        self.on_level = on_level
        self.on_pause = on_pause
        self._chunks = []
        self._stream = None
        self._spoke = False
        self._quiet = 0.0
        self._fired = False

    def start(self):
        import numpy as np
        try:
            import sounddevice as sd
        except OSError as exc:   # Linux sin PortAudio
            raise RuntimeError("Falta la biblioteca de audio PortAudio. En Linux instálala con el gestor de paquetes "
                               "(p. ej. «sudo apt install libportaudio2») y reinicia QGIS. (%s)" % exc)
        self._chunks = []

        def cb(indata, frames, _time, _status):
            block = indata[:, 0].copy()
            self._chunks.append(block)
            level = float(np.sqrt(np.mean(block * block)) + 1e-9)
            if self.on_level:
                self.on_level(level)
            if level > 0.02:
                self._spoke, self._quiet = True, 0.0
            elif self._spoke:
                self._quiet += frames / SAMPLE_RATE
                if self.pause and self._quiet >= self.pause and not self._fired and self.on_pause:
                    self._fired = True
                    self.on_pause()
        try:
            self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=cb,
                                          blocksize=1600)
            self._stream.start()
        except Exception as exc:  # noqa: BLE001 - sin micrófono o sin permiso
            self._stream = None
            hint = ("En macOS, da permiso de micrófono a QGIS en Ajustes del Sistema › Privacidad y seguridad › "
                    "Micrófono y reinicia QGIS." if sys.platform == "darwin" else
                    "Revisa que haya un micrófono conectado y que el sistema le dé permiso a QGIS.")
            raise RuntimeError("No pude abrir el micrófono. %s (%s)" % (hint, exc))

    def stop(self):
        import numpy as np
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:  # noqa: BLE001
                pass
            self._stream = None
        return np.concatenate(self._chunks) if self._chunks else np.zeros(0, dtype="float32")


_MODEL = {}
_LOCK = threading.Lock()


def transcribe(audio, size="base"):
    """Audio (float32 16 kHz) -> texto en español."""
    if audio is None or len(audio) < SAMPLE_RATE * 0.3:
        return ""
    with _LOCK:
        key = size
        if key not in _MODEL:
            from faster_whisper import WhisperModel
            _MODEL.clear()
            _MODEL[key] = WhisperModel(size, device="cpu", compute_type="int8", download_root=models_dir())
        model = _MODEL[key]
    segments, _info = model.transcribe(audio, language="es", beam_size=5, vad_filter=True,
                                       initial_prompt=GIS_PROMPT, condition_on_previous_text=False)
    text = " ".join(s.text.strip() for s in segments).strip()
    return text


def decode(data):
    """Audio comprimido (OGG/Opus de Telegram, MP3…) -> float32 a 16 kHz, con PyAV, que ya trae faster-whisper.
    No se usa su `decode_audio`: algunas versiones no abren archivos con el PyAV más reciente."""
    import io

    import av
    import numpy as np
    chunks = []
    with av.open(io.BytesIO(data), mode="r") as container:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        for frame in container.decode(audio=0):
            frame.pts = None
            chunks += [f.to_ndarray().reshape(-1) for f in resampler.resample(frame)]
        chunks += [f.to_ndarray().reshape(-1) for f in resampler.resample(None)]
    return np.concatenate(chunks).astype("float32") / 32768.0 if chunks else np.zeros(0, dtype="float32")


def transcribe_bytes(data, size="base"):
    """Una nota de voz ya grabada -> texto. Todo se hace en este equipo."""
    return transcribe(decode(data), size)


def prepare(size="base"):
    """Descarga y carga el modelo de voz (para hacerlo antes de la primera vez)."""
    with _LOCK:
        if size not in _MODEL:
            from faster_whisper import WhisperModel
            _MODEL.clear()
            _MODEL[size] = WhisperModel(size, device="cpu", compute_type="int8", download_root=models_dir())
