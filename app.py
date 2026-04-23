#!/usr/bin/env python3
"""
MiMo TTS Studio — 语音合成桌面客户端
调用 MiMo-V2.5-TTS API，支持文字转语音、风格控制、音色克隆
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import queue
import os
import sys
import json
import time
import base64
import struct
import io
import wave
import tempfile
from pathlib import Path
from datetime import datetime

try:
    import requests
except ImportError:
    print("缺少 requests 库，正在安装...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])
    import requests

try:
    import ttkbootstrap as ttkb
    from ttkbootstrap.constants import *
    HAS_BOOTSTRAP = True
except ImportError:
    HAS_BOOTSTRAP = False

# ─── 配置 ────────────────────────────────────────────────────────────────────

CONFIG_DIR = Path.home() / ".mimo-tts-studio"
CONFIG_FILE = CONFIG_DIR / "config.json"
HISTORY_FILE = CONFIG_DIR / "history.json"

DEFAULT_CONFIG = {
    "api_endpoint": "https://api.xiaomimimo.com/v1/chat/completions",
    "api_key": "",
    "model": "mimo-v2.5-audio-tts",
    "default_style": "",
    "output_dir": str(Path.home() / "Documents" / "MiMoTTS"),
    "sample_rate": 24000,
}

STYLE_PRESETS = {
    "自然": "",
    "温柔": "温柔 轻声 细腻",
    "开心": "开心 活泼 热情",
    "悲伤": "悲伤 低沉 缓慢",
    "生气": "生气 严厉 有力",
    "悄悄话": "悄悄话 轻声 细腻",
    "深情": "深情款款 语速慢",
    "诗意": "诗意 朗诵 抑扬顿挫",
    "慵懒": "慵懒 刚睡醒 慢悠悠",
    "像个大将军": "像个大将军 威严 有力",
    "像个小孩": "像个小孩 天真 可爱",
    "东北话": "东北话 亲切 搞笑",
    "四川话": "四川话 亲切 悠闲",
    "粤语": "粤语 亲切",
    "台湾腔": "台湾腔 软糯 甜蜜",
    "语速慢": "语速慢 清晰",
    "语速快": "语速快 流畅",
}


def load_config():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                config = DEFAULT_CONFIG.copy()
                config.update(saved)
                return config
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()


def save_config(config):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def load_history():
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def save_history(history):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    # 只保留最近 100 条
    history = history[-100:]
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


# ─── TTS 引擎 ──────────────────────────────────────────────────────────────

class TTSEngine:
    def __init__(self, config):
        self.config = config
        self.session = requests.Session()

    def synthesize(self, text, style="", voice_sample_path=None, progress_cb=None):
        """
        调用 MiMo TTS API 合成语音
        返回 WAV 字节数据
        """
        api_key = self.config.get("api_key", "")
        if not api_key:
            raise ValueError("未设置 API Key，请在设置中配置")

        endpoint = self.config.get("api_endpoint", DEFAULT_CONFIG["api_endpoint"])
        model = self.config.get("model", DEFAULT_CONFIG["model"])

        # 构建 content
        if style:
            content = f"<style>{style}</style>{text}"
        else:
            content = text

        # 构建 payload
        if voice_sample_path and os.path.isfile(voice_sample_path):
            with open(voice_sample_path, "rb") as f:
                audio_b64 = base64.b64encode(f.read()).decode("utf-8")
            payload = {
                "model": model,
                "audio": {
                    "format": "wav",
                    "voice_audio": {"format": "wav", "data": audio_b64}
                },
                "messages": [{"role": "assistant", "content": content}]
            }
        else:
            payload = {
                "model": model,
                "audio": {"format": "wav", "voice": "mimo_default"},
                "messages": [{"role": "assistant", "content": content}]
            }

        headers = {
            "Content-Type": "application/json",
            "api-key": api_key,
        }

        if progress_cb:
            progress_cb("正在合成...")

        resp = self.session.post(
            endpoint,
            json=payload,
            headers=headers,
            timeout=60,
        )

        if resp.status_code != 200:
            raise RuntimeError(f"API 返回 HTTP {resp.status_code}: {resp.text[:300]}")

        data = resp.json()

        if data.get("error"):
            raise RuntimeError(f"API 错误: {data['error']}")

        try:
            audio_data = data["choices"][0]["message"]["audio"]["data"]
            raw = base64.b64decode(audio_data)
        except (KeyError, IndexError, TypeError) as e:
            raise RuntimeError(f"响应格式异常: {e}")

        # 处理 WAV 或裸 PCM
        if raw[:4] == b"RIFF":
            wav_bytes = raw
        else:
            sr, bps, ch = 24000, 16, 1
            br = sr * ch * bps // 8
            buf = io.BytesIO()
            buf.write(b"RIFF")
            buf.write(struct.pack("<I", 36 + len(raw)))
            buf.write(b"WAVEfmt ")
            buf.write(struct.pack("<IHHIIHH", 16, 1, ch, sr, br, ch * bps // 8, bps))
            buf.write(b"data")
            buf.write(struct.pack("<I", len(raw)))
            buf.write(raw)
            wav_bytes = buf.getvalue()

        if progress_cb:
            progress_cb(f"完成! {len(wav_bytes) / 1024:.1f} KB")

        return wav_bytes


# ─── 音频播放器 ────────────────────────────────────────────────────────────

class AudioPlayer:
    def __init__(self):
        self._initialized = False
        self._temp_file = None

    def _init_pygame(self):
        if not self._initialized:
            try:
                import pygame
                pygame.mixer.init(frequency=24000, size=-16, channels=1, buffer=2048)
                self._initialized = True
            except ImportError:
                raise RuntimeError("缺少 pygame 库，请运行: pip install pygame")

    def play(self, wav_bytes):
        self._init_pygame()
        import pygame
        self.stop()
        self._temp_file = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        self._temp_file.write(wav_bytes)
        self._temp_file.close()
        pygame.mixer.music.load(self._temp_file.name)
        pygame.mixer.music.play()

    def stop(self):
        if self._initialized:
            try:
                import pygame
                pygame.mixer.music.stop()
            except Exception:
                pass
        if self._temp_file and os.path.exists(self._temp_file.name):
            try:
                os.unlink(self._temp_file.name)
            except Exception:
                pass
            self._temp_file = None

    def is_playing(self):
        if not self._initialized:
            return False
        try:
            import pygame
            return pygame.mixer.music.get_busy()
        except Exception:
            return False


# ─── 主界面 ──────────────────────────────────────────────────────────────

class MiMoTTSApp:
    def __init__(self):
        self.config = load_config()
        self.history = load_history()
        self.engine = TTSEngine(self.config)
        self.player = AudioPlayer()
        self.current_wav = None
        self.msg_queue = queue.Queue()

        self._build_ui()
        self._poll_queue()

    def _build_ui(self):
        # 创建主窗口
        if HAS_BOOTSTRAP:
            self.root = ttkb.Window(
                title="MiMo TTS Studio",
                themename="cosmo",
                size=(900, 720),
                minsize=(750, 600),
            )
        else:
            self.root = tk.Tk()
            self.root.title("MiMo TTS Studio")
            self.root.geometry("900x720")
            self.root.minsize(750, 600)

        self.root.configure(bg="#FAFAF8")

        # ── 顶部标题栏 ──
        header = tk.Frame(self.root, bg="#4A6741", height=64)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header, text="🌸 MiMo TTS Studio",
            font=("Microsoft YaHei UI", 18, "bold"),
            fg="white", bg="#4A6741"
        ).pack(side="left", padx=20, pady=12)

        tk.Label(
            header, text="MiMo-V2.5-TTS · 语音合成",
            font=("Microsoft YaHei UI", 10),
            fg="#C8DFC4", bg="#4A6741"
        ).pack(side="left", padx=10)

        # 设置按钮
        gear_btn = tk.Button(
            header, text="⚙ 设置", font=("Microsoft YaHei UI", 10),
            fg="white", bg="#5A7D51", bd=0, padx=12, pady=4,
            activebackground="#6B8E62", activeforeground="white",
            cursor="hand2", command=self._open_settings
        )
        gear_btn.pack(side="right", padx=20)

        # ── 主内容区 ──
        main = tk.Frame(self.root, bg="#FAFAF8")
        main.pack(fill="both", expand=True, padx=20, pady=16)

        # 左右分栏
        left = tk.Frame(main, bg="#FAFAF8")
        left.pack(side="left", fill="both", expand=True)

        right = tk.Frame(main, bg="#FAFAF8", width=280)
        right.pack(side="right", fill="y", padx=(16, 0))
        right.pack_propagate(False)

        # ── 左侧：文本输入 ──
        text_label = tk.Label(
            left, text="📝 输入文本",
            font=("Microsoft YaHei UI", 12, "bold"),
            fg="#2D3436", bg="#FAFAF8", anchor="w"
        )
        text_label.pack(fill="x")

        self.text_input = tk.Text(
            left, font=("Microsoft YaHei UI", 12),
            wrap="word", height=12,
            bg="white", fg="#2D3436",
            insertbackground="#4A6741",
            selectbackground="#B8D4B0",
            relief="solid", bd=1,
            padx=12, pady=10,
        )
        self.text_input.pack(fill="both", expand=True, pady=(6, 0))
        self.text_input.insert("1.0", "我有一所庭院，藤蔓爬满了窗台，露水打湿了衣裳。")

        # 字数统计
        self.char_count = tk.Label(
            left, text="字数: 0",
            font=("Microsoft YaHei UI", 9), fg="#999", bg="#FAFAF8", anchor="e"
        )
        self.char_count.pack(fill="x", pady=(4, 0))
        self.text_input.bind("<KeyRelease>", self._update_char_count)
        self._update_char_count()

        # ── 右侧：控制面板 ──
        ctrl_title = tk.Label(
            right, text="🎛️ 控制面板",
            font=("Microsoft YaHei UI", 12, "bold"),
            fg="#2D3436", bg="#FAFAF8", anchor="w"
        )
        ctrl_title.pack(fill="x", pady=(0, 8))

        # 风格预设
        style_frame = tk.LabelFrame(
            right, text=" 风格预设 ",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg="#4A6741", bg="#FAFAF8",
            padx=8, pady=6
        )
        style_frame.pack(fill="x", pady=(0, 10))

        self.style_var = tk.StringVar(value="自然")
        style_combo = ttk.Combobox(
            style_frame, textvariable=self.style_var,
            values=list(STYLE_PRESETS.keys()),
            state="readonly", font=("Microsoft YaHei UI", 10),
            width=18,
        )
        style_combo.pack(fill="x")
        style_combo.bind("<<ComboboxSelected>>", self._on_style_change)

        # 自定义风格
        custom_style_frame = tk.LabelFrame(
            right, text=" 自定义风格 ",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg="#4A6741", bg="#FAFAF8",
            padx=8, pady=6
        )
        custom_style_frame.pack(fill="x", pady=(0, 10))

        self.custom_style = tk.Entry(
            custom_style_frame, font=("Microsoft YaHei UI", 10),
            bg="white", fg="#2D3436", relief="solid", bd=1,
        )
        self.custom_style.pack(fill="x")
        self.custom_style.insert(0, "")
        tk.Label(
            custom_style_frame,
            text="例: 慵懒 刚睡醒 / 撒娇 夹子音 / 深情款款 语速慢",
            font=("Microsoft YaHei UI", 8), fg="#999", bg="#FAFAF8",
            wraplength=240, justify="left"
        ).pack(fill="x", pady=(4, 0))

        # 音色克隆
        voice_frame = tk.LabelFrame(
            right, text=" 🎤 音色克隆 ",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg="#4A6741", bg="#FAFAF8",
            padx=8, pady=6
        )
        voice_frame.pack(fill="x", pady=(0, 10))

        self.voice_path = tk.StringVar(value="")
        voice_row = tk.Frame(voice_frame, bg="#FAFAF8")
        voice_row.pack(fill="x")

        self.voice_label = tk.Label(
            voice_row, text="使用预设音色",
            font=("Microsoft YaHei UI", 9), fg="#666", bg="#FAFAF8",
            anchor="w", width=22
        )
        self.voice_label.pack(side="left", fill="x", expand=True)

        tk.Button(
            voice_row, text="选择", font=("Microsoft YaHei UI", 9),
            fg="white", bg="#4A6741", bd=0, padx=8, pady=2,
            activebackground="#5A7D51", cursor="hand2",
            command=self._select_voice
        ).pack(side="right")

        tk.Button(
            voice_row, text="清除", font=("Microsoft YaHei UI", 9),
            fg="#999", bg="#F0F0F0", bd=0, padx=8, pady=2,
            activebackground="#DDD", cursor="hand2",
            command=self._clear_voice
        ).pack(side="right", padx=(0, 4))

        tk.Label(
            voice_frame,
            text="WAV 格式, 24kHz, 16bit, 单声道, 5-15秒",
            font=("Microsoft YaHei UI", 8), fg="#999", bg="#FAFAF8",
            wraplength=240, justify="left"
        ).pack(fill="x", pady=(4, 0))

        # ── 生成按钮 ──
        self.generate_btn = tk.Button(
            right, text="🎵 生成语音",
            font=("Microsoft YaHei UI", 13, "bold"),
            fg="white", bg="#4A6741",
            activebackground="#5A7D51", activeforeground="white",
            bd=0, padx=20, pady=10, cursor="hand2",
            command=self._on_generate
        )
        self.generate_btn.pack(fill="x", pady=(4, 10))

        # 状态
        self.status_label = tk.Label(
            right, text="就绪",
            font=("Microsoft YaHei UI", 9), fg="#999", bg="#FAFAF8",
            anchor="w"
        )
        self.status_label.pack(fill="x")

        # ── 底部：播放控制 + 历史 ──
        bottom = tk.Frame(self.root, bg="#F0F0EE", height=140)
        bottom.pack(fill="x", side="bottom")
        bottom.pack_propagate(False)

        # 播放控制
        play_frame = tk.Frame(bottom, bg="#F0F0EE")
        play_frame.pack(fill="x", padx=20, pady=(12, 0))

        tk.Label(
            play_frame, text="🔊 播放控制",
            font=("Microsoft YaHei UI", 11, "bold"),
            fg="#2D3436", bg="#F0F0EE"
        ).pack(side="left")

        self.play_btn = tk.Button(
            play_frame, text="▶ 播放", font=("Microsoft YaHei UI", 10),
            fg="white", bg="#5B8C5A", bd=0, padx=14, pady=4,
            activebackground="#6B9E6A", cursor="hand2",
            command=self._on_play, state="disabled"
        )
        self.play_btn.pack(side="left", padx=(16, 0))

        self.stop_btn = tk.Button(
            play_frame, text="⏹ 停止", font=("Microsoft YaHei UI", 10),
            fg="#666", bg="#E0E0E0", bd=0, padx=14, pady=4,
            activebackground="#CCC", cursor="hand2",
            command=self._on_stop, state="disabled"
        )
        self.stop_btn.pack(side="left", padx=(8, 0))

        self.save_btn = tk.Button(
            play_frame, text="💾 保存", font=("Microsoft YaHei UI", 10),
            fg="white", bg="#5B8C5A", bd=0, padx=14, pady=4,
            activebackground="#6B9E6A", cursor="hand2",
            command=self._on_save, state="disabled"
        )
        self.save_btn.pack(side="left", padx=(8, 0))

        self.file_info = tk.Label(
            play_frame, text="",
            font=("Microsoft YaHei UI", 9), fg="#999", bg="#F0F0EE"
        )
        self.file_info.pack(side="right")

        # 历史记录
        hist_frame = tk.Frame(bottom, bg="#F0F0EE")
        hist_frame.pack(fill="both", expand=True, padx=20, pady=(8, 12))

        tk.Label(
            hist_frame, text="📜 最近生成",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg="#2D3436", bg="#F0F0EE", anchor="w"
        ).pack(fill="x")

        self.hist_listbox = tk.Listbox(
            hist_frame, font=("Microsoft YaHei UI", 9),
            bg="white", fg="#333", selectbackground="#B8D4B0",
            relief="solid", bd=1, height=4,
        )
        self.hist_listbox.pack(fill="both", expand=True, pady=(4, 0))
        self.hist_listbox.bind("<Double-Button-1>", self._on_history_dclick)

        self._refresh_history()

    def _update_char_count(self, event=None):
        text = self.text_input.get("1.0", "end-1c")
        self.char_count.config(text=f"字数: {len(text)}")

    def _on_style_change(self, event=None):
        style_name = self.style_var.get()
        preset = STYLE_PRESETS.get(style_name, "")
        self.custom_style.delete(0, "end")
        if preset:
            self.custom_style.insert(0, preset)

    def _select_voice(self):
        path = filedialog.askopenfilename(
            title="选择声音样本 (WAV)",
            filetypes=[("WAV 文件", "*.wav"), ("所有文件", "*.*")]
        )
        if path:
            self.voice_path.set(path)
            name = os.path.basename(path)
            self.voice_label.config(text=f"🎤 {name}", fg="#4A6741")

    def _clear_voice(self):
        self.voice_path.set("")
        self.voice_label.config(text="使用预设音色", fg="#666")

    def _get_style(self):
        custom = self.custom_style.get().strip()
        if custom:
            return custom
        name = self.style_var.get()
        return STYLE_PRESETS.get(name, "")

    def _on_generate(self):
        text = self.text_input.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showwarning("提示", "请输入要合成的文本")
            return

        if not self.config.get("api_key"):
            messagebox.showwarning("提示", "请先在设置中配置 API Key")
            self._open_settings()
            return

        style = self._get_style()
        voice = self.voice_path.get() or None

        self.generate_btn.config(state="disabled", text="⏳ 合成中...")
        self.status_label.config(text="正在调用 MiMo TTS API...", fg="#E67E22")

        def worker():
            try:
                wav_bytes = self.engine.synthesize(text, style, voice)
                self.msg_queue.put(("success", wav_bytes, text, style))
            except Exception as e:
                self.msg_queue.put(("error", str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _on_play(self):
        if self.current_wav:
            try:
                self.player.play(self.current_wav)
                self.play_btn.config(state="disabled")
                self.stop_btn.config(state="normal")
                self._check_playing()
            except Exception as e:
                messagebox.showerror("播放错误", str(e))

    def _check_playing(self):
        if self.player.is_playing():
            self.root.after(200, self._check_playing)
        else:
            self.play_btn.config(state="normal")
            self.stop_btn.config(state="disabled")

    def _on_stop(self):
        self.player.stop()
        self.play_btn.config(state="normal")
        self.stop_btn.config(state="disabled")

    def _on_save(self):
        if not self.current_wav:
            return
        output_dir = self.config.get("output_dir", DEFAULT_CONFIG["output_dir"])
        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"mimo_tts_{timestamp}.wav"
        path = filedialog.asksaveasfilename(
            title="保存 WAV 文件",
            initialdir=output_dir,
            initialfile=default_name,
            defaultextension=".wav",
            filetypes=[("WAV 文件", "*.wav")]
        )
        if path:
            with open(path, "wb") as f:
                f.write(self.current_wav)
            self.status_label.config(text=f"已保存: {path}", fg="#27AE60")

    def _on_history_dclick(self, event):
        sel = self.hist_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        hist = self.history
        if idx < len(hist):
            item = hist[-(idx + 1)]  # 倒序显示
            file_path = item.get("file", "")
            if file_path and os.path.exists(file_path):
                try:
                    with open(file_path, "rb") as f:
                        self.current_wav = f.read()
                    self.play_btn.config(state="normal")
                    self.save_btn.config(state="normal")
                    self.file_info.config(
                        text=f"{len(self.current_wav)/1024:.1f} KB · {file_path}"
                    )
                    self._on_play()
                except Exception as e:
                    messagebox.showerror("错误", str(e))

    def _refresh_history(self):
        self.hist_listbox.delete(0, "end")
        for item in reversed(self.history[-20:]):
            text = item.get("text", "")[:40]
            style = item.get("style", "")
            ts = item.get("time", "")
            display = f"[{ts}] {text}"
            if style:
                display += f" ({style})"
            self.hist_listbox.insert("end", display)

    def _poll_queue(self):
        try:
            while True:
                msg = self.msg_queue.get_nowait()
                if msg[0] == "success":
                    _, wav_bytes, text, style = msg
                    self.current_wav = wav_bytes
                    self.generate_btn.config(state="normal", text="🎵 生成语音")
                    self.play_btn.config(state="normal")
                    self.stop_btn.config(state="disabled")
                    self.save_btn.config(state="normal")
                    size_kb = len(wav_bytes) / 1024
                    self.status_label.config(
                        text=f"✅ 合成成功! {size_kb:.1f} KB", fg="#27AE60"
                    )
                    self.file_info.config(text=f"{size_kb:.1f} KB · 未保存")

                    # 保存到历史
                    entry = {
                        "text": text[:100],
                        "style": style,
                        "time": datetime.now().strftime("%H:%M:%S"),
                        "size": len(wav_bytes),
                        "file": "",
                    }
                    self.history.append(entry)
                    save_history(self.history)
                    self._refresh_history()

                elif msg[0] == "error":
                    _, error_msg = msg
                    self.generate_btn.config(state="normal", text="🎵 生成语音")
                    self.status_label.config(text=f"❌ {error_msg}", fg="#E74C3C")
                    messagebox.showerror("合成失败", error_msg)

        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _open_settings(self):
        SettingsWindow(self.root, self.config, self._on_settings_saved)

    def _on_settings_saved(self, new_config):
        self.config = new_config
        save_config(self.config)
        self.engine = TTSEngine(self.config)
        self.status_label.config(text="设置已保存", fg="#27AE60")

    def run(self):
        self.root.mainloop()
        self.player.stop()


# ─── 设置窗口 ────────────────────────────────────────────────────────────

class SettingsWindow:
    def __init__(self, parent, config, on_save):
        self.config = config.copy()
        self.on_save = on_save

        self.win = tk.Toplevel(parent)
        self.win.title("⚙ 设置")
        self.win.geometry("520x480")
        self.win.resizable(False, False)
        self.win.configure(bg="#FAFAF8")
        self.win.transient(parent)
        self.win.grab_set()

        # 居中
        self.win.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 520) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 480) // 2
        self.win.geometry(f"+{x}+{y}")

        self._build()

    def _build(self):
        pad = {"padx": 20, "pady": (12, 0)}

        tk.Label(
            self.win, text="⚙ MiMo TTS 设置",
            font=("Microsoft YaHei UI", 16, "bold"),
            fg="#2D3436", bg="#FAFAF8"
        ).pack(pady=(20, 10))

        # API Key
        f1 = tk.LabelFrame(
            self.win, text=" API Key * ",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg="#4A6741", bg="#FAFAF8", padx=10, pady=6
        )
        f1.pack(fill="x", **pad)

        self.api_key_entry = tk.Entry(
            f1, font=("Consolas", 11), show="•",
            bg="white", fg="#2D3436", relief="solid", bd=1
        )
        self.api_key_entry.pack(fill="x")
        self.api_key_entry.insert(0, self.config.get("api_key", ""))

        tk.Label(
            f1, text="从 MiMo 开放平台获取",
            font=("Microsoft YaHei UI", 8), fg="#999", bg="#FAFAF8"
        ).pack(anchor="w", pady=(2, 0))

        # API Endpoint
        f2 = tk.LabelFrame(
            self.win, text=" API 地址 ",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg="#4A6741", bg="#FAFAF8", padx=10, pady=6
        )
        f2.pack(fill="x", **pad)

        self.endpoint_entry = tk.Entry(
            f2, font=("Consolas", 10),
            bg="white", fg="#2D3436", relief="solid", bd=1
        )
        self.endpoint_entry.pack(fill="x")
        self.endpoint_entry.insert(0, self.config.get("api_endpoint", DEFAULT_CONFIG["api_endpoint"]))

        # Model
        f3 = tk.LabelFrame(
            self.win, text=" 模型 ",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg="#4A6741", bg="#FAFAF8", padx=10, pady=6
        )
        f3.pack(fill="x", **pad)

        self.model_entry = tk.Entry(
            f3, font=("Consolas", 10),
            bg="white", fg="#2D3436", relief="solid", bd=1
        )
        self.model_entry.pack(fill="x")
        self.model_entry.insert(0, self.config.get("model", DEFAULT_CONFIG["model"]))

        # 输出目录
        f4 = tk.LabelFrame(
            self.win, text=" 默认保存目录 ",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg="#4A6741", bg="#FAFAF8", padx=10, pady=6
        )
        f4.pack(fill="x", **pad)

        dir_row = tk.Frame(f4, bg="#FAFAF8")
        dir_row.pack(fill="x")

        self.dir_entry = tk.Entry(
            dir_row, font=("Microsoft YaHei UI", 10),
            bg="white", fg="#2D3436", relief="solid", bd=1
        )
        self.dir_entry.pack(side="left", fill="x", expand=True)
        self.dir_entry.insert(0, self.config.get("output_dir", DEFAULT_CONFIG["output_dir"]))

        tk.Button(
            dir_row, text="浏览", font=("Microsoft YaHei UI", 9),
            fg="white", bg="#4A6741", bd=0, padx=10,
            cursor="hand2", command=self._browse_dir
        ).pack(side="right", padx=(8, 0))

        # 按钮
        btn_frame = tk.Frame(self.win, bg="#FAFAF8")
        btn_frame.pack(fill="x", pady=20, padx=20)

        tk.Button(
            btn_frame, text="取消", font=("Microsoft YaHei UI", 10),
            fg="#666", bg="#E0E0E0", bd=0, padx=20, pady=6,
            cursor="hand2", command=self.win.destroy
        ).pack(side="right")

        tk.Button(
            btn_frame, text="💾 保存", font=("Microsoft YaHei UI", 10, "bold"),
            fg="white", bg="#4A6741", bd=0, padx=20, pady=6,
            activebackground="#5A7D51", cursor="hand2",
            command=self._save
        ).pack(side="right", padx=(0, 10))

    def _browse_dir(self):
        path = filedialog.askdirectory(title="选择默认保存目录")
        if path:
            self.dir_entry.delete(0, "end")
            self.dir_entry.insert(0, path)

    def _save(self):
        self.config["api_key"] = self.api_key_entry.get().strip()
        self.config["api_endpoint"] = self.endpoint_entry.get().strip()
        self.config["model"] = self.model_entry.get().strip()
        self.config["output_dir"] = self.dir_entry.get().strip()

        if not self.config["api_key"]:
            messagebox.showwarning("提示", "请输入 API Key")
            return

        self.on_save(self.config)
        self.win.destroy()


# ─── 入口 ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = MiMoTTSApp()
    app.run()
