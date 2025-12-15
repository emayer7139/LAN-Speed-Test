import threading
import queue
import tkinter as tk
from tkinter import messagebox

from .ui.theme import APP_TITLE, DARK_BG, TEXT_FG, MUTED_FG
from .ui.widgets import MetricCard
from .ui.gauge import TransformGauge
from .net.ping import run_ping_stats
from .net.smbtest import run_full_smb_test
from .utils.paths import normalize_unc_path, validate_unc_share_path, extract_host_from_unc

PING_COUNT = 8

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.configure(bg=DARK_BG)
        self.minsize(940, 600)

        self.q: "queue.Queue[tuple[str, object]]" = queue.Queue()
        self.worker = None

        self._build_ui()
        self.after(50, self._poll)
        self.stop_event = threading.Event()
    
    def stop_current(self):
     if self.worker and self.worker.is_alive():
        self.stop_event.set()
        self.status_var.set("Stopping...")
        self.stop_btn.configure(state="disabled")


    def _build_ui(self):
        outer = tk.Frame(self, bg=DARK_BG)
        outer.pack(fill="both", expand=True, padx=18, pady=18)

        tk.Label(
            outer,
            text="SPEEDTEST",
            bg=DARK_BG,
            fg=TEXT_FG,
            font=("Segoe UI", 18, "bold")
        ).pack(anchor="w", pady=(0, 10))

        cfg = tk.Frame(outer, bg=DARK_BG)
        cfg.pack(fill="x", pady=(0, 14))

        left_cfg = tk.Frame(cfg, bg=DARK_BG)
        left_cfg.pack(side="left", fill="x", expand=True)
        tk.Label(left_cfg, text="Target UNC share path", bg=DARK_BG, fg=MUTED_FG, font=("Segoe UI", 10)).pack(anchor="w")

        self.share_var = tk.StringVar(value=r"\\example\Public")
        self.share_entry = tk.Entry(
            left_cfg, textvariable=self.share_var,
            bg="#0f1628", fg=TEXT_FG, insertbackground=TEXT_FG,
            relief="flat", font=("Consolas", 11)
        )
        self.share_entry.pack(fill="x", pady=(4, 0), ipady=6)

        right_cfg = tk.Frame(cfg, bg=DARK_BG)
        right_cfg.pack(side="left", fill="x", expand=True, padx=(14, 0))

        top_row = tk.Frame(right_cfg, bg=DARK_BG)
        top_row.pack(fill="x")
        tk.Label(top_row, text="Ping host", bg=DARK_BG, fg=MUTED_FG, font=("Segoe UI", 10)).pack(side="left")

        self.stop_btn = tk.Button(
            top_row, text="Stop", command=self.stop_current,
            bg="#2a1a1a", fg=TEXT_FG, relief="flat",
            activebackground="#3a2222", activeforeground=TEXT_FG,
            state="disabled"
        )
        self.stop_btn.pack(side="right", padx=(8, 0))

        self.ping_btn = tk.Button(
            top_row, text="Ping", command=self.ping_only,
        bg="#1a2540", fg=TEXT_FG, relief="flat",
            activebackground="#253455", activeforeground=TEXT_FG
        )
        self.ping_btn.pack(side="right")

        self.ping_var = tk.StringVar(value="")
        self.ping_entry = tk.Entry(
            right_cfg, textvariable=self.ping_var,
            bg="#0f1628", fg=TEXT_FG, insertbackground=TEXT_FG,
            relief="flat", font=("Consolas", 11)
        )
        self.ping_entry.pack(fill="x", pady=(4, 0), ipady=6)

        def on_share_change(*_):
            host = extract_host_from_unc(self.share_var.get())
            if host and not self.ping_var.get().strip():
                self.ping_var.set(host)

        self.share_var.trace_add("write", on_share_change)
        on_share_change()

        main = tk.Frame(outer, bg=DARK_BG)
        main.pack(fill="both", expand=True)

        left = tk.Frame(main, bg=DARK_BG)
        left.pack(side="left", fill="both", expand=True)

        right = tk.Frame(main, bg=DARK_BG)
        right.pack(side="left", fill="y", padx=(18, 0))

        self.ping_card = MetricCard(right, "PING", "N/A", "ms", "●")
        self.ping_card.pack(fill="x", pady=(0, 10))
        self.ping_card.set_sub("Loss: N/A   Jitter: N/A")

        self.down_card = MetricCard(right, "DOWNLOAD", "0.00", "Mbps", "↓")
        self.down_card.pack(fill="x", pady=(0, 10))

        self.up_card = MetricCard(right, "UPLOAD", "0.00", "Mbps", "↑")
        self.up_card.pack(fill="x")

        center = tk.Frame(left, bg=DARK_BG)
        center.pack(expand=True)

        self.gauge = TransformGauge(center, width=560, height=420)

        self.gauge.pack()
        self.gauge.bind("<Button-1>", lambda _e: self.start_full_test())

        self.status_var = tk.StringVar(value="")
        tk.Label(left, textvariable=self.status_var, bg=DARK_BG, fg=MUTED_FG, font=("Segoe UI", 10)).pack(anchor="w", pady=(10, 0))

        self._set_ui_enabled(True)

    def _set_ui_enabled(self, enabled: bool):
        state = "normal" if enabled else "disabled"
        self.share_entry.configure(state=state)
        self.ping_entry.configure(state=state)
        self.ping_btn.configure(state=state)
        # Stop is enabled only while a worker is running
        if enabled:
            self.stop_btn.configure(state="disabled")
        else:
            self.stop_btn.configure(state="normal")


    def _cfg(self):
        share = normalize_unc_path(self.share_var.get())
        validate_unc_share_path(share)

        ping_host = self.ping_var.get().strip()
        if not ping_host:
            ping_host = extract_host_from_unc(share)

        return share, ping_host

    def _queue(self, kind: str, payload):
        self.q.put((kind, payload))

    def ping_only(self):
        if self.worker and self.worker.is_alive():
            return
        try:
            share, ping_host = self._cfg()
        except Exception as e:
            messagebox.showerror(APP_TITLE, str(e))
            return

        if not ping_host:
            messagebox.showerror(APP_TITLE, "Ping host is empty.")
            return

        self.stop_event.clear()

        self._set_ui_enabled(False)
        self.status_var.set(f"Pinging {ping_host} ...")
        self.gauge.set_mode("PING")

        self.worker = threading.Thread(target=self._run_ping, args=(ping_host,), daemon=True)
        self.worker.start()

    def _run_ping(self, ping_host: str):
        try:
            avg, loss, jitter = run_ping_stats(ping_host, PING_COUNT, stop_event=self.stop_event)
            self._queue("ping", (avg, loss, jitter))
            self._queue("status", "Ping complete")
        except Exception as e:
            msg = str(e)
            if "stopped" in msg.lower():
                self._queue("ping_na", None)
                self._queue("status", "Stopped")
            else:
                self._queue("ping_na", None)
                self._queue("error", msg)
        finally:
            self._queue("enable", True)
            self._queue("gauge_mode", "GO")


    def start_full_test(self):
        if self.worker and self.worker.is_alive():
            return
        try:
            share, ping_host = self._cfg()
        except Exception as e:
            messagebox.showerror(APP_TITLE, str(e))
            return
        self.stop_event.clear()
        self._set_ui_enabled(False)
        self.ping_card.set_value("N/A")
        self.ping_card.set_sub("Loss: N/A   Jitter: N/A")
        self.down_card.set_value("0.00")
        self.up_card.set_value("0.00")
        self.status_var.set("Connecting...")

        self.gauge.begin_transition_to_gauge()

        self.worker = threading.Thread(target=self._run_full, args=(share, ping_host), daemon=True)
        self.worker.start()

    def _run_full(self, share: str, ping_host: str):
        try:
            for kind, payload in run_full_smb_test(share, ping_host, stop_event=self.stop_event):
                self._queue(kind, payload)
        except Exception as e:
            msg = str(e)
            if "stopped" in msg.lower():
                self._queue("status", "Stopped")
            else:
                self._queue("phase", "ERROR")
                self._queue("error", msg)
        finally:
            self._queue("enable", True)
            self._queue("phase", "IDLE")
            self._queue("gauge_mode", "GO")

    def _poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()

                if kind == "enable":
                    self._set_ui_enabled(bool(payload))

                elif kind == "status":
                    self.status_var.set(str(payload))

                elif kind == "phase":
                    # payload is "PING"/"DOWNLOAD"/"UPLOAD"/"IDLE"/"ERROR"
                    self.gauge.set_phase(str(payload))

                elif kind == "gauge_mode":
                    self.gauge.set_mode(str(payload))

                elif kind == "speed":
                    # payload is float Mbps (current)
                    self.gauge.set_value(float(payload))

                elif kind == "ping":
                    avg, loss, jitter = payload
                    # Avoid showing 0 due to rounding. Show one decimal.
                    self.ping_card.set_value(f"{avg:.1f}")
                    self.ping_card.set_sub(f"Loss: {loss:.0f}%   Jitter: {jitter:.2f} ms")

                elif kind == "ping_na":
                    self.ping_card.set_value("N/A")
                    self.ping_card.set_sub("Loss: N/A   Jitter: N/A")

                elif kind == "download_done":
                    self.down_card.set_value(f"{float(payload):.2f}")

                elif kind == "upload_done":
                    self.up_card.set_value(f"{float(payload):.2f}")

                elif kind == "error":
                    messagebox.showerror(APP_TITLE, str(payload))

        except queue.Empty:
            pass

        self.after(50, self._poll)


def main():
    app = App()
    app.mainloop()
