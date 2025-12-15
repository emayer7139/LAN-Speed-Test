import re
import math
import time
import subprocess
import platform

def run_ping_stats(host: str, count: int, stop_event=None):
    """
    Returns (avg_ms, loss_percent, jitter_ms).
    - If 0 replies are received, raises RuntimeError.
    - stop_event can be used to cancel ping.
    """
    host = (host or "").strip()
    if not host:
        raise ValueError("Ping host is empty.")

    system = platform.system().lower()
    if system.startswith("win"):
        cmd = ["ping", "-n", str(count), "-w", "1000", host]
    else:
        cmd = ["ping", "-c", str(count), "-W", "1", host]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    # Allow cancellation
    while True:
        if stop_event is not None and stop_event.is_set():
            try:
                proc.terminate()
            except Exception:
                pass
            raise RuntimeError("Ping stopped.")
        rc = proc.poll()
        if rc is not None:
            break
        time.sleep(0.05)

    out, err = proc.communicate(timeout=2)
    text = (out or "") + "\n" + (err or "")

    # RTT samples (only real replies typically contain time=)
    rtts = []
    for t in re.findall(r"time[=<]\s*([\d\.]+)\s*ms", text, re.IGNORECASE):
        try:
            rtts.append(float(t))
        except ValueError:
            pass

    sent = None
    received = None
    loss_pct = None
    avg_ms = None

    if system.startswith("win"):
        m = re.search(r"Sent\s*=\s*(\d+),\s*Received\s*=\s*(\d+),\s*Lost\s*=\s*(\d+)\s*\((\d+)%\s*loss\)", text, re.IGNORECASE)
        if m:
            sent = int(m.group(1))
            received = int(m.group(2))
            loss_pct = float(m.group(4))

        m = re.search(r"Average\s*=\s*(\d+)\s*ms", text, re.IGNORECASE)
        if m:
            avg_ms = float(m.group(1))

    else:
        m = re.search(r"(\d+)\s+packets transmitted,\s+(\d+)\s+received", text, re.IGNORECASE)
        if m:
            sent = int(m.group(1))
            received = int(m.group(2))

        m = re.search(r"(\d+(?:\.\d+)?)%\s*packet\s*loss", text, re.IGNORECASE)
        if m:
            loss_pct = float(m.group(1))

        m = re.search(r"=\s*[\d\.]+/([\d\.]+)/[\d\.]+/[\d\.]+\s*ms", text)
        if m:
            avg_ms = float(m.group(1))

    # Fallbacks
    if received is None and sent is not None:
        # Try to infer received from RTT count
        received = len(rtts)

    if sent is None:
        sent = count

    if received is None:
        received = len(rtts)

    if loss_pct is None:
        if sent > 0:
            loss_pct = max(0.0, min(100.0, (1.0 - (received / float(sent))) * 100.0))
        else:
            loss_pct = 0.0

    # If nothing replied, do not return fake stats
    if received <= 0:
        raise RuntimeError("No ping replies received (host unreachable or ICMP blocked).")

    if avg_ms is None:
        # derive from RTT list if the summary wasn't present
        avg_ms = sum(rtts) / len(rtts) if rtts else None

    if avg_ms is None:
        raise RuntimeError("Ping succeeded but RTT could not be parsed.")

    jitter = 0.0
    if len(rtts) >= 2:
        mean = sum(rtts) / len(rtts)
        var = sum((x - mean) ** 2 for x in rtts) / (len(rtts) - 1)
        jitter = math.sqrt(var)

    return avg_ms, loss_pct, jitter
