import cv2
import numpy as np
import random
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class AntiSpoofingDetector:
    """Anti-spoofing detector using challenge-response mechanism"""
    
    def __init__(self):
        self.current_challenge = None
        self.challenge_start_time = None
        self.challenge_duration = 5.0  # seconds
        self.challenges = ['turn_left', 'turn_right', 'nod_up', 'nod_down']
        
    def start_challenge(self):
        """Start a new liveness challenge"""
        self.current_challenge = random.choice(self.challenges)
        self.challenge_start_time = datetime.now()
        logger.info(f"Started liveness challenge: {self.current_challenge}")
        return self.current_challenge
    
    def process_challenge_frame(self, frame):
        """Process frame during challenge"""
        if self.current_challenge is None:
            return {'status': 'no_challenge', 'message': 'No active challenge'}
        
        # Simple challenge validation (in production, use more sophisticated detection)
        elapsed = (datetime.now() - self.challenge_start_time).total_seconds()
        
        if elapsed > self.challenge_duration:
            # Challenge completed
            challenge_type = self.current_challenge
            self.current_challenge = None
            return {
                'status': 'completed',
                'challenge_type': challenge_type,
                'message': 'Challenge completed successfully'
            }
        
        return {
            'status': 'in_progress',
            'challenge_type': self.current_challenge,
            'remaining_time': self.challenge_duration - elapsed,
            'message': f'Continue {self.current_challenge}'
        }
    
    def validate_liveness(self, frame):
        """Basic liveness validation"""
        # Simple texture analysis for liveness detection
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Calculate image quality metrics
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        
        # Basic liveness score (higher = more likely to be live)
        liveness_score = min(laplacian_var / 100.0, 1.0)
        
        return {
            'is_live': liveness_score > 0.3,
            'confidence': liveness_score,
            'metrics': {
                'laplacian_variance': laplacian_var,
                'liveness_score': liveness_score
            }
        }