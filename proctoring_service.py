# Suppress all messages first
import silent_startup

import cv2
import numpy as np

# Import with suppression
with silent_startup.suppress_stdout_stderr():
    import mediapipe as mp
    try:
        from ultralytics import YOLO
    except Exception:
        YOLO = None

import asyncio
from datetime import datetime
from collections import deque
import base64
from io import BytesIO
from PIL import Image
import os
import csv
import html
from face_recognition_service import face_service
from config import settings


class SpeechState:
    def __init__(self):
        self.mar_out_buf = deque(maxlen=20)
        self.mar_in_buf = deque(maxlen=20)
        self.speak_hist = deque(maxlen=10)
        self.mar_out_ema = None
        self.mar_in_ema = None
        self.width_baseline = None
        self.base_collect = []
        self.base_ready = False

        # Base thresholds (will be adapted by baseline)
        self.thr_out = 0.28
        self.thr_in = 0.18
        # NOTE: now we use normalized vertical distance (vs mouth width), not pixels
        self.thr_dist = 0.18

        # movement std thresholds (slightly stricter)
        self.std_out_thr = 0.020
        self.std_in_thr = 0.015

    def update_baseline(self, m_out, m_in, vdist_px, mouth_width=None):
        """Adaptive baseline collection (runs until base_ready=True)."""
        if self.base_ready:
            return
        # collect only when motion is low (use inner buffer std as proxy)
        self.mar_in_buf.append(m_in)
        if len(self.mar_in_buf) >= 10:
            if np.std(list(self.mar_in_buf)[-10:]) < 0.010:  # BASELINE_MAX_MOTION_STD
                # convert vdist to normalized if width available
                if mouth_width and mouth_width > 1e-6:
                    vd_norm = vdist_px / mouth_width
                else:
                    vd_norm = 0.0
                self.base_collect.append((m_out, m_in, vd_norm))
        if len(self.base_collect) >= 60:  # BASELINE_FRAMES
            data = np.array(self.base_collect)
            base_out = float(np.median(data[:, 0]))
            base_in = float(np.median(data[:, 1]))
            base_vd = float(np.median(data[:, 2]))
            # Adapt thresholds upward from baseline medians
            self.thr_out = max(0.28, base_out + 0.06)
            self.thr_in = max(0.18, base_in + 0.04)
            self.thr_dist = max(0.18, base_vd + 0.06)  # normalized add
            self.base_ready = True

    def smooth(self, val, prev, alpha=0.3):
        return val if prev is None else (alpha * val + (1 - alpha) * prev)

    def decide(self, pts, m_out, m_in, vdist_px):
        """
        Returns:
            speaking_persist (bool), confidence (0..1), metrics (dict)
        """
        # EMA smoothing to reduce jitter
        self.mar_out_ema = self.smooth(m_out, self.mar_out_ema, alpha=0.3)
        self.mar_in_ema = self.smooth(m_in, self.mar_in_ema, alpha=0.3)
        mo = self.mar_out_ema if self.mar_out_ema is not None else m_out
        mi = self.mar_in_ema if self.mar_in_ema is not None else m_in

        self.mar_out_buf.append(mo)
        self.mar_in_buf.append(mi)

        # compute mouth width and normalized vertical distance
        width = self.mouth_width(pts)
        if self.width_baseline is None:
            self.width_baseline = max(width, 1e-6)
        width_gain = (width / max(self.width_baseline, 1e-6)) if self.width_baseline else 1.0
        vd_norm = (vdist_px / max(width, 1e-6)) if width > 0 else 0.0

        # thresholds (adaptive if baseline ready)
        thr_out = self.thr_out
        thr_in = self.thr_in
        thr_dist = self.thr_dist  # normalized

        # primary votes ONLY
        v_out = (mo > thr_out)
        v_in = (mi > thr_in)
        v_dist = (vd_norm > thr_dist)

        # movement flags (do NOT count as votes)
        v_mov_out = False
        v_mov_in = False
        if len(self.mar_out_buf) >= 10:
            v_mov_out = np.std(list(self.mar_out_buf)[-10:]) > self.std_out_thr
        if len(self.mar_in_buf) >= 10:
            v_mov_in = np.std(list(self.mar_in_buf)[-10:]) > self.std_in_thr

        # confidence only accrues ABOVE thresholds (excess over thr)
        def over_ratio(val, thr):
            if thr <= 0:
                return 0.0
            excess = max(val - thr, 0.0) / thr
            return float(min(excess, 1.0))

        conf_parts = []
        conf_parts.append(over_ratio(mo, thr_out) * 0.45)
        conf_parts.append(over_ratio(mi, thr_in) * 0.45)
        conf_parts.append(over_ratio(vd_norm, thr_dist) * 0.20)
        # small movement bonuses only if there is at least one primary vote
        if (v_out or v_in or v_dist):
            if v_mov_out:
                conf_parts.append(0.03)
            if v_mov_in:
                conf_parts.append(0.07)

        confidence = min(sum(conf_parts), 1.0)

        # idle floor to stop drift
        if mo < 0.14 and mi < 0.10:
            confidence = 0.0

        # smile-guard: width expands but vertical small => suppress
        if width_gain > 1.08 and vd_norm < 0.12:
            v_out = v_in = v_dist = False

        primary_votes = [v_out, v_in, v_dist]

        # speaking decision (tight)
        speaking = (sum(primary_votes) >= 1) and (confidence > 0.60)

        # temporal persistence
        self.speak_hist.append(1 if speaking else 0)
        speaking_persist = (sum(self.speak_hist) >= 6)  # 6/10 frames

        metrics = {
            "mar_outer": float(mo),
            "mar_inner": float(mi),
            "lip_distance_norm": float(vd_norm),
            "outer_speaking": bool(v_out),
            "inner_speaking": bool(v_in),
            "distance_speaking": bool(v_dist),
            "movement_speaking": bool(v_mov_out or v_mov_in),
            "votes_primary": int(sum(primary_votes)),
            "width_gain": float(width_gain),
            "thr_out": float(thr_out),
            "thr_in": float(thr_in),
            "thr_dist_norm": float(thr_dist),
        }
        return speaking_persist, confidence, metrics

    def mouth_width(self, pts):
        left_corner = pts[61][:2]   # mouth_left
        right_corner = pts[291][:2] # mouth_right
        return float(np.linalg.norm(np.array(left_corner) - np.array(right_corner)))


