"""Odi goz: kameradan gordugunu robota bildirir.

Logi kamerayi okur ve robota su olaylari yollar (ne yapilacagina robot karar verir):
  /wave          el sallama (acik avuc 1.5 sn icinde 3+ kez saga-sola)
  /see/present   masaya biri geldi
  /see/away      masada kimse yok (AWAY_SEC boyunca insan gorulmedi)
  /see/phone     elde telefon goruldu

Modeller (~/.odi/models, run.py indirir): hand_landmarker.task (el),
efficientdet_lite0.tflite (insan + telefon)

Calistirma: genelde run.py baslatir. Elle:
    python gor.py
Secenekler:
    --robot 192.168.1.50   robotun adresi (bos: agda aranir)
    --kamera 0             kamera sirasi (yanlis kamera acilirsa 1, 2 dene; ODI_KAMERA)
    --goster               kamera goruntusunu pencerede goster (ayar icin)
"""
import argparse
import os
import queue
import sys
import threading
import time
from collections import deque

import cv2
import mediapipe as mp
import requests
from mediapipe.tasks.python import BaseOptions, vision

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import odi_common  # noqa: E402

MODELS = os.environ.get("ODI_MODELS") or os.path.join(odi_common.HOME, "models")
HAND_MODEL = os.path.join(MODELS, "hand_landmarker.task")
OBJ_MODEL = os.path.join(MODELS, "efficientdet_lite0.tflite")

# Ayarlar ~/.odi/config.json "goz" bolumunden (varsayilanlar odi_common.DEFAULTS)
CFG = odi_common.settings("goz")
WINDOW = float(CFG["el_pencere_sn"])      # sn: bu sure icindeki hareketlere bakilir
MIN_SWINGS = int(CFG["el_salinim"])       # en az kac yon degisimi
MIN_AMPLITUDE = 0.04  # bir salinimin genisligi (goruntu genisliginin orani)
WAVE_COOLDOWN = 10
# masada olma
PERSON_SCORE = 0.5
AWAY_SEC = float(CFG["uzaklasma_sn"])     # bu kadar sn kimse gorulmezse "gitti"
BACK_SEC = float(CFG["gelme_sn"])         # bu kadar sn ust uste gorulurse "geldi"
# telefon
PHONE_SCORE = 0.35
PHONE_HITS = int(CFG["telefon_tekrar"])   # son 2 sn icinde kac kez gorulmeli
PHONE_COOLDOWN = float(CFG["telefon_bekleme_sn"])
OBJ_EVERY = max(1, int(CFG["nesne_her_kac_karede"]))


def open_palm(lm):
    """Isaret, orta, yuzuk, serce: parmak ucu orta ekleminden yukaridaysa acik."""
    up = sum(1 for tip, pip in ((8, 6), (12, 10), (16, 14), (20, 18)) if lm[tip].y < lm[pip].y)
    return up >= 3


def count_swings(xs):
    """x dizisinde, yeterince genis olan yon degisimlerini say."""
    swings, direction, anchor = 0, 0, xs[0]
    for x in xs[1:]:
        d = x - anchor
        if direction >= 0 and d < -MIN_AMPLITUDE:
            swings += direction == 1
            direction, anchor = -1, x
        elif direction <= 0 and d > MIN_AMPLITUDE:
            swings += direction == -1
            direction, anchor = 1, x
        elif (direction == 1 and x > anchor) or (direction == -1 and x < anchor):
            anchor = x  # ayni yonde devam: uc noktayi guncelle
    return swings


def in_hand(box, hands, w, h):
    """Telefon kutusu bir elin (biraz genisletilmis) cevresiyle kesisiyor mu?"""
    bx0, by0 = box.origin_x / w, box.origin_y / h
    bx1, by1 = bx0 + box.width / w, by0 + box.height / h
    for lm in hands:
        xs, ys = [p.x for p in lm], [p.y for p in lm]
        hx0, hx1, hy0, hy1 = min(xs), max(xs), min(ys), max(ys)
        mx, my = (hx1 - hx0) * 0.5, (hy1 - hy0) * 0.5
        if bx0 < hx1 + mx and bx1 > hx0 - mx and by0 < hy1 + my and by1 > hy0 - my:
            return True
    return False


