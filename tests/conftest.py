import tkinter as tk

_real_init = tk.Tk.__init__


def _init_with_retry(self, *args, **kwargs):
    # Windows CI only: Tcl sometimes fails to read its own init.tcl ("couldn't read file ...: No error"),
    # a transient file lock on the hosted runner. One retry; any other TclError still fails the test.
    try:
        _real_init(self, *args, **kwargs)
    except tk.TclError as exc:
        if "init.tcl" not in str(exc):
            raise
        _real_init(self, *args, **kwargs)


tk.Tk.__init__ = _init_with_retry
