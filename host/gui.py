#!/usr/bin/env python3
"""Minimal desktop front-end over the same host library as prog.py.
Offline actions (profiles, simulations, US70 report) work without hardware.
Serial actions use the selected port. Destructive serial workflows stay in
the CLI/library where confirm tokens are explicit."""
import json, os, sys, tkinter as tk
from tkinter import ttk, scrolledtext
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prog as cli
from repair import profiles, us70

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ESP32 Repair Programmer")
        self.geometry("900x600")
        bar = ttk.Frame(self); bar.pack(fill="x", padx=8, pady=8)
        ttk.Label(bar, text="Serial port:").pack(side="left")
        self.port = ttk.Entry(bar, width=14); self.port.pack(side="left", padx=4)
        for label, fn in [
            ("Profiles", self.show_profiles),
            ("Simulate SPI NOR", lambda: self.show(cli.simulate("spi-nor", None))),
            ("Simulate ITE", lambda: self.show(cli.simulate("ite", None))),
            ("Simulate serprog", lambda: self.show(cli.simulate("serprog", None))),
            ("US70 report (no endpoint)", self.show_us70),
            ("Status (serial)", self.show_status),
        ]:
            ttk.Button(bar, text=label, command=fn).pack(side="left", padx=2)
        self.out = scrolledtext.ScrolledText(self, font=("Consolas", 10))
        self.out.pack(fill="both", expand=True, padx=8, pady=8)
        self.show({"note": "Qualification levels: simulated / profile / named / "
                           "physical. See docs/COMPATIBILITY.md."})
    def show(self, obj):
        self.out.delete("1.0", "end")
        self.out.insert("end", json.dumps(obj, indent=2, default=str))
    def show_profiles(self):
        self.show(profiles.all_profiles())
    def show_us70(self):
        linux = us70.parse_linux_snapshot("PCI bridge: Root Port")
        self.show(us70.build_report(linux=linux).to_dict())
    def show_status(self):
        from repair.backends import SerialBackend
        backend = SerialBackend(self.port.get())
        try:
            data, payload = backend.command("status")
            self.show({"data": data, "hex": payload.hex()})
        except Exception as exc:
            self.show({"error": str(exc)})
        finally:
            backend.ser.close()

if __name__ == "__main__":
    App().mainloop()
