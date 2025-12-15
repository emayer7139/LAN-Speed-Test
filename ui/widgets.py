import tkinter as tk
from .theme import CARD_BG, TEXT_FG, MUTED_FG, PING_COLOR

class MetricCard(tk.Frame):
    def __init__(self, master, title: str, value: str, unit: str, icon_text: str, **kwargs):
        super().__init__(master, bg=CARD_BG, **kwargs)

        tk.Label(self, text=title, bg=CARD_BG, fg=MUTED_FG, font=("Segoe UI", 10, "bold")).pack(
            anchor="w", padx=12, pady=(10, 2)
        )

        row = tk.Frame(self, bg=CARD_BG)
        row.pack(fill="x", padx=12, pady=(0, 2))

        tk.Label(row, text=icon_text, bg=CARD_BG, fg=PING_COLOR, font=("Segoe UI", 12, "bold")).pack(side="left")

        self.value_var = tk.StringVar(value=value)
        tk.Label(row, textvariable=self.value_var, bg=CARD_BG, fg=TEXT_FG, font=("Segoe UI", 22, "bold")).pack(
            side="left", padx=(8, 6)
        )

        tk.Label(row, text=unit, bg=CARD_BG, fg=MUTED_FG, font=("Segoe UI", 11)).pack(side="left")

        self.sub_var = tk.StringVar(value="")
        tk.Label(self, textvariable=self.sub_var, bg=CARD_BG, fg=MUTED_FG, font=("Segoe UI", 9)).pack(
            anchor="w", padx=12, pady=(0, 10)
        )

    def set_value(self, v: str):
        self.value_var.set(v)

    def set_sub(self, v: str):
        self.sub_var.set(v)