class ProctoringService:
    def __init__(self):
        # Initialize YOLO (safe fallback if unavailable)
        self.yolo = None
        try:
            if YOLO is not None:
                with silent_startup.suppress_stdout_stderr():
                    self.yolo = YOLO('yolov8n.pt')
        except Exception:
            self.yolo = None

        # Initialize MediaPipe with enhanced settings
        self.mp_face_mesh = mp.solutions.face_mesh
        self.mp_hands = mp.solutions.hands
        with silent_startup.suppress_stdout_stderr():
            self.face_mesh = self.mp_face_mesh.FaceMesh(
                static_image_mode=False,
                max_num_faces=2,
                refine_landmarks=True,
                min_detection_confidence=0.1,
                min_tracking_confidence=0.3
            )
            self.hands = self.mp_hands.Hands(
                static_image_mode=False,
                max_num_hands=2,
                min_detection_confidence=0.3,
                min_tracking_confidence=0.4
            )

        # Enhanced facial landmark indices
        self.IDX = {
            'nose_tip': 1, 'chin': 152,
            'left_eye_outer': 33, 'right_eye_outer': 263,
            'mouth_left': 61, 'mouth_right': 291,
            'left_iris': 468, 'right_iris': 473,
            'upper_lip_center': 13, 'lower_lip_center': 14,
            'inner_upper': [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308],
            'inner_lower': [324, 318, 402, 317, 14, 87, 178, 88, 95],
            'outer_upper': [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291],
            'outer_lower': [146, 91, 181, 84, 17, 314, 405, 321, 375],
        }

        # 3D model points for head pose
        self.MODEL_3D_POINTS = np.array([
            (0.0, 0.0, 0.0),
            (0.0, -63.6, -12.5),
            (-43.3, 32.7, -26.0),
            (43.3, 32.7, -26.0),
            (-28.9, -28.9, -24.1),
            (28.9, -28.9, -24.1)
        ], dtype=np.float64)

        # Initialize speech state (before load_thresholds so we can update it)
        self.speech_state = SpeechState()

        # Load thresholds from settings (must be after IDX and speech_state)
        self.load_thresholds()

        # State tracking
        self.last_violation_time = {}
    
    def load_thresholds(self):
        """Load detection thresholds from settings"""
        thresholds = settings.detection_thresholds
        
        # Service enable/disable flags
        services_enabled = thresholds.get('services_enabled', {})
        self.SERVICES_ENABLED = {
            'speech_detection': services_enabled.get('speech_detection', True),
            'head_movement_detection': services_enabled.get('head_movement_detection', True),
            'gaze_detection': services_enabled.get('gaze_detection', True),
            'object_detection': services_enabled.get('object_detection', True),
            'phone_detection': services_enabled.get('phone_detection', True),
            'multiple_person_detection': services_enabled.get('multiple_person_detection', True),
            'no_person_detection': services_enabled.get('no_person_detection', True),
            'hand_covering_detection': services_enabled.get('hand_covering_detection', True)
        }
        
        # Object detection thresholds
        self.PERSON_CONF = thresholds.get('person_confidence', 0.60)
        self.PHONE_CONF = thresholds.get('phone_confidence', 0.45)
        self.OTHER_CONF = thresholds.get('object_confidence', 0.50)
        self.MULTI_PERSON_COUNT = 2

        # Head movement thresholds
        self.HEAD_MOVE_YAW_THRESHOLD = thresholds.get('head_movement_std_enter', 40.0)
        self.HEAD_MOVEMENT_VARIANCE_WINDOW = 20
        self.HEAD_MOVEMENT_STD_THRESHOLD = thresholds.get('head_movement_std_enter', 40.0)
        self.HEAD_MOVEMENT_STD_EXIT = thresholds.get('head_movement_std_exit', 30.0)
        self.HEAD_MIN_DURATION_MS = thresholds.get('head_min_duration_ms', 3000)

        # Eye gaze thresholds
        self.EYE_GAZE_THRESHOLD = thresholds.get('gaze_deviation_enter', 0.40)
        self.GAZE_DEVIATION_EXIT = thresholds.get('gaze_deviation_exit', 0.30)
        self.GAZE_MIN_DURATION_MS = thresholds.get('gaze_min_duration_ms', 2500)

        # Speech detection thresholds (used by SpeechState)
        self.SPEECH_MAR_OUTER_ENTER = thresholds.get('speech_mar_outer_enter', 0.32)
        self.SPEECH_MAR_OUTER_EXIT = thresholds.get('speech_mar_outer_exit', 0.24)
        self.SPEECH_MAR_INNER_ENTER = thresholds.get('speech_mar_inner_enter', 0.20)
        self.SPEECH_MIN_DURATION_MS = thresholds.get('speech_min_duration_ms', 1500)

        # Cooldown periods
        cooldowns = thresholds.get('violation_cooldown_seconds', {})
        self.cooldown_seconds = cooldowns.get('speaking', 15.0)
        self.cooldowns = {
            'speaking': cooldowns.get('speaking', 15),
            'head_movement': cooldowns.get('head_movement', 8),
            'looking_away': cooldowns.get('looking_away', 5),
            'phone_detected': cooldowns.get('phone_detected', 20),
            'multiple_persons': cooldowns.get('multiple_persons', 12),
            'no_person': cooldowns.get('no_person', 10)  # Add default for no_person
        }
        
        # Initialize or update head_yaw_history maxlen
        if not hasattr(self, 'head_yaw_history'):
            self.head_yaw_history = deque(maxlen=self.HEAD_MOVEMENT_VARIANCE_WINDOW)
        else:
            # Update maxlen by recreating deque if needed
            if self.head_yaw_history.maxlen != self.HEAD_MOVEMENT_VARIANCE_WINDOW:
                old_data = list(self.head_yaw_history)
                self.head_yaw_history = deque(old_data[-self.HEAD_MOVEMENT_VARIANCE_WINDOW:], maxlen=self.HEAD_MOVEMENT_VARIANCE_WINDOW)
        
        # Update speech state thresholds
        if hasattr(self, 'speech_state') and self.speech_state:
            self.speech_state.thr_out = self.SPEECH_MAR_OUTER_ENTER
            self.speech_state.thr_in = self.SPEECH_MAR_INNER_ENTER
    
    def update_thresholds(self, thresholds_dict):
        """Update thresholds dynamically (called by API)"""
        # Update settings first
        settings.detection_thresholds.update(thresholds_dict)
        # Reload thresholds from updated settings
        self.load_thresholds()
    
    def reload_from_database(self):
        """Reload thresholds from settings (which should have database values)"""
        # This ensures the service always uses the latest settings from database
        self.load_thresholds()

    def convert_numpy_types(self, obj):
        """Convert numpy types to native Python types for JSON serialization"""
        import numpy as np
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, (np.bool_, np.bool8)):
            return bool(obj)
        elif isinstance(obj, (np.int_, np.intc, np.intp, np.int8, np.int16, np.int32, np.int64)):
            return int(obj)
        elif isinstance(obj, (np.float_, np.floating, np.float16, np.float32, np.float64)):
            return float(obj)
        elif isinstance(obj, dict):
            return {key: self.convert_numpy_types(value) for key, value in obj.items()}
        elif isinstance(obj, list):
            return [self.convert_numpy_types(item) for item in obj]
        elif isinstance(obj, tuple):
            return tuple(self.convert_numpy_types(item) for item in obj)
        else:
            return obj

    def decode_frame(self, base64_str):
        """Decode base64 image to numpy array"""
        try:
            img_data = base64.b64decode(base64_str.split(',')[1] if ',' in base64_str else base64_str)
            img = Image.open(BytesIO(img_data))
            return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        except Exception as e:
            print(f"Error decoding frame: {e}")
            return None

    def bbox_iou(self, boxA, boxB):
        xa = max(boxA[0], boxB[0]); ya = max(boxA[1], boxB[1])
        xb = min(boxA[2], boxB[2]); yb = min(boxA[3], boxB[3])
        inter_w = max(0, xb - xa); inter_h = max(0, yb - ya)
        inter = inter_w * inter_h
        areaA = (boxA[2]-boxA[0])*(boxA[3]-boxA[1])
        areaB = (boxB[2]-boxB[0])*(boxB[3]-boxB[1])
        union = areaA + areaB - inter
        return 0.0 if union == 0 else inter/union

    def mediapipe_landmarks_to_np(self, landmarks, img_w, img_h):
        pts = []
        for lm in landmarks:
            pts.append((int(lm.x * img_w), int(lm.y * img_h), lm.z))
        return np.array(pts)

    def detect_yolo_objects(self, frame):
        """YOLO detection with safe fallbacks."""
        persons, phones, chairs = [], [], []
        if self.yolo is None:
            return persons, phones, chairs
        try:
            # Use lower confidence threshold to catch more objects, then filter
            min_conf = min(self.PERSON_CONF, self.PHONE_CONF, 0.2)
            results = self.yolo.predict(frame, imgsz=640, conf=min_conf, verbose=False)[0]
        except Exception:
            return persons, phones, chairs

        # Phone class name variations in YOLO/COCO dataset
        # In COCO dataset, "cell phone" is class ID 67
        phone_names = ['cell phone', 'cellphone', 'phone', 'mobile phone', 'smartphone', 'mobile']
        phone_class_ids = [67]  # COCO class ID for "cell phone"
        
        for box in results.boxes:
            cls_id = int(box.cls[0])
            conf = float(box.conf[0])
            bbox = box.xyxy[0].cpu().numpy()
            class_name = results.names.get(cls_id, str(cls_id))
            
            # Normalize class name for comparison (lowercase, strip spaces)
            class_name_lower = class_name.lower().strip()
            
            if class_name == 'person' and conf >= self.PERSON_CONF:
                persons.append(bbox)
            elif class_name == 'person' and conf >= 0.15:
                persons.append(bbox)
            # Check phone by class ID (most reliable) or by class name
            elif (cls_id in phone_class_ids or class_name_lower in [p.lower() for p in phone_names]) and conf >= self.PHONE_CONF:
                phones.append(bbox)
            elif class_name == 'chair' and conf >= self.OTHER_CONF:
                chairs.append(bbox)
        return persons, phones, chairs

    def mouth_width(self, pts):
        left_corner = pts[self.IDX['mouth_left']][:2]
        right_corner = pts[self.IDX['mouth_right']][:2]
        return float(np.linalg.norm(np.array(left_corner) - np.array(right_corner)))

    def mar_outer(self, pts):
        try:
            upper_pts = [pts[i][:2] for i in self.IDX['outer_upper'][:5]]
            lower_pts = [pts[i][:2] for i in self.IDX['outer_lower'][:5]]
            vds = [np.linalg.norm(np.array(up) - np.array(lp)) for up, lp in zip(upper_pts, lower_pts)]
            width = self.mouth_width(pts)
            if width < 1e-6:
                return 0.0
            return float(np.mean(vds) / width)
        except Exception:
            return 0.0

    def mar_inner(self, pts):
        try:
            upper_pts = [pts[i][:2] for i in self.IDX['inner_upper'][:5]]
            lower_pts = [pts[i][:2] for i in self.IDX['inner_lower'][:5]]
            vds = [np.linalg.norm(np.array(up) - np.array(lp)) for up, lp in zip(upper_pts, lower_pts)]
            inner_left = pts[78][:2]; inner_right = pts[308][:2]
            inner_width = np.linalg.norm(np.array(inner_left) - np.array(inner_right))
            if inner_width < 1e-6:
                return 0.0
            return float(np.mean(vds) / (inner_width + 1e-6))
        except Exception:
            return 0.0

    def lips_vertical_distance(self, pts):
        try:
            top_center = pts[self.IDX['upper_lip_center']][:2]
            bottom_center = pts[self.IDX['lower_lip_center']][:2]
            return float(np.linalg.norm(np.array(top_center) - np.array(bottom_center)))
        except Exception:
            return 0.0

    def estimate_head_pose(self, pts2d, camera_matrix, dist_coeffs=np.zeros((4, 1))):
        success, rotation_vec, translation_vec = cv2.solvePnP(
            self.MODEL_3D_POINTS, pts2d.astype(np.float64), camera_matrix, dist_coeffs,
            flags=cv2.SOLVEPNP_ITERATIVE
        )
        if not success:
            return None
        rmat, _ = cv2.Rodrigues(rotation_vec)
        proj_matrix = np.hstack((rmat, translation_vec))
        _, _, _, _, _, _, euler_angles = cv2.decomposeProjectionMatrix(proj_matrix)
        pitch, yaw, roll = float(euler_angles[0]), float(euler_angles[1]), float(euler_angles[2])
        return (yaw, pitch, roll)

    def eye_iris_offset(self, eye_outer, eye_inner, iris_center):
        ex, ey = eye_outer; ix, iy = eye_inner; cx, cy = iris_center
        bx = (ex + ix) / 2; by = (ey + iy) / 2
        w = abs(ex - ix); h = w * 0.6 if w > 0 else 1.0
        dx = (cx - bx) / (w / 2 + 1e-6)
        dy = (cy - by) / (h / 2 + 1e-6)
        return dx, dy

    def check_cooldown(self, violation_type):
        """Check if enough time has passed since last violation of this type"""
        now = datetime.now().timestamp()
        # Use dynamic cooldown for this violation type, fallback to default
        cooldown = self.cooldowns.get(violation_type, self.cooldown_seconds)
        if violation_type in self.last_violation_time:
            if now - self.last_violation_time[violation_type] < cooldown:
                return False
        self.last_violation_time[violation_type] = now
        return True

    def log_minimal(self, message, level='INFO'):
        if level == 'ERROR' and self.log_violations:
            print(f"[{level}] {message}")

    async def process_frame(self, frame_data, user_id=None):
        """Enhanced frame processing with robust speech detection (fewer false positives).
        Uses settings from database to ensure accurate detection without misinformation."""
        # Settings are loaded from database on startup and reloaded when updated via API
        # No need to reload on every frame - settings object is kept in sync by API
        
        frame = self.decode_frame(frame_data)
        if frame is None:
            return None

        violations = []

        img_h, img_w = frame.shape[:2]

        # Camera matrix for head pose estimation
        focal_length = img_w
        center = (img_w / 2, img_h / 2)
        camera_matrix = np.array([
            [focal_length, 0, center[0]],
            [0, focal_length, center[1]],
            [0, 0, 1]
        ], dtype="double")

        # YOLO Detection (safe)
        persons, phones, chairs = self.detect_yolo_objects(frame)

        # Multi-person detection
        if self.SERVICES_ENABLED.get('multiple_person_detection', True):
            if len(persons) >= self.MULTI_PERSON_COUNT and self.check_cooldown('multiple_persons'):
                violations.append({
                    'type': 'multiple_persons',
                    'description': f'Multiple persons detected ({len(persons)})',
                    'severity': 'high',
                    'bounding_boxes': [box.tolist() if hasattr(box, 'tolist') else list(box) for box in persons]
                })

        # Phone detection
        if self.SERVICES_ENABLED.get('phone_detection', True):
            if len(phones) > 0 and self.check_cooldown('phone_detected'):
                violations.append({
                    'type': 'unauthorized_device',
                    'description': 'Mobile phone detected',
                    'severity': 'critical',
                    'bounding_boxes': [box.tolist() if hasattr(box, 'tolist') else list(box) for box in phones]
                })

        # Enhanced no person detection with readiness check
        if self.SERVICES_ENABLED.get('no_person_detection', True):
            if len(persons) == 0 and self.yolo is not None:
                frame_mean = float(np.mean(frame))
                if frame_mean < 10:
                    pass  # skip pure black frames
                else:
                    try:
                        low_light_results = self.yolo.predict(frame, imgsz=640, conf=0.1, verbose=False)[0]
                        low_light_persons = []
                        for box in low_light_results.boxes:
                            cls_id = int(box.cls[0])
                            class_name = low_light_results.names.get(cls_id, str(cls_id))
                            if class_name == 'person':
                                low_light_persons.append(box.xyxy[0].cpu().numpy())
                        if len(low_light_persons) == 0 and frame_mean > 30 and self.check_cooldown('no_person'):
                            violations.append({
                                'type': 'no_person',
                                'description': 'No person detected in frame',
                                'severity': 'low',
                                'bounding_boxes': []
                            })
                        else:
                            persons = low_light_persons
                    except Exception:
                        pass

        # MediaPipe Face/Hands (with simple low-light enhancement)
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        frame_enhanced = frame_rgb.copy()
        if np.mean(frame_rgb) < 80:
            lab = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2LAB)
            l, a, b = cv2.split(lab)
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            l = clahe.apply(l)
            frame_enhanced = cv2.merge([l, a, b])
            frame_enhanced = cv2.cvtColor(frame_enhanced, cv2.COLOR_LAB2RGB)

        face_results = self.face_mesh.process(frame_enhanced)
        hand_results = self.hands.process(frame_enhanced)

        # Hand landmarks
        hand_landmark_points = []
        if hand_results.multi_hand_landmarks:
            for hland in hand_results.multi_hand_landmarks:
                for hl in hland.landmark:
                    hx, hy = int(hl.x * img_w), int(hl.y * img_h)
                    hand_landmark_points.append((hx, hy))

        if face_results.multi_face_landmarks:
            for face_landmarks in face_results.multi_face_landmarks:
                lm = face_landmarks.landmark
                pts = self.mediapipe_landmarks_to_np(lm, img_w, img_h)

                # Head pose
                try:
                    p2d = np.array([
                        (pts[self.IDX['nose_tip']][0], pts[self.IDX['nose_tip']][1]),
                        (pts[self.IDX['chin']][0], pts[self.IDX['chin']][1]),
                        (pts[self.IDX['left_eye_outer']][0], pts[self.IDX['left_eye_outer']][1]),
                        (pts[self.IDX['right_eye_outer']][0], pts[self.IDX['right_eye_outer']][1]),
                        (pts[self.IDX['mouth_left']][0], pts[self.IDX['mouth_left']][1]),
                        (pts[self.IDX['mouth_right']][0], pts[self.IDX['mouth_right']][1]),
                    ], dtype=np.float64)
                except Exception:
                    continue

                head_pose = self.estimate_head_pose(p2d, camera_matrix)
                yaw, pitch, roll = (0, 0, 0)
                if head_pose is not None:
                    yaw, pitch, roll = head_pose
                self.head_yaw_history.append(yaw)

                # Gaze (rough)
                left_outer = (pts[33][0], pts[33][1])
                right_outer = (pts[263][0], pts[263][1])
                left_iris = (int(pts[self.IDX['left_iris']][0]), int(pts[self.IDX['left_iris']][1]))
                right_iris = (int(pts[self.IDX['right_iris']][0]), int(pts[self.IDX['right_iris']][1]))
                # Gaze detection
                if self.SERVICES_ENABLED.get('gaze_detection', True):
                    left_offset = self.eye_iris_offset(left_outer, pts[133][:2], left_iris)
                    right_offset = self.eye_iris_offset(pts[362][:2], right_outer, right_iris)
                    gaze_side = abs(left_offset[0]) > self.EYE_GAZE_THRESHOLD or abs(right_offset[0]) > self.EYE_GAZE_THRESHOLD

                    if gaze_side and self.check_cooldown('looking_away'):
                        violations.append({
                            'type': 'looking_away',
                            'description': 'Looking away from screen',
                            'severity': 'medium',
                            'gaze_metrics': {
                                'left_offset': [float(left_offset[0]), float(left_offset[1])],
                                'right_offset': [float(right_offset[0]), float(right_offset[1])],
                                'threshold': float(self.EYE_GAZE_THRESHOLD)
                            }
                        })

                # Speech detection
                if self.SERVICES_ENABLED.get('speech_detection', True):
                    # Speech features
                    m_out = self.mar_outer(pts)
                    m_in = self.mar_inner(pts)
                    vdist_px = self.lips_vertical_distance(pts)

                    # Run baseline collection (uses normalized vdist internally)
                    mouth_w = self.mouth_width(pts)
                    self.speech_state.update_baseline(m_out, m_in, vdist_px, mouth_width=mouth_w)

                    # Decide speaking
                    speaking_persist, confidence, speech_metrics = self.speech_state.decide(pts, m_out, m_in, vdist_px)

                    speaking_detected = speaking_persist and (confidence > 0.60) and (
                        speech_metrics.get('outer_speaking') or
                        speech_metrics.get('inner_speaking') or
                        speech_metrics.get('distance_speaking')
                    )

                    if speaking_detected and self.check_cooldown('speaking'):
                        violations.append({
                            'type': 'speaking',
                            'description': f'Speaking detected - mouth activity (conf: {confidence:.2f})',
                            'severity': 'medium',
                            'confidence': float(confidence),
                            'speech_metrics': speech_metrics
                        })

                # Head movement detection
                if self.SERVICES_ENABLED.get('head_movement_detection', True):
                    head_move_flag = False
                    if len(self.head_yaw_history) >= 5:
                        std_yaw = np.std(list(self.head_yaw_history)[-20:])
                        head_move_flag = std_yaw > self.HEAD_MOVEMENT_STD_THRESHOLD

                    if head_move_flag and self.check_cooldown('head_movement'):
                        violations.append({
                            'type': 'excessive_head_movement',
                            'description': f'Excessive head movement detected (std: {std_yaw:.2f})',
                            'severity': 'medium',
                            'head_metrics': {
                                'yaw_std': float(std_yaw),
                                'threshold': float(self.HEAD_MOVEMENT_STD_THRESHOLD)
                            }
                        })

                # Hand covering detection
                if self.SERVICES_ENABLED.get('hand_covering_detection', True):
                    hand_cover = False
                    if len(hand_landmark_points) > 0:
                        nose_xy = (int(lm[self.IDX['nose_tip']].x * img_w), int(lm[self.IDX['nose_tip']].y * img_h))
                        mouth_left_xy = (int(lm[self.IDX['mouth_left']].x * img_w), int(lm[self.IDX['mouth_left']].y * img_h))
                        mouth_right_xy = (int(lm[self.IDX['mouth_right']].x * img_w), int(lm[self.IDX['mouth_right']].y * img_h))
                        mouth_center = ((mouth_left_xy[0] + mouth_right_xy[0]) // 2, (mouth_left_xy[1] + mouth_right_xy[1]) // 2)
                        for (hx, hy) in hand_landmark_points:
                            if abs(hx - nose_xy[0]) < 70 and abs(hy - nose_xy[1]) < 70:
                                hand_cover = True
                            if abs(hx - mouth_center[0]) < 80 and abs(hy - mouth_center[1]) < 80:
                                hand_cover = True

                    if hand_cover and self.check_cooldown('hand_covering'):
                        violations.append({
                            'type': 'hand_covering_face',
                            'description': 'Hand detected near face',
                            'severity': 'low',
                            'hand_positions': hand_landmark_points
                        })

                # Optional: lightweight debug (once per second)
                # if int(datetime.now().timestamp()) % 1 == 0:
                #     print({
                #         "mo": round(m_out, 3),
                #         "mi": round(m_in, 3),
                #         "conf": round(confidence, 3),
                #         "votes": {
                #             "outer": speech_metrics.get("outer_speaking"),
                #             "inner": speech_metrics.get("inner_speaking"),
                #             "dist":  speech_metrics.get("distance_speaking")
                #         },
                #         "thr": {
                #             "out": round(self.speech_state.thr_out, 3),
                #             "in":  round(self.speech_state.thr_in, 3),
                #             "dist_norm": round(self.speech_state.thr_dist, 3),
                #         }
                #     })

        # Convert numpy types before returning
        return self.convert_numpy_types(violations)

    def create_annotated_frame(self, frame, violations):
        annotated_frame = frame.copy()

        for violation in violations:
            if 'bounding_boxes' in violation:
                bboxes = violation['bounding_boxes']
                violation_type = violation['type']

                if violation_type == 'multiple_persons':
                    color = (0, 255, 255)  # Yellow
                    label = "MULTIPLE PEOPLE"
                elif violation_type == 'unauthorized_device':
                    color = (0, 0, 255)    # Red
                    label = "PHONE DETECTED"
                elif violation_type == 'empty_chair':
                    color = (0, 165, 255)  # Orange
                    label = "EMPTY CHAIR"
                elif violation_type == 'no_person':
                    color = (128, 0, 128)  # Purple
                    label = "NO PERSON"
                else:
                    color = (255, 0, 0)    # Blue
                    label = violation_type.upper()

                for bbox in bboxes:
                    x1, y1, x2, y2 = map(int, bbox[:4])
                    cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
                    cv2.putText(annotated_frame, label, (x1, y1 - 10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        if violations:
            status_text = f"VIOLATIONS: {len(violations)}"
            cv2.rectangle(annotated_frame, (10, 10), (300, 50), (0, 0, 0), -1)
            cv2.putText(annotated_frame, status_text, (20, 35),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        else:
            status_text = "STATUS: OK"
            cv2.rectangle(annotated_frame, (10, 10), (200, 50), (0, 0, 0), -1)
            cv2.putText(annotated_frame, status_text, (20, 35),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        return annotated_frame

    def encode_frame(self, frame):
        try:
            _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            img_base64 = base64.b64encode(buffer).decode('utf-8')
            return f"data:image/jpeg;base64,{img_base64}"
        except Exception as e:
            print(f"Error encoding frame: {e}")
            return None
