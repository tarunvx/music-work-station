"""Banks: a one-to-one map of pads -> sequence files, saved as JSON.

A bank lets you load a set of sequences at startup and trigger them from the
pads in Launch mode. The "active" bank name is persisted so the app reloads the
same set next time; it can be overridden from the command line.

Bank file (banks/Bank-A.json)::

    {"name": "Bank-A", "pads": {"1": "seq_001.json", "2": null, ...}}

Edit a bank by changing the sequence filenames by hand.
"""

import json
import os

from . import config


class Bank:
    def __init__(self, name=config.DEFAULT_BANK):
        self.name = name
        # pad index (0-based) -> sequence filename or None
        self.pads = {i: None for i in range(config.NUM_PADS)}

    def to_dict(self):
        return {
            "name": self.name,
            "pads": {str(i + 1): self.pads[i] for i in range(config.NUM_PADS)},
        }

    @classmethod
    def from_dict(cls, data):
        bank = cls(name=data.get("name", config.DEFAULT_BANK))
        for key, filename in data.get("pads", {}).items():
            pad = int(key) - 1
            if 0 <= pad < config.NUM_PADS:
                bank.pads[pad] = filename
        return bank


class BankStore:
    """Loads and saves banks and tracks which one is active."""

    def __init__(self, directory=config.BANKS_DIR):
        self.directory = directory
        os.makedirs(self.directory, exist_ok=True)
        self._active_file = os.path.join(self.directory, "_active.txt")

    def _path(self, name):
        return os.path.join(self.directory, f"{name}.json")

    def load(self, name):
        """Load a bank by name, returning an empty bank if the file is missing."""
        path = self._path(name)
        if not os.path.exists(path):
            return Bank(name=name)
        with open(path) as fh:
            return Bank.from_dict(json.load(fh))

    def save(self, bank):
        with open(self._path(bank.name), "w") as fh:
            json.dump(bank.to_dict(), fh, indent=2)

    def get_active_name(self):
        if os.path.exists(self._active_file):
            with open(self._active_file) as fh:
                name = fh.read().strip()
                if name:
                    return name
        return config.DEFAULT_BANK

    def set_active_name(self, name):
        with open(self._active_file, "w") as fh:
            fh.write(name)
