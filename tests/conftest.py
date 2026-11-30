import tkinter as tk

_real_init = tk.Tk.__init__


def _init_with_retry(self, *args, **kwargs):
    # Windows CI only: Tcl/Tk sometimes fails to read its own init.tcl or tk.tcl ("Can't find a
    # usable ...", a transient file lock on the hosted runner). Up to 3 tries; any other TclError fails.
    for attempt in range(3):
        try:
            return _real_init(self, *args, **kwargs)
        except tk.TclError as exc:
            if attempt == 2 or not any(f in str(exc) for f in ("init.tcl", "tk.tcl")):
                raise


tk.Tk.__init__ = _init_with_retry
