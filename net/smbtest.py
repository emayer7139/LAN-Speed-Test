import os
import time
import uuid
from collections import deque

from .ping import run_ping_stats
from .winio import (
    IS_WINDOWS, win_is_dir, AlignedBuffer,
    win_open, win_close, win_seek_begin, win_read_some, win_write_exact,
    GENERIC_READ, GENERIC_WRITE,
    OPEN_EXISTING, CREATE_ALWAYS,
    FILE_ATTRIBUTE_NORMAL, FILE_FLAG_NO_BUFFERING, FILE_FLAG_WRITE_THROUGH, FILE_FLAG_SEQUENTIAL_SCAN
)

# Timings must match UI expectations
PING_COUNT = 8
DOWNLOAD_SECONDS = 12.0
UPLOAD_SECONDS = 12.0

ALIGNMENT = 4096
CHUNK_BYTES = 1 * 1024 * 1024
CHUNK_BYTES = (CHUNK_BYTES // ALIGNMENT) * ALIGNMENT

SEED_BYTES = 64 * 1024 * 1024
SEED_BYTES = (SEED_BYTES // ALIGNMENT) * ALIGNMENT

MAX_UPLOAD_BYTES = 4 * 1024 * 1024 * 1024

def _mbps(bytes_count: int, seconds: float) -> float:
    if seconds <= 0:
        return 0.0
    return (bytes_count * 8.0) / seconds / 1_000_000.0

def _window_speed(window: deque, now_t: float, total_bytes: int, window_seconds: float = 1.0) -> float:
    window.append((now_t, total_bytes))
    while window and (now_t - window[0][0]) > window_seconds:
        window.popleft()
    if len(window) < 2:
        return 0.0
    t0, b0 = window[0]
    t1, b1 = window[-1]
    return _mbps(b1 - b0, max(0.001, t1 - t0))

def _safe_delete(path: str):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception:
        pass

def run_full_smb_test(share: str, ping_host: str, stop_event=None):
    """
    Yields events: (kind, payload)
      - ("status", str)
      - ("phase", "PING"/"DOWNLOAD"/"UPLOAD"/"IDLE"/"ERROR")
      - ("ping", (avg, loss, jitter)) or ("ping_na", None)
      - ("speed", float current_mbps)
      - ("download_done", float avg_mbps)
      - ("upload_done", float avg_mbps)
    """
    seed_name = f"__onprem_speedtest_seed_{uuid.uuid4().hex}.bin"
    up_name = f"__onprem_speedtest_up_{uuid.uuid4().hex}.bin"
    seed_path = os.path.join(share, seed_name)
    up_path = os.path.join(share, up_name)
    def _stopped():
        return stop_event is not None and stop_event.is_set()
    
    stopped_flag = False


    # Prebuild IO buffers
    if IS_WINDOWS:
        wbuf = AlignedBuffer(CHUNK_BYTES, ALIGNMENT)
        wbuf.fill_random()
        rbuf = AlignedBuffer(CHUNK_BYTES, ALIGNMENT)

    try:
        # Validate access without popping OS dialogs
        if not win_is_dir(share):
            raise FileNotFoundError(f"Share path not found or not accessible: {share}")
        if _stopped():
            yield ("status", "Stopped")
            return


        # PING
        if ping_host:
            yield ("phase", "PING")
            yield ("status", f"Pinging {ping_host} ...")
            try:
                avg, loss, jitter = run_ping_stats(ping_host, PING_COUNT)
                yield ("ping", (avg, loss, jitter))
            except Exception:
                yield ("ping_na", None)

        # Seed file creation (not part of upload metric)
        yield ("status", f"Preparing test file on {share} ...")
        if IS_WINDOWS:
            h = None
            try:
                h = win_open(seed_path, GENERIC_WRITE, CREATE_ALWAYS,
                             FILE_ATTRIBUTE_NORMAL | FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH)
                written = 0
                while written < SEED_BYTES:
                    if _stopped():
                        stopped_flag = True
                        break

                    win_write_exact(h, wbuf, CHUNK_BYTES)
                    written += CHUNK_BYTES
            finally:
                if h is not None:
                    win_close(h)
        else:
            # Non-Windows client fallback
            if stopped_flag:
                yield ("status", "Stopped")
                return

            with open(seed_path, "wb", buffering=4 * 1024 * 1024) as f:
                remaining = SEED_BYTES
                block = os.urandom(CHUNK_BYTES)
                while remaining > 0:
                    n = min(len(block), remaining)
                    f.write(block[:n])
                    remaining -= n
                f.flush()

        # DOWNLOAD
        yield ("phase", "DOWNLOAD")
        yield ("status", f"Downloading from {share}")
        start = time.perf_counter()
        last_ui = start
        total = 0
        window = deque()

        if IS_WINDOWS:
            h = None
            if _stopped():
                yield ("status", "Stopped")
                return

            try:
                h = win_open(seed_path, GENERIC_READ, OPEN_EXISTING,
                             FILE_ATTRIBUTE_NORMAL | FILE_FLAG_NO_BUFFERING | FILE_FLAG_SEQUENTIAL_SCAN)
                while True:
                    now = time.perf_counter()
                    if (now - start) >= DOWNLOAD_SECONDS:
                        break

                    n = win_read_some(h, rbuf, CHUNK_BYTES)
                    if n == 0:
                        win_seek_begin(h)
                        continue

                    total += n

                    if (now - last_ui) >= 0.12:
                        yield ("speed", _window_speed(window, now, total, 1.0))
                        last_ui = now
            finally:
                if h is not None:
                    win_close(h)
        else:
            with open(seed_path, "rb", buffering=0) as f:
                while True:
                    now = time.perf_counter()
                    if (now - start) >= DOWNLOAD_SECONDS:
                        break
                    data = f.read(CHUNK_BYTES)
                    if not data:
                        f.seek(0)
                        continue
                    total += len(data)
                    if (now - last_ui) >= 0.12:
                        yield ("speed", _window_speed(window, now, total, 1.0))
                        last_ui = now

        down_avg = _mbps(total, max(0.001, time.perf_counter() - start))
        yield ("download_done", down_avg)
        yield ("speed", down_avg)

        # UPLOAD
        yield ("phase", "UPLOAD")
        yield ("status", f"Uploading to {share}")
        start = time.perf_counter()
        last_ui = start
        total = 0
        window = deque()

        if IS_WINDOWS:
            h = None
            if _stopped():
                yield ("status", "Stopped")
                return

            try:
                h = win_open(up_path, GENERIC_WRITE, CREATE_ALWAYS,
                             FILE_ATTRIBUTE_NORMAL | FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH)
                while True:
                    now = time.perf_counter()
                    if (now - start) >= UPLOAD_SECONDS:
                        break
                    if total + CHUNK_BYTES > MAX_UPLOAD_BYTES:
                        break

                    win_write_exact(h, wbuf, CHUNK_BYTES)
                    total += CHUNK_BYTES

                    if (now - last_ui) >= 0.12:
                        yield ("speed", _window_speed(window, now, total, 1.0))
                        last_ui = now
            finally:
                if h is not None:
                    win_close(h)
        else:
            block = os.urandom(CHUNK_BYTES)
            with open(up_path, "wb", buffering=4 * 1024 * 1024) as f:
                while True:
                    now = time.perf_counter()
                    if (now - start) >= UPLOAD_SECONDS:
                        break
                    if total + CHUNK_BYTES > MAX_UPLOAD_BYTES:
                        break
                    f.write(block)
                    total += CHUNK_BYTES
                    if (now - last_ui) >= 0.12:
                        yield ("speed", _window_speed(window, now, total, 1.0))
                        last_ui = now
                f.flush()

        up_avg = _mbps(total, max(0.001, time.perf_counter() - start))
        yield ("upload_done", up_avg)
        yield ("speed", up_avg)

        yield ("status", "Done")

    finally:
        _safe_delete(seed_path)
        _safe_delete(up_path)
        yield ("phase", "IDLE")
