#include <Arduino.h>

// Match the silkscreen numbers on the AMB82-MINI.
constexpr int TRIG_PIN = 2;  // PF7
constexpr int ECHO_PIN = 1;  // PF6, from the 5 V to 3.3 V divider
constexpr unsigned long ECHO_TIMEOUT_US = 30000;
constexpr unsigned long SAMPLE_MS = 80;
constexpr unsigned long DISPLAY_MS = 240;
constexpr unsigned long ROUND_MS = 3000;
constexpr unsigned long HOLD_MS = 500;
constexpr unsigned long BREAK_MS = 1000;
constexpr unsigned int TOTAL_ROUNDS = 5;
constexpr unsigned int CLEAR_SAMPLES = 3;
constexpr float MIN_DISTANCE_CM = 2.0f;
constexpr float MAX_DISTANCE_CM = 400.0f;
constexpr float CLEAR_CM = 48.0f;

enum Zone { NO_ZONE, NEAR_ZONE, MID_ZONE, FAR_ZONE };
enum State { IDLE, MONITOR, WAIT_CLEAR, PLAYING };

constexpr float LOWER_CM[] = {0.0f, 8.0f, 20.0f, 34.0f};
constexpr float UPPER_CM[] = {0.0f, 16.0f, 28.0f, 44.0f};
const char* const ZONE_NAMES[] = {"--", "NEAR", "MID", "FAR"};

State state = IDLE;
Zone target = NO_ZONE;
Zone candidate = NO_ZONE;
bool requireHold = true;
unsigned int clearCount = 0;
unsigned int roundNumber = 0;
unsigned int score = 0;
unsigned long scoreTimeMs = 0;
unsigned long stateSinceMs = 0;
unsigned long candidateSinceMs = 0;
unsigned long lastSampleMs = 0;
unsigned long lastDisplayMs = 0;

float samples[3] = {};
unsigned int sampleCount = 0;
unsigned int sampleIndex = 0;

float measureDistanceCm() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  const unsigned long duration = pulseIn(ECHO_PIN, HIGH, ECHO_TIMEOUT_US);
  return duration == 0 ? -1.0f : duration * 0.0343f / 2.0f;
}

float filterDistance(float raw) {
  // Drop stale samples when the echo is lost or outside the module's range.
  if (raw < MIN_DISTANCE_CM || raw > MAX_DISTANCE_CM) {
    sampleCount = 0;
    sampleIndex = 0;
    return -1.0f;
  }
  samples[sampleIndex] = raw;
  sampleIndex = (sampleIndex + 1) % 3;
  if (sampleCount < 3) {
    ++sampleCount;
  }
  if (sampleCount < 3) {
    return -1.0f;
  }

  float a = samples[0];
  float b = samples[1];
  float c = samples[2];
  if (a > b) {
    const float saved = a;
    a = b;
    b = saved;
  }
  if (b > c) {
    b = c;
  }
  return a > b ? a : b;
}

Zone zoneFor(float distance) {
  for (int zone = NEAR_ZONE; zone <= FAR_ZONE; ++zone) {
    if (distance >= LOWER_CM[zone] && distance < UPPER_CM[zone]) {
      return static_cast<Zone>(zone);
    }
  }
  return NO_ZONE;
}

void printDistance(float distance) {
  if (distance < 0.0f) {
    Serial.print("--");
  } else {
    Serial.print(distance, 1);
  }
}

void printHelp() {
  Serial.println("s: start 5 rounds | m: distance monitor | q: stop | h: help");
  Serial.println("t: toggle hold rule (only outside a game)");
  Serial.println("NEAR [8,16) cm | MID [20,28) cm | FAR [34,44) cm");
}

void waitForClear(unsigned long now) {
  state = WAIT_CLEAR;
  stateSinceMs = now;
  clearCount = 0;
  candidate = NO_ZONE;
  Serial.println("Clear the sensing area for the next round (>=48 cm or no echo).");
}

void startRound(unsigned long now) {
  ++roundNumber;
  target = static_cast<Zone>(random(NEAR_ZONE, FAR_ZONE + 1));
  state = PLAYING;
  stateSinceMs = now;
  Serial.print("Round ");
  Serial.print(roundNumber);
  Serial.print("/");
  Serial.print(TOTAL_ROUNDS);
  Serial.print(" | Target: ");
  Serial.print(ZONE_NAMES[target]);
  Serial.print(" [");
  Serial.print(LOWER_CM[target], 0);
  Serial.print(", ");
  Serial.print(UPPER_CM[target], 0);
  Serial.println(") cm | 3 s");
}

