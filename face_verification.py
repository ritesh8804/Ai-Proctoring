import cv2
import numpy as np
import face_recognition
import base64
from io import BytesIO
from PIL import Image
import logging
from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass
import time
import json

logger = logging.getLogger(__name__)

@dataclass
class FaceVerificationResult:
    """Result of face verification process"""
    verified: bool
    confidence: float
    similarity_score: float
    face_detected: bool
    reference_face_count: int
    current_face_count: int
    verification_time: float
    error_message: Optional[str] = None

class FaceVerificationEngine:
    """
    Professional face verification system for exam security
    Verifies student identity during ongoing exams
    Enhanced for low-light conditions
    """
    
    def __init__(self):
        self.verification_threshold = 0.6  # Configurable threshold
        self.face_detection_model = "cnn"  # CNN model for better low-light performance
        self.enable_low_light_enhancement = True  # Enable low-light enhancement
        
    def encode_reference_face(self, image_data: str) -> Optional[np.ndarray]:
        """
        Encode reference face from base64 image data
        Returns face encoding or None if no face detected
        """
        try:
            # Decode image
            frame = self._decode_image(image_data)
            if frame is None:
                return None
            
            # Preprocess image for low-light conditions
            processed_frame, is_low_light = self._preprocess_image(frame)
            
            # Convert to RGB
            rgb_frame = cv2.cvtColor(processed_frame, cv2.COLOR_BGR2RGB)
            
            # Try with CNN model first (better for low-light), fallback to HOG if needed
            face_locations = face_recognition.face_locations(rgb_frame, model=self.face_detection_model)
            
            # If no face detected and low-light, try with HOG as fallback
            if not face_locations and is_low_light:
                logger.info("Trying HOG model as fallback for low-light image")
                face_locations = face_recognition.face_locations(rgb_frame, model="hog")
            
            if not face_locations:
                logger.warning("No face detected in reference image")
                return None
            
            if len(face_locations) > 1:
                logger.warning(f"Multiple faces detected in reference image: {len(face_locations)}")
                # Use the largest face (first one returned by face_recognition)
            
            # Get face encoding
            face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)
            
            if face_encodings:
                return face_encodings[0]
            
            return None
            
        except Exception as e:
            logger.error(f"Error encoding reference face: {e}")
            return None
    
    def verify_face_live(self, reference_encoding: np.ndarray, current_image: str) -> FaceVerificationResult:
        """
        Verify current face against reference encoding
        Enhanced for low-light conditions
        """
        start_time = time.time()
        
        try:
            # Decode current image
            frame = self._decode_image(current_image)
            if frame is None:
                return FaceVerificationResult(
                    verified=False,
                    confidence=0.0,
                    similarity_score=0.0,
                    face_detected=False,
                    reference_face_count=1,
                    current_face_count=0,
                    verification_time=time.time() - start_time,
                    error_message="Failed to decode image"
                )
            
            # Preprocess image for low-light conditions
            processed_frame, is_low_light = self._preprocess_image(frame)
            
            # Convert to RGB
            rgb_frame = cv2.cvtColor(processed_frame, cv2.COLOR_BGR2RGB)
            
            # Find faces in current image - try CNN first (better for low-light)
            face_locations = face_recognition.face_locations(rgb_frame, model=self.face_detection_model)
            current_face_count = len(face_locations)
            
            # If no face detected and low-light, try with HOG as fallback
            if current_face_count == 0 and is_low_light:
                logger.info("Trying HOG model as fallback for low-light image")
                face_locations = face_recognition.face_locations(rgb_frame, model="hog")
                current_face_count = len(face_locations)
            
            if current_face_count == 0:
                return FaceVerificationResult(
                    verified=False,
                    confidence=0.0,
                    similarity_score=0.0,
                    face_detected=False,
                    reference_face_count=1,
                    current_face_count=0,
                    verification_time=time.time() - start_time,
                    error_message="No face detected in current image"
                )
            
            if current_face_count > 1:
                return FaceVerificationResult(
                    verified=False,
                    confidence=0.0,
                    similarity_score=0.0,
                    face_detected=True,
                    reference_face_count=1,
                    current_face_count=current_face_count,
                    verification_time=time.time() - start_time,
                    error_message=f"Multiple faces detected: {current_face_count}"
                )
            
            # Get encoding for current face
            current_encodings = face_recognition.face_encodings(rgb_frame, face_locations)
            
            if not current_encodings:
                return FaceVerificationResult(
                    verified=False,
                    confidence=0.0,
                    similarity_score=0.0,
                    face_detected=True,
                    reference_face_count=1,
                    current_face_count=1,
                    verification_time=time.time() - start_time,
                    error_message="Failed to encode current face"
                )
            
            current_encoding = current_encodings[0]
            
            # Calculate face distance (lower = more similar)
            face_distance = face_recognition.face_distance([reference_encoding], current_encoding)[0]
            
            # Convert distance to similarity score (0-1, higher = more similar)
            similarity_score = 1 - face_distance
            
            # Determine if verified based on threshold
            verified = similarity_score >= self.verification_threshold
            
            # Calculate confidence based on how far from threshold
            if verified:
                confidence = min(0.99, similarity_score + (similarity_score - self.verification_threshold) * 0.5)
            else:
                confidence = max(0.01, similarity_score - (self.verification_threshold - similarity_score) * 0.5)
            
            verification_time = time.time() - start_time
            
            return FaceVerificationResult(
                verified=verified,
                confidence=confidence,
                similarity_score=similarity_score,
                face_detected=True,
                reference_face_count=1,
                current_face_count=1,
                verification_time=verification_time
            )
            
        except Exception as e:
            logger.error(f"Face verification error: {e}")
            return FaceVerificationResult(
                verified=False,
                confidence=0.0,
                similarity_score=0.0,
                face_detected=False,
                reference_face_count=1,
                current_face_count=0,
                verification_time=time.time() - start_time,
                error_message=str(e)
            )
    
    def batch_verify_faces(self, reference_encoding: np.ndarray, image_list: list) -> Dict[str, FaceVerificationResult]:
        """
        Verify multiple images against reference encoding
        Returns dict with image_id -> verification result
        """
        results = {}
        
        for i, image_data in enumerate(image_list):
            image_id = f"image_{i}"
            results[image_id] = self.verify_face_live(reference_encoding, image_data)
        
        return results
    
    def get_verification_accuracy_metrics(self, results: list) -> Dict[str, Any]:
        """
        Calculate accuracy metrics from verification results
        """
        if not results:
            return {
                "total_verifications": 0,
                "successful_verifications": 0,
                "accuracy_rate": 0.0,
                "average_confidence": 0.0,
                "average_similarity": 0.0,
                "average_verification_time": 0.0
            }
        
        total = len(results)
        successful = sum(1 for r in results if r.verified)
        
        avg_confidence = np.mean([r.confidence for r in results])
        avg_similarity = np.mean([r.similarity_score for r in results])
        avg_time = np.mean([r.verification_time for r in results])
        
        return {
            "total_verifications": total,
            "successful_verifications": successful,
            "accuracy_rate": successful / total if total > 0 else 0.0,
            "average_confidence": float(avg_confidence),
            "average_similarity": float(avg_similarity),
            "average_verification_time": float(avg_time),
            "face_detection_rate": sum(1 for r in results if r.face_detected) / total if total > 0 else 0.0
        }
    
    def _decode_image(self, base64_str: str) -> Optional[np.ndarray]:
        """Decode base64 image to numpy array"""
        try:
            if ',' in base64_str:
                base64_str = base64_str.split(',')[1]
            
            img_data = base64.b64decode(base64_str)
            img = Image.open(BytesIO(img_data)).convert('RGB')
            return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        except Exception as e:
            logger.error(f"Image decode error: {e}")
            return None
    
    def set_verification_threshold(self, threshold: float):
        """Set verification threshold (0.0 to 1.0)"""
        if 0.0 <= threshold <= 1.0:
            self.verification_threshold = threshold
            logger.info(f"Verification threshold set to {threshold}")
        else:
            logger.warning(f"Invalid threshold {threshold}, must be between 0.0 and 1.0")
    
    def _enhance_low_light(self, image: np.ndarray) -> np.ndarray:
        """
        Enhance image for low-light conditions using multiple techniques
        """
        enhanced = image.copy()
        
        # Convert to LAB color space for better luminance handling
        lab = cv2.cvtColor(enhanced, cv2.COLOR_BGR2LAB)
        l_channel, a, b = cv2.split(lab)
        
        # Calculate brightness to determine if enhancement is needed
        brightness = np.mean(l_channel)
        
        # Apply CLAHE (Contrast Limited Adaptive Histogram Equalization) to L channel
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
        l_channel_enhanced = clahe.apply(l_channel)
        
        # If image is very dark, apply additional gamma correction
        if brightness < 50:
            # Gamma correction for very dark images
            gamma = 1.5
            inv_gamma = 1.0 / gamma
            table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in np.arange(0, 256)]).astype("uint8")
            l_channel_enhanced = cv2.LUT(l_channel_enhanced, table)
        
        # Merge channels back
        lab_enhanced = cv2.merge([l_channel_enhanced, a, b])
        enhanced = cv2.cvtColor(lab_enhanced, cv2.COLOR_LAB2BGR)
        
        # Apply bilateral filter for noise reduction while preserving edges
        enhanced = cv2.bilateralFilter(enhanced, 9, 75, 75)
        
        # Adaptive brightness adjustment
        if brightness < 80:
            # Increase brightness for dark images
            alpha = 1.2  # Contrast control
            beta = 30    # Brightness control
            enhanced = cv2.convertScaleAbs(enhanced, alpha=alpha, beta=beta)
        
        return enhanced
    
    def _preprocess_image(self, image: np.ndarray) -> Tuple[np.ndarray, bool]:
        """
        Preprocess image for face detection
        Returns (processed_image, is_low_light)
        """
        # Convert to grayscale to check brightness
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        brightness = np.mean(gray)
        
        is_low_light = brightness < 100
        
        if self.enable_low_light_enhancement and is_low_light:
            enhanced = self._enhance_low_light(image)
            return enhanced, True
        
        return image, False

# Global face verification engine
face_verification_engine = FaceVerificationEngine()