import platform
IS_WINDOWS = platform.system().lower().startswith("win")

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value

    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000

    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    FILE_SHARE_DELETE = 0x00000004

    OPEN_EXISTING = 3
    CREATE_ALWAYS = 2

    FILE_ATTRIBUTE_NORMAL = 0x00000080
    FILE_FLAG_NO_BUFFERING = 0x20000000
    FILE_FLAG_WRITE_THROUGH = 0x80000000
    FILE_FLAG_SEQUENTIAL_SCAN = 0x08000000

    FILE_BEGIN = 0

    GetFileAttributesW = kernel32.GetFileAttributesW
    GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    GetFileAttributesW.restype = wintypes.DWORD
    INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF
    FILE_ATTRIBUTE_DIRECTORY = 0x10

    CreateFileW = kernel32.CreateFileW
    CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE
    ]
    CreateFileW.restype = wintypes.HANDLE

    ReadFile = kernel32.ReadFile
    ReadFile.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    ReadFile.restype = wintypes.BOOL

    WriteFile = kernel32.WriteFile
    WriteFile.argtypes = [wintypes.HANDLE, wintypes.LPCVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    WriteFile.restype = wintypes.BOOL

    CloseHandle = kernel32.CloseHandle
    CloseHandle.argtypes = [wintypes.HANDLE]
    CloseHandle.restype = wintypes.BOOL

    SetFilePointerEx = kernel32.SetFilePointerEx
    SetFilePointerEx.argtypes = [wintypes.HANDLE, ctypes.c_longlong, ctypes.POINTER(ctypes.c_longlong), wintypes.DWORD]
    SetFilePointerEx.restype = wintypes.BOOL

def win_is_dir(path: str) -> bool:
    if not IS_WINDOWS:
        import os
        return os.path.isdir(path)

    attr = GetFileAttributesW(path)
    if attr == INVALID_FILE_ATTRIBUTES:
        return False
    return bool(attr & FILE_ATTRIBUTE_DIRECTORY)

class AlignedBuffer:
    def __init__(self, size: int, alignment: int):
        if not IS_WINDOWS:
            self.size = size
            self.ptr = None
            self._ptr_addr = None
            self._raw = None
            self._data = bytearray(size)
            return

        self.size = size
        self.alignment = alignment
        self._raw = ctypes.create_string_buffer(size + alignment)
        addr = ctypes.addressof(self._raw)
        offset = (alignment - (addr % alignment)) % alignment
        self._ptr_addr = addr + offset
        self.ptr = ctypes.c_void_p(self._ptr_addr)

    def fill_random(self):
        if not IS_WINDOWS:
            import os
            self._data[:] = os.urandom(self.size)
            return
        import os
        data = os.urandom(self.size)
        ctypes.memmove(self._ptr_addr, data, self.size)

def win_open(path: str, access: int, creation: int, flags: int):
    if not IS_WINDOWS:
        raise RuntimeError("win_open called on non-Windows")

    handle = CreateFileW(
        path,
        access,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        None,
        creation,
        flags,
        None
    )
    if handle == INVALID_HANDLE_VALUE:
        err = ctypes.get_last_error()
        raise OSError(err, f"CreateFileW failed for {path}")
    return handle

def win_close(handle):
    if IS_WINDOWS and handle and handle != INVALID_HANDLE_VALUE:
        CloseHandle(handle)

def win_seek_begin(handle):
    if not IS_WINDOWS:
        return
    newpos = ctypes.c_longlong(0)
    if not SetFilePointerEx(handle, 0, ctypes.byref(newpos), FILE_BEGIN):
        err = ctypes.get_last_error()
        raise OSError(err, "SetFilePointerEx failed")

def win_write_exact(handle, buf: AlignedBuffer, size: int):
    if not IS_WINDOWS:
        raise RuntimeError("win_write_exact called on non-Windows")

    written = wintypes.DWORD(0)
    if not WriteFile(handle, buf.ptr, size, ctypes.byref(written), None):
        err = ctypes.get_last_error()
        raise OSError(err, "WriteFile failed")
    if written.value != size:
        raise OSError(0, f"WriteFile short write: {written.value}/{size}")

def win_read_some(handle, buf: AlignedBuffer, size: int) -> int:
    if not IS_WINDOWS:
        raise RuntimeError("win_read_some called on non-Windows")

    read = wintypes.DWORD(0)
    ok = ReadFile(handle, buf.ptr, size, ctypes.byref(read), None)
    if not ok:
        err = ctypes.get_last_error()
        raise OSError(err, "ReadFile failed")
    return int(read.value)
