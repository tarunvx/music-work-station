/*
 * Octapad firmware for Arduino Nano (ATmega328P)
 * -------------------------------------------------
 * Reads 8 piezo pads on A0..A7, detects a hit with velocity, and streams
 * one ASCII message per hit over USB serial:
 *
 *     H,<pad>,<velocity>\n
 *
 * where <pad> is 1..8 and <velocity> is 1..127 (MIDI-style).
 *
 * Wiring per pad (protect the analog input!):
 *   piezo(+) --> Ax
 *   piezo(+) --> 1M ohm resistor --> GND   (bleeds charge / sets sensitivity)
 *   piezo(+) --> 5.1V zener --> GND         (clamps spikes, cathode to Ax)
 *   piezo(-) --> GND
 *
 * Note: A6/A7 on the Nano are analog-input only, which is fine here.
 */

const uint8_t PAD_PINS[8] = {A0, A1, A2, A3, A4, A5, A6, A7};

const int THRESHOLD    = 40;    // ADC counts to start a hit (raise if noisy)
const int PEAK_WINDOW  = 4;     // ms to capture the peak of the strike
const unsigned long LOCKOUT_MS = 40;  // ignore re-triggers within this window

const int ADC_MAX = 1023;

unsigned long lastHit[8] = {0};

void setup() {
  Serial.begin(115200);
}

void loop() {
  unsigned long now = millis();

  for (uint8_t i = 0; i < 8; i++) {
    if (now - lastHit[i] < LOCKOUT_MS) {
      continue;  // still in lockout for this pad
    }

    int value = analogRead(PAD_PINS[i]);
    if (value <= THRESHOLD) {
      continue;  // below trigger threshold
    }

    // Capture the peak over a short window to estimate strike force.
    int peak = value;
    unsigned long start = millis();
    while (millis() - start < (unsigned long)PEAK_WINDOW) {
      int r = analogRead(PAD_PINS[i]);
      if (r > peak) {
        peak = r;
      }
    }

    int velocity = map(peak, THRESHOLD, ADC_MAX, 1, 127);
    velocity = constrain(velocity, 1, 127);

    Serial.print('H');
    Serial.print(',');
    Serial.print(i + 1);   // 1-based pad number
    Serial.print(',');
    Serial.println(velocity);

    lastHit[i] = millis();
  }
}
