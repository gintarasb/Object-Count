import cv2
import numpy as np
from mss import mss
from ultralytics import YOLO
import pandas as pd
from datetime import datetime

# -------------------------
# 1. SCREEN REGION TO CAPTURE
# -------------------------
monitor = {
    "top": 850,      # change these
    "left": 45,
    "width": 780,
    "height": 290
}

# -------------------------
# 2. LOAD AI MODEL
# -------------------------
model = YOLO("yolov8n.pt")

# -------------------------
# 3. SETTINGS
# -------------------------
count_line_y = int(monitor["height"] * 0.6)
vehicle_classes = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

# CSV file to store results
csv_file = "vehicle_log.csv"

# Create CSV if not exists
df = pd.DataFrame(columns=["timestamp", "vehicle_type", "direction"])
df.to_csv(csv_file, index=False)

# Track previous x positions to calculate direction
prev_positions = {}
logged_ids = set()  # vehicles already logged this pass

sct = mss()

while True:
    img = np.array(sct.grab(monitor))
    frame = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

    # Detect & track vehicles
    results = model.track(
        frame, persist=True,
        classes=[2, 3, 5, 7]  # car, motorcycle, bus, truck
    )

    if results[0].boxes is not None:
        for box in results[0].boxes:
            cls = int(box.cls[0])
            vehicle_name = vehicle_classes.get(cls, "vehicle")

            track_id = int(box.id[0]) if box.id is not None else None
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            cx = int((x1 + x2) / 2)
            cy = int((y1 + y2) / 2)

            # Draw box
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.putText(frame, f"{vehicle_name}-{track_id}", (x1, y1 - 5),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 2)

            # Save previous position
            if track_id not in prev_positions:
                prev_positions[track_id] = cx
                continue

            # Direction: compare new X to previous X
            direction = None
            if cx > prev_positions[track_id]:
                direction = "right"
            elif cx < prev_positions[track_id]:
                direction = "left"

            # Update previous X
            prev_positions[track_id] = cx

            # Count only if the vehicle crosses the line
            if count_line_y - 4 < cy < count_line_y + 4:
                if track_id not in logged_ids and direction is not None:
                    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                    new_entry = pd.DataFrame([{
                        "timestamp": timestamp,
                        "vehicle_type": vehicle_name,
                        "direction": direction
                    }])

                    new_entry.to_csv(csv_file, mode='a', header=False, index=False)
                    logged_ids.add(track_id)

    # Draw counting line
    cv2.line(frame, (0, count_line_y), (monitor["width"], count_line_y), (0, 0, 255), 2)

    cv2.imshow("Vehicle Counter", frame)
    if cv2.waitKey(1) == 27:  # ESC
        break

cv2.destroyAllWindows()