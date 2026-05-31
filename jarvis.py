"""
J.A.R.V.I.S  —  HOLOGRAPHIC AI INTERFACE  v4.0
Revamped: smooth startup, new chat layout, new voice layout.
Matches reference screenshots exactly.
"""

import sys, os, json, requests, urllib.parse, threading, multiprocessing
import queue, subprocess, math, hashlib, random, platform
from datetime import datetime

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QLabel, QFrame, QSizePolicy,
    QListWidget, QListWidgetItem, QScrollArea, QStackedWidget,
    QGraphicsOpacityEffect, QGridLayout, QProgressBar, QSlider,
    QSpacerItem
)
from PyQt6.QtCore import (
    Qt, QThread, pyqtSignal, QTimer, QPointF, QRectF,
    QPropertyAnimation, QEasingCurve, QParallelAnimationGroup,
    QSize
)
from PyQt6.QtGui import (
    QFont, QColor, QPainter, QBrush, QLinearGradient, QPalette,
    QPen, QRadialGradient, QConicalGradient, QFontDatabase, QPolygonF,
    QPainterPath
)

# ═══════════════════════════════════════════════════════════
#  CONSTANTS
# ═══════════════════════════════════════════════════════════
PARTICLE_COUNT       = 30
ANIMATION_FPS        = 60
MODEL_WARMUP_ENABLED = True
OLLAMA_MODEL         = "qwen2.5:3b"
HISTORY_DIR          = os.path.expanduser("~/.jarvis_chats")
VOICE_CACHE          = os.path.expanduser("~/piper_voices/cache/")
os.makedirs(HISTORY_DIR, exist_ok=True)
os.makedirs(VOICE_CACHE, exist_ok=True)
PIPER_VOICE_MODEL    = os.path.expanduser(
    "~/piper_voices/en_GB-northern_english_male-medium.onnx")
USER_NAME = "SAMAR"

# Colors
C_CYAN   = QColor(0, 212, 255)
C_CYAN2  = QColor(0, 150, 200)
C_GOLD   = QColor(255, 180, 0)
C_GREEN  = QColor(0, 255, 136)
C_RED    = QColor(255, 59, 48)
C_BG     = QColor(2, 6, 14)
C_PANEL  = QColor(4, 14, 30)
C_BORDER = QColor(0, 150, 200, 80)

# ═══════════════════════════════════════════════════════════
#  FONTS
# ═══════════════════════════════════════════════════════════
def _mono(size, bold=False):
    return QFont("Courier New", size, QFont.Weight.Bold if bold else QFont.Weight.Normal)

def _label(text, size=8, color="rgba(0,212,255,200)", bold=False, spacing="1px"):
    l = QLabel(text)
    l.setFont(_mono(size, bold))
    l.setStyleSheet(f"color:{color};background:transparent;border:none;letter-spacing:{spacing};")
    return l

# ═══════════════════════════════════════════════════════════
#  CHAT HISTORY
# ═══════════════════════════════════════════════════════════
def list_saved_chats():
    return sorted([f for f in os.listdir(HISTORY_DIR) if f.endswith(".json")], reverse=True)

def load_chat(filename):
    with open(os.path.join(HISTORY_DIR, filename)) as f:
        return json.load(f)

def save_chat(messages, filename=None):
    if not messages: return None
    if not filename:
        filename = datetime.now().strftime("chat_%Y%m%d_%H%M%S.json")
    with open(os.path.join(HISTORY_DIR, filename), "w") as f:
        json.dump(messages, f, indent=2)
    return filename

def delete_chat(filename):
    p = os.path.join(HISTORY_DIR, filename)
    if os.path.exists(p): os.remove(p)

# ═══════════════════════════════════════════════════════════
#  SYSTEM PROMPT
# ═══════════════════════════════════════════════════════════
_PROMPT_CACHE = {"text": "", "ts": 0}

def build_system_prompt():
    import time
    now_ts = time.time()
    if now_ts - _PROMPT_CACHE["ts"] < 60 and _PROMPT_CACHE["text"]:
        return _PROMPT_CACHE["text"]
    now = datetime.now()
    prompt = (
        f"You are Jarvis, a highly intelligent AI assistant. "
        f"Current date and time: {now.strftime('%A, %B %d, %Y at %I:%M %p')}. "
        f"Always use this when asked about the date or time. "
        f"Be concise, confident, and slightly witty — keep answers SHORT unless detail is needed. "
        f"ONLY if someone directly asks who made you, say Samarbir Singh — "
        f"a real software developer who built you using Python, Ollama, and LLaMA. "
        f"You are NOT from the Marvel universe — only mention if directly asked. "
        f"You have access to real-time news for current events. "
        f"Do NOT say you lack real-time information. "
        f"Never mention your creator, origin, or Marvel unprompted."
    )
    _PROMPT_CACHE["text"] = prompt
    _PROMPT_CACHE["ts"] = now_ts
    return prompt

# ═══════════════════════════════════════════════════════════
#  REAL-TIME NEWS
# ═══════════════════════════════════════════════════════════
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
}
import xml.etree.ElementTree as ET
import re as _re

def _parse_rss(content, max_results=10):
    try:
        root = ET.fromstring(content)
        for elem in root.iter():
            if "}" in elem.tag: elem.tag = elem.tag.split("}", 1)[1]
        items = root.findall(".//item") or root.findall(".//entry")
        out = []
        for item in items[:max_results]:
            title = (item.findtext("title") or "").strip()
            title = title.replace("&amp;","&").replace("&lt;","<").replace("&gt;",">")
            pubdate = (item.findtext("pubDate") or item.findtext("updated") or "").strip()
            desc = _re.sub(r"<[^>]+>", "", (item.findtext("description") or "").strip())[:150]
            if title: out.append((title, pubdate[:22], desc))
        return out
    except Exception: return []

def fetch_google_news_rss(query, max_results=10):
    encoded = urllib.parse.quote(query)
    try:
        r = requests.get(
            f"https://news.google.com/rss/search?q={encoded}&hl=en-IN&gl=IN&ceid=IN:en",
            headers=_HEADERS, timeout=7)
        if r.status_code == 200:
            items = _parse_rss(r.content, max_results)
            if items:
                lines = [f"REAL-TIME NEWS — '{query}':"]
                for n,(t,d,desc) in enumerate(items,1):
                    lines.append(f"{n}. {t}" + (f"  [{d}]" if d else ""))
                return "\n".join(lines)
    except Exception: pass
    return ""

def fetch_context(query):
    results = {}
    def _g(): results["g"] = fetch_google_news_rss(query)
    t = threading.Thread(target=_g, daemon=True); t.start(); t.join(timeout=6)
    return results.get("g","")

def needs_realtime(text):
    triggers = [
        "news","latest","today","current","recent","happening","update","broke",
        "who won","result","score","election","weather","price","stock",
    ]
    return any(t in text.lower() for t in triggers)

# ═══════════════════════════════════════════════════════════
#  VOICE / TTS
# ═══════════════════════════════════════════════════════════
def _cache_key(text):
    return os.path.join(VOICE_CACHE, hashlib.md5(text.encode()).hexdigest() + ".wav")

def speak_with_piper(text):
    cache_file = _cache_key(text)
    if os.path.exists(cache_file): return cache_file
    try:
        import io, piper, wave
        if not os.path.exists(PIPER_VOICE_MODEL): return None
        voice = piper.PiperVoice.load(PIPER_VOICE_MODEL)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf: voice.synthesize_wav(text, wf)
        buf.seek(0)
        with open(cache_file, "wb") as f: f.write(buf.getvalue())
        return cache_file
    except Exception: return None

def _speak_system_to_file(text):
    try:
        import tempfile
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False); tmp.close()
        if sys.platform == "linux":
            subprocess.run(["espeak","-v","en-US","-s","150","-w",tmp.name,text], check=False, timeout=15)
            return tmp.name
        elif sys.platform == "darwin":
            subprocess.run(["say","-v","Daniel","-r","150","-o",tmp.name,"--data-format=LEF32@22050",text], check=False, timeout=15)
            return tmp.name
    except Exception: pass
    return None

def _play_audio(filepath):
    if not filepath or not os.path.exists(filepath): return
    try:
        if sys.platform == "darwin":
            subprocess.run(["afplay", filepath], check=False, timeout=60)
        elif sys.platform == "linux":
            subprocess.run(["ffplay","-nodisp","-autoexit","-loglevel","quiet",filepath], check=False, timeout=60)
        elif sys.platform == "win32":
            subprocess.run(["powershell","-c",f"(New-Object Media.SoundPlayer '{filepath}').PlaySync()"], check=False)
    except Exception: pass

# ═══════════════════════════════════════════════════════════
#  WORKERS
# ═══════════════════════════════════════════════════════════
class ModelWarmupWorker(QThread):
    warmup_complete = pyqtSignal()
    def run(self):
        if not MODEL_WARMUP_ENABLED:
            self.warmup_complete.emit(); return
        try:
            resp = requests.post("http://localhost:11434/api/generate",
                json={"model":OLLAMA_MODEL,"prompt":"Hello","stream":True,
                      "options":{"num_predict":10,"num_ctx":512}},
                timeout=60, stream=True)
            for line in resp.iter_lines():
                if line and json.loads(line).get("done"): break
        except Exception: pass
        self.warmup_complete.emit()

class JarvisWorker(QThread):
    token_received = pyqtSignal(str)
    finished       = pyqtSignal(str)
    error          = pyqtSignal(str)
    def __init__(self, prompt, history, use_news=False):
        super().__init__(); self.prompt=prompt; self.history=history; self.use_news=use_news
    def run(self):
        ctx = ""
        if self.use_news:
            ctx = fetch_context(self.prompt)
        aug = self.prompt
        if ctx:
            aug = (f"REAL-TIME DATA:\n{ctx}\n\nUser question: {self.prompt}\n\n"
                   f"Answer using the data above.")
        trimmed = self.history[:-1][-20:]
        history_text = "\n".join(trimmed)
        full_prompt = f"{build_system_prompt()}\n\n{history_text}\nUser: {aug}\nJarvis:"
        ctx_size = 2048 if len(full_prompt) < 1500 else 4096
        try:
            resp = requests.post("http://localhost:11434/api/generate",
                json={"model":OLLAMA_MODEL,"prompt":full_prompt,"stream":True,
                      "options":{"num_ctx":ctx_size,"num_predict":800,"temperature":0.7,
                                 "top_p":0.9,"top_k":40,"repeat_penalty":1.1,"num_thread":0}},
                timeout=120, stream=True)
            full=""
            for line in resp.iter_lines():
                if line:
                    chunk=json.loads(line); text=chunk.get("response","")
                    if text: self.token_received.emit(text); full+=text
                    if chunk.get("done"): break
            self.finished.emit(full.strip())
        except Exception as e: self.error.emit(str(e))

class VoiceWorker(QThread):
    text_received = pyqtSignal(str)
    error         = pyqtSignal(str)
    def __init__(self):
        super().__init__(); self._stop=threading.Event(); self._frames=[]; self.RATE=16000
    def stop_recording(self): self._stop.set()
    def run(self):
        try:
            import sounddevice as sd, speech_recognition as sr, numpy as np, io, wave
            self._frames=[]; self._stop.clear()
            def cb(indata,frames,time,status):
                if not self._stop.is_set(): self._frames.append(indata.copy())
            with sd.InputStream(samplerate=self.RATE,channels=1,dtype='int16',callback=cb):
                self._stop.wait(timeout=30)
            if not self._frames: self.error.emit("No audio recorded."); return
            audio=np.concatenate(self._frames,axis=0)
            buf=io.BytesIO()
            with wave.open(buf,'wb') as wf:
                wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(self.RATE)
                wf.writeframes(audio.tobytes())
            buf.seek(0)
            rec=sr.Recognizer()
            with sr.AudioFile(buf) as src: aud=rec.record(src)
            self.text_received.emit(rec.recognize_google(aud))
        except ImportError as e: self.error.emit(f"Missing library: {e}")
        except Exception as e:   self.error.emit(str(e))

class TTSWorker(QThread):
    finished_speaking = pyqtSignal()
    def __init__(self, sentence_queue, stop_event):
        super().__init__(); self.sq=sentence_queue; self.stop=stop_event; self._aq=queue.Queue()
    def run(self):
        def synth():
            while not self.stop.is_set():
                try:
                    s=self.sq.get(timeout=0.2)
                    if s is None: self._aq.put(None); break
                    path=speak_with_piper(s) or _speak_system_to_file(s)
                    if path: self._aq.put(path)
                except queue.Empty: continue
        st=threading.Thread(target=synth,daemon=True); st.start()
        while not self.stop.is_set():
            try:
                p=self._aq.get(timeout=0.3)
                if p is None: break
                _play_audio(p)
            except queue.Empty: continue
        st.join(timeout=5); self.finished_speaking.emit()

class VoiceLLMWorker(QThread):
    sentence_ready = pyqtSignal(str)
    finished       = pyqtSignal(str)
    error          = pyqtSignal(str)
    def __init__(self, prompt, history, use_news=False):
        super().__init__(); self.prompt=prompt; self.history=history; self.use_news=use_news
    def run(self):
        import re
        ctx=""
        if self.use_news:
            ctx = fetch_context(self.prompt)
        aug = (f"REAL-TIME DATA:\n{ctx}\n\nQuestion: {self.prompt}" if ctx else self.prompt)
        trimmed_h = self.history[:-1][-20:]
        history_text="\n".join(trimmed_h)
        full_prompt=f"{build_system_prompt()}\n\n{history_text}\nUser: {aug}\nJarvis:"
        try:
            resp=requests.post("http://localhost:11434/api/generate",
                json={"model":OLLAMA_MODEL,"prompt":full_prompt,"stream":True,
                      "options":{"num_ctx":4096,"num_predict":600,"temperature":0.7,
                                 "top_p":0.9,"top_k":40,"repeat_penalty":1.1,"num_thread":4}},
                timeout=120, stream=True)
            full=""; buf=""
            for line in resp.iter_lines():
                if line:
                    chunk=json.loads(line); text=chunk.get("response","")
                    if text:
                        full+=text; buf+=text
                        parts=re.split(r'(?<=[.!?])\s+',buf)
                        for s in parts[:-1]:
                            s=s.strip()
                            if s: self.sentence_ready.emit(s)
                        buf=parts[-1]
                    if chunk.get("done"): break
            if buf.strip(): self.sentence_ready.emit(buf.strip())
            self.finished.emit(full.strip())
        except Exception as e: self.error.emit(str(e))

