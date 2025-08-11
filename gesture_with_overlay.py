import cv2
import mediapipe as mp
import pyautogui
import time
import numpy as np
from collections import deque
import threading
import tkinter as tk
import ctypes

# === Overlay Window Class ===
class Overlay(tk.Tk):
    def __init__(self):
        super().__init__()
        self.overrideredirect(True)  # Remove title bar
        self.attributes("-topmost", True)  # Always on top
        self.attributes("-transparentcolor", "white")  # White is transparent
        self.config(bg='white')

        # Fullscreen overlay
        self.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")

        self.canvas = tk.Canvas(self, width=self.winfo_screenwidth(), height=self.winfo_screenheight(),
                                bg='white', highlightthickness=0)
        self.canvas.pack()

        self.radius = 15
        # Draw red dot initially at (0,0)
        self.red_dot = self.canvas.create_oval(0, 0, self.radius*2, self.radius*2, fill="red", outline="red")

        # Make click-through after window is created
        self.after(10, self.make_clickthrough)

    def make_clickthrough(self):
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        # WS_EX_LAYERED=0x80000, WS_EX_TRANSPARENT=0x20
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex_style | 0x80000 | 0x20)

    def move_dot(self, x, y):
        r = self.radius
        self.canvas.coords(self.red_dot, x - r, y - r, x + r, y + r)
        self.update_idletasks()  # Refresh the canvas quickly

# === Your existing gesture detection code, wrapped in a function ===
def hand_gesture_loop(overlay):
    mp_hands = mp.solutions.hands
    hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7, min_tracking_confidence=0.7)
    mp_draw = mp.solutions.drawing_utils

    fingertip_ids = [4, 8, 12, 16, 20]

    gesture_history = deque(maxlen=7)
    current_mode = "None"
    last_mode_change_time = time.time()
    mode_lock_time = 0.3

    draw_points = []
    screen_w, screen_h = pyautogui.size()

    wave_history = deque(maxlen=15)
    wave_cooldown = 1.5
    last_wave_time = 0

    cap = cv2.VideoCapture(0)

    def detect_wave(wave_history):
        if len(wave_history) < 15:
            return None
        xs = list(wave_history)
        left = xs[0]
        right = xs[-1]
        if right - left > 80:
            return "next"
        elif left - right > 80:
            return "prev"
        return None

    nonlocal_current_mode = [current_mode]  # workaround for modifying in nested scope

    while cap.isOpened():
        success, img = cap.read()
        if not success:
            break

        img = cv2.flip(img, 1)
        h, w, _ = img.shape
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        results = hands.process(img_rgb)

        tip_positions = {}
        fingertip_count = 0
        palm_open = False

        if results.multi_hand_landmarks:
            for hand_landmarks in results.multi_hand_landmarks:
                for id in fingertip_ids:
                    lm = hand_landmarks.landmark[id]
                    px, py = int(lm.x * w), int(lm.y * h)
                    tip_positions[id] = (px, py)
                    cv2.circle(img, (px, py), 8, (0, 255, 0), cv2.FILLED)

                fingers_up = []
                # Thumb
                if hand_landmarks.landmark[fingertip_ids[0]].x < hand_landmarks.landmark[fingertip_ids[0] - 1].x:
                    fingers_up.append(1)
                else:
                    fingers_up.append(0)
                # Other fingers with tolerance
                for i in range(1, 5):
                    if (hand_landmarks.landmark[fingertip_ids[i]].y
                            < hand_landmarks.landmark[fingertip_ids[i] - 2].y - 0.015):
                        fingers_up.append(1)
                    else:
                        fingers_up.append(0)

                fingertip_count = fingers_up.count(1)
                palm_open = fingertip_count == 5

                # Update wave history only when palm is open
                if palm_open and 8 in tip_positions:
                    wave_history.append(tip_positions[8][0])
                else:
                    wave_history.clear()

        gesture_history.append(fingertip_count)

        stable_count = None
        if len(gesture_history) == gesture_history.maxlen:
            stable_count = max(set(gesture_history), key=gesture_history.count)

        if stable_count is not None and time.time() - last_mode_change_time > mode_lock_time:
            if stable_count == 1:
                current_mode = "Laser Pointer"
                last_mode_change_time = time.time()
            elif stable_count == 2:
                current_mode = "Draw Mode"
                last_mode_change_time = time.time()
            elif palm_open:
                current_mode = "Erase Mode"
                last_mode_change_time = time.time()
            elif stable_count == 3:
                current_mode = "Mouse Mode"
                last_mode_change_time = time.time()
            elif stable_count == 4:
                current_mode = "Select Mode"
                last_mode_change_time = time.time()

        nonlocal_current_mode[0] = current_mode

        # Actions
        if current_mode == "Laser Pointer" and 8 in tip_positions:
            cv2.circle(img, tip_positions[8], 15, (0, 0, 255), cv2.FILLED)

        elif current_mode == "Draw Mode" and 8 in tip_positions:
            draw_points.append(tip_positions[8])

        elif current_mode == "Erase Mode":
            draw_points.clear()

        elif current_mode == "Mouse Mode" and 8 in tip_positions:
            ix, iy = tip_positions[8]
            mouse_x = np.interp(ix, [0, w], [0, screen_w])
            mouse_y = np.interp(iy, [0, h], [0, screen_h])
            pyautogui.moveTo(mouse_x, mouse_y)

            # Move the red dot on the overlay to fingertip position
            overlay.move_dot(mouse_x, mouse_y)

        elif current_mode == "Select Mode":
            pyautogui.click()
            current_mode = "None"

        # Wave gesture slide control
        if palm_open and time.time() - last_wave_time > wave_cooldown:
            wave_gesture = detect_wave(wave_history)
            if wave_gesture == "next":
                pyautogui.press('right')
                last_wave_time = time.time()
                cv2.putText(img, "Next Slide", (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 3)
                wave_history.clear()
            elif wave_gesture == "prev":
                pyautogui.press('left')
                last_wave_time = time.time()
                cv2.putText(img, "Previous Slide", (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 3)
                wave_history.clear()

        for i in range(1, len(draw_points)):
            cv2.line(img, draw_points[i - 1], draw_points[i], (255, 0, 0), 5)

        cv2.putText(img, f"Mode: {current_mode}", (10, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 0), 3)

        cv2.imshow("Gesture & Slide Control", img)
        if cv2.waitKey(1) & 0xFF == 27:
            break

    cap.release()
    cv2.destroyAllWindows()
    overlay.destroy()

if __name__ == "__main__":
    # Create overlay window
    overlay = Overlay()

    # Run gesture loop in a separate thread so Tkinter mainloop runs smoothly
    gesture_thread = threading.Thread(target=hand_gesture_loop, args=(overlay,), daemon=True)
    gesture_thread.start()

    # Start the Tkinter event loop (overlay window)
    overlay.mainloop()
