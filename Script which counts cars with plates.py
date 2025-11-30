import ctypes
ctypes.windll.user32.SetProcessDPIAware()  # important for 4K / scaling

import tkinter as tk
from tkinter import messagebox
import cv2
import numpy as np
from mss import mss
from ultralytics import YOLO
import pandas as pd
from datetime import datetime
import easyocr
import os
import threading

# -------------------------
# 1. FULLSCREEN SCREEN-REGION SELECTOR
# -------------------------

def select_screen_region():
    start_x = start_y = 0
    rect = None
    selection = {"top": 0, "left": 0, "width": 0, "height": 0}

    def on_mouse_down(event):
        nonlocal start_x, start_y, rect
        start_x = root.winfo_pointerx()
        start_y = root.winfo_pointery()
        rect = canvas.create_rectangle(start_x, start_y, start_x, start_y,
                                       outline="red", width=2)

    def on_mouse_move(event):
        nonlocal rect
        if rect:
            cur_x = root.winfo_pointerx()
            cur_y = root.winfo_pointery()
            canvas.coords(rect, start_x, start_y, cur_x, cur_y)

    def on_mouse_up(event):
        end_x = root.winfo_pointerx()
        end_y = root.winfo_pointery()

        left   = min(start_x, end_x)
        top    = min(start_y, end_y)
        width  = abs(end_x - start_x)
        height = abs(end_y - start_y)

        selection["top"] = int(top)
        selection["left"] = int(left)
        selection["width"] = int(width)
        selection["height"] = int(height)

        print("\n✔ Captured screen area:")
        print(f"top: {selection['top']}")
        print(f"left: {selection['left']}")
        print(f"width: {selection['width']}")
        print(f"height: {selection['height']}")

        print("\n👉 Using this monitor region for capture:")
        print(f"monitor = {{'top': {selection['top']}, 'left': {selection['left']}, "
              f"'width': {selection['width']}, 'height': {selection['height']}}}\n")

        root.destroy()

    root = tk.Tk()
    root.attributes("-fullscreen", True)
    root.attributes("-alpha", 0.3)
    root.configure(bg="black")

    canvas = tk.Canvas(root, bg="gray", highlightthickness=0, cursor="crosshair")
    canvas.pack(fill="both", expand=True)

    canvas.bind("<ButtonPress-1>", on_mouse_down)
    canvas.bind("<B1-Motion>", on_mouse_move)
    canvas.bind("<ButtonRelease-1>", on_mouse_up)

    print("\n🖱 Drag anywhere on the screen to select the area.")
    print("Press ESC to cancel.\n")

    root.bind("<Escape>", lambda e: root.destroy())

    root.mainloop()

    return selection


# -------------------------
# 2. MAIN CAR + PLATE COUNTER
# -------------------------

