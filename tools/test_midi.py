"""Manual smoke test for MIDI output. Run: python tools/test_midi.py"""

import time

from octapad.midi import MidiOutput, list_output_ports

print("ports before:", list_output_ports())
out = MidiOutput()  # virtual port "Octapad"
print("opened:", out.description)
for pad in range(8):
    out.play(pad, velocity=100)
    print("sent pad", pad, "-> note", out.notes[pad])
    time.sleep(0.05)
time.sleep(0.2)
out.close()
print("closed OK")
