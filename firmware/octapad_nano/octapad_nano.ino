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
 * It also reads 7 optional control push-buttons (wired to GND, using the
 * internal pull-ups) and sends:
 *
 *     C,<code>\n
 *
 * where <code> is one of R E P L B D M + - < > (record, stop/end, play, loop,
 * bank/assign, delete, mode, tempo up, tempo down, prev kit, next kit).
 * These mirror the keyboard controls in software.
 *
 * Wiring per pad (protect the analog input!):
 *   piezo(+) --> Ax
 *   piezo(+) --> 1M ohm resistor --> GND   (bleeds charge / sets sensitivity)
 *   piezo(+) --> 5.1V zener --> GND         (clamps spikes, cathode to Ax)
 *   piezo(-) --> GND
 *
 * Wiring per control button:
 *   button --> Dn and GND (no resistor needed; INPUT_PULLUP is used)
 *
 * Note: A6/A7 on the Nano are analog-input only, which is fine here.
 */

const uint8_t PAD_PINS[8] = {A0, A1, A2, A3, A4, A5, A6, A7};

const int THRESHOLD    = 40;    // ADC counts to start a hit (raise if noisy)
const int PEAK_WINDOW  = 4;     // ms to capture the peak of the strike
const unsigned long LOCKOUT_MS = 40;  // ignore re-triggers within this window

const int ADC_MAX = 1023;

unsigned long lastHit[8] = {0};

// --- Control buttons (optional) ------------------------------------------
// Comment out this block if you are not wiring physical control buttons.
const uint8_t  BTN_PINS[11]  = {2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12};
const char     BTN_CODES[11] = {'R', 'E', 'P', 'L', 'B', 'D', 'M', '+', '-', '<', '>'};
const unsigned long BTN_DEBOUNCE_MS = 150;

bool          btnPrev[11] = {false};
unsigned long btnLast[11] = {0};

void setup() {
  Serial.begin(115200);
  for (uint8_t i = 0; i < 11; i++) {
    pinMode(BTN_PINS[i], INPUT_PULLUP);
  }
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

  // Poll control buttons: send C,<code> on a debounced press (HIGH -> LOW).
  for (uint8_t i = 0; i < 11; i++) {
    bool pressed = (digitalRead(BTN_PINS[i]) == LOW);
    if (pressed && !btnPrev[i] && (now - btnLast[i] > BTN_DEBOUNCE_MS)) {
      Serial.print('C');
      Serial.print(',');
      Serial.println(BTN_CODES[i]);
      btnLast[i] = now;
    }
    btnPrev[i] = pressed;  // fire once per press
  }
}
