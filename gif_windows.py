"""Native Windows integration for Tk top-level windows."""
import ctypes
import sys
from ctypes import wintypes


def reset_dll_search_path():
    """Keep bundled DLLs out of the search path inherited by external programs."""
    set_directory = ctypes.WinDLL('kernel32', use_last_error=True).SetDllDirectoryW
    set_directory.argtypes = wintypes.LPCWSTR,
    set_directory.restype = wintypes.BOOL
    set_directory(None)


def top_window(tk_id):
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.GetAncestor.argtypes = wintypes.HWND, wintypes.UINT
    user.GetAncestor.restype = wintypes.HWND
    return user.GetAncestor(tk_id, 2) or tk_id


def set_titlebar_theme(tk_id, dark):
    build = sys.getwindowsversion().build
    if build < 17763:
        return
    dwm = ctypes.WinDLL('dwmapi', use_last_error=True)
    set_attribute = dwm.DwmSetWindowAttribute
    set_attribute.argtypes = wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD
    set_attribute.restype = ctypes.c_long
    window = top_window(tk_id)
    setting = wintypes.BOOL(dark)
    immersive_dark_mode = 20 if build >= 18985 else 19
    if set_attribute(window, immersive_dark_mode, ctypes.byref(setting), ctypes.sizeof(setting)) != 0:
        return
    if build >= 22000:
        return

    # Windows 10 caches caption colors until the non-client activation state changes.
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.GetForegroundWindow.restype = wintypes.HWND
    send_message = user.SendMessageW
    send_message.argtypes = wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    send_message.restype = wintypes.LPARAM
    active = user.GetForegroundWindow() == window
    wm_ncactivate = 0x0086
    send_message(window, wm_ncactivate, not active, 0)
    send_message(window, wm_ncactivate, active, 0)


class FileDrop:
    def __init__(self, tk_id, events):
        shell = ctypes.WinDLL('shell32', use_last_error=True)
        controls = ctypes.WinDLL('comctl32', use_last_error=True)
        pointer = ctypes.c_size_t
        signed_pointer = ctypes.c_ssize_t
        callback_type = ctypes.WINFUNCTYPE(
            signed_pointer, wintypes.HWND, wintypes.UINT, pointer, signed_pointer, pointer, pointer
        )
        shell.DragAcceptFiles.argtypes = wintypes.HWND, wintypes.BOOL
        shell.DragAcceptFiles.restype = None
        shell.DragFinish.argtypes = wintypes.HANDLE,
        shell.DragFinish.restype = None
        shell.DragQueryFileW.argtypes = wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT
        shell.DragQueryFileW.restype = wintypes.UINT
        controls.SetWindowSubclass.argtypes = wintypes.HWND, callback_type, pointer, pointer
        controls.SetWindowSubclass.restype = wintypes.BOOL
        controls.RemoveWindowSubclass.argtypes = wintypes.HWND, callback_type, pointer
        controls.RemoveWindowSubclass.restype = wintypes.BOOL
        controls.DefSubclassProc.argtypes = wintypes.HWND, wintypes.UINT, pointer, signed_pointer
        controls.DefSubclassProc.restype = signed_pointer

        def handle(window, message, wparam, lparam, subclass_id, _):
            if message == 0x0233:  # WM_DROPFILES
                try:
                    paths = []
                    for index in range(shell.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)):
                        size = shell.DragQueryFileW(wparam, index, None, 0) + 1
                        name = ctypes.create_unicode_buffer(size)
                        shell.DragQueryFileW(wparam, index, name, size)
                        paths.append(name.value)
                    events.put(('drop', (paths,)))
                finally:
                    shell.DragFinish(wparam)
                return 0
            if message == 0x0082:  # WM_NCDESTROY
                controls.RemoveWindowSubclass(window, self.callback, subclass_id)
            return controls.DefSubclassProc(window, message, wparam, lparam)

        self.callback = callback_type(handle)
        window = top_window(tk_id)
        if not controls.SetWindowSubclass(window, self.callback, 1, 0):
            raise OSError('Nie udało się włączyć przeciągania z Eksploratora.')
        shell.DragAcceptFiles(window, True)
