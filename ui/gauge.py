import math
import tkinter as tk

from .theme import (
    DARK_BG, TEXT_FG, MUTED_FG, RING_BG,
    DOWNLOAD_COLOR, UPLOAD_COLOR, PING_COLOR, ACCENT_GO
)

GAUGE_MAX_MBPS = 1000.0

# Keep labels sparse to avoid clutter/overlap
MAJOR_LABELS = list(range(0, 1001, 100))
# Add minor ticks between majors for a more "finished" look
MINOR_TICKS  = list(range(50, 1000, 100))


class TransformGauge(tk.Canvas):
    """
    Two modes:
      - GO: GO circle button
      - GAUGE: 270-degree speedometer
    Transition:
      GO circle morphs into gauge arc with a short animation.
    """
    def __init__(self, master, width=740, height=540, **kwargs):
        super().__init__(master, width=width, height=height, highlightthickness=0, bg=DARK_BG, **kwargs)

        self.w = width
        self.h = height

        self.mode = "GO"          # GO, GAUGE, PING
        self.phase = "IDLE"       # IDLE, PING, DOWNLOAD, UPLOAD, ERROR

        # GO circle geometry
        self.go_cx = width // 2
        self.go_cy = height // 2
        self.go_r = int(min(width, height) * 0.20)

        # GAUGE geometry
        self.g_cx = width // 2
        self.g_cy = int(height * 0.70)
        self.r_outer = int(min(width, height) * 0.42)
        self.r_inner = self.r_outer - 22

        # Ookla-like
        self.start_deg = 225
        self.sweep_deg = 270

        self.value_mbps = 0.0
        self.arc_color = DOWNLOAD_COLOR

        self._ids = {}

        self._draw_go()

    # ---------------- Public API ----------------
    def set_mode(self, mode: str):
        mode = (mode or "").upper()
        if mode == "PING":
            self.mode = "PING"
            self._draw_go(text="PING", sub="")
        elif mode == "GO":
            self.mode = "GO"
            self._draw_go(text="GO", sub="")
        elif mode == "GAUGE":
            self.mode = "GAUGE"
            self._draw_gauge()
        else:
            self.mode = "GO"
            self._draw_go(text="GO", sub="")

    def set_phase(self, phase: str):
        phase = (phase or "").upper()
        self.phase = phase

        if phase == "DOWNLOAD":
            self.arc_color = DOWNLOAD_COLOR
            if self.mode == "GAUGE":
                self.itemconfigure(self._ids["phase"], text="DOWNLOAD")
        elif phase == "UPLOAD":
            self.arc_color = UPLOAD_COLOR
            if self.mode == "GAUGE":
                self.itemconfigure(self._ids["phase"], text="UPLOAD")
        elif phase == "PING":
            self.arc_color = PING_COLOR
        elif phase == "ERROR":
            self.arc_color = "#ff4d4d"
        else:
            pass

        if self.mode == "GAUGE":
            self.itemconfigure(self._ids["val_arc"], outline=self.arc_color)
            self.itemconfigure(self._ids["val_glow"], outline=self._glow_color(self.arc_color))

    def set_value(self, value_mbps: float):
        self.value_mbps = max(0.0, float(value_mbps))
        if self.mode != "GAUGE":
            return

        shown = min(self.value_mbps, GAUGE_MAX_MBPS)
        ratio = self._value_to_ratio(shown)

        extent = -self.sweep_deg * ratio
        self.itemconfigure(self._ids["val_arc"], extent=extent)
        self.itemconfigure(self._ids["val_glow"], extent=extent)

        deg = self._ratio_to_deg(ratio)
        self._set_needle(deg)

        if self.value_mbps > GAUGE_MAX_MBPS:
            big = f"{GAUGE_MAX_MBPS:.0f}+"
        else:
            big = f"{self.value_mbps:.2f}"
        self.itemconfigure(self._ids["big"], text=big)

    def begin_transition_to_gauge(self):
        if self.mode == "GAUGE":
            return

        self.mode = "GO"
        self._draw_go(text="Connecting...", sub="")

        frames = 18
        dur_ms = 14

        self.delete("all")
        self._ids.clear()

        sx, sy, sr = self.go_cx, self.go_cy, self.go_r
        ex, ey, er = self.g_cx, self.g_cy, self.r_outer

        self._ids["bg"] = self.create_oval(sx - sr, sy - sr, sx + sr, sy + sr, outline=RING_BG, width=10)
        self._ids["fg"] = self.create_arc(sx - sr, sy - sr, sx + sr, sy + sr, start=90, extent=-360,
                                          style="arc", outline=ACCENT_GO, width=10)
        self._ids["txt"] = self.create_text(sx, sy, text="Connecting...", fill=ACCENT_GO, font=("Segoe UI", 14, "bold"))

        def lerp(a, b, t):
            return a + (b - a) * t

        def step(i: int):
            t = i / frames

            cx = lerp(sx, ex, t)
            cy = lerp(sy, ey, t)
            r = lerp(sr, er, t)

            start = lerp(90, self.start_deg, t)
            sweep = lerp(360, self.sweep_deg, t)

            bbox = (cx - r, cy - r, cx + r, cy + r)
            self.coords(self._ids["bg"], *bbox)
            self.coords(self._ids["fg"], *bbox)
            self.itemconfigure(self._ids["fg"], start=start, extent=-sweep)

            if i < frames:
                self.after(dur_ms, lambda: step(i + 1))
            else:
                self.set_mode("GAUGE")

        step(0)

    # ---------------- Drawing ----------------
    def _draw_go(self, text="GO", sub=""):
        self.delete("all")
        self._ids.clear()

        cx, cy, r = self.go_cx, self.go_cy, self.go_r

        # Outer ring
        self._ids["ring1"] = self.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#2a3a5f", width=3)
        # Inner accent ring
        self._ids["ring2"] = self.create_oval(cx - (r - 10), cy - (r - 10), cx + (r - 10), cy + (r - 10),
                                              outline=ACCENT_GO, width=3)

        self._ids["go_txt"] = self.create_text(cx, cy - 4, text=text, fill=ACCENT_GO, font=("Segoe UI", 34, "bold"))
        if sub:
            self._ids["sub_txt"] = self.create_text(cx, cy + 30, text=sub, fill=MUTED_FG, font=("Segoe UI", 10))

    def _draw_gauge(self):
        self.delete("all")
        self._ids.clear()

        bbox = (self.g_cx - self.r_outer, self.g_cy - self.r_outer, self.g_cx + self.r_outer, self.g_cy + self.r_outer)

        # Background arc: layered to feel smoother/richer
        self._ids["bg_arc_1"] = self.create_arc(
            *bbox, start=self.start_deg, extent=-self.sweep_deg,
            style="arc", outline="#17233d", width=26
        )
        self._ids["bg_arc_2"] = self.create_arc(
            *bbox, start=self.start_deg, extent=-self.sweep_deg,
            style="arc", outline=RING_BG, width=18
        )

        # Value arc: glow layer + main layer
        self._ids["val_glow"] = self.create_arc(
            *bbox, start=self.start_deg, extent=0,
            style="arc", outline=self._glow_color(self.arc_color), width=26
        )
        self._ids["val_arc"] = self.create_arc(
            *bbox, start=self.start_deg, extent=0,
            style="arc", outline=self.arc_color, width=18
        )

        # Major ticks + labels OUTSIDE the arc so they never collide with center readout
        for t in MAJOR_LABELS:
            ratio = self._value_to_ratio(float(t))
            deg = self._ratio_to_deg(ratio)

            x1, y1 = self._deg_to_xy(deg, self.r_outer - 14)
            x2, y2 = self._deg_to_xy(deg, self.r_outer + 6)
            self.create_line(x1, y1, x2, y2, fill="#2a3a5f", width=2)

            lx, ly = self._deg_to_xy(deg, self.r_outer + 26)
            self.create_text(lx, ly, text=str(t), fill=MUTED_FG, font=("Segoe UI", 10))

        # Minor ticks (no labels)
        for t in MINOR_TICKS:
            ratio = self._value_to_ratio(float(t))
            deg = self._ratio_to_deg(ratio)
            x1, y1 = self._deg_to_xy(deg, self.r_outer - 10)
            x2, y2 = self._deg_to_xy(deg, self.r_outer + 4)
            self.create_line(x1, y1, x2, y2, fill="#223252", width=1)

        # Needle: use a polygon plus a subtle shadow for "smoother" look
        self._ids["needle_shadow"] = self.create_polygon(0, 0, 0, 0, 0, 0, fill="#0a1020", outline="")
        self._ids["needle"] = self.create_polygon(0, 0, 0, 0, 0, 0, fill=TEXT_FG, outline="")
        self._ids["hub"] = self.create_oval(self.g_cx - 7, self.g_cy - 7, self.g_cx + 7, self.g_cy + 7,
                                            fill=TEXT_FG, outline="")

        # Place readout BELOW the pivot (Ookla style) so it never overlaps ticks
        self._ids["big"] = self.create_text(self.g_cx, self.g_cy + 38, text="0.00", fill=TEXT_FG,
                                    font=("Segoe UI", 34, "bold"))
        self._ids["small"] = self.create_text(self.g_cx, self.g_cy + 70, text="Mbps", fill=MUTED_FG,
                                      font=("Segoe UI", 12))
        self._ids["phase"] = self.create_text(self.g_cx, self.g_cy + 96, text="", fill=MUTED_FG,
                                      font=("Segoe UI", 11, "bold"))


        self.set_phase(self.phase)
        self.set_value(0.0)

    # ---------------- Math helpers ----------------
    def _value_to_ratio(self, v: float) -> float:
       v = max(0.0, min(GAUGE_MAX_MBPS, v))
       return v / GAUGE_MAX_MBPS if GAUGE_MAX_MBPS else 0.0


    def _ratio_to_deg(self, ratio: float) -> float:
        ratio = max(0.0, min(1.0, ratio))
        return self.start_deg - (self.sweep_deg * ratio)

    def _deg_to_xy(self, deg: float, r: float):
        rad = math.radians(deg)
        x = self.g_cx + r * math.cos(rad)
        y = self.g_cy - r * math.sin(rad)
        return x, y

    def _set_needle(self, deg: float):
        # Longer needle, wider base, plus shadow offset for a cleaner look.
        tip_x, tip_y = self._deg_to_xy(deg, self.r_inner + 26)

        rad = math.radians(deg)
        dx = math.cos(rad)
        dy = -math.sin(rad)

        # perpendicular for width
        px = -dy
        py = dx

        base_x = self.g_cx
        base_y = self.g_cy

        base_w = 9.0
        left_x = base_x + px * base_w
        left_y = base_y + py * base_w
        right_x = base_x - px * base_w
        right_y = base_y - py * base_w

        # mid point to make the needle look less jagged
        mid_x = base_x + (tip_x - base_x) * 0.75
        mid_y = base_y + (tip_y - base_y) * 0.75

        mid_w = 4.0
        mid_left_x = mid_x + px * mid_w
        mid_left_y = mid_y + py * mid_w
        mid_right_x = mid_x - px * mid_w
        mid_right_y = mid_y - py * mid_w

        # slight shortening of tip to reduce aliasing
        tip_x2 = base_x + (tip_x - base_x) * 0.985
        tip_y2 = base_y + (tip_y - base_y) * 0.985

        pts = (left_x, left_y, mid_left_x, mid_left_y, tip_x2, tip_y2, mid_right_x, mid_right_y, right_x, right_y)

        # shadow (tiny offset)
        shadow_off = 2.0
        shadow_pts = tuple((pts[i] + (shadow_off if i % 2 == 0 else shadow_off)) for i in range(len(pts)))

        self.coords(self._ids["needle_shadow"], *shadow_pts)
        self.coords(self._ids["needle"], *pts)

    def _glow_color(self, hex_color: str) -> str:
        # brighten for a soft glow look (no alpha in Tk, so we fake it with color + thicker stroke)
        try:
            hex_color = hex_color.lstrip("#")
            r = int(hex_color[0:2], 16)
            g = int(hex_color[2:4], 16)
            b = int(hex_color[4:6], 16)
            r = min(255, int(r * 0.55 + 90))
            g = min(255, int(g * 0.55 + 90))
            b = min(255, int(b * 0.55 + 90))
            return f"#{r:02x}{g:02x}{b:02x}"
        except Exception:
            return hex_color