void finishRound(const char* result, Zone answer, unsigned long now) {
  const unsigned long elapsed = now - stateSinceMs;
  if (answer == target) {
    ++score;
    scoreTimeMs += elapsed;
  }
  Serial.print(result);
  Serial.print(" | answer=");
  Serial.print(ZONE_NAMES[answer]);
  Serial.print(" | confirmation_ms=");
  if (answer == NO_ZONE) {
    Serial.print("--");
  } else {
    Serial.print(elapsed);
  }
  Serial.print(" | score=");
  Serial.println(score);

  if (roundNumber < TOTAL_ROUNDS) {
    waitForClear(now);
    return;
  }
  state = IDLE;
  Serial.print("Final score: ");
  Serial.print(score);
  Serial.print("/");
  Serial.print(TOTAL_ROUNDS);
  Serial.print(" | mean correct confirmation_ms=");
  if (score > 0) {
    Serial.println(scoreTimeMs / score);
  } else {
    Serial.println("--");
  }
  Serial.println("Send s to play again.");
}

void readCommands() {
  while (Serial.available() > 0) {
    const int command = Serial.read();
    switch (command) {
      case 's':
      case 'S':
        if (state == WAIT_CLEAR || state == PLAYING) {
          Serial.println("Game running. Send q before starting again.");
          break;
        }
        randomSeed(micros());
        roundNumber = 0;
        score = 0;
        scoreTimeMs = 0;
        Serial.println(requireHold ? "Mode: 500 ms hold" : "Mode: no hold");
        waitForClear(millis());
        break;
      case 'm':
      case 'M':
        state = MONITOR;
        Serial.println("Distance monitor | send s to play or q to stop.");
        break;
      case 'q':
      case 'Q':
        state = IDLE;
        Serial.println("Stopped. Send h for commands.");
        break;
      case 'h':
      case 'H':
        printHelp();
        break;
      case 't':
      case 'T':
        if (state == WAIT_CLEAR || state == PLAYING) {
          Serial.println("Finish the game or send q before switching modes.");
          break;
        }
        requireHold = !requireHold;
        Serial.println(requireHold ? "Mode: 500 ms hold" : "Mode: no hold");
        break;
    }
  }
}

void updateGame(float raw, Zone measuredZone, unsigned long now) {
  if (state == WAIT_CLEAR) {
    // A short or ambiguous close-range reading cannot arm the round.
    const bool clear = raw < 0.0f || raw >= CLEAR_CM;
    clearCount = clear ? clearCount + (clearCount < CLEAR_SAMPLES) : 0;
    if (clearCount == CLEAR_SAMPLES && now - stateSinceMs >= BREAK_MS) {
      startRound(now);
    }
    return;
  }
  if (state != PLAYING) {
    return;
  }
  if (now - stateSinceMs >= ROUND_MS) {
    finishRound("TIMEOUT", NO_ZONE, now);
    return;
  }

  // Require the newest echo and median to agree before counting a hold.
  const Zone current = measuredZone == zoneFor(raw) ? measuredZone : NO_ZONE;
  if (current != candidate) {
    candidate = current;
    candidateSinceMs = now;
  }
  if (candidate != NO_ZONE && now - candidateSinceMs >= (requireHold ? HOLD_MS : 0)) {
    finishRound(candidate == target ? "HIT" : "WRONG", candidate, now);
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  digitalWrite(TRIG_PIN, LOW);
  Serial.println("Ultrasonic Gesture Reaction Game");
  printHelp();
}

void loop() {
  readCommands();
  const unsigned long sampleStart = millis();
  if (sampleStart - lastSampleMs < SAMPLE_MS) {
    delay(1);
    return;
  }
  lastSampleMs = sampleStart;
  const float raw = measureDistanceCm();
  const float filtered = filterDistance(raw);
  const Zone measuredZone = zoneFor(filtered);
  const unsigned long now = millis();
  updateGame(raw, measuredZone, now);

  if ((state == MONITOR || state == PLAYING || state == WAIT_CLEAR)
      && now - lastDisplayMs >= DISPLAY_MS) {
    lastDisplayMs = now;
    Serial.print("raw_cm=");
    printDistance(raw);
    Serial.print(" | median_cm=");
    printDistance(filtered);
    Serial.print(" | zone=");
    Serial.println(ZONE_NAMES[measuredZone]);
  }
}