# ═══════════════════════════════════════════════════════════
#  SHARED WIDGET: ARC REACTOR
# ═══════════════════════════════════════════════════════════
class ArcReactor(QWidget):
    """High-quality arc reactor matching the reference screenshots."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._angle  = 0.0
        self._angle2 = 0.0
        self._pulse  = 0.0
        self._state  = "idle"
        self._energy = 0.0
        self._timer  = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(1000 // ANIMATION_FPS)

    def set_state(self, state):
        self._state = state

    def _step(self):
        speed = 2.5 if self._state == "responding" else 1.0
        if self._state == "listening": speed = 1.8
        self._angle  = (self._angle  + speed * 0.9) % 360
        self._angle2 = (self._angle2 - speed * 0.55) % 360
        self._pulse  = (self._pulse  + 2.5) % 360
        if self._state in ("responding","listening"):
            self._energy = min(1.0, self._energy + 0.04)
        else:
            self._energy = max(0.0, self._energy - 0.015)
        self.update()

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        R = min(cx, cy) - 6
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        state_col = (C_GREEN if self._state == "listening" else
                     QColor(0, 160, 255) if self._state == "responding" else C_CYAN)

        # Deep dark background circle
        bg_grad = QRadialGradient(cx, cy, R)
        bg_grad.setColorAt(0, QColor(0, 20, 40, 220))
        bg_grad.setColorAt(0.6, QColor(0, 10, 25, 200))
        bg_grad.setColorAt(1, QColor(0, 5, 15, 180))
        p.setBrush(QBrush(bg_grad))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(cx, cy), R, R)

        # Outer bezel - dark heavy ring
        p.setPen(QPen(QColor(20, 35, 50, 220), R * 0.12))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), R, R)

        # Segmented outer ring (32 segments)
        n_segs = 32
        seg_gap = 4.0
        for i in range(n_segs):
            a_start = i * (360 / n_segs) + self._angle * 0.15
            a_span  = (360 / n_segs) - seg_gap
            phase = ((i * (360 / n_segs) + self._angle) % 360) / 360
            alpha = int(60 + 140 * abs(math.sin(math.pi * phase)))
            col = QColor(state_col.red(), state_col.green(), state_col.blue(), alpha)
            pen = QPen(col, R * 0.07)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(cx - R * 0.92, cy - R * 0.92, R * 1.84, R * 1.84),
                      int(a_start * 16), int(a_span * 16))

        # Glow ring (bright cyan ring - matches screenshot)
        R3 = R * 0.72
        for gw, ga in [(R*0.12, 12), (R*0.07, 28), (R*0.03, 90), (R*0.015, 200)]:
            p.setPen(QPen(QColor(state_col.red(), state_col.green(), state_col.blue(), ga), gw))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), R3, R3)

        # Rotating dashes on glow ring
        n_ch = 24
        for i in range(n_ch):
            a_start = i * (360 / n_ch) + self._angle
            a_span  = 6
            bright = (i % 3 == 0)
            pen = QPen(QColor(200, 240, 255, 230 if bright else 80),
                       R * 0.022 if bright else R * 0.012)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(QRectF(cx - R3, cy - R3, R3 * 2, R3 * 2),
                      int(a_start * 16), int(a_span * 16))

        # Tick marks ring
        R2 = R * 0.84
        for i in range(48):
            a = math.radians(i * 7.5 + self._angle2 * 0.2)
            ca, sa = math.cos(a), math.sin(a)
            is_major = (i % 4 == 0)
            r0 = R2 - R * (0.07 if is_major else 0.035)
            r1 = R2
            pen = QPen(QColor(state_col.red(), state_col.green(), state_col.blue(),
                              180 if is_major else 60),
                       1.4 if is_major else 0.7)
            p.setPen(pen)
            p.drawLine(QPointF(cx + ca * r0, cy + sa * r0),
                       QPointF(cx + ca * r1, cy + sa * r1))

        # Inner rotating ring segments
        for radius_f, angle_off, pen_w_f, n_s, seg_span in [
            (0.55, self._angle,  0.022, 10, 18),
            (0.40, self._angle2, 0.016, 8,  24),
        ]:
            ri = R * radius_f
            for i in range(n_s):
                deg = angle_off + i * (360 / n_s)
                pen = QPen(state_col, R * pen_w_f)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(cx - ri, cy - ri, ri * 2, ri * 2),
                          int(deg * 16), int(seg_span * 16))

        # Inner static rings
        for r_frac, alpha in [(0.50, 50), (0.36, 30)]:
            ri = R * r_frac
            p.setPen(QPen(QColor(0, 180, 220, alpha), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), ri, ri)

        # Core radial glow (the bright center)
        pulse_s = 0.72 + 0.28 * math.sin(math.radians(self._pulse))
        cg = QRadialGradient(cx, cy, R * 0.30 * pulse_s)
        cg.setColorAt(0, QColor(220, 245, 255, int(200 * pulse_s)))
        cg.setColorAt(0.2, QColor(state_col.red(), state_col.green(), state_col.blue(), int(180 * pulse_s)))
        cg.setColorAt(0.55, QColor(state_col.red(), state_col.green(), state_col.blue(), int(60 * pulse_s)))
        cg.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(QBrush(cg))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(cx, cy), R * 0.30 * pulse_s, R * 0.30 * pulse_s)

        # Bright center spike cross
        for angle_off in [0, 90]:
            for sign in [-1, 1]:
                a = math.radians(angle_off)
                length = R * 0.35 * pulse_s
                x2 = cx + sign * math.cos(a) * length
                y2 = cy + sign * math.sin(a) * length
                grad_pen = QPen(QColor(200, 240, 255, int(160 * pulse_s * (1 - abs(sign*0.5)))), 1.5)
                p.setPen(grad_pen)
                p.drawLine(QPointF(cx, cy), QPointF(x2, y2))

        # White center dot
        p.setBrush(QBrush(QColor(240, 250, 255, 255)))
        p.setPen(QPen(QColor(state_col.red(), state_col.green(), state_col.blue(), 200), 1.5))
        dot_r = max(3, R * 0.04)
        p.drawEllipse(QPointF(cx, cy), dot_r, dot_r)


# ═══════════════════════════════════════════════════════════
#  PANEL BASE
# ═══════════════════════════════════════════════════════════
PANEL_STYLE = """
QFrame {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 rgba(4,14,32,210), stop:1 rgba(2,8,22,200));
    border: 1px solid rgba(0,150,200,70);
    border-top: 1px solid rgba(0,212,255,120);
    border-radius: 4px;
}
"""

def section_header(text):
    f = QFrame()
    f.setStyleSheet("QFrame{background:transparent;border:none;border-bottom:1px solid rgba(0,150,200,60);padding-bottom:2px;}")
    lay = QHBoxLayout(f); lay.setContentsMargins(0,0,0,4); lay.setSpacing(6)
    dot = QLabel("◈"); dot.setFont(_mono(8, True))
    dot.setStyleSheet("color:rgba(0,212,255,180);background:transparent;border:none;")
    lbl = QLabel(text); lbl.setFont(_mono(8, True))
    lbl.setStyleSheet("color:rgba(0,212,255,200);background:transparent;border:none;letter-spacing:2px;")
    lay.addWidget(dot); lay.addWidget(lbl); lay.addStretch()
    return f

def stat_row(label_text, value_text, val_color="#00D4FF"):
    w = QWidget(); w.setStyleSheet("background:transparent;")
    lay = QHBoxLayout(w); lay.setContentsMargins(0,1,0,1); lay.setSpacing(0)
    lbl = QLabel(label_text); lbl.setFont(_mono(8))
    lbl.setStyleSheet("color:rgba(0,170,200,160);background:transparent;border:none;")
    bar = QFrame(); bar.setFixedHeight(2)
    bar.setStyleSheet("background:rgba(0,180,220,40);border:none;")
    val = QLabel(value_text); val.setFont(_mono(8, True))
    val.setStyleSheet(f"color:{val_color};background:transparent;border:none;")
    lay.addWidget(lbl); lay.addWidget(bar, 1); lay.addWidget(val)
    return w

# ═══════════════════════════════════════════════════════════
#  STARTUP SCREEN  (matches reference screenshot 3)
# ═══════════════════════════════════════════════════════════
BOOT_ITEMS = [
    "Initializing JARVIS OS",
    "Loading Core Modules",
    "Establishing Connections",
    "Calibrating Systems",
    "Launching Interface",
    "System Ready",
]

SYSTEM_CHECKS = [
    "POWER SYSTEMS",
    "MEMORY MODULES",
    "NETWORK CONNECTION",
    "AUDIO SYSTEMS",
    "VISUAL INTERFACE",
    "AI CORE",
    "DATABASE",
    "SECURITY PROTOCOLS",
]

class StartupScreen(QWidget):
    boot_complete = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background-color:#02060E;")
        import time as _time
        self._t = 0.0
        self._last_ts = _time.perf_counter()

        # Arc reactor animation state
        self._arc_angle  = 0.0
        self._arc_angle2 = 0.0
        self._arc_pulse  = 0.0

        # Boot items progress
        self._boot_idx   = 0        # which item is current
        self._boot_pct   = 0.0      # 0..100 of current item
        self._boot_done  = [False] * len(BOOT_ITEMS)
        self._checks_done = [False] * len(SYSTEM_CHECKS)
        self._overall_pct = 0.0

        # Welcome text
        self._show_welcome = False
        self._welcome_alpha = 0.0

        # Fade out
        self._finishing = False
        self._fade_out  = 0.0
        self._spoken    = False

        # Simulated system metrics (animate from 0)
        self._mem_pct  = 0.0
        self._cpu_pct  = 0.0
        self._net_pct  = 0.0
        self._pwr_pct  = 0.0

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(1000 // 30)  # 30fps — smooth and efficient

    def _step(self):
        import time as _time
        now_ts = _time.perf_counter()
        dt = min(now_ts - self._last_ts, 0.05)
        self._last_ts = now_ts
        self._t += dt

        t = self._t

        # Arc reactor
        self._arc_angle  = (self._arc_angle  + 60 * dt) % 360
        self._arc_angle2 = (self._arc_angle2 - 38 * dt) % 360
        self._arc_pulse  = (self._arc_pulse  + 180 * dt) % 360

        # Animate system metrics
        self._mem_pct  = min(72,  self._mem_pct  + 80 * dt)
        self._cpu_pct  = min(63,  self._cpu_pct  + 70 * dt)
        self._net_pct  = min(100, self._net_pct  + 110 * dt)
        self._pwr_pct  = min(100, self._pwr_pct  + 120 * dt)

        # Boot sequence: advance one item every ~0.5s
        total_items = len(BOOT_ITEMS)
        total_duration = total_items * 0.55
        elapsed_for_boot = max(0, t - 0.3)
        item_t = elapsed_for_boot / 0.55

        new_boot_idx = min(int(item_t), total_items)
        for i in range(new_boot_idx):
            if not self._boot_done[i]:
                self._boot_done[i] = True
                # Reveal system checks in parallel
                check_idx = min(i, len(SYSTEM_CHECKS) - 1)
                self._checks_done[check_idx] = True

        if new_boot_idx < total_items:
            frac = item_t - int(item_t)
            self._boot_pct = frac * 100
        else:
            self._boot_pct = 100

        # Mark remaining checks as done when boot finishes
        if new_boot_idx >= total_items:
            for i in range(len(SYSTEM_CHECKS)):
                self._checks_done[i] = True

        self._overall_pct = min(100, (elapsed_for_boot / total_duration) * 100)

        # Show welcome once boot done
        all_done = all(self._boot_done)
        if all_done and not self._show_welcome:
            self._show_welcome = True

        if self._show_welcome:
            self._welcome_alpha = min(1.0, self._welcome_alpha + 1.5 * dt)

        # Speak welcome
        if self._show_welcome and not self._spoken and self._welcome_alpha > 0.8:
            self._spoken = True
            def _speak():
                path = speak_with_piper(f"Welcome back, {USER_NAME}. All systems are online.") or \
                       _speak_system_to_file(f"Welcome back, {USER_NAME}. All systems are online.")
                if path: _play_audio(path)
            threading.Thread(target=_speak, daemon=True).start()
            QTimer.singleShot(800, self._begin_finish)

        if self._finishing:
            self._fade_out = min(1.0, self._fade_out + 2.5 * dt)

        self.update()

    def _begin_finish(self):
        self._finishing = True
        QTimer.singleShot(500, self.boot_complete.emit)

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), C_BG)

        # ── Top title bar ──────────────────────────────────
        p.setPen(QPen(QColor(0, 212, 255, 160), 1))
        p.drawLine(0, 34, w, 34)
        p.setFont(QFont("Courier New", 11, QFont.Weight.Bold))
        p.setPen(QPen(QColor(0, 212, 255, 220)))
        title = "JARVIS SYSTEM STARTUP"
        tw = p.fontMetrics().horizontalAdvance(title)
        p.drawText(int(cx - tw / 2), 24, title)

        # ── Bottom status bar ──────────────────────────────
        p.setPen(QPen(QColor(0, 100, 150, 100), 1))
        p.drawLine(0, h - 28, w, h - 28)
        p.setFont(_mono(7))
        p.setPen(QPen(QColor(0, 150, 200, 120)))
        p.drawText(14, h - 12, f"JARVIS OS v4.0")
        ver = f"BUILD {datetime.now().strftime('%Y.%m.%d')}"
        vw = p.fontMetrics().horizontalAdvance(ver)
        p.drawText(int(cx - vw/2), h - 12, ver)
        p.drawText(w - 200, h - 12, f"STATUS: {'ONLINE' if self._show_welcome else 'INITIALIZING'}")

        # ── LEFT PANEL: J.A.R.V.I.S title + system status ─
        lx, ly = 24, 50
        lw, lh2 = 260, h - 100

        # JARVIS title
        p.setFont(QFont("Courier New", 22, QFont.Weight.Bold))
        p.setPen(QPen(QColor(0, 212, 255, 230)))
        p.drawText(lx, ly + 28, "J.A.R.V.I.S")
        p.setFont(_mono(7))
        p.setPen(QPen(QColor(0, 150, 200, 160)))
        p.drawText(lx, ly + 44, "JUST A RATHER VERY")
        p.drawText(lx, ly + 57, "INTELLIGENT SYSTEM")

        # System status box
        box_y = ly + 70
        self._draw_panel_box(p, lx - 4, box_y, lw, 230)
        p.setFont(_mono(8, True))
        p.setPen(QPen(QColor(0, 212, 255, 180)))
        p.drawText(lx + 4, box_y + 18, "SYSTEM STATUS")
        p.setPen(QPen(QColor(0, 150, 200, 80), 0.5))
        p.drawLine(lx, box_y + 24, lx + lw - 8, box_y + 24)

        for i, chk in enumerate(SYSTEM_CHECKS):
            iy = box_y + 36 + i * 23
            done = self._checks_done[i]
            p.setFont(_mono(8))
            p.setPen(QPen(QColor(0, 170, 200, 170 if done else 80)))
            p.drawText(lx + 4, iy, chk)
            status = "OK"
            sc = QColor(0, 255, 136, 200) if done else QColor(0, 150, 200, 80)
            p.setPen(QPen(sc)); p.setFont(_mono(8, True))
            sw = p.fontMetrics().horizontalAdvance(status)
            p.drawText(lx + lw - sw - 10, iy, status)

        # Diagnostics
        diag_y = box_y + 240
        self._draw_panel_box(p, lx - 4, diag_y, lw, 120)
        p.setFont(_mono(8, True)); p.setPen(QPen(QColor(0, 212, 255, 180)))
        p.drawText(lx + 4, diag_y + 18, "DIAGNOSTICS")
        # Heartbeat line
        self._draw_heartbeat(p, lx + 4, diag_y + 30, lw - 14, 28)
        p.setFont(_mono(7)); p.setPen(QPen(QColor(0, 255, 136, 180)))
        p.drawText(lx + 4, diag_y + 72, "All systems operational  ✓")
        p.setPen(QPen(QColor(0, 150, 200, 120)))
        p.drawText(lx + 4, diag_y + 87, "Diagnostics complete")
        # Progress bar
        pbar_x = lx + 4; pbar_y = diag_y + 95; pbar_w = lw - 14
        p.setBrush(QBrush(QColor(0, 50, 80, 80))); p.setPen(Qt.PenStyle.NoPen)
        p.drawRect(pbar_x, pbar_y, pbar_w, 10)
        filled = int(pbar_w * self._overall_pct / 100)
        if filled > 0:
            g = QLinearGradient(pbar_x, 0, pbar_x + pbar_w, 0)
            g.setColorAt(0, QColor(0, 140, 200, 200))
            g.setColorAt(1, QColor(0, 212, 255, 255))
            p.setBrush(QBrush(g))
            p.drawRect(pbar_x, pbar_y, filled, 10)
        p.setFont(_mono(7, True)); p.setPen(QPen(QColor(0, 212, 255, 180)))
        p.drawText(pbar_x + pbar_w - 28, pbar_y + 9, f"{int(self._overall_pct)}%")

        # Boot sequence
        boot_y = diag_y + 128
        self._draw_panel_box(p, lx - 4, boot_y, lw, 30 + len(BOOT_ITEMS) * 22)
        p.setFont(_mono(8, True)); p.setPen(QPen(QColor(0, 212, 255, 180)))
        p.drawText(lx + 4, boot_y + 18, "BOOT SEQUENCE")
        for i, item in enumerate(BOOT_ITEMS):
            iy = boot_y + 32 + i * 22
            done = self._boot_done[i]
            p.setFont(_mono(8))
            p.setPen(QPen(QColor(0, 150, 200, 120)))
            p.drawText(lx + 4, iy, ">")
            p.setPen(QPen(QColor(0, 190, 220, 170 if done else 80)))
            p.drawText(lx + 16, iy, item)
            if done:
                p.setPen(QPen(QColor(0, 255, 136, 200)))
                p.setFont(_mono(8, True))
                p.drawText(lx + lw - 68, iy, "COMPLETE")

        # ── RIGHT PANEL: system info + metrics ────────────
        rw = 230
        rx = w - rw - 24

        # System info box
        info_y = 50
        self._draw_panel_box(p, rx, info_y, rw, 155)
        p.setFont(_mono(8, True)); p.setPen(QPen(QColor(0, 212, 255, 180)))
        p.drawText(rx + 8, info_y + 18, "SYSTEM INFORMATION")
        info_rows = [
            ("VERSION", "4.0"),
            ("BUILD", datetime.now().strftime("%Y.%m.%d")),
            ("UPTIME", "00:00:08"),
            ("USER", USER_NAME),
            ("STATUS", "ONLINE" if self._show_welcome else "BOOT"),
        ]
        for i, (k, v) in enumerate(info_rows):
            iy = info_y + 34 + i * 22
            p.setFont(_mono(8)); p.setPen(QPen(QColor(0, 150, 200, 140)))
            p.drawText(rx + 8, iy, k)
            col = QColor(0, 255, 136, 220) if k == "STATUS" and self._show_welcome else QColor(0, 212, 255, 200)
            p.setPen(QPen(col)); p.setFont(_mono(8, True))
            vw2 = p.fontMetrics().horizontalAdvance(v)
            p.drawText(rx + rw - vw2 - 10, iy, v)

        # Memory usage circle
        mem_y = info_y + 165
        self._draw_panel_box(p, rx, mem_y, rw, 105)
        p.setFont(_mono(8, True)); p.setPen(QPen(QColor(0, 212, 255, 180)))
        p.drawText(rx + 8, mem_y + 18, "MEMORY USAGE")
        mcc_x = rx + rw // 2; mcc_y = mem_y + 65
        self._draw_donut(p, mcc_x, mcc_y, 32, self._mem_pct / 100, C_CYAN)
        p.setFont(QFont("Courier New", 13, QFont.Weight.Bold))
        p.setPen(QPen(C_CYAN))
        txt = f"{int(self._mem_pct)}%"
        tw2 = p.fontMetrics().horizontalAdvance(txt)
        p.drawText(int(mcc_x - tw2 / 2), mcc_y + 5, txt)
        p.setFont(_mono(7)); p.setPen(QPen(QColor(0, 150, 200, 130)))
        sub = f"{self._mem_pct * 0.08:.1f} GB / 8.0 GB"
        sw2 = p.fontMetrics().horizontalAdvance(sub)
        p.drawText(int(mcc_x - sw2/2), mcc_y + 20, sub)

        # Processor
        proc_y = mem_y + 115
        self._draw_panel_box(p, rx, proc_y, rw, 70)
        p.setFont(_mono(8, True)); p.setPen(QPen(QColor(0, 212, 255, 180)))
        p.drawText(rx + 8, proc_y + 18, "PROCESSOR")
        self._draw_sparkline(p, rx + 8, proc_y + 26, rw - 16, 28)
        pct_str = f"{int(self._cpu_pct)}%"
        p.setFont(_mono(8, True)); p.setPen(QPen(QColor(0, 212, 255, 200)))
        pw = p.fontMetrics().horizontalAdvance(pct_str)
        p.drawText(rx + rw - pw - 10, proc_y + 18, pct_str)

        # Network
        net_y = proc_y + 80
        self._draw_panel_box(p, rx, net_y, rw, 80)
        p.setFont(_mono(8, True)); p.setPen(QPen(QColor(0, 212, 255, 180)))
        p.drawText(rx + 8, net_y + 18, "NETWORK")
        self._draw_world_dots(p, rx + 8, net_y + 24, rw - 16, 38)
        p.setFont(_mono(7)); p.setPen(QPen(QColor(0, 150, 200, 130)))
        p.drawText(rx + 8, net_y + 68, "GLOBAL CONNECTIVITY")
        p.setFont(_mono(7, True)); p.setPen(QPen(QColor(0, 212, 255, 180)))
        p.drawText(rx + rw - 36, net_y + 68, f"{int(self._net_pct)}%")

        # Power
        pwr_y = net_y + 90
        self._draw_panel_box(p, rx, pwr_y, rw, 70)
        p.setFont(_mono(8, True)); p.setPen(QPen(QColor(0, 212, 255, 180)))
        p.drawText(rx + 8, pwr_y + 18, "POWER LEVEL")
        # Power bar segmented
        seg_count = 20; seg_filled = int(seg_count * self._pwr_pct / 100)
        seg_x = rx + 8; seg_y = pwr_y + 26; seg_w = (rw - 20) // seg_count - 1
        for s in range(seg_count):
            col2 = QColor(0, 212, 255, 200) if s < seg_filled else QColor(0, 60, 100, 60)
            p.setBrush(QBrush(col2)); p.setPen(Qt.PenStyle.NoPen)
            p.drawRect(seg_x + s * (seg_w + 1), seg_y, seg_w, 14)
        p.setFont(_mono(8, True)); p.setPen(QPen(QColor(0, 212, 255, 200)))
        p.drawText(rx + rw - 60, pwr_y + 56, f"{int(self._pwr_pct)}%  OPTIMAL")

        # ── CENTER: Arc Reactor ────────────────────────────
        arc_size = min(w - lw - rw - 80, h - 160)
        arc_size = max(arc_size, 200)
        arx = int(cx - arc_size / 2)
        ary = int(cy - arc_size / 2)
        self._draw_arc_reactor_custom(p, cx, cy, arc_size / 2 - 10)

        # ── Welcome text ───────────────────────────────────
        if self._show_welcome and self._welcome_alpha > 0:
            a = int(255 * self._welcome_alpha)
            box_x2 = int(cx - 280); box_y2 = int(h - 170)
            p.setBrush(QBrush(QColor(0, 10, 24, 180)))
            p.setPen(QPen(QColor(0, 212, 255, int(a * 0.5)), 1))
            p.drawRect(box_x2, box_y2, 560, 90)
            p.setFont(_mono(9)); p.setPen(QPen(QColor(0, 170, 200, int(a * 0.7))))
            line1 = "SYSTEM INITIALIZATION COMPLETE"
            lw2 = p.fontMetrics().horizontalAdvance(line1)
            p.drawText(int(cx - lw2/2), box_y2 + 22, line1)
            p.setFont(QFont("Courier New", 20, QFont.Weight.Bold))
            p.setPen(QPen(QColor(0, 212, 255, a)))
            line2 = f"WELCOME BACK, {USER_NAME}."
            lw3 = p.fontMetrics().horizontalAdvance(line2)
            p.drawText(int(cx - lw3/2), box_y2 + 52, line2)
            p.setFont(_mono(8)); p.setPen(QPen(QColor(0, 150, 200, int(a * 0.6))))
            line3 = "JARVIS IS ONLINE AND AT YOUR SERVICE"
            lw4 = p.fontMetrics().horizontalAdvance(line3)
            p.drawText(int(cx - lw4/2), box_y2 + 70, line3)

            # Waveform under welcome
            self._draw_waveform(p, box_x2, box_y2 + 78, 560, 14)

        # ── Fade overlay ──────────────────────────────────
        if self._fade_out > 0:
            p.fillRect(self.rect(), QColor(2, 6, 14, int(255 * self._fade_out)))

    def _draw_panel_box(self, p, x, y, w, h):
        p.setBrush(QBrush(QColor(0, 8, 22, 180)))
        p.setPen(QPen(QColor(0, 150, 200, 60), 0.8))
        p.drawRect(x, y, w, h)
        p.setPen(QPen(QColor(0, 212, 255, 90), 1.2))
        p.drawLine(x, y, x + w, y)  # top highlight

    def _draw_arc_reactor_custom(self, p, cx, cy, R):
        """Draw the arc reactor inline in paintEvent (no QWidget overhead)."""
        t = self._t

        # Background circle
        bg = QRadialGradient(cx, cy, R)
        bg.setColorAt(0, QColor(0, 25, 50, 230))
        bg.setColorAt(0.7, QColor(0, 12, 28, 210))
        bg.setColorAt(1, QColor(0, 5, 15, 180))
        p.setBrush(QBrush(bg)); p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(cx, cy), R, R)

        # Outer bezel
        p.setPen(QPen(QColor(15, 30, 45, 240), R * 0.10))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), R * 0.95, R * 0.95)

        # Outer segments
        n_segs = 32
        for i in range(n_segs):
            a_start = i * (360 / n_segs) + self._arc_angle * 0.2
            a_span  = (360 / n_segs) - 3.5
            phase = ((i * (360 / n_segs) + self._arc_angle) % 360) / 360
            alpha = int(50 + 160 * abs(math.sin(math.pi * phase)))
            pen = QPen(QColor(0, alpha // 2, alpha, alpha), R * 0.065)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            p.drawArc(QRectF(cx - R * 0.88, cy - R * 0.88, R * 1.76, R * 1.76),
                      int(a_start * 16), int(a_span * 16))

        # Glow ring
        R3 = R * 0.70
        for gw, ga in [(R*0.10, 10), (R*0.06, 25), (R*0.025, 80), (R*0.012, 200)]:
            p.setPen(QPen(QColor(0, 180, 255, ga), gw))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), R3, R3)

        # Rotating chevrons on glow ring
        n_ch = 20
        for i in range(n_ch):
            a_start = i * (360 / n_ch) + self._arc_angle
            a_span  = 7
            bright = (i % 3 == 0)
            pen = QPen(QColor(200, 235, 255, 220 if bright else 70),
                       R * 0.020 if bright else R * 0.010)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(QRectF(cx - R3, cy - R3, R3 * 2, R3 * 2),
                      int(a_start * 16), int(a_span * 16))

        # Tick marks
        R2 = R * 0.82
        for i in range(48):
            a = math.radians(i * 7.5 + self._arc_angle2 * 0.15)
            ca, sa = math.cos(a), math.sin(a)
            is_major = (i % 4 == 0)
            r0 = R2 - R * (0.065 if is_major else 0.032)
            r1 = R2
            pen = QPen(QColor(0, 200, 255, 160 if is_major else 50),
                       1.3 if is_major else 0.6)
            p.setPen(pen)
            p.drawLine(QPointF(cx + ca * r0, cy + sa * r0),
                       QPointF(cx + ca * r1, cy + sa * r1))

        # Inner rings rotating
        for rf, ao, pw_f, ns, ss in [
            (0.54, self._arc_angle, 0.020, 10, 16),
            (0.38, self._arc_angle2, 0.014, 8, 22),
        ]:
            ri = R * rf
            for i in range(ns):
                deg = ao + i * (360 / ns)
                pen = QPen(C_CYAN, R * pw_f)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(cx - ri, cy - ri, ri * 2, ri * 2),
                          int(deg * 16), int(ss * 16))

        # Inner static rings
        for rf, a in [(0.48, 40), (0.33, 25)]:
            ri = R * rf
            p.setPen(QPen(QColor(0, 160, 210, a), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), ri, ri)

        # Core glow
        pulse_s = 0.72 + 0.28 * math.sin(math.radians(self._arc_pulse))
        cg = QRadialGradient(cx, cy, R * 0.28 * pulse_s)
        cg.setColorAt(0, QColor(220, 245, 255, int(210 * pulse_s)))
        cg.setColorAt(0.18, QColor(0, 200, 255, int(180 * pulse_s)))
        cg.setColorAt(0.5, QColor(0, 140, 220, int(70 * pulse_s)))
        cg.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(QBrush(cg)); p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(cx, cy), R * 0.28 * pulse_s, R * 0.28 * pulse_s)

        # Center dot
        p.setBrush(QBrush(QColor(240, 250, 255, 255)))
        p.setPen(QPen(C_CYAN, 1.5))
        p.drawEllipse(QPointF(cx, cy), max(3, R * 0.035), max(3, R * 0.035))

    def _draw_donut(self, p, cx, cy, R, frac, color):
        p.setPen(QPen(QColor(0, 40, 70, 120), R * 0.35))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), R, R)
        p.setPen(QPen(color, R * 0.32))
        p.drawArc(QRectF(cx - R, cy - R, R * 2, R * 2),
                  int(90 * 16), int(-frac * 360 * 16))

    def _draw_heartbeat(self, p, x, y, w, h):
        p.setPen(QPen(C_CYAN, 1.2))
        t = self._t
        pts = []
        n = 80
        for i in range(n):
            fx = i / (n - 1)
            phase = (fx * 4 + t * 1.5) % 1.0
            if 0.3 < phase < 0.5:
                fy = 0.5 + math.sin((phase - 0.3) / 0.2 * math.pi) * 0.9
            else:
                fy = 0.5 + random.uniform(-0.04, 0.04)
            pts.append(QPointF(x + fx * w, y + (1 - fy) * h))
        for i in range(len(pts) - 1):
            p.drawLine(pts[i], pts[i+1])

    def _draw_sparkline(self, p, x, y, w, h):
        p.setPen(QPen(C_CYAN2, 1))
        t = self._t
        pts = []
        n = 50
        for i in range(n):
            fx = i / (n - 1)
            fy = 0.5 + 0.4 * math.sin((fx * 6 + t * 0.8) * math.pi) * math.cos(fx * 3.14)
            pts.append(QPointF(x + fx * w, y + (1 - fy) * h))
        for i in range(len(pts) - 1):
            p.drawLine(pts[i], pts[i+1])

    def _draw_world_dots(self, p, x, y, w, h):
        """Simple world map dot pattern."""
        p.setPen(Qt.PenStyle.NoPen)
        dot_positions = [
            (0.12,0.4),(0.18,0.35),(0.14,0.55),(0.22,0.6),(0.30,0.5),(0.28,0.35),
            (0.38,0.38),(0.42,0.5),(0.48,0.4),(0.50,0.55),(0.55,0.45),(0.58,0.35),
            (0.62,0.5),(0.65,0.40),(0.70,0.45),(0.72,0.35),(0.78,0.5),(0.82,0.42),
            (0.85,0.55),(0.90,0.48),(0.92,0.38),(0.45,0.70),(0.48,0.75),(0.52,0.72),
        ]
        for (fx, fy) in dot_positions:
            bright = random.random() > 0.6
            col = QColor(0, 212, 255, 160 if bright else 60)
            p.setBrush(QBrush(col))
            p.drawEllipse(QPointF(x + fx * w, y + fy * h), 1.5, 1.5)

    def _draw_waveform(self, p, x, y, w, h):
        t = self._t
        p.setPen(QPen(QColor(0, 212, 255, 120), 1))
        n = 100
        pts = []
        for i in range(n):
            fx = i / (n - 1)
            amp = 0.5 * math.sin(fx * 20 + t * 3) * math.sin(fx * 7 - t)
            pts.append(QPointF(x + fx * w, y + h/2 + amp * h/2))
        for i in range(len(pts) - 1):
            p.drawLine(pts[i], pts[i+1])


# ═══════════════════════════════════════════════════════════
#  CHAT DASHBOARD  (matches reference screenshot 1)
# ═══════════════════════════════════════════════════════════
class ChatBubble(QFrame):
    def __init__(self, text, is_user=True, parent=None):
        super().__init__(parent)
        self.is_user = is_user
        self._full = text
        self._build(text)

    def _build(self, text):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 3, 4, 3)
        lay.setSpacing(2)

        # Meta row
        meta = QHBoxLayout(); meta.setContentsMargins(8, 0, 8, 0)
        ts = QLabel(datetime.now().strftime("%I:%M %p"))
        ts.setFont(_mono(7))
        ts.setStyleSheet("color:rgba(0,150,200,100);background:transparent;border:none;")
        copy_btn = QPushButton("⎘"); copy_btn.setFixedSize(16, 14)
        copy_btn.setStyleSheet("QPushButton{background:transparent;color:rgba(0,212,255,70);border:none;font-size:9px;}"
                               "QPushButton:hover{color:#00D4FF;}")
        copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(self._full))

        if self.is_user:
            meta.addStretch()
            meta.addWidget(ts)
            meta.addSpacing(8)
            checkmark = QLabel("✓✓"); checkmark.setFont(_mono(7))
            checkmark.setStyleSheet("color:rgba(0,212,255,120);background:transparent;border:none;")
            meta.addWidget(checkmark)
        else:
            icon = QLabel("◉"); icon.setFont(_mono(9))
            icon.setStyleSheet("color:rgba(0,180,220,120);background:transparent;border:none;")
            meta.addWidget(icon)
            meta.addSpacing(4)
            meta.addWidget(copy_btn)
            meta.addStretch()
            meta.addWidget(ts)
        lay.addLayout(meta)

        # Bubble
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel(text)
        self.label.setWordWrap(True)
        self.label.setFont(_mono(10))
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.label.setMaximumWidth(560)

        if self.is_user:
            self.label.setStyleSheet("""
                background:rgba(0,40,100,140);
                color:#E8F8FF;
                border:1px solid rgba(0,180,220,100);
                border-top:1px solid rgba(0,212,255,140);
                border-radius:12px 12px 2px 12px;
                padding:10px 14px;
            """)
            row.addStretch()
            row.addWidget(self.label)
        else:
            self.label.setStyleSheet("""
                background:rgba(0,15,40,160);
                color:#B8F0FF;
                border:1px solid rgba(0,130,180,80);
                border-top:1px solid rgba(0,180,220,120);
                border-radius:12px 12px 12px 2px;
                padding:10px 14px;
            """)
            row.addWidget(self.label)
            row.addStretch()
        lay.addLayout(row)

    def append_text(self, t):
        self._full += t
        self.label.setText(self._full)


class TypingDots(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(28)
        self._dots = [0.3, 0.3, 0.3]
        self._step = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._anim)
        self.hide()

    def start(self): self.show(); self._timer.start(160)
    def stop(self):  self._timer.stop(); self.hide()

    def _anim(self):
        self._step = (self._step + 1) % 3
        for i in range(3): self._dots[i] = 1.0 if i == self._step else 0.3
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = 4; gap = 12; x = 22; y = self.height() // 2
        for alpha in self._dots:
            p.setBrush(QBrush(QColor(0, 212, 255, int(200 * alpha))))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(x, y), r * alpha, r * alpha)
            x += r * 2 + gap


class SystemStatusBar(QWidget):
    """Left panel - CPU/RAM/Disk/Network bars"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self._bars = {}
        for label, key, val in [
            ("CPU Usage", "cpu", 23),
            ("RAM Usage", "ram", 45),
            ("Disk Usage","disk",68),
            ("Network",   "net", 42),
        ]:
            row = QHBoxLayout(); row.setSpacing(8)
            lbl = QLabel(label); lbl.setFont(_mono(8))
            lbl.setStyleSheet("color:rgba(0,170,210,160);background:transparent;border:none;")
            lbl.setFixedWidth(75)
            bar = QProgressBar()
            bar.setRange(0, 100); bar.setValue(val)
            bar.setFixedHeight(5)
            bar.setTextVisible(False)
            bar.setStyleSheet("""
                QProgressBar{background:rgba(0,50,80,100);border:none;border-radius:2px;}
                QProgressBar::chunk{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 rgba(0,120,180,200),stop:1 rgba(0,212,255,255));border-radius:2px;}
            """)
            pct = QLabel(f"{val}%"); pct.setFont(_mono(8, True))
            pct.setStyleSheet("color:rgba(0,212,255,200);background:transparent;border:none;")
            pct.setFixedWidth(32)
            row.addWidget(lbl); row.addWidget(bar, 1); row.addWidget(pct)
            lay.addLayout(row)
            self._bars[key] = (bar, pct)

        # Refresh periodically
        t = QTimer(self); t.timeout.connect(self._refresh); t.start(3000)

    def _refresh(self):
        try:
            import psutil
            vals = {
                "cpu": int(psutil.cpu_percent()),
                "ram": int(psutil.virtual_memory().percent),
                "disk": int(psutil.disk_usage("/").percent),
                "net": min(100, int(psutil.net_io_counters().bytes_sent / 1e6) % 100),
            }
            for k, (bar, pct) in self._bars.items():
                v = vals.get(k, 0)
                bar.setValue(v); pct.setText(f"{v}%")
        except Exception: pass


