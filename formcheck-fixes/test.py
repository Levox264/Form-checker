import mediapipe as mp
import cv2
import time
import numpy as np

model_path = r"/home/levente/Desktop/Form Checking AI/pose_landmarker_lite.task"

BaseOptions = mp.tasks.BaseOptions
PoseLandmarker = mp.tasks.vision.PoseLandmarker
PoseLandmarkerOptions = mp.tasks.vision.PoseLandmarkerOptions
PoseLandmarkerResult = mp.tasks.vision.PoseLandmarkerResult
VisionRunningMode = mp.tasks.vision.RunningMode

# Standard MediaPipe Pose skeleton connections (33-landmark model)
POSE_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 7), (0, 4), (4, 5), (5, 6), (6, 8),
    (9, 10),
    (11, 12), (11, 13), (13, 15), (15, 17), (15, 19), (15, 21), (17, 19),
    (12, 14), (14, 16), (16, 18), (16, 20), (16, 22), (18, 20),
    (11, 23), (12, 24), (23, 24),
    (23, 25), (25, 27), (27, 29), (27, 31), (29, 31),
    (24, 26), (26, 28), (28, 30), (28, 32), (30, 32)
]

latest_result = None

VISIBILITY_THRESHOLD = 0.3  # tweak this (0-1) based on how strict you want it

def draw_landmarks_on_image(frame, detection_result):
    h, w, _ = frame.shape
    for pose_landmarks in detection_result.pose_landmarks:
        # Draw connections
        for start_idx, end_idx in POSE_CONNECTIONS:
            start = pose_landmarks[start_idx]
            end = pose_landmarks[end_idx]

            if start.visibility < VISIBILITY_THRESHOLD or end.visibility < VISIBILITY_THRESHOLD:
                continue  # skip this connection if either end is unreliable

            x1, y1 = int(start.x * w), int(start.y * h)
            x2, y2 = int(end.x * w), int(end.y * h)
            cv2.line(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)

        # Draw landmark points
        for lm in pose_landmarks:
            if lm.visibility < VISIBILITY_THRESHOLD:
                continue  # skip this point
            x, y = int(lm.x * w), int(lm.y * h)
            cv2.circle(frame, (x, y), 4, (0, 0, 255), -1)
    return frame

def calculate_angle(a, b, c, width, height):
    a = np.array([a.x * width, a.y * height])
    b = np.array([b.x * width, b.y * height])
    c = np.array([c.x * width, c.y * height])
    ba = a-b
    bc = c-b
    cosine_angle = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc)+ 1e-6)
    cosine_angle = np.clip(cosine_angle, -1.0, 1.0)
    angle = np.degrees(np.arccos(cosine_angle))
    return angle

JOINTS = {
    "left_elbow":    (11, 13, 15),  # shoulder-elbow-wrist
    "right_elbow":   (12, 14, 16),
    "left_shoulder": (13, 11, 23),  # elbow-shoulder-hip
    "right_shoulder":(14, 12, 24),
    "left_hip":      (11, 23, 25),  # shoulder-hip-knee
    "right_hip":     (12, 24, 26),
    "left_knee":     (23, 25, 27),  # hip-knee-ankle
    "right_knee":    (24, 26, 28),
}

def get_joint_angles(pose_landmarks, width, height):
    angles = {}
    for name, (i, j, k) in JOINTS.items():
        a, b, c = pose_landmarks[i], pose_landmarks[j], pose_landmarks[k]
        if (a.visibility < VISIBILITY_THRESHOLD or
            b.visibility < VISIBILITY_THRESHOLD or
            c.visibility < VISIBILITY_THRESHOLD):
            continue  # skip unreliable joints entirely
        angles[name] = calculate_angle(a, b, c, width, height)
    return angles

def draw_angles_on_image(frame, pose_landmarks, angles):
    h, w, _ = frame.shape
    for name, (i, j, k) in JOINTS.items():
        a, b, c = pose_landmarks[i], pose_landmarks[j], pose_landmarks[k]

        if (a.visibility < VISIBILITY_THRESHOLD or
            b.visibility < VISIBILITY_THRESHOLD or
            c.visibility < VISIBILITY_THRESHOLD):
            continue  # skip this joint label if any of its 3 points are unreliable

        joint_point = pose_landmarks[j]
        x, y = int(joint_point.x * w), int(joint_point.y * h)
        angle_text = f"{int(angles[name])}"
        cv2.putText(frame, angle_text, (x + 10, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
    return frame

def print_result(result: PoseLandmarkerResult, output_image: mp.Image, timestamp_ms: int):
    global latest_result
    latest_result = result

options = PoseLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=model_path),
    running_mode=VisionRunningMode.LIVE_STREAM,
    result_callback=print_result)

cap = cv2.VideoCapture(0, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

with PoseLandmarker.create_from_options(options) as landmarker:
    start_time = time.time()
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        timestamp_ms = int((time.time() - start_time) * 1000)
        landmarker.detect_async(mp_image, timestamp_ms)

        if latest_result is not None and latest_result.pose_landmarks:
            frame = draw_landmarks_on_image(frame, latest_result)
            for pose_landmarks in latest_result.pose_landmarks:
                angles = get_joint_angles(pose_landmarks, frame.shape[1], frame.shape[0])
                frame = draw_angles_on_image(frame, pose_landmarks, angles)

        cv2.imshow('Webcam', frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

cap.release()
cv2.destroyAllWindows()
