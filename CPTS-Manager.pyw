"""Windows double-click entry point. Never installs dependencies or accesses the network."""
import sys
from pathlib import Path
from tkinter import Tk, messagebox

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
window = Tk()
window.withdraw()
try:
    from cpts_manager import Manager
    manager = Manager(window)
except Exception as exc:
    messagebox.showerror("CPTS Manager", f"{exc}\n\n请检查 trust 目录及 Python 依赖。详见 docs/CPTS.md。")
    window.destroy()
else:
    window.deiconify()
    window.mainloop()