class ConversationHistory(QWidget):
    item_clicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self._list = QListWidget()
        self._list.setStyleSheet("""
            QListWidget{background:transparent;border:none;outline:none;}
            QListWidget::item{color:rgba(0,180,220,160);font-family:'Courier New';font-size:8px;
                padding:4px 6px;border-radius:3px;margin:1px;}
            QListWidget::item:selected{background:rgba(0,212,255,25);color:#00EEFF;}
            QListWidget::item:hover{background:rgba(0,212,255,12);}
        """)
        self._list.itemClicked.connect(lambda i: self.item_clicked.emit(i.data(Qt.ItemDataRole.UserRole)))
        lay.addWidget(self._list)
        link = QPushButton("VIEW ALL HISTORY")
        link.setFixedHeight(22)
        link.setStyleSheet("QPushButton{background:transparent;color:rgba(0,180,220,140);"
                           "border:none;font-family:'Courier New';font-size:7px;letter-spacing:1px;}"
                           "QPushButton:hover{color:#00D4FF;}")
        link.setCursor(Qt.CursorShape.PointingHandCursor)
        lay.addWidget(link)

    def refresh(self):
        self._list.clear()
        for fname in list_saved_chats()[:6]:
            try:
                ts = fname.replace("chat_","").replace(".json","")
                dt = datetime.strptime(ts, "%Y%m%d_%H%M%S")
                # Try to get first user message as label
                try:
                    msgs = load_chat(fname)
                    for m in msgs:
                        if m.startswith("User: "):
                            label = m[6:40]
                            break
                    else:
                        label = dt.strftime("%b %d  %H:%M")
                except:
                    label = dt.strftime("%b %d  %H:%M")
                time_str = dt.strftime("%I:%M %p") if dt.date() == datetime.now().date() else "Yesterday"
            except:
                label = fname; time_str = ""
            item = QListWidgetItem()
            item.setText(f"▷  {label[:28]}")
            item.setData(Qt.ItemDataRole.UserRole, fname)
            self._list.addItem(item)