def run_car_plate_counter(monitor):
    # LOAD MODELS
    vehicle_model = YOLO("yolov8n.pt")                 # vehicle detection
    plate_model = YOLO("license_plate_detector.pt")    # license plate detector
    ocr_reader = easyocr.Reader(['en'])                # OCR engine

    # SETTINGS
    line_orientation = monitor.get("line_orientation", "vertical")
    count_line_pos = int(monitor["width"] * 0.6) if line_orientation == "vertical" else int(monitor["height"] * 0.6)

    vehicle_classes = {
        2: "car",
        3: "motorcycle",
        5: "bus",
        7: "truck"
    }

    csv_file = "vehicle_log_with_plates.csv"
    recognized_csv = "recognized_plates.csv"

    # Create CSV if missing
    if not os.path.exists(csv_file):
        df = pd.DataFrame(columns=["timestamp", "vehicle_type", "direction", "plate"])
        df.to_csv(csv_file, index=False)

    if not os.path.exists(recognized_csv):
        df = pd.DataFrame(columns=["timestamp", "vehicle_type", "direction", "plate"])
        df.to_csv(recognized_csv, index=False)

    prev_positions = {}
    logged_ids = set()

    sct = mss()

    stop_flag = {"stop": False}

    # Tiny Tkinter window with STOP button running on a separate thread
    def start_stop_window():
        win = tk.Tk()
        win.title("Control")
        win.geometry("180x80")
        win.attributes("-topmost", True)
        tk.Label(win, text="Car counter running").pack(pady=5)

        def do_stop():
            stop_flag["stop"] = True
            win.destroy()

        tk.Button(win, text="STOP", command=do_stop, fg="white", bg="red", width=10).pack(pady=5)
        win.mainloop()

    threading.Thread(target=start_stop_window, daemon=True).start()

    # Prepare OpenCV window (no auto scaling)
    window_name = "Car + Plate Counter"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, monitor["width"], monitor["height"])

    print("▶ Car + Plate counter running. Press ESC in the window to stop.\n")

    while True:
        # SCREEN CAPTURE
        img = np.array(sct.grab(monitor))
        frame = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

        # VEHICLE TRACKING
        results = vehicle_model.track(
            frame, persist=True, classes=[2, 3, 5, 7]
        )

        if results[0].boxes is not None:
            for box in results[0].boxes:
                cls = int(box.cls[0])
                vehicle_name = vehicle_classes.get(cls, "vehicle")
                track_id = int(box.id[0]) if box.id is not None else None
                if track_id is None:
                    continue

                x1, y1, x2, y2 = map(int, box.xyxy[0])
                cx = int((x1 + x2) / 2)
                cy = int((y1 + y2) / 2)

                # DRAW VEHICLE BOX
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(frame, f"{vehicle_name}-{track_id}", (x1, y1 - 5),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 2)

                prev_pos = prev_positions.get(track_id)
                prev_positions[track_id] = {"x": cx, "y": cy}

                if prev_pos is None:
                    continue

                direction = None
                crosses_line = False

                if line_orientation == "vertical":
                    if cx > prev_pos["x"]:
                        direction = "right"
                    elif cx < prev_pos["x"]:
                        direction = "left"
                    crosses_line = (prev_pos["x"] <= count_line_pos <= cx) or (cx <= count_line_pos <= prev_pos["x"])
                else:
                    if cy > prev_pos["y"]:
                        direction = "down"
                    elif cy < prev_pos["y"]:
                        direction = "up"
                    crosses_line = (prev_pos["y"] <= count_line_pos <= cy) or (cy <= count_line_pos <= prev_pos["y"])

                if crosses_line and track_id not in logged_ids and direction is not None:
                    # LICENSE PLATE DETECTION
                    vehicle_crop = frame[y1:y2, x1:x2]
                    plate_text = "not_readable"

                    plate_results = plate_model(vehicle_crop, conf=0.3)

                    if plate_results and plate_results[0].boxes is not None:
                        for pbox in plate_results[0].boxes:
                            px1, py1, px2, py2 = map(int, pbox.xyxy[0])
                            plate_crop = vehicle_crop[py1:py2, px1:px2]

                            # OCR
                            try:
                                text = ocr_reader.readtext(plate_crop, detail=0)
                                if len(text) > 0:
                                    plate_text = text[0]
                            except Exception:
                                pass

                    # LOG TO CSV
                    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    new_entry = pd.DataFrame([{
                        "timestamp": timestamp,
                        "vehicle_type": vehicle_name,
                        "direction": direction,
                        "plate": plate_text
                    }])
                    new_entry.to_csv(csv_file, mode='a', header=False, index=False)

                    # Log only successful plate reads separately
                    if plate_text != "not_readable" and plate_text.strip():
                        recognized_entry = pd.DataFrame([{
                            "timestamp": timestamp,
                            "vehicle_type": vehicle_name,
                            "direction": direction,
                            "plate": plate_text
                        }])
                        recognized_entry.to_csv(recognized_csv, mode='a', header=False, index=False)

                    logged_ids.add(track_id)

        # DRAW COUNT LINE
        if line_orientation == "vertical":
            cv2.line(frame, (count_line_pos, 0), (count_line_pos, monitor["height"]), (0, 0, 255), 2)
        else:
            cv2.line(frame, (0, count_line_pos), (monitor["width"], count_line_pos), (0, 0, 255), 2)

        # SHOW WINDOW
        cv2.imshow(window_name, frame)
        if cv2.waitKey(1) == 27 or stop_flag["stop"]:  # ESC or STOP button
            break

    cv2.destroyAllWindows()


# -------------------------
# 3. ENTRY POINT
# -------------------------

if __name__ == "__main__":
    monitor = select_screen_region()

    # Basic sanity check: width/height > 0
    if monitor["width"] <= 0 or monitor["height"] <= 0:
        print("❌ Invalid selection (zero width/height). Exiting.")
    else:
        root = tk.Tk()
        root.withdraw()
        use_vertical = messagebox.askyesno(
            "Counting Line Orientation",
            "Use a vertical counting line?\nYes = vertical, No = horizontal."
        )
        root.destroy()

        monitor["line_orientation"] = "vertical" if use_vertical else "horizontal"
        run_car_plate_counter(monitor)
