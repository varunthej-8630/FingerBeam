import cv2
import mediapipe as mp
import pyautogui
import time
import numpy as np
from collections import deque
import threading
import tkinter as tk
import ctypes

class Overlay(tk.Tk):
    def __init__(self):
        super().__init__()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-transparentcolor", "white")
        self.config(bg='white')
        self.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")

        self.canvas = tk.Canvas(self, width=self.winfo_screenwidth(), height=self.winfo_screenheight(),
                                bg='white', highlightthickness=0)
        self.canvas.pack()

        self.radius = 15
        self.red_dot = self.canvas.create_oval(0, 0, self.radius*2, self.radius*2, fill="red", outline="red")

        self.drawn_lines = []

        self.after(10, self.make_clickthrough)

    def make_clickthrough(self):
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex_style | 0x80000 | 0x20)

    def move_dot(self, x, y):
        r = self.radius
        self.canvas.coords(self.red_dot, x - r, y - r, x + r, y + r)
        self.update_idletasks()

    def clear_drawings(self):
        for line_id in self.drawn_lines:
            self.canvas.delete(line_id)
        self.drawn_lines.clear()

def hand_gesture_loop(overlay):
    mp_hands = mp.solutions.hands
    # Increase max_num_hands to 2 to detect both hands
    hands = mp_hands.Hands(max_num_hands=2, min_detection_confidence=0.75, min_tracking_confidence=0.75)

    fingertip_ids = [4, 8, 12, 16, 20]

    gesture_history = deque(maxlen=7)
    current_mode = "None"
    last_mode_change_time = time.time()
    mode_lock_time = 0.3

    all_strokes = []
    current_stroke = []

    screen_w, screen_h = pyautogui.size()

    slide_cooldown = 1.5  # 1.5 seconds cooldown between slides
    last_slide_time = 0

    # Store last 5 fingertip counts for slide gesture stability
    slide_gesture_buffer = deque(maxlen=5)

    # For zoom detection: keep track of previous distances
    prev_distance = None
    zoom_cooldown = 0.5  # seconds between zoom actions
    last_zoom_time = 0

    cap = cv2.VideoCapture(0)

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

        multi_hand_landmarks = results.multi_hand_landmarks
        multi_handedness = results.multi_handedness

        # Detect two hands for zoom gestures
        if multi_hand_landmarks and len(multi_hand_landmarks) == 2:
            # Get left and right hands using handedness info
            left_hand = None
            right_hand = None
            for i, hand_landmarks in enumerate(multi_hand_landmarks):
                label = multi_handedness[i].classification[0].label
                if label == "Left":
                    left_hand = hand_landmarks
                else:
                    right_hand = hand_landmarks

            if left_hand and right_hand:
                # Use index fingertips (landmark 8) for distance measurement
                left_tip = left_hand.landmark[8]
                right_tip = right_hand.landmark[8]

                x1, y1 = int(left_tip.x * w), int(left_tip.y * h)
                x2, y2 = int(right_tip.x * w), int(right_tip.y * h)

                # Draw line between fingertips for visualization
                cv2.line(img, (x1, y1), (x2, y2), (0, 255, 255), 3)
                cv2.circle(img, (x1, y1), 10, (255, 0, 0), -1)
                cv2.circle(img, (x2, y2), 10, (0, 0, 255), -1)

                curr_distance = np.hypot(x2 - x1, y2 - y1)

                # Zoom detection logic with thresholds and cooldown
                if prev_distance is not None:
                    dist_change = curr_distance - prev_distance
                    now = time.time()
                    threshold = 20  # minimum pixels difference to consider zoom gesture

                    if now - last_zoom_time > zoom_cooldown:
                        if dist_change > threshold:
                            pyautogui.hotkey('ctrl', '+')  # Zoom in (Ctrl + Plus)
                            last_zoom_time = now
                            cv2.putText(img, "Zoom In", (50, 80), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 3)
                        elif dist_change < -threshold:
                            pyautogui.hotkey('ctrl', '-')  # Zoom out (Ctrl + Minus)
                            last_zoom_time = now
                            cv2.putText(img, "Zoom Out", (50, 80), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)

                prev_distance = curr_distance

        else:
            prev_distance = None  # reset if two hands are not detected

        # Existing single hand detection for other modes
        if multi_hand_landmarks:
            # For simplicity, use only the first detected hand for single hand gestures
            hand_landmarks = multi_hand_landmarks[0]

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

        gesture_history.append(fingertip_count)

        stable_count = None
        if len(gesture_history) == gesture_history.maxlen:
            stable_count = max(set(gesture_history), key=gesture_history.count)

        if stable_count is not None and time.time() - last_mode_change_time > mode_lock_time:
            new_mode = current_mode
            if stable_count == 1:
                new_mode = "Laser Pointer"
            elif stable_count == 2:
                new_mode = "Draw Mode"
            elif palm_open:
                new_mode = "Erase Mode"
            elif stable_count == 3:
                new_mode = "Mouse Mode"
            elif stable_count == 4:
                new_mode = "Select Mode"

            if new_mode != current_mode:
                last_mode_change_time = time.time()
                # Handle mode transitions:
                if current_mode == "Draw Mode" and new_mode != "Draw Mode":
                    if current_stroke:
                        all_strokes.append(current_stroke)
                    current_stroke = []
                if new_mode == "Erase Mode":
                    all_strokes.clear()
                    current_stroke = []
                    overlay.clear_drawings()
                if new_mode == "Draw Mode":
                    current_stroke = []

                current_mode = new_mode

        # Slide gesture detection (outside Draw Mode)
        if current_mode != "Draw Mode":
            slide_gesture_buffer.append(fingertip_count)
            if len(slide_gesture_buffer) == slide_gesture_buffer.maxlen:
                # Check for stable 3 fingers for next slide
                if all(count == 3 for count in slide_gesture_buffer):
                    if time.time() - last_slide_time > slide_cooldown:
                        pyautogui.press('right')
                        last_slide_time = time.time()
                        slide_gesture_buffer.clear()
                # Check for stable 4 fingers for previous slide
                elif all(count == 4 for count in slide_gesture_buffer):
                    if time.time() - last_slide_time > slide_cooldown:
                        pyautogui.press('left')
                        last_slide_time = time.time()
                        slide_gesture_buffer.clear()
        else:
            slide_gesture_buffer.clear()

        # Actions
        if current_mode in ["Laser Pointer", "Mouse Mode"] and 8 in tip_positions:
            ix, iy = tip_positions[8]
            mouse_x = np.interp(ix, [0, w], [0, screen_w])
            mouse_y = np.interp(iy, [0, h], [0, screen_h])
            overlay.move_dot(mouse_x, mouse_y)

            if current_mode == "Mouse Mode":
                pyautogui.moveTo(mouse_x, mouse_y)

        elif current_mode == "Draw Mode" and 8 in tip_positions:
            ix, iy = tip_positions[8]
            mouse_x = np.interp(ix, [0, w], [0, screen_w])
            mouse_y = np.interp(iy, [0, h], [0, screen_h])
            current_stroke.append((mouse_x, mouse_y))

            # Draw all previous strokes plus current stroke separately (no connections between strokes)
            overlay.clear_drawings()
            for stroke in all_strokes + [current_stroke]:
                if len(stroke) < 2:
                    continue
                for i in range(1, len(stroke)):
                    overlay.drawn_lines.append(
                        overlay.canvas.create_line(stroke[i-1][0], stroke[i-1][1], stroke[i][0], stroke[i][1],
                                                  fill='blue', width=5)
                    )
            overlay.update_idletasks()

        elif current_mode == "Erase Mode":
            pass  # cleared when switched to Erase Mode

        elif current_mode == "Select Mode":
            pyautogui.click()
            current_mode = "None"

        cv2.putText(img, f"Mode: {current_mode}", (10, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 0), 3)

        cv2.imshow("Gesture & Slide Control", img)
        if cv2.waitKey(1) & 0xFF == ord('q'):  # Press 'q' to quit
            break

    cap.release()
    cv2.destroyAllWindows()
    overlay.destroy()

if __name__ == "__main__":
    overlay = Overlay()
    gesture_thread = threading.Thread(target=hand_gesture_loop, args=(overlay,), daemon=True)
    gesture_thread.start()
    overlay.mainloop()