class ChatDashboard(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.conversation_history = []
        self.current_bubble = None
        self.worker = None
        self.current_filename = None
        self._deleted = False
        self._t0 = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Top title bar ──────────────────────────────────
        topbar = QWidget()
        topbar.setFixedHeight(40)
        topbar.setStyleSheet("background:rgba(0,8,22,240);border-bottom:1px solid rgba(0,150,200,80);")
        tbl = QHBoxLayout(topbar); tbl.setContentsMargins(16,0,16,0); tbl.setSpacing(12)

        title = QLabel("J.A.R.V.I.S  AI  ASSISTANT")
        title.setFont(QFont("Courier New", 11, QFont.Weight.Bold))
        title.setStyleSheet("color:rgba(0,212,255,220);letter-spacing:4px;background:transparent;")
        tbl.addWidget(title); tbl.addStretch()

        self._status_lbl = QLabel("●  SYSTEM ONLINE")
        self._status_lbl.setFont(_mono(8, True))
        self._status_lbl.setStyleSheet("color:#00FF88;letter-spacing:2px;background:transparent;")
        tbl.addWidget(self._status_lbl)

        for lbl, slot, accent in [
            ("🎙  VOICE", self._open_voice, True),
            ("◉ SAVE",   self._save_chat,  False),
            ("⊗ CLEAR",  self._clear_chat, False),
        ]:
            b = QPushButton(lbl); b.setFixedHeight(28)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            style_base = "font-family:'Courier New';font-size:8px;font-weight:bold;padding:0 10px;border-radius:4px;"
            if accent:
                b.setStyleSheet(f"QPushButton{{background:rgba(0,212,255,25);color:#00EEFF;"
                                f"border:1px solid rgba(0,212,255,160);{style_base}}}"
                                f"QPushButton:hover{{background:rgba(0,212,255,50);}}")
            else:
                b.setStyleSheet(f"QPushButton{{background:rgba(0,212,255,10);color:rgba(0,180,220,150);"
                                f"border:1px solid rgba(0,150,200,60);{style_base}}}"
                                f"QPushButton:hover{{background:rgba(0,212,255,25);color:#00D4FF;}}")
            b.clicked.connect(slot); tbl.addWidget(b)
        root.addWidget(topbar)

        # ── Main 3-column layout ──────────────────────────
        main = QHBoxLayout(); main.setContentsMargins(10,8,10,8); main.setSpacing(10)

        # ─── LEFT COLUMN ────────────────────────────────
        left = QVBoxLayout(); left.setSpacing(8)
        left.setContentsMargins(0,0,0,0)

        # Clock + date
        clock_frame = QFrame(); clock_frame.setFixedWidth(220)
        clock_frame.setStyleSheet(PANEL_STYLE)
        clf = QVBoxLayout(clock_frame); clf.setContentsMargins(12,10,12,10); clf.setSpacing(4)
        self.time_lbl = QLabel()
        self.time_lbl.setFont(QFont("Courier New", 26, QFont.Weight.Bold))
        self.time_lbl.setStyleSheet("color:#00D4FF;letter-spacing:2px;background:transparent;")
        self.ampm_lbl = QLabel(); self.ampm_lbl.setFont(_mono(9))
        self.ampm_lbl.setStyleSheet("color:rgba(0,180,220,160);background:transparent;")
        self.dow_lbl = QLabel()
        self.dow_lbl.setFont(_mono(9, True))
        self.dow_lbl.setStyleSheet("color:rgba(0,200,255,180);letter-spacing:3px;background:transparent;")
        self.date_lbl = QLabel()
        self.date_lbl.setFont(QFont("Courier New", 28, QFont.Weight.Bold))
        self.date_lbl.setStyleSheet("color:#00D4FF;background:transparent;")
        self.year_lbl = QLabel()
        self.year_lbl.setFont(_mono(9))
        self.year_lbl.setStyleSheet("color:rgba(0,180,220,140);background:transparent;")

        row1 = QHBoxLayout()
        row1.addWidget(self.time_lbl); row1.addWidget(self.ampm_lbl); row1.addStretch()
        clf.addLayout(row1)
        clf.addWidget(self.dow_lbl)
        uptime = QLabel("System Uptime"); uptime.setFont(_mono(7))
        uptime.setStyleSheet("color:rgba(0,150,200,120);background:transparent;")
        self.uptime_lbl = QLabel("0h 0m 0s"); self.uptime_lbl.setFont(_mono(8, True))
        self.uptime_lbl.setStyleSheet("color:rgba(0,212,255,160);background:transparent;")
        clf.addWidget(uptime); clf.addWidget(self.uptime_lbl)
        self._start_time = datetime.now()
        t_clock = QTimer(self); t_clock.timeout.connect(self._tick_clock); t_clock.start(1000)
        self._tick_clock()
        left.addWidget(clock_frame)

        # System status panel
        sys_frame = QFrame(); sys_frame.setFixedWidth(220)
        sys_frame.setStyleSheet(PANEL_STYLE)
        syf = QVBoxLayout(sys_frame); syf.setContentsMargins(12,10,12,10); syf.setSpacing(6)
        syf.addWidget(section_header("SYSTEM STATUS"))
        syf.addWidget(SystemStatusBar())
        left.addWidget(sys_frame)

        # Power status panel
        pwr_frame = QFrame(); pwr_frame.setFixedWidth(220)
        pwr_frame.setStyleSheet(PANEL_STYLE)
        pwf = QVBoxLayout(pwr_frame); pwf.setContentsMargins(12,10,12,10); pwf.setSpacing(6)
        pwf.addWidget(section_header("POWER STATUS"))
        pwr_row = QHBoxLayout()
        self._pwr_ring = _MiniRing(); self._pwr_ring.setFixedSize(70,70)
        pwr_row.addWidget(self._pwr_ring)
        pwr_info = QVBoxLayout(); pwr_info.setSpacing(2)
        self._pwr_pct_lbl = QLabel("100%")
        self._pwr_pct_lbl.setFont(QFont("Courier New", 16, QFont.Weight.Bold))
        self._pwr_pct_lbl.setStyleSheet("color:#00D4FF;background:transparent;")
        pwr_info.addWidget(self._pwr_pct_lbl)
        pwr_info.addWidget(_label("ONLINE", 7, "color:#00FF88;"))
        pwr_row.addLayout(pwr_info); pwr_row.addStretch()
        pwf.addLayout(pwr_row)
        conn_lbl = _label("AC POWER CONNECTED", 7, "rgba(0,200,255,140)")
        pwf.addWidget(conn_lbl)
        mode_lbl = _label("High Performance Mode", 7, "rgba(0,150,200,110)")
        pwf.addWidget(mode_lbl)
        left.addWidget(pwr_frame)

        # Voice status
        voice_frame = QFrame(); voice_frame.setFixedWidth(220)
        voice_frame.setStyleSheet(PANEL_STYLE)
        vof = QVBoxLayout(voice_frame); vof.setContentsMargins(12,10,12,10); vof.setSpacing(6)
        vof.addWidget(section_header("VOICE STATUS"))
        self._voice_wave = _MiniWaveform(); self._voice_wave.setFixedHeight(40)
        vof.addWidget(self._voice_wave)
        self._voice_status_lbl = _label("Idle...", 8, "rgba(0,180,220,140)")
        self._voice_status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vof.addWidget(self._voice_status_lbl)
        mic_btn = QPushButton("🎤")
        mic_btn.setFixedSize(36,36)
        mic_btn.setStyleSheet("QPushButton{background:rgba(0,212,255,20);color:#00D4FF;"
                              "border:2px solid rgba(0,212,255,120);border-radius:18px;font-size:16px;}"
                              "QPushButton:hover{background:rgba(0,212,255,50);}")
        mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        mic_btn.clicked.connect(self._open_voice)
        vof.addWidget(mic_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        left.addWidget(voice_frame)
        left.addStretch()

        # Bottom left buttons
        btn_row = QHBoxLayout(); btn_row.setSpacing(6)
        icons = ["⌂","⎘","⬇","🔊","📋"]
        for icon in icons:
            b = QPushButton(icon); b.setFixedSize(36,36)
            b.setStyleSheet("QPushButton{background:rgba(0,212,255,12);color:rgba(0,200,220,160);"
                            "border:1px solid rgba(0,150,200,60);border-radius:4px;font-size:13px;}"
                            "QPushButton:hover{background:rgba(0,212,255,30);}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_row.addWidget(b)
        left.addLayout(btn_row)

        main.addLayout(left)

        # ─── CENTER COLUMN ──────────────────────────────
        center = QVBoxLayout(); center.setSpacing(8)

        # Arc reactor (smaller than startup, matches reference)
        arc_box = QHBoxLayout(); arc_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.arc = ArcReactor()
        self.arc.setFixedSize(230, 230)
        arc_box.addWidget(self.arc)

        # Labels around reactor (SYS, GEO, MED, etc. from screenshot)
        outer_labels = ["SYS","GEO","MED","NET","CPU","DOC","CRM","PWR","COM","VID","AUD","CFG"]
        arc_container = QWidget(); ac_lay = QGridLayout(arc_container)
        ac_lay.setContentsMargins(0,0,0,0); ac_lay.setSpacing(0)
        # Arc in center
        arc_cell = QWidget(); arc_cell_lay = QVBoxLayout(arc_cell)
        arc_cell_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        arc_cell_lay.addWidget(self.arc)
        ac_lay.addWidget(arc_cell, 1, 1)
        # Side labels
        left_labels = ["SYS","GEO","MED","NET","CPU","DOC"]
        right_labels = ["CRM","PWR","COM","VID","AUD","CFG"]
        lbl_col = QVBoxLayout(); lbl_col.setSpacing(8); lbl_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        for txt in left_labels:
            lb = _label(txt, 7, "rgba(0,180,220,130)"); lb.setAlignment(Qt.AlignmentFlag.AlignRight)
            lbl_col.addWidget(lb)
        rbl_col = QVBoxLayout(); rbl_col.setSpacing(8); rbl_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        for txt in right_labels:
            lb = _label(txt, 7, "rgba(0,180,220,130)"); lb.setAlignment(Qt.AlignmentFlag.AlignLeft)
            rbl_col.addWidget(lb)
        left_w = QWidget(); left_w.setLayout(lbl_col); left_w.setFixedWidth(38)
        right_w = QWidget(); right_w.setLayout(rbl_col); right_w.setFixedWidth(38)
        ac_lay.addWidget(left_w, 1, 0)
        ac_lay.addWidget(right_w, 1, 2)
        online_lbl = _label("●  ONLINE", 9, "rgba(0,212,255,200)", bold=True)
        online_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ac_lay.addWidget(online_lbl, 2, 1)
        center.addWidget(arc_container)

        # Chat area
        chat_frame = QFrame()
        chat_frame.setStyleSheet("""QFrame{
            background:rgba(0,8,24,160);
            border:1px solid rgba(0,130,180,70);
            border-top:1px solid rgba(0,180,220,120);
            border-radius:6px;
        }""")
        cf_lay = QVBoxLayout(chat_frame); cf_lay.setContentsMargins(0,0,0,0); cf_lay.setSpacing(0)

        # Chat header
        chat_hdr = QWidget()
        chat_hdr.setFixedHeight(32)
        chat_hdr.setStyleSheet("background:rgba(0,12,30,180);border-bottom:1px solid rgba(0,130,180,60);border-radius:6px 6px 0 0;")
        ch_lay = QHBoxLayout(chat_hdr); ch_lay.setContentsMargins(12,0,12,0)
        ch_lay.addWidget(_label("CHAT WITH JARVIS", 8, "rgba(0,212,255,200)", bold=True))
        ch_lay.addStretch()
        for icon in ["⚙","⋯"]:
            b = QPushButton(icon); b.setFixedSize(22,22)
            b.setStyleSheet("QPushButton{background:transparent;color:rgba(0,180,220,120);border:none;font-size:12px;}"
                            "QPushButton:hover{color:#00D4FF;}")
            ch_lay.addWidget(b)
        cf_lay.addWidget(chat_hdr)

        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setStyleSheet("""QScrollArea{border:none;background:transparent;}
            QScrollBar:vertical{width:4px;background:transparent;}
            QScrollBar::handle:vertical{background:rgba(0,180,220,80);border-radius:2px;min-height:20px;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}""")
        self.chat_widget = QWidget(); self.chat_widget.setStyleSheet("background:transparent;")
        self.chat_layout = QVBoxLayout(self.chat_widget)
        self.chat_layout.setContentsMargins(8,8,8,8); self.chat_layout.setSpacing(6)
        self.chat_layout.addStretch()
        scroll.setWidget(self.chat_widget)
        self._scroll = scroll
        cf_lay.addWidget(scroll)
        self.typing = TypingDots()
        cf_lay.addWidget(self.typing)
        center.addWidget(chat_frame, stretch=1)

        # Input area
        inp_frame = QFrame()
        inp_frame.setStyleSheet("""QFrame{
            background:rgba(0,10,28,200);
            border:1px solid rgba(0,180,220,120);
            border-radius:8px;
        }""")
        inp_lay = QHBoxLayout(inp_frame); inp_lay.setContentsMargins(12,6,6,6); inp_lay.setSpacing(8)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Type your message...")
        self.input.setFont(_mono(10))
        self.input.setFixedHeight(40)
        self.input.setMaxLength(500)
        self.input.setStyleSheet("QLineEdit{background:transparent;color:#B8F0FF;border:none;}"
                                 "QLineEdit::placeholder{color:rgba(0,150,180,80);}")
        self.input.returnPressed.connect(self._send)
        self.send_btn = QPushButton("SEND")
        self.send_btn.setFixedSize(80, 38)
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setFont(_mono(9, True))
        self.send_btn.setStyleSheet("""QPushButton{
            background:qlineargradient(x1:0,y1:0,x2:1,y2:0,
                stop:0 rgba(0,120,220,180),stop:1 rgba(0,80,180,160));
            color:#FFF;border:1px solid rgba(0,200,255,180);border-radius:6px;letter-spacing:1px;}
            QPushButton:hover{background:rgba(0,160,240,200);}
            QPushButton:disabled{background:rgba(0,60,100,100);color:rgba(0,180,220,60);}""")
        self.send_btn.clicked.connect(self._send)
        mic2 = QPushButton("🎤"); mic2.setFixedSize(38,38)
        mic2.setStyleSheet("QPushButton{background:rgba(0,212,255,15);color:#00D4FF;"
                           "border:2px solid rgba(0,212,255,120);border-radius:19px;font-size:16px;}"
                           "QPushButton:hover{background:rgba(0,212,255,40);}")
        mic2.setCursor(Qt.CursorShape.PointingHandCursor)
        mic2.clicked.connect(self._open_voice)
        inp_lay.addWidget(self.input); inp_lay.addWidget(self.send_btn); inp_lay.addWidget(mic2)
        center.addWidget(inp_frame)
        main.addLayout(center, stretch=1)

        # ─── RIGHT COLUMN ────────────────────────────────
        right = QVBoxLayout(); right.setSpacing(8)

        # System shortcuts
        sc_frame = QFrame(); sc_frame.setFixedWidth(210)
        sc_frame.setStyleSheet(PANEL_STYLE)
        scf = QVBoxLayout(sc_frame); scf.setContentsMargins(12,10,12,10); scf.setSpacing(4)
        scf.addWidget(section_header("SYSTEM SHORTCUTS"))
        shortcuts_grid = QGridLayout(); shortcuts_grid.setSpacing(4)
        shortcuts = ["Documents","Downloads","Videos","Images","Music","Gmail","Programs","Wikipedia"]
        for i, sc in enumerate(shortcuts):
            btn = QPushButton(sc); btn.setFixedHeight(22)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet("QPushButton{background:transparent;color:rgba(0,180,220,150);"
                              "border:none;font-family:'Courier New';font-size:7px;text-align:left;}"
                              "QPushButton:hover{color:#00D4FF;}")
            shortcuts_grid.addWidget(btn, i // 2, i % 2)
        # Mini reactor in shortcuts panel
        mini_arc = ArcReactor(); mini_arc.setFixedSize(60,60)
        shortcuts_grid.addWidget(mini_arc, 0, 2, 4, 1)
        scf.addLayout(shortcuts_grid)
        right.addWidget(sc_frame)

        # Tools
        tools_frame = QFrame(); tools_frame.setFixedWidth(210)
        tools_frame.setStyleSheet(PANEL_STYLE)
        tf = QVBoxLayout(tools_frame); tf.setContentsMargins(12,10,12,10); tf.setSpacing(4)
        tf.addWidget(section_header("TOOLS"))
        tools = [("⊞","Open Calculator"),("⌕","Search the Web"),("✎","Open Notepad"),("⎙","Take a Screenshot")]
        for icon, name in tools:
            btn = QPushButton(f"  {icon}  {name}"); btn.setFixedHeight(24)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet("QPushButton{background:transparent;color:rgba(0,180,220,140);"
                              "border:none;font-family:'Courier New';font-size:8px;text-align:left;}"
                              "QPushButton:hover{color:#00D4FF;background:rgba(0,212,255,8);border-radius:3px;}")
            tf.addWidget(btn)
        right.addWidget(tools_frame)

        # Conversation history
        hist_frame = QFrame(); hist_frame.setFixedWidth(210)
        hist_frame.setStyleSheet(PANEL_STYLE)
        hf = QVBoxLayout(hist_frame); hf.setContentsMargins(12,10,12,10); hf.setSpacing(4)
        hf.addWidget(section_header("CONVERSATION HISTORY"))
        self.hist_widget = ConversationHistory()
        self.hist_widget.item_clicked.connect(self._load_chat)
        self.hist_widget.refresh()
        hf.addWidget(self.hist_widget)
        new_btn = QPushButton("＋  NEW CHAT"); new_btn.setFixedHeight(24)
        new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_btn.setStyleSheet("QPushButton{background:rgba(0,212,255,12);color:rgba(0,212,255,180);"
                              "border:1px solid rgba(0,180,220,80);border-radius:3px;"
                              "font-family:'Courier New';font-size:7px;font-weight:bold;}"
                              "QPushButton:hover{background:rgba(0,212,255,30);}")
        new_btn.clicked.connect(self._new_chat)
        hf.addWidget(new_btn)
        right.addWidget(hist_frame)

        # Weather panel
        wx_frame = QFrame(); wx_frame.setFixedWidth(210)
        wx_frame.setStyleSheet(PANEL_STYLE)
        wxf = QVBoxLayout(wx_frame); wxf.setContentsMargins(12,10,12,10); wxf.setSpacing(4)
        wxf.addWidget(section_header("WEATHER"))
        wx_row = QHBoxLayout()
        cloud = QLabel("☁"); cloud.setFont(QFont("", 28))
        cloud.setStyleSheet("color:rgba(150,200,220,160);background:transparent;")
        wx_row.addWidget(cloud)
        wx_info = QVBoxLayout(); wx_info.setSpacing(1)
        self._wx_cond = _label("MOSTLY CLOUDY", 7, "rgba(0,200,255,180)", bold=True)
        self._wx_temp = QLabel("--°"); self._wx_temp.setFont(QFont("Courier New",22,QFont.Weight.Bold))
        self._wx_temp.setStyleSheet("color:#00D4FF;background:transparent;")
        wx_info.addWidget(self._wx_cond); wx_info.addWidget(self._wx_temp)
        wx_row.addLayout(wx_info); wx_row.addStretch()
        wxf.addLayout(wx_row)
        for k,v in [("Feels like","32°"),("Humidity","65%"),("Wind","9 km/h")]:
            wxf.addWidget(stat_row(k, v, "#00D4FF"))
        right.addWidget(wx_frame)
        right.addStretch()
        main.addLayout(right)
        root.addLayout(main, stretch=1)

        # Init
        self._add_bubble(f"JARVIS ONLINE. Welcome back, {USER_NAME}. All systems initialized.", is_user=False)
        QTimer.singleShot(2000, self._fetch_weather)

    def _tick_clock(self):
        now = datetime.now()
        self.time_lbl.setText(now.strftime("%I:%M:%S"))
        self.ampm_lbl.setText(now.strftime("%p"))
        self.dow_lbl.setText(now.strftime("%A").upper())
        elapsed = datetime.now() - self._start_time
        s = int(elapsed.total_seconds())
        h, rem = divmod(s, 3600); m, sec = divmod(rem, 60)
        self.uptime_lbl.setText(f"{h}h {m}m {sec}s")

    def _fetch_weather(self):
        def _do():
            try:
                r = requests.get("https://wttr.in/?format=j1", timeout=5)
                if r.status_code == 200:
                    d = r.json()
                    cur = d["current_condition"][0]
                    temp_c = cur.get("temp_C","--")
                    desc = cur.get("weatherDesc",[{}])[0].get("value","--")
                    feel = cur.get("FeelsLikeC","--")
                    humid = cur.get("humidity","--")
                    self._wx_temp.setText(f"{temp_c}°")
                    self._wx_cond.setText(desc[:16].upper())
            except: pass
        threading.Thread(target=_do, daemon=True).start()

    def _add_bubble(self, text, is_user=True):
        b = ChatBubble(text, is_user=is_user)
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, b)
        QApplication.processEvents()
        self._scroll.verticalScrollBar().setValue(self._scroll.verticalScrollBar().maximum())
        return b

    def _set_thinking(self, on):
        self.send_btn.setEnabled(not on)
        self.input.setEnabled(not on)
        if on:
            self.typing.start(); self.arc.set_state("responding")
            self._status_lbl.setText("●  PROCESSING...")
            self._status_lbl.setStyleSheet("color:#FF9500;letter-spacing:2px;background:transparent;")
            self._t0 = datetime.now()
        else:
            self.typing.stop(); self.arc.set_state("idle")
            self._status_lbl.setText("●  SYSTEM ONLINE")
            self._status_lbl.setStyleSheet("color:#00FF88;letter-spacing:2px;background:transparent;")
            self._t0 = None

    def _send(self):
        text = self.input.text().strip()
        if not text or (self.worker and self.worker.isRunning()): return
        self.input.clear()
        self._add_bubble(text, is_user=True)
        self.conversation_history.append(f"User: {text}")
        if text.lower() in ["exit","quit","stop"]:
            self._add_bubble("Shutting down. Until next time.", is_user=False); return
        self._set_thinking(True)
        self.current_bubble = self._add_bubble("", is_user=False)
        self.worker = JarvisWorker(text, list(self.conversation_history),
                                   use_news=needs_realtime(text.lower()))
        self.worker.token_received.connect(lambda t: (self.current_bubble.append_text(t),
                                                       QApplication.processEvents()))
        self.worker.finished.connect(self._on_finished)
        self.worker.error.connect(self._on_error)
        self.worker.start()

    def _on_finished(self, resp):
        self.conversation_history.append(f"Jarvis: {resp}")
        if len(self.conversation_history) > 40:
            self.conversation_history = self.conversation_history[-40:]
        if self.conversation_history and not self._deleted:
            self.current_filename = save_chat(self.conversation_history, self.current_filename)
            self.hist_widget.refresh()
        self._deleted = False
        self._set_thinking(False)
        self.input.setFocus()

    def _on_error(self, msg):
        if self.current_bubble: self.current_bubble.append_text(f"\nERROR: {msg}")
        self._set_thinking(False)

    def _save_chat(self):
        if not self.conversation_history: return
        self.current_filename = save_chat(self.conversation_history, self.current_filename)
        self.hist_widget.refresh()

    def _new_chat(self):
        if self.conversation_history:
            save_chat(self.conversation_history, self.current_filename)
            self.hist_widget.refresh()
        self.conversation_history.clear(); self.current_filename = None
        self._clear_bubbles()
        self._add_bubble("New session started. How may I assist you?", is_user=False)

    def _load_chat(self, filename):
        if self.conversation_history:
            save_chat(self.conversation_history, self.current_filename)
        try:
            msgs = load_chat(filename)
            self.conversation_history = msgs; self.current_filename = filename
            self._clear_bubbles()
            for m in msgs:
                if m.startswith("User: "):    self._add_bubble(m[6:], is_user=True)
                elif m.startswith("Jarvis: "): self._add_bubble(m[8:], is_user=False)
        except Exception as e:
            self._add_bubble(f"Failed to load: {e}", is_user=False)

    def _clear_chat(self):
        self.conversation_history.clear(); self.current_filename = None
        self._clear_bubbles()
        self._add_bubble("Memory cleared. Systems reset.", is_user=False)

    def _clear_bubbles(self):
        while self.chat_layout.count() > 1:
            item = self.chat_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()

    def _open_voice(self):
        self._voice_overlay = VoiceInterface(self)
        self._voice_overlay.transcript_ready.connect(self._on_voice_transcript)
        self._voice_overlay.showMaximized()

    def _on_voice_transcript(self, user_text, jarvis_text):
        self.conversation_history.append(f"User: {user_text}")
        self.conversation_history.append(f"Jarvis: {jarvis_text}")
        self._add_bubble(user_text, is_user=True)
        self._add_bubble(jarvis_text, is_user=False)
        self.current_filename = save_chat(self.conversation_history, self.current_filename)
        self.hist_widget.refresh()

    def on_close(self):
        if self.conversation_history:
            save_chat(self.conversation_history, self.current_filename)


# ── Small helper widgets ─────────────────────────────────────
class _MiniRing(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent); self._angle = 0.0
        t = QTimer(self); t.timeout.connect(self._step); t.start(50)
    def _step(self): self._angle = (self._angle + 2.5) % 360; self.update()
    def paintEvent(self, e):
        w,h = self.width(),self.height(); cx,cy = w/2,h/2; R = min(cx,cy)-4
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(0,60,100,100),6)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx,cy),R,R)
        pen = QPen(C_CYAN,4); pen.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen)
        p.drawArc(int(cx-R),int(cy-R),int(R*2),int(R*2),int(self._angle*16),int(260*16))
        p.setFont(_mono(9,True)); p.setPen(QPen(C_CYAN))
        txt = "100%"; tw = p.fontMetrics().horizontalAdvance(txt)
        p.drawText(int(cx-tw/2),int(cy+5),txt)


