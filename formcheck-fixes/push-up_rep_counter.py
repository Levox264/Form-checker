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

latest_result = None

VISIBILITY_THRESHOLD = 0.3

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

# --- Rep counter thresholds ---
DOWN_THRESHOLD = 100.0  # elbow angle must drop below this to register "down"
UP_THRESHOLD = 160.0    # elbow angle must rise above this to register "up" + count rep


def calculate_angle(a, b, c, width, height):
    a = np.array([a.x * width, a.y * height])
    b = np.array([b.x * width, b.y * height])
    c = np.array([c.x * width, c.y * height])
    ba = a - b
    bc = c - b
    cosine_angle = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-6)
    cosine_angle = np.clip(cosine_angle, -1.0, 1.0)
    angle = np.degrees(np.arccos(cosine_angle))
    return angle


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


def get_elbow_angle(angles: dict):
    """Average left/right elbow angle, falling back to whichever side is
    visible if only one is available. Returns None if neither is visible."""
    left = angles.get("left_elbow")
    right = angles.get("right_elbow")
    if left is not None and right is not None:
        return (left + right) / 2.0
    if left is not None:
        return left
    if right is not None:
        return right
    return None


class RepCounter:
    """Hysteresis-based push-up rep counter.

    Starts in 'up' state. Counts a rep on the down->up transition, i.e. only
    once the user has gone down past DOWN_THRESHOLD and back up past
    UP_THRESHOLD. This gap between thresholds prevents angle noise near a
    single cutoff from double-counting or missing reps.
    """

    def __init__(self, down_threshold=DOWN_THRESHOLD, up_threshold=UP_THRESHOLD):
        self.down_threshold = down_threshold
        self.up_threshold = up_threshold
        self.state = "up"
        self.rep_count = 0
        # track the minimum angle reached during the current rep's down phase
        # (useful later for depth-based form checking, harmless for now)
        self.current_rep_min_angle = None

    def update(self, elbow_angle: float):
        if elbow_angle is None:
            return  # no reliable reading this frame, skip

        if self.state == "up":
            if elbow_angle < self.down_threshold:
                self.state = "down"
                self.current_rep_min_angle = elbow_angle
        elif self.state == "down":
            if self.current_rep_min_angle is None or elbow_angle < self.current_rep_min_angle:
                self.current_rep_min_angle = elbow_angle
            if elbow_angle > self.up_threshold:
                self.state = "up"
                self.rep_count += 1
                self.current_rep_min_angle = None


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

rep_counter = RepCounter()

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
            for pose_landmarks in latest_result.pose_landmarks:
                angles = get_joint_angles(pose_landmarks, frame.shape[1], frame.shape[0])
                elbow_angle = get_elbow_angle(angles)
                rep_counter.update(elbow_angle)

        # overlay rep count / state / current elbow angle for debugging
        cv2.putText(frame, f"Reps: {rep_counter.rep_count}", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)
        cv2.putText(frame, f"State: {rep_counter.state}", (20, 75),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        cv2.imshow('Webcam', frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

cap.release()
cv2.destroyAllWindows()