class Robot:
    """Robota olay yollar. Arka planda sirayla gider; kamera dongusu cevap beklerken durmaz."""
    def __init__(self, host):
        self.base = f"http://{host}:7000"
        self.q = queue.Queue()
        self.session = requests.Session()  # baglanti acik kalir, her olayda yeniden kurulmaz
        threading.Thread(target=self._worker, daemon=True).start()

    def send(self, path, label):
        print(time.strftime("%H:%M:%S"), label)
        self.q.put((path, time.time()))

    def _worker(self):
        while True:
            path, at = self.q.get()
            try:
                r = self.session.get(self.base + path, timeout=5).json()
                print(f"  -> robot ({time.time() - at:.2f} sn):", r.get("text") or r.get("reason") or r)
            except Exception as e:
                print("  -> robota ulasilamadi:", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--robot", default=None, help="bos birakilirsa agda aranir")
    ap.add_argument("--kamera", type=int, default=int(os.environ.get("ODI_KAMERA", CFG["kamera"])))
    ap.add_argument("--goster", action="store_true")
    args = ap.parse_args()
    odi_common.watchdog("goz")
    host = args.robot or odi_common.find_robot()
    if not host:
        raise SystemExit("Odi agda bulunamadi. --robot <ip> ile adres ver.")
    print(f"Odi: {host}")
    robot = Robot(host)

    cap = cv2.VideoCapture(args.kamera, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    if not cap.isOpened():
        raise SystemExit(f"Kamera {args.kamera} acilamadi. --kamera 1 dene.")

    hands = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=HAND_MODEL),
        running_mode=vision.RunningMode.VIDEO, num_hands=2,
        min_hand_detection_confidence=0.6, min_tracking_confidence=0.5))
    objects = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(
        base_options=BaseOptions(model_asset_path=OBJ_MODEL),
        running_mode=vision.RunningMode.VIDEO, score_threshold=0.25, max_results=5,
        category_allowlist=["person", "cell phone"]))

    track = deque()          # (zaman, bilek x)
    phone_seen = deque()     # telefon gorulme zamanlari
    last_wave = last_phone = 0.0
    present = True           # acilista masada sayilir
    seen_at = time.time()    # en son insan gorulen an
    seen_since = None        # ust uste gorulmeye ne zaman basladi
    frame_no = 0
    t0 = time.time()
    print("Kameraya bakiyorum... (cikmak icin Ctrl+C)")
    while True:
        ok, frame = cap.read()
        if not ok:
            time.sleep(0.1)
            continue
        now = time.time()
        frame_no += 1
        ts = int((now - t0) * 1000)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

        # --- el (her kare) ---
        res = hands.detect_for_video(image, ts)
        all_hands = res.hand_landmarks or []
        hand = all_hands[0] if all_hands else None
        if hand and open_palm(hand):
            track.append((now, hand[0].x))
        while track and now - track[0][0] > WINDOW:
            track.popleft()
        if len(track) >= 6 and now - last_wave > WAVE_COOLDOWN and count_swings([x for _, x in track]) >= MIN_SWINGS:
            last_wave = now
            track.clear()
            robot.send("/wave", "El sallama gordum!")

        # --- insan + telefon (iki karede bir, islemciyi yormasin) ---
        person = bool(hand)
        if frame_no % OBJ_EVERY == 0:
            dets = objects.detect_for_video(image, ts).detections
            for d in dets:
                c = d.categories[0]
                if c.category_name == "person" and c.score >= PERSON_SCORE:
                    person = True
                elif (c.category_name == "cell phone" and c.score >= PHONE_SCORE
                      and in_hand(d.bounding_box, all_hands, frame.shape[1], frame.shape[0])):
                    phone_seen.append(now)  # masada duran telefon sayilmaz, elde olmali
                    if args.goster:
                        b = d.bounding_box
                        cv2.rectangle(frame, (b.origin_x, b.origin_y),
                                      (b.origin_x + b.width, b.origin_y + b.height), (0, 0, 255), 2)
        else:
            person = person or (now - seen_at < 0.2)  # aradaki karede son durumu koru

        while phone_seen and now - phone_seen[0] > 2:
            phone_seen.popleft()
        if len(phone_seen) >= PHONE_HITS and now - last_phone > PHONE_COOLDOWN:
            last_phone = now
            phone_seen.clear()
            robot.send("/see/phone", "Telefon gordum!")

        # --- masada mi? ---
        if person:
            seen_at = now
            seen_since = seen_since or now
            if not present and now - seen_since >= BACK_SEC:
                present = True
                robot.send("/see/present", "Masaya biri geldi.")
        else:
            seen_since = None
            if present and now - seen_at > AWAY_SEC:
                present = False
                robot.send("/see/away", "Masada kimse yok.")

        if args.goster:
            if hand:
                for p in hand:
                    cv2.circle(frame, (int(p.x * frame.shape[1]), int(p.y * frame.shape[0])), 3, (0, 255, 255), -1)
            cv2.putText(frame, "masada" if present else "yok", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                        (0, 255, 0) if present else (0, 0, 255), 2)
            cv2.imshow("Odi goz", frame)
            if cv2.waitKey(1) & 0xFF == 27:
                break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nGorusuruz!")