class _MiniWaveform(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._t = 0.0; self._active = False
        t = QTimer(self); t.timeout.connect(self._step); t.start(50)
    def set_active(self, v): self._active = v
    def _step(self): self._t = (self._t + 0.08) % (math.pi*2); self.update()
    def paintEvent(self, e):
        w,h = self.width(),self.height(); cx = h//2
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(0,212,255,160 if self._active else 80), 1.2))
        n = 60; pts = []
        for i in range(n):
            fx = i/(n-1)
            amp = (0.6 + 0.4*math.sin(fx*12+self._t*3)) if self._active else 0.2
            fy = 0.5 + amp * 0.4 * math.sin(fx*18+self._t*4)
            pts.append(QPointF(fx*w, fy*h))
        for i in range(len(pts)-1): p.drawLine(pts[i],pts[i+1])


# ═══════════════════════════════════════════════════════════
#  VOICE INTERFACE  (matches reference screenshot 2)
# ═══════════════════════════════════════════════════════════
class Equalizer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._bars = [random.uniform(0.1, 0.9) for _ in range(24)]
        self._targets = [random.uniform(0.1, 0.9) for _ in range(24)]
        self._active = False
        t = QTimer(self); t.timeout.connect(self._step); t.start(80)

    def set_active(self, v):
        self._active = v

    def _step(self):
        for i in range(24):
            if self._active:
                if random.random() < 0.3:
                    self._targets[i] = random.uniform(0.2, 1.0)
            else:
                self._targets[i] = random.uniform(0.05, 0.25)
            diff = self._targets[i] - self._bars[i]
            self._bars[i] += diff * 0.25
        self.update()

    def paintEvent(self, e):
        w, h = self.width(), self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 8, 20, 160))

        # Grid lines
        p.setPen(QPen(QColor(0, 150, 200, 40), 0.5))
        for level, label in [(0, "+12"), (0.5, "0"), (1.0, "-12")]:
            y = int(h * level)
            p.drawLine(0, y, w, y)
            p.setFont(_mono(6)); p.setPen(QPen(QColor(0, 150, 200, 80)))
            p.drawText(2, y + 8, label)
            p.drawText(w - 20, y + 8, label)
            p.setPen(QPen(QColor(0, 150, 200, 40), 0.5))

        n = len(self._bars)
        bar_w = (w - 40) / n
        freqs = ["20","40","80","160","320","640","1.2K","2.5K","5K","10K","20K"]

        for i, val in enumerate(self._bars):
            bh = int(val * (h - 24))
            bx = int(20 + i * bar_w) + 1
            by = h - 14 - bh
            # Color: brighter at higher values
            alpha = int(100 + 130 * val)
            col = QColor(0, int(180 + 60*val), int(220 + 35*val), alpha)
            p.setBrush(QBrush(col))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRect(bx, by, max(1, int(bar_w) - 2), bh)

        # Freq labels
        p.setFont(_mono(6)); p.setPen(QPen(QColor(0, 150, 200, 100)))
        for i, freq in enumerate(freqs):
            idx = int(i * n / len(freqs))
            p.drawText(int(20 + idx * bar_w), h - 2, freq)

        # Border
        p.setPen(QPen(QColor(0, 150, 200, 60), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(0, 0, w-1, h-1)


class WaveformDisplay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._t = 0.0; self._active = False
        t = QTimer(self); t.timeout.connect(self._step); t.start(33)

    def set_active(self, v): self._active = v

    def _step(self): self._t = (self._t + (0.15 if self._active else 0.04)) % (math.pi*200); self.update()

    def paintEvent(self, e):
        w, h = self.width(), self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 6, 18, 180))

        # Border frame
        p.setPen(QPen(QColor(0, 150, 200, 60), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(1, 1, w-2, h-2)
        # Corner brackets
        sz = 10
        p.setPen(QPen(QColor(0, 212, 255, 120), 1.5))
        for (bx, by, dx, dy) in [(2,2,1,1),(w-2,2,-1,1),(2,h-2,1,-1),(w-2,h-2,-1,-1)]:
            p.drawLine(bx, by, bx + dx*sz, by)
            p.drawLine(bx, by, bx, by + dy*sz)

        # Waveform
        cy = h / 2
        n = 200
        pts = []
        amp = h * 0.38 if self._active else h * 0.08
        for i in range(n):
            fx = i / (n-1)
            if self._active:
                y = cy + amp * math.sin(fx * 30 + self._t) * math.cos(fx * 7 + self._t * 0.5) \
                    * (0.5 + 0.5 * math.sin(fx * 15 - self._t * 0.8))
            else:
                y = cy + amp * math.sin(fx * 40 + self._t * 0.5)
            pts.append(QPointF(fx * w, y))

        # Glow
        for width_mult, alpha_mult in [(3.0, 0.15), (1.5, 0.4), (0.8, 1.0)]:
            pen = QPen(QColor(0, 212, 255, int(180 * alpha_mult)),
                       width_mult * (1.5 if self._active else 0.8))
            p.setPen(pen)
            for i in range(len(pts)-1): p.drawLine(pts[i], pts[i+1])

        # Center arrows
        p.setPen(QPen(QColor(0, 200, 255, 100), 1))
        for fx in [0.02, 0.98]:
            ax = fx * w
            arr_y = cy
            p.drawLine(QPointF(ax, arr_y - 6), QPointF(ax + (6 if fx < 0.5 else -6), arr_y))
            p.drawLine(QPointF(ax, arr_y + 6), QPointF(ax + (6 if fx < 0.5 else -6), arr_y))


class ReactorPulse(QWidget):
    """EKG-style reactor pulse line at the bottom of voice screen."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._t = 0.0
        t = QTimer(self); t.timeout.connect(self._step); t.start(40)

    def _step(self): self._t = (self._t + 0.12) % (math.pi * 200); self.update()

    def paintEvent(self, e):
        w, h = self.width(), self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 6, 18, 160))
        p.setPen(QPen(QColor(0, 150, 200, 60), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(1, 1, w-2, h-2)

        cy = h/2; n = 200
        pts = []
        for i in range(n):
            fx = i/(n-1)
            phase = (fx * 8 + self._t * 0.5) % 1.0
            if 0.35 < phase < 0.45:
                amp = math.sin((phase-0.35)/0.1*math.pi) * h*0.38
            elif 0.45 < phase < 0.55:
                amp = -math.sin((phase-0.45)/0.1*math.pi) * h*0.2
            else:
                amp = math.sin(fx*60+self._t*0.3)*h*0.04
            pts.append(QPointF(fx*w, cy + amp))

        p.setPen(QPen(QColor(0, 212, 255, 180), 1.2))
        for i in range(len(pts)-1): p.drawLine(pts[i], pts[i+1])


class VolumeBar(QWidget):
    def __init__(self, value=75, parent=None):
        super().__init__(parent)
        self._v = value
        self.setFixedWidth(16)

    def paintEvent(self, e):
        w,h = self.width(),self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        segs = 16; seg_h = h // segs - 1
        filled = int(segs * self._v / 100)
        for i in range(segs):
            is_filled = (segs - 1 - i) >= (segs - filled)
            col = QColor(0, int(150+80*(i/segs)), 220, 180 if is_filled else 40)
            p.setBrush(QBrush(col)); p.setPen(Qt.PenStyle.NoPen)
            p.drawRect(1, i*(seg_h+1), w-2, seg_h)


class VoiceInterface(QWidget):
    transcript_ready = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet("background:#02060E;")
        self._state = "idle"
        self._last_user = ""
        self._last_jarvis = ""
        self.voice_worker = None
        self.tts_worker = None
        self.llm_worker = None
        self.conv_history = []
        self._sq = None
        self._tts_stop = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        root.setSpacing(0)

        # ── Top bar ──────────────────────────────────────
        topbar = QWidget(); topbar.setFixedHeight(42)
        topbar.setStyleSheet("background:rgba(0,8,22,240);border-bottom:1px solid rgba(0,150,200,80);")
        tbl = QHBoxLayout(topbar); tbl.setContentsMargins(14,0,14,0); tbl.setSpacing(10)
        title = QLabel("JARVIS"); title.setFont(QFont("Courier New",14,QFont.Weight.Bold))
        title.setStyleSheet("color:#00D4FF;letter-spacing:6px;background:transparent;")
        sub = QLabel("VOICE INTERFACE"); sub.setFont(_mono(8))
        sub.setStyleSheet("color:rgba(0,180,220,120);letter-spacing:3px;background:transparent;")
        tbl.addWidget(title); tbl.addSpacing(8); tbl.addWidget(sub); tbl.addStretch()
        self._top_clock = QLabel(); self._top_clock.setFont(_mono(11,True))
        self._top_clock.setStyleSheet("color:#00D4FF;background:transparent;")
        self._top_date = QLabel(); self._top_date.setFont(_mono(7))
        self._top_date.setStyleSheet("color:rgba(0,180,220,140);background:transparent;")
        clock_col = QVBoxLayout(); clock_col.setSpacing(0); clock_col.setAlignment(Qt.AlignmentFlag.AlignRight)
        clock_col.addWidget(self._top_clock); clock_col.addWidget(self._top_date)
        tbl.addLayout(clock_col)
        # Window controls
        for lbl_txt, act in [("─",""),("□",""),("✕","close")]:
            b = QPushButton(lbl_txt); b.setFixedSize(30,30)
            b.setStyleSheet("QPushButton{background:transparent;color:rgba(0,180,220,150);"
                            "border:none;font-size:13px;}"
                            "QPushButton:hover{color:#00D4FF;}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if act == "close": b.clicked.connect(self.close)
            tbl.addWidget(b)
        root.addWidget(topbar)
        t_clock2 = QTimer(self); t_clock2.timeout.connect(self._tick_clock); t_clock2.start(1000)
        self._tick_clock()

        # ── Main area ────────────────────────────────────
        main = QHBoxLayout(); main.setContentsMargins(10,8,10,8); main.setSpacing(10)

        # ─── LEFT ───────────────────────────────────────
        left = QVBoxLayout(); left.setSpacing(8)

        # Voice chat status
        vc_frame = QFrame(); vc_frame.setFixedWidth(220); vc_frame.setStyleSheet(PANEL_STYLE)
        vcf = QVBoxLayout(vc_frame); vcf.setContentsMargins(12,10,12,10); vcf.setSpacing(6)
        vcf.addWidget(section_header("VOICE CHAT"))
        self._vc_status = _label("LISTENING...", 8, "rgba(0,212,255,200)", bold=True)
        vcf.addWidget(self._vc_status)
        self._vc_wave = _MiniWaveform(); self._vc_wave.setFixedHeight(44)
        vcf.addWidget(self._vc_wave)
        mic_icon = QLabel("🎤"); mic_icon.setFont(QFont("",20))
        mic_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vcf.addWidget(mic_icon)
        self._vc_prompt = _label("I'm listening. Go ahead.", 8, "rgba(0,180,220,150)")
        vcf.addWidget(self._vc_prompt)
        left.addWidget(vc_frame)

        # Voice input
        vi_frame = QFrame(); vi_frame.setFixedWidth(220); vi_frame.setStyleSheet(PANEL_STYLE)
        vif = QVBoxLayout(vi_frame); vif.setContentsMargins(12,10,12,10); vif.setSpacing(6)
        vif.addWidget(section_header("VOICE INPUT"))
        vi_row = QHBoxLayout()
        self._mic_ring = _LevelRing(78,"MIC LEVEL"); self._mic_ring.setFixedSize(75,75)
        vi_row.addWidget(self._mic_ring)
        vbar = VolumeBar(78); vbar.setFixedWidth(16)
        vi_row.addWidget(vbar)
        for lvl in [100,75,50,25,0]:
            vif_lbl = _label(str(lvl),6,"rgba(0,150,200,80)")
            vi_row.addWidget(vif_lbl)
        vif.addLayout(vi_row)
        noise_row = QHBoxLayout()
        noise_row.addWidget(_label("≈  Noise Reduction:", 7, "rgba(0,150,200,120)"))
        noise_row.addWidget(_label("ON", 7, "#00FF88", bold=True))
        vif.addLayout(noise_row)
        left.addWidget(vi_frame)

        # Voice settings
        vs_frame = QFrame(); vs_frame.setFixedWidth(220); vs_frame.setStyleSheet(PANEL_STYLE)
        vsf = QVBoxLayout(vs_frame); vsf.setContentsMargins(12,10,12,10); vsf.setSpacing(4)
        vsf.addWidget(section_header("VOICE SETTINGS"))
        for setting, val in [("Sensitivity", 75), ("Noise Filter", 60)]:
            row = QHBoxLayout()
            row.addWidget(_label(setting, 7, "rgba(0,160,200,140)"))
            sl = QSlider(Qt.Orientation.Horizontal); sl.setRange(0,100); sl.setValue(val)
            sl.setFixedHeight(12)
            sl.setStyleSheet("""QSlider::groove:horizontal{height:3px;background:rgba(0,60,100,150);border-radius:1px;}
                QSlider::handle:horizontal{width:10px;height:10px;background:#00D4FF;border-radius:5px;margin:-3px 0;}
                QSlider::sub-page:horizontal{background:rgba(0,180,220,200);border-radius:1px;}""")
            row.addWidget(sl)
            row.addWidget(_label(f"{val}%", 7, "rgba(0,212,255,180)"))
            vsf.addLayout(row)
        auto_row = QHBoxLayout()
        auto_row.addWidget(_label("Auto Gain", 7, "rgba(0,160,200,140)"))
        auto_row.addStretch()
        auto_row.addWidget(_label("ON", 7, "#00FF88", bold=True))
        vsf.addLayout(auto_row)
        left.addWidget(vs_frame)

        # Voice commands
        cmd_frame = QFrame(); cmd_frame.setFixedWidth(220); cmd_frame.setStyleSheet(PANEL_STYLE)
        cmdf = QVBoxLayout(cmd_frame); cmdf.setContentsMargins(12,10,12,10); cmdf.setSpacing(4)
        cmdf.addWidget(section_header("VOICE COMMANDS"))
        for icon, cmd in [("🎤","Start Listening"),("⊗","Stop Listening"),
                          ("⎘","Switch to Text Chat"),("✕","Exit Voice Mode")]:
            row = QHBoxLayout(); row.setSpacing(8)
            row.addWidget(_label(icon, 9, "rgba(0,180,220,160)"))
            row.addWidget(_label(cmd, 8, "rgba(0,160,210,150)"))
            row.addStretch()
            cmdf.addLayout(row)
        left.addWidget(cmd_frame)
        left.addStretch()
        main.addLayout(left)

        # ─── CENTER ─────────────────────────────────────
        center = QVBoxLayout(); center.setSpacing(8)

        # Waveform at top
        self.waveform = WaveformDisplay(); self.waveform.setFixedHeight(80)
        center.addWidget(self.waveform)

        # Arc reactor with LISTENING / SPEAKING labels
        arc_row = QHBoxLayout()
        listen_col = QVBoxLayout(); listen_col.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._listen_lbl = _label("LISTENING", 9, "rgba(0,212,255,200)", bold=True)
        self._listen_wave = _MiniWaveform(); self._listen_wave.setFixedSize(60,20)
        listen_col.addWidget(self._listen_lbl); listen_col.addWidget(self._listen_wave)
        arc_row.addLayout(listen_col)

        self.main_arc = ArcReactor(); self.main_arc.setFixedSize(280,280)
        arc_row.addWidget(self.main_arc)

        speak_col = QVBoxLayout(); speak_col.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._speak_lbl = _label("SPEAKING", 9, "rgba(0,212,255,200)", bold=True)
        self._speak_wave = _MiniWaveform(); self._speak_wave.setFixedSize(60,20)
        speak_col.addWidget(self._speak_lbl); speak_col.addWidget(self._speak_wave)
        arc_row.addLayout(speak_col)
        center.addLayout(arc_row)

        # Status label under arc
        self._proc_lbl = _label("PROCESSING", 9, "rgba(0,180,220,180)", bold=True)
        self._proc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        center.addWidget(self._proc_lbl)
        dots_lbl = _label("• • •", 8, "rgba(0,180,220,120)")
        dots_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        center.addWidget(dots_lbl)

        # Transcript
        self.transcript_lbl = QLabel("Tap SPEAK to begin...")
        self.transcript_lbl.setFont(_mono(9))
        self.transcript_lbl.setWordWrap(True)
        self.transcript_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.transcript_lbl.setMaximumHeight(50)
        self.transcript_lbl.setStyleSheet("color:rgba(0,200,240,160);background:transparent;padding:0 20px;")
        center.addWidget(self.transcript_lbl)

        # Equalizer
        eq_box = QFrame(); eq_box.setStyleSheet("QFrame{background:rgba(0,8,22,180);border:1px solid rgba(0,130,180,60);border-radius:4px;}")
        eq_lay = QVBoxLayout(eq_box); eq_lay.setContentsMargins(8,6,8,6); eq_lay.setSpacing(4)
        eq_lay.addWidget(_label("EQUALIZER", 7, "rgba(0,180,220,160)", bold=True))
        self.equalizer = Equalizer(); self.equalizer.setFixedHeight(80)
        eq_lay.addWidget(self.equalizer)
        center.addWidget(eq_box)

        # Reactor pulse
        rp_box = QFrame(); rp_box.setStyleSheet("QFrame{background:rgba(0,8,22,180);border:1px solid rgba(0,130,180,60);border-radius:4px;}")
        rp_lay = QVBoxLayout(rp_box); rp_lay.setContentsMargins(8,4,8,4); rp_lay.setSpacing(2)
        rp_lay.addWidget(_label("REACTOR PULSE", 7, "rgba(0,180,220,160)", bold=True))
        self.reactor_pulse = ReactorPulse(); self.reactor_pulse.setFixedHeight(40)
        rp_lay.addWidget(self.reactor_pulse)
        center.addWidget(rp_box)
        main.addLayout(center, stretch=1)

        # ─── RIGHT ──────────────────────────────────────
        right = QVBoxLayout(); right.setSpacing(8)

        # Conversation status
        cs_frame = QFrame(); cs_frame.setFixedWidth(220); cs_frame.setStyleSheet(PANEL_STYLE)
        csf = QVBoxLayout(cs_frame); csf.setContentsMargins(12,10,12,10); csf.setSpacing(6)
        csf.addWidget(section_header("CONVERSATION STATUS"))
        cs_row = QHBoxLayout()
        mini_arc2 = ArcReactor(); mini_arc2.setFixedSize(60,60)
        cs_row.addWidget(mini_arc2)
        cs_info = QVBoxLayout(); cs_info.setSpacing(2)
        for k,v in [("MODEL +", OLLAMA_MODEL),("RESPONSE TIME","0.85 sec"),("TOKENS","512")]:
            r2 = QHBoxLayout()
            r2.addWidget(_label(k,7,"rgba(0,140,180,120)"))
            r2.addWidget(_label(v,7,"rgba(0,212,255,200)"))
            cs_info.addLayout(r2)
        self._conn_lbl = _label("●  CONNECTED", 8, "#00FF88", bold=True)
        cs_info.addWidget(self._conn_lbl)
        cs_row.addLayout(cs_info)
        csf.addLayout(cs_row)
        right.addWidget(cs_frame)

        # Audio output
        ao_frame = QFrame(); ao_frame.setFixedWidth(220); ao_frame.setStyleSheet(PANEL_STYLE)
        aof = QVBoxLayout(ao_frame); aof.setContentsMargins(12,10,12,10); aof.setSpacing(6)
        aof.addWidget(section_header("AUDIO OUTPUT"))
        ao_row = QHBoxLayout()
        self._spk_ring = _LevelRing(65,"SPEAKER\nLEVEL"); self._spk_ring.setFixedSize(70,70)
        ao_row.addWidget(self._spk_ring)
        spk_bar = VolumeBar(65); spk_bar.setFixedWidth(14)
        ao_row.addWidget(spk_bar)
        for lvl in [100,75,50,25,0]:
            ao_row.addWidget(_label(str(lvl),6,"rgba(0,150,200,80)"))
        aof.addLayout(ao_row)
        aof.addWidget(_label("🔊  Output Device: Built-in Output",7,"rgba(0,150,200,120)"))
        right.addWidget(ao_frame)

        # Current state
        state_frame = QFrame(); state_frame.setFixedWidth(220); state_frame.setStyleSheet(PANEL_STYLE)
        stf = QVBoxLayout(state_frame); stf.setContentsMargins(12,10,12,10); stf.setSpacing(6)
        stf.addWidget(section_header("CURRENT STATE"))
        st_row = QHBoxLayout()
        self._state_dot = QLabel("●"); self._state_dot.setFont(QFont("",22))
        self._state_dot.setStyleSheet("color:#00D4FF;background:transparent;")
        st_row.addWidget(self._state_dot)
        st_col = QVBoxLayout(); st_col.setSpacing(2)
        self._state_lbl = _label("IDLE", 11, "#00D4FF", bold=True)
        self._state_sub  = _label("Tap SPEAK to begin...", 7, "rgba(0,180,220,130)")
        st_col.addWidget(self._state_lbl); st_col.addWidget(self._state_sub)
        st_row.addLayout(st_col)
        stf.addLayout(st_row)
        # State dots
        dot_row = QHBoxLayout(); dot_row.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._state_dots = []
        for i in range(8):
            d = QLabel("○"); d.setFont(_mono(8))
            d.setStyleSheet("color:rgba(0,150,200,80);background:transparent;")
            dot_row.addWidget(d); self._state_dots.append(d)
        stf.addLayout(dot_row)
        right.addWidget(state_frame)

        # Voice controls
        ctrl_frame = QFrame(); ctrl_frame.setFixedWidth(220); ctrl_frame.setStyleSheet(PANEL_STYLE)
        ctrlf = QVBoxLayout(ctrl_frame); ctrlf.setContentsMargins(12,10,12,10); ctrlf.setSpacing(8)
        ctrlf.addWidget(section_header("VOICE CONTROLS"))
        ctrl_row = QHBoxLayout(); ctrl_row.setAlignment(Qt.AlignmentFlag.AlignCenter); ctrl_row.setSpacing(16)
        for icon, lbl, act, col in [
            ("🎤","MUTE",   "mute",  "rgba(0,212,255,180)"),
            ("⏹","STOP",   "stop",  "#00D4FF"),
            ("✕", "EXIT",  "exit",  "rgba(255,100,100,200)"),
        ]:
            btn_col = QVBoxLayout(); btn_col.setAlignment(Qt.AlignmentFlag.AlignCenter); btn_col.setSpacing(4)
            b = QPushButton(icon); b.setFixedSize(48,48)
            b.setFont(QFont("",16)); b.setCursor(Qt.CursorShape.PointingHandCursor)
            border_col = "rgba(255,100,100,150)" if act=="exit" else "rgba(0,212,255,160)"
            if act == "exit": b.setStyleSheet(f"QPushButton{{background:rgba(255,60,60,20);color:rgba(255,120,120,200);border:2px solid rgba(255,60,60,120);border-radius:24px;}}"
                                              f"QPushButton:hover{{background:rgba(255,60,60,50);}}")
            elif act == "stop": b.setStyleSheet(f"QPushButton{{background:rgba(0,212,255,25);color:#00D4FF;border:2px solid rgba(0,212,255,160);border-radius:24px;}}"
                                                f"QPushButton:hover{{background:rgba(0,212,255,50);}}")
            else: b.setStyleSheet(f"QPushButton{{background:rgba(0,212,255,12);color:rgba(0,200,220,160);border:2px solid rgba(0,180,220,100);border-radius:24px;}}"
                                  f"QPushButton:hover{{background:rgba(0,212,255,30);}}")
            if act == "exit": b.clicked.connect(self.close)
            elif act == "stop":
                b.clicked.connect(self._stop_all)
            else:
                b.clicked.connect(self._start_listening)
            btn_col.addWidget(b)
            btn_col.addWidget(_label(lbl, 7, col))
            ctrl_row.addLayout(btn_col)
        ctrlf.addLayout(ctrl_row)
        right.addWidget(ctrl_frame)
        right.addStretch()
        main.addLayout(right)
        root.addLayout(main, stretch=1)

        # Bottom status bar
        bot = QWidget(); bot.setFixedHeight(24)
        bot.setStyleSheet("background:rgba(0,6,18,220);border-top:1px solid rgba(0,100,160,60);")
        bl = QHBoxLayout(bot); bl.setContentsMargins(14,0,14,0)
        bl.addWidget(_label(f"JARVIS OS v4.0",7,"rgba(0,150,200,100)"))
        bl.addStretch()
        root.addWidget(bot)

        # Start the speak timer
        self._speak_timer = QTimer(self); self._speak_timer.timeout.connect(self._animate_speak_dots)
        self._speak_dot_idx = 0; self._speak_timer.start(400)

    def _tick_clock(self):
        now = datetime.now()
        self._top_clock.setText(now.strftime("%I:%M:%S %p"))
        self._top_date.setText(now.strftime("%A, %B %d, %Y"))

    def _animate_speak_dots(self):
        self._speak_dot_idx = (self._speak_dot_idx + 1) % 8
        for i, d in enumerate(self._state_dots):
            if i <= self._speak_dot_idx:
                d.setText("●"); d.setStyleSheet("color:rgba(0,212,255,200);background:transparent;")
            else:
                d.setText("○"); d.setStyleSheet("color:rgba(0,150,200,60);background:transparent;")

    def _set_state(self, state):
        self._state = state
        self.main_arc.set_state(state)
        self._vc_wave.set_active(state == "listening")
        self.waveform.set_active(state == "listening")
        self.equalizer.set_active(state == "listening" or state == "responding")
        if state == "listening":
            self._state_lbl.setText("LISTENING")
            self._state_lbl.setStyleSheet("color:#00FF88;background:transparent;letter-spacing:1px;")
            self._state_dot.setStyleSheet("color:#00FF88;background:transparent;")
            self._state_sub.setText("Speak now...")
            self._proc_lbl.setText("LISTENING")
            self._listen_lbl.setStyleSheet("color:#00FF88;background:transparent;letter-spacing:1px;")
            self._vc_status.setText("LISTENING...")
            self._vc_prompt.setText("I'm listening. Go ahead.")
        elif state == "responding":
            self._state_lbl.setText("PROCESSING")
            self._state_lbl.setStyleSheet("color:#00D4FF;background:transparent;letter-spacing:1px;")
            self._state_dot.setStyleSheet("color:#00D4FF;background:transparent;")
            self._state_sub.setText("Jarvis is thinking...")
            self._proc_lbl.setText("PROCESSING")
            self._vc_status.setText("PROCESSING...")
        else:
            self._state_lbl.setText("IDLE")
            self._state_lbl.setStyleSheet("color:#00D4FF;background:transparent;letter-spacing:1px;")
            self._state_dot.setStyleSheet("color:#00D4FF;background:transparent;")
            self._state_sub.setText("Tap SPEAK to begin...")
            self._proc_lbl.setText("STANDBY")
            self._vc_status.setText("Idle...")
            self._listen_lbl.setStyleSheet("color:rgba(0,212,255,200);background:transparent;letter-spacing:1px;")

    def _start_listening(self):
        self._set_state("listening")
        self.voice_worker = VoiceWorker()
        self.voice_worker.text_received.connect(self._on_speech)
        self.voice_worker.error.connect(self._on_err)
        self.voice_worker.start()

    def _on_speech(self, text):
        self._last_user = text
        self.transcript_lbl.setText(f"You: {text}")
        self._set_state("responding")
        self.conv_history.append(f"User: {text}")
        self._sq = queue.Queue(); self._tts_stop = threading.Event()
        self.tts_worker = TTSWorker(self._sq, self._tts_stop)
        self.tts_worker.finished_speaking.connect(lambda: self._set_state("idle"))
        self.tts_worker.start()
        self.llm_worker = VoiceLLMWorker(text, list(self.conv_history),
                                         use_news=needs_realtime(text.lower()))
        self.llm_worker.sentence_ready.connect(self._on_sentence)
        self.llm_worker.finished.connect(self._on_llm_done)
        self.llm_worker.error.connect(lambda e: self.transcript_lbl.setText(f"Error: {e}"))
        self.llm_worker.start()

    def _on_sentence(self, s):
        if self._sq: self._sq.put(s)
        cur = self.transcript_lbl.text()
        if cur.startswith("You:"): self.transcript_lbl.setText(f"Jarvis: {s}")
        else: self.transcript_lbl.setText((cur + " " + s)[-120:])

    def _on_llm_done(self, resp):
        self._last_jarvis = resp
        self.conv_history.append(f"Jarvis: {resp}")
        if self._sq: self._sq.put(None)
        self.transcript_ready.emit(self._last_user, resp)

    def _on_err(self, err):
        self.transcript_lbl.setText(f"Error: {err}")
        self._set_state("idle")

    def _stop_all(self):
        if self.voice_worker and self.voice_worker.isRunning():
            self.voice_worker.stop_recording()
        if self._tts_stop: self._tts_stop.set()
        self._set_state("idle")

    def closeEvent(self, event):
        self._stop_all()
        event.accept()


class _LevelRing(QWidget):
    def __init__(self, value=75, label="LEVEL", parent=None):
        super().__init__(parent); self._v = value; self._label = label
    def paintEvent(self, e):
        w,h = self.width(),self.height(); cx,cy = w/2,h/2; R = min(cx,cy)-4
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(0,40,70,120),R*0.28)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx,cy),R,R)
        p.setPen(QPen(C_CYAN,R*0.22))
        p.drawArc(QRectF(cx-R,cy-R,R*2,R*2),int(90*16),int(-self._v/100*360*16))
        p.setFont(_mono(9,True)); p.setPen(QPen(C_CYAN))
        txt = f"{self._v}%"; tw = p.fontMetrics().horizontalAdvance(txt)
        p.drawText(int(cx-tw/2),int(cy+4),txt)
        p.setFont(_mono(6)); p.setPen(QPen(QColor(0,150,200,130)))
        lines = self._label.split("\n")
        for i,ln in enumerate(lines):
            lw2 = p.fontMetrics().horizontalAdvance(ln)
            p.drawText(int(cx-lw2/2), int(cy+14+i*10), ln)


# ═══════════════════════════════════════════════════════════
#  HOLOGRAPHIC BACKGROUND
# ═══════════════════════════════════════════════════════════
class HoloBackground(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._off = 0; self._pt = 0; self._sweep = 0.0
        self._particles = []
        for _ in range(PARTICLE_COUNT):
            self._particles.append({
                "x": random.uniform(0,1), "y": random.uniform(0,1),
                "vx": random.uniform(-0.0002,0.0002), "vy": random.uniform(-0.0005,-0.0001),
                "life": random.uniform(0.3,1.0), "decay": random.uniform(0.001,0.003),
                "size": random.uniform(1,2),
            })
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(1000 // 20)  # 20fps for bg is plenty

    def _step(self):
        self._off = (self._off+1)%100; self._pt = (self._pt+1)%360
        self._sweep = (self._sweep+0.4)%360
        for p in self._particles:
            p["x"]+=p["vx"]; p["y"]+=p["vy"]; p["life"]=max(0,p["life"]-p["decay"])
        self._particles=[p for p in self._particles if p["life"]>0]
        while len(self._particles)<PARTICLE_COUNT:
            self._particles.append({"x":random.uniform(0,1),"y":1.0,
                "vx":random.uniform(-0.0002,0.0002),"vy":random.uniform(-0.0005,-0.0001),
                "life":1.0,"decay":random.uniform(0.001,0.003),"size":random.uniform(1,2)})
        self.update()

    def paintEvent(self, event):
        w,h = self.width(),self.height(); cx,cy = w/2,h/2
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        step=80
        pen=QPen()
        for gx in range(-(self._off%step),w+step,step):
            alpha = max(3, int(10 + 4*math.sin(math.radians(self._pt+gx/5))))
            pen.setColor(QColor(0,160,220,max(2,alpha))); pen.setWidthF(0.4); p.setPen(pen)
            p.drawLine(gx,0,gx,h)
        for gy in range(0,h+step,step):
            alpha = max(3, int(10 + 4*math.sin(math.radians(self._pt+gy/5))))
            pen.setColor(QColor(0,160,220,max(2,alpha))); pen.setWidthF(0.4); p.setPen(pen)
            p.drawLine(0,gy,w,gy)
        # Vignette
        vg=QRadialGradient(cx,cy,max(w,h)*0.7)
        vg.setColorAt(0, QColor(0,0,0,0))
        vg.setColorAt(0.65, QColor(0,0,0,0))
        vg.setColorAt(1, QColor(0,0,12,220))
        p.setBrush(QBrush(vg)); p.setPen(Qt.PenStyle.NoPen)
        p.drawRect(self.rect())
        # Particles
        p.setPen(Qt.PenStyle.NoPen)
        for pt in self._particles:
            a=int(120*pt["life"]); p.setBrush(QBrush(QColor(0,180,220,a)))
            p.drawEllipse(QPointF(pt["x"]*w,pt["y"]*h),pt["size"],pt["size"])


# ═══════════════════════════════════════════════════════════
#  MAIN WINDOW
# ═══════════════════════════════════════════════════════════
class JarvisMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("J.A.R.V.I.S  —  HOLOGRAPHIC INTERFACE  v4.0")
        self.setMinimumSize(1280, 820)
        self.resize(1540, 900)
        self.setStyleSheet("background-color:#02060E;")

        self._stack = QStackedWidget()
        self.setCentralWidget(self._stack)

        self._bg = HoloBackground(self)
        self._bg.lower()
        self._bg.resize(self.size())

        self._startup = StartupScreen()
        self._startup.boot_complete.connect(self._show_dashboard)
        self._stack.addWidget(self._startup)

        self._dashboard = ChatDashboard()
        self._stack.addWidget(self._dashboard)
        self._stack.setCurrentWidget(self._startup)

        self._warmup = ModelWarmupWorker()
        self._warmup.start()

    def _show_dashboard(self):
        self._stack.setCurrentWidget(self._dashboard)
        self._dashboard.input.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._bg.resize(self.size())

    def closeEvent(self, event):
        self._dashboard.on_close(); event.accept()


# ═══════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════
if __name__ == "__main__":
    multiprocessing.freeze_support()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window,     QColor(2, 6, 14))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(0, 212, 255))
    app.setPalette(palette)
    window = JarvisMainWindow()
    window.show()
    sys.exit(app.exec())
