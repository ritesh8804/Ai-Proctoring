import base64
import json
import cv2
import numpy as np
from datetime import datetime, timezone
from typing import List, Optional
from io import BytesIO
from PIL import Image
from proctoring_service import ProctoringService

class Violation:
    def __init__(self, type: str, description: str, severity: str = "medium", 
                 confidence: float = None, bounding_boxes: List = None, metrics: dict = None):
        self.type = type
        self.description = description
        self.severity = severity
        # Only use default confidence if not provided - calculate from metrics if available
        if confidence is None:
            # Try to calculate confidence from metrics
            if metrics:
                if 'confidence' in metrics:
                    self.confidence = float(metrics['confidence'])
                elif type == 'speaking' and 'mar_outer' in metrics:
                    # Calculate confidence from speech metrics
                    mar_outer = metrics.get('mar_outer', 0)
                    mar_inner = metrics.get('mar_inner', 0)
                    lip_dist = metrics.get('lip_distance', 0)
                    # Normalize to 0-1 range
                    conf = min(1.0, (mar_outer / 0.3 + mar_inner / 0.2 + lip_dist / 10.0) / 3.0)
                    self.confidence = max(0.3, min(0.95, conf))
                else:
                    self.confidence = 0.7  # Default for other types
            else:
                self.confidence = 0.7  # Default if no metrics
        else:
            self.confidence = confidence
        self.bounding_boxes = bounding_boxes or []
        self.metrics = metrics or {}
        self.timestamp = datetime.now(timezone.utc).isoformat()

class ProctoringEngine:
    def __init__(self):
        self.proctoring_service = ProctoringService()
    
    async def analyze_frame(self, frame_data: str, user_id: str = None) -> List[Violation]:
        """Analyze frame using the full proctoring service"""
        try:
            # Validate frame first
            frame = self.decode_frame(frame_data)
            if frame is None:
                return []
            
            # Skip black/empty frames
            frame_mean = np.mean(frame)
            if frame_mean < 15:
                return []
            
            violations_data = await self.proctoring_service.process_frame(frame_data, user_id=user_id)
            
            if not violations_data:
                return []
            
            violations = []
            for v_data in violations_data:
                violation = Violation(
                    type=v_data.get('type', 'unknown'),
                    description=v_data.get('description', ''),
                    severity=v_data.get('severity', 'medium'),
                    confidence=v_data.get('confidence', 0.8),
                    bounding_boxes=v_data.get('bounding_boxes', []),
                    metrics=v_data.get('speech_metrics') or v_data.get('gaze_metrics') or v_data.get('head_metrics') or {}
                )
                violations.append(violation)
            
            return violations
        except Exception:
            return []
    
    def decode_frame(self, frame_data: str):
        """Decode base64 frame data to OpenCV format"""
        try:
            if ',' in frame_data:
                frame_data = frame_data.split(',')[1]
            img_data = base64.b64decode(frame_data)
            img = Image.open(BytesIO(img_data)).convert('RGB')
            return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        except Exception:
            return None
    
    def create_annotated_frame(self, frame, violations: List[Violation]):
        """Create annotated frame with violation indicators"""
        if frame is None:
            return None
        
        annotated_frame = frame.copy()
        
        for violation in violations:
            if violation.bounding_boxes:
                for bbox in violation.bounding_boxes:
                    if isinstance(bbox, dict):
                        x1, y1, x2, y2 = bbox.get('x1', 0), bbox.get('y1', 0), bbox.get('x2', 0), bbox.get('y2', 0)
                    else:
                        x1, y1, x2, y2 = bbox[:4]
                    
                    # Color based on severity
                    color = (0, 0, 255) if violation.severity == 'critical' else \
                           (0, 165, 255) if violation.severity == 'high' else \
                           (0, 255, 255) if violation.severity == 'medium' else (255, 0, 0)
                    
                    cv2.rectangle(annotated_frame, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
                    cv2.putText(annotated_frame, violation.type.upper(), (int(x1), int(y1)-10), 
                              cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        
        # Add violation count overlay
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
    
    def create_clean_monitoring_frame(self, frame):
        """Create clean frame with minimal monitoring overlay for student view"""
        if frame is None:
            return None, False
        
        try:
            # Use YOLO to detect person (but don't show bounding boxes)
            results = self.proctoring_service.yolo.predict(frame, imgsz=640, conf=0.3, verbose=False)[0]
            
            person_detected = False
            clean_frame = frame.copy()
            
            for box in results.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                class_name = results.names[cls_id]
                
                if class_name == 'person' and conf >= 0.15:  # Lower threshold
                    person_detected = True
                    break
            
            # Add minimal status indicator only
            status_text = "MONITORING" if person_detected else "NO PERSON"
            color = (0, 255, 0) if person_detected else (0, 0, 255)
            cv2.circle(clean_frame, (30, 30), 8, color, -1)
            cv2.putText(clean_frame, status_text, (50, 35), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
            
            return clean_frame, person_detected
        except Exception:
            return frame, False
    
    def encode_frame(self, frame):
        """Encode frame to base64"""
        try:
            if frame is None:
                return None
            _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            encoded = base64.b64encode(buffer).decode('utf-8')
            return encoded
        except Exception:
            return None

proctoring_engine = ProctoringEngine()