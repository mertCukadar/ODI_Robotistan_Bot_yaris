// Odi'nin sesi: D6'daki pasif buzzer. Notalar arka planda calar (loop'u bekletmez).
// Ses komutu: sound("on"/"off") sesi acar/kapatir, sound("<ad>") o sesi calar.
#pragma once

#define BUZZER_PIN 6

struct Note { uint16_t f; uint16_t ms; };  // f=0 sessizlik; ms=0 melodinin sonu

// Notalar 2 kHz'in altinda tutuldu (pasif buzzer ve zamanlayici icin rahat)
const Note SND_BOOT[]   = {{523,90},{659,90},{784,90},{1047,180},{0,0}};
const Note SND_DONE[]   = {{784,110},{988,110},{1175,110},{1568,260},{0,0}};
const Note SND_LONG[]   = {{784,100},{988,100},{1175,100},{1568,150},{0,60},{1175,100},{1568,320},{0,0}};
const Note SND_GOAL[]   = {{1047,100},{0,40},{1047,100},{0,40},{1047,100},{1319,140},{1568,140},{2093,300},{0,0}};
const Note SND_BREAKEND[] = {{880,120},{0,60},{880,120},{0,60},{1175,220},{0,0}};
const Note SND_START[]  = {{659,70},{988,120},{0,0}};
const Note SND_PAUSE[]  = {{988,70},{659,120},{0,0}};
const Note SND_ANGRY[]  = {{311,160},{0,40},{262,160},{0,40},{208,380},{0,0}};
const Note SND_HAPPY[]  = {{1047,70},{1319,70},{1568,120},{0,0}};
const Note SND_SURPRISE[] = {{600,50},{900,50},{1400,110},{0,0}};
const Note SND_SAD[]    = {{784,180},{698,180},{587,320},{0,0}};
const Note SND_SLEEP[]  = {{784,160},{659,160},{523,160},{392,360},{0,0}};
const Note SND_RELAX[]  = {{659,140},{784,220},{0,0}};
const Note SND_ALERT[]  = {{1397,110},{0,90},{1397,110},{0,90},{1397,110},{0,0}};
const Note SND_TAP[]    = {{1760,25},{0,0}};

bool soundOn = true;
const Note *sndCur = nullptr;
int sndIdx = 0;
unsigned long sndNoteEnd = 0;

// gece 23-06 arasi yalnizca onemli sesler (pomodoro bitti, hedef, pes etme) calar
bool soundNight() { return clockH >= 23 || (clockH >= 0 && clockH < 6); }

void sndStartNote() {
  const Note &n = sndCur[sndIdx];
  if (n.f) tone(BUZZER_PIN, n.f); else noTone(BUZZER_PIN);
  sndNoteEnd = millis() + n.ms;
}

void playSound(const Note *m, bool important = false) {
  if (!soundOn || !m) return;
  if (!important && soundNight()) return;
  sndCur = m;
  sndIdx = 0;
  sndStartNote();
}

void soundTick() {
  if (!sndCur || millis() < sndNoteEnd) return;
  sndIdx++;
  if (sndCur[sndIdx].ms == 0) {  // melodi bitti
    noTone(BUZZER_PIN);
    sndCur = nullptr;
    return;
  }
  sndStartNote();
}

// her duygu aninin kendi kisa sesi var (karsilama, telefon, "Neredesin?" ...)
const Note *exprSound(int e) {
  switch (e) {
    case E_HAPPY: return SND_HAPPY;
    case E_ANGRY: return SND_ANGRY;
    case E_SURPRISE: return SND_SURPRISE;
    case E_SAD: return SND_SAD;
    case E_SLEEPY: return SND_SLEEP;
    case E_RELAX: return SND_RELAX;
    default: return nullptr;  // notr ve odak sessiz
  }
}

const Note *soundByName(String n) {
  n.toLowerCase();
  if (n == "boot" || n == "merhaba") return SND_BOOT;
  if (n == "done") return SND_DONE;
  if (n == "long") return SND_LONG;
  if (n == "goal") return SND_GOAL;
  if (n == "break_end") return SND_BREAKEND;
  if (n == "start") return SND_START;
  if (n == "pause") return SND_PAUSE;
  if (n == "alert") return SND_ALERT;
  if (n == "tap") return SND_TAP;
  for (int i = 0; i < E_COUNT; i++) if (n == EXPR_NAMES[i]) return exprSound(i);
  return nullptr;
}

void soundCmd(String name) {
  name.toLowerCase();
  if (name == "off") { soundOn = false; sndCur = nullptr; noTone(BUZZER_PIN); return; }
  if (name == "on") { soundOn = true; playSound(SND_HAPPY, true); return; }
  playSound(soundByName(name), true);  // Claude ya da panel istediyse gece de calar
}
