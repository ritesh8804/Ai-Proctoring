import logging
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
import csv

@dataclass
class DetectionMetrics:
    """Structured detection metrics for analysis"""
    timestamp: float
    user_id: str
    violation_type: str
    triggered: bool
    confidence: float
    raw_metrics: Dict[str, Any]
    threshold_used: Dict[str, Any]
    duration_ms: Optional[float] = None
    false_positive_likely: bool = False

class ProfessionalDetectionLogger:
    """
    Professional logging system for AI detection analysis and tuning
    """
    
    def __init__(self, log_dir: str = "./logs/detection"):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        # Setup structured logging
        self.logger = logging.getLogger("detection_analysis")
        self.logger.setLevel(logging.INFO)
        
        # Create handlers if not already present
        if not self.logger.handlers:
            # JSON log handler for machine analysis
            json_handler = logging.FileHandler(
                self.log_dir / f"detection_metrics_{datetime.now().strftime('%Y%m%d')}.jsonl"
            )
            json_formatter = logging.Formatter('%(message)s')
            json_handler.setFormatter(json_formatter)
            
            # Human readable log handler
            readable_handler = logging.FileHandler(
                self.log_dir / f"detection_readable_{datetime.now().strftime('%Y%m%d')}.log"
            )
            readable_formatter = logging.Formatter(
                '%(asctime)s - %(levelname)s - %(message)s'
            )
            readable_handler.setFormatter(readable_formatter)
            
            self.logger.addHandler(json_handler)
            self.logger.addHandler(readable_handler)
        
        # CSV file for easy analysis
        self.csv_file = self.log_dir / f"detection_analysis_{datetime.now().strftime('%Y%m%d')}.csv"
        self._init_csv()
    
    def _init_csv(self):
        """Initialize CSV file with headers"""
        if not self.csv_file.exists():
            with open(self.csv_file, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([
                    'timestamp', 'datetime', 'user_id', 'violation_type', 
                    'triggered', 'confidence', 'duration_ms', 'false_positive_likely',
                    'speech_mar_outer', 'speech_mar_inner', 'speech_variance',
                    'head_movement_std', 'gaze_deviation', 'threshold_enter', 'threshold_exit'
                ])
    
    def log_speech_detection(self, user_id: str, mar_outer: float, mar_inner: float, 
                           variance: float, triggered: bool, confidence: float = 0.0,
                           thresholds: Dict = None, duration_ms: float = None):
        """Log speech detection metrics"""
        
        # Analyze for potential false positive
        false_positive_likely = self._analyze_speech_false_positive(
            mar_outer, mar_inner, variance, triggered
        )
        
        metrics = DetectionMetrics(
            timestamp=time.time(),
            user_id=user_id,
            violation_type="speaking",
            triggered=triggered,
            confidence=confidence,
            raw_metrics={
                "mar_outer": mar_outer,
                "mar_inner": mar_inner,
                "variance": variance
            },
            threshold_used=thresholds or {},
            duration_ms=duration_ms,
            false_positive_likely=false_positive_likely
        )
        
        self._log_metrics(metrics)
        
        # Log human readable format
        if triggered:
            self.logger.info(
                f"SPEECH VIOLATION - User: {user_id}, MAR_Outer: {mar_outer:.3f}, "
                f"MAR_Inner: {mar_inner:.3f}, Variance: {variance:.4f}, "
                f"Duration: {duration_ms}ms, Confidence: {confidence:.2f}, "
                f"Likely_FP: {false_positive_likely}"
            )
    
    def log_head_movement(self, user_id: str, movement_std: float, yaw: float, 
                         pitch: float, roll: float, triggered: bool, 
                         confidence: float = 0.0, thresholds: Dict = None, 
                         duration_ms: float = None):
        """Log head movement detection metrics"""
        
        false_positive_likely = self._analyze_head_movement_false_positive(
            movement_std, yaw, pitch, roll, triggered
        )
        
        metrics = DetectionMetrics(
            timestamp=time.time(),
            user_id=user_id,
            violation_type="head_movement",
            triggered=triggered,
            confidence=confidence,
            raw_metrics={
                "movement_std": movement_std,
                "yaw": yaw,
                "pitch": pitch,
                "roll": roll
            },
            threshold_used=thresholds or {},
            duration_ms=duration_ms,
            false_positive_likely=false_positive_likely
        )
        
        self._log_metrics(metrics)
        
        if triggered:
            self.logger.info(
                f"HEAD MOVEMENT VIOLATION - User: {user_id}, Std: {movement_std:.2f}, "
                f"Yaw: {yaw:.1f}°, Pitch: {pitch:.1f}°, Roll: {roll:.1f}°, "
                f"Duration: {duration_ms}ms, Confidence: {confidence:.2f}, "
                f"Likely_FP: {false_positive_likely}"
            )
    
    def log_gaze_detection(self, user_id: str, deviation: float, left_dev: float,
                          right_dev: float, triggered: bool, confidence: float = 0.0,
                          thresholds: Dict = None, duration_ms: float = None):
        """Log gaze detection metrics"""
        
        false_positive_likely = self._analyze_gaze_false_positive(
            deviation, left_dev, right_dev, triggered
        )
        
        metrics = DetectionMetrics(
            timestamp=time.time(),
            user_id=user_id,
            violation_type="looking_away",
            triggered=triggered,
            confidence=confidence,
            raw_metrics={
                "average_deviation": deviation,
                "left_deviation": left_dev,
                "right_deviation": right_dev
            },
            threshold_used=thresholds or {},
            duration_ms=duration_ms,
            false_positive_likely=false_positive_likely
        )
        
        self._log_metrics(metrics)
        
        if triggered:
            self.logger.info(
                f"GAZE VIOLATION - User: {user_id}, Deviation: {deviation:.2f}, "
                f"Left: {left_dev:.2f}, Right: {right_dev:.2f}, "
                f"Duration: {duration_ms}ms, Confidence: {confidence:.2f}, "
                f"Likely_FP: {false_positive_likely}"
            )
    
    def log_object_detection(self, user_id: str, object_type: str, confidence: float,
                           bbox: Dict, triggered: bool, thresholds: Dict = None):
        """Log object detection metrics"""
        
        metrics = DetectionMetrics(
            timestamp=time.time(),
            user_id=user_id,
            violation_type=f"{object_type}_detected",
            triggered=triggered,
            confidence=confidence,
            raw_metrics={
                "object_type": object_type,
                "bbox": bbox
            },
            threshold_used=thresholds or {},
            false_positive_likely=confidence < 0.6  # Low confidence suggests FP
        )
        
        self._log_metrics(metrics)
        
        if triggered:
            self.logger.info(
                f"OBJECT VIOLATION - User: {user_id}, Object: {object_type}, "
                f"Confidence: {confidence:.2f}, BBox: {bbox}"
            )
    
    def _log_metrics(self, metrics: DetectionMetrics):
        """Log structured metrics to JSON and CSV"""
        
        # JSON log for machine processing
        json_data = asdict(metrics)
        json_data['datetime'] = datetime.fromtimestamp(metrics.timestamp).isoformat()
        
        # Log as JSON line
        json_handler = next(h for h in self.logger.handlers if 'jsonl' in str(h.baseFilename))
        json_handler.emit(logging.LogRecord(
            name=self.logger.name,
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg=json.dumps(json_data),
            args=(),
            exc_info=None
        ))
        
        # CSV log for easy analysis
        self._append_to_csv(metrics)
    
    def _append_to_csv(self, metrics: DetectionMetrics):
        """Append metrics to CSV file"""
        try:
            with open(self.csv_file, 'a', newline='') as f:
                writer = csv.writer(f)
                
                # Extract specific metrics for CSV
                raw = metrics.raw_metrics
                thresh = metrics.threshold_used
                
                writer.writerow([
                    metrics.timestamp,
                    datetime.fromtimestamp(metrics.timestamp).isoformat(),
                    metrics.user_id,
                    metrics.violation_type,
                    metrics.triggered,
                    metrics.confidence,
                    metrics.duration_ms,
                    metrics.false_positive_likely,
                    raw.get('mar_outer', ''),
                    raw.get('mar_inner', ''),
                    raw.get('variance', ''),
                    raw.get('movement_std', ''),
                    raw.get('average_deviation', ''),
                    thresh.get('enter_threshold', ''),
                    thresh.get('exit_threshold', '')
                ])
        except Exception as e:
            self.logger.error(f"Failed to write CSV: {e}")
    
    def _analyze_speech_false_positive(self, mar_outer: float, mar_inner: float, 
                                     variance: float, triggered: bool) -> bool:
        """Analyze if speech detection is likely a false positive"""
        if not triggered:
            return False
        
        # Heuristics for false positives
        false_positive_indicators = [
            mar_outer < 0.35 and triggered,  # Very low MAR but still triggered
            variance < 0.001,  # Very low variance suggests static mouth
            mar_inner < 0.15 and mar_outer > 0.30,  # Inconsistent ratios
        ]
        
        return sum(false_positive_indicators) >= 2
    
    def _analyze_head_movement_false_positive(self, movement_std: float, yaw: float,
                                            pitch: float, roll: float, triggered: bool) -> bool:
        """Analyze if head movement detection is likely a false positive"""
        if not triggered:
            return False
        
        false_positive_indicators = [
            movement_std < 15.0 and triggered,  # Low movement but triggered
            abs(yaw) < 10 and abs(pitch) < 10 and abs(roll) < 10,  # Minimal actual movement
            movement_std > 50.0,  # Extremely high (likely noise)
        ]
        
        return sum(false_positive_indicators) >= 2
    
    def _analyze_gaze_false_positive(self, deviation: float, left_dev: float,
                                   right_dev: float, triggered: bool) -> bool:
        """Analyze if gaze detection is likely a false positive"""
        if not triggered:
            return False
        
        false_positive_indicators = [
            deviation < 0.45 and triggered,  # Low deviation but triggered
            abs(left_dev - right_dev) > 0.5,  # Inconsistent eye tracking
            deviation > 1.0,  # Extremely high (likely tracking error)
        ]
        
        return sum(false_positive_indicators) >= 2
    
    def generate_analysis_report(self, hours_back: int = 24) -> Dict[str, Any]:
        """Generate analysis report for the last N hours"""
        
        cutoff_time = time.time() - (hours_back * 3600)
        
        # Read recent data from CSV
        analysis_data = {
            'total_detections': 0,
            'violations_by_type': {},
            'false_positive_rate': {},
            'avg_confidence': {},
            'threshold_recommendations': {}
        }
        
        try:
            with open(self.csv_file, 'r') as f:
                reader = csv.DictReader(f)
                
                for row in reader:
                    if float(row['timestamp']) < cutoff_time:
                        continue
                    
                    analysis_data['total_detections'] += 1
                    
                    violation_type = row['violation_type']
                    triggered = row['triggered'].lower() == 'true'
                    false_positive = row['false_positive_likely'].lower() == 'true'
                    
                    if violation_type not in analysis_data['violations_by_type']:
                        analysis_data['violations_by_type'][violation_type] = {
                            'total': 0, 'triggered': 0, 'false_positives': 0
                        }
                    
                    analysis_data['violations_by_type'][violation_type]['total'] += 1
                    
                    if triggered:
                        analysis_data['violations_by_type'][violation_type]['triggered'] += 1
                        
                        if false_positive:
                            analysis_data['violations_by_type'][violation_type]['false_positives'] += 1
            
            # Calculate rates
            for vtype, data in analysis_data['violations_by_type'].items():
                if data['triggered'] > 0:
                    fp_rate = data['false_positives'] / data['triggered']
                    analysis_data['false_positive_rate'][vtype] = fp_rate
                    
                    # Generate threshold recommendations
                    if fp_rate > 0.3:  # High false positive rate
                        analysis_data['threshold_recommendations'][vtype] = "INCREASE_THRESHOLD"
                    elif fp_rate < 0.1 and data['triggered'] < 5:  # Very low violations
                        analysis_data['threshold_recommendations'][vtype] = "DECREASE_THRESHOLD"
                    else:
                        analysis_data['threshold_recommendations'][vtype] = "OPTIMAL"
        
        except Exception as e:
            self.logger.error(f"Failed to generate analysis report: {e}")
        
        return analysis_data
    
    def log_threshold_change(self, parameter: str, old_value: float, new_value: float, 
                           reason: str):
        """Log threshold parameter changes"""
        self.logger.info(
            f"THRESHOLD CHANGE - Parameter: {parameter}, "
            f"Old: {old_value}, New: {new_value}, Reason: {reason}"
        )

# Global logger instance
detection_logger = ProfessionalDetectionLogger()