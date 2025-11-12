import os
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

class Settings(BaseModel):
    # Application
    app_name: str = "AI Proctoring System"
    version: str = "1.0.0"
    debug: bool = False
    
     # Database - MSSQL Configuration
    database_url: str = os.getenv(
        'DATABASE_URL',
        'mssql+aioodbc://sa:YourPassword@localhost:1433/proctoring?driver=ODBC+Driver+17+for+SQL+Server'
    )
    # # Database
    # database_url: str = "sqlite+aiosqlite:///./proctoring.db"
    # redis_url: Optional[str] = None
    
    # Security
    secret_key: str = "change-this-in-production"
    jwt_secret: str = "change-this-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    
    # CORS
    cors_origins: List[str] = ["http://localhost:3000", "http://localhost:4200"]
    
    # File Upload
    upload_path: str = "./uploads"
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    
    # AI Configuration
    face_recognition_threshold: float = 0.85
    anti_spoofing_enabled: bool = True
    violation_sensitivity: str = "medium"
    
    # Professional Detection Thresholds
    detection_thresholds: dict = {
        # Service Enable/Disable Flags
        'services_enabled': {
            'speech_detection': True,
            'head_movement_detection': True,
            'gaze_detection': True,
            'object_detection': True,
            'phone_detection': True,
            'multiple_person_detection': True,
            'no_person_detection': True,
            'hand_covering_detection': True
        },
        
        # Speech Detection
        'speech_mar_outer_enter': 0.32,      # Higher threshold to reduce false positives
        'speech_mar_outer_exit': 0.24,       # Exit threshold for hysteresis
        'speech_mar_inner_enter': 0.20,      # Inner mouth threshold
        'speech_variance_min': 0.002,        # Minimum variance for speech activity
        'speech_min_duration_ms': 1500,      # Minimum duration before flagging
        
        # Head Movement Detection  
        'head_movement_std_enter': 40.0,     # Much higher threshold to reduce false positives
        'head_movement_std_exit': 30.0,      # Exit threshold
        'head_min_duration_ms': 3000,        # Longer minimum duration
        
        # Gaze Detection
        'gaze_deviation_enter': 0.40,        # More lenient gaze threshold
        'gaze_deviation_exit': 0.30,         # Exit threshold
        'gaze_min_duration_ms': 2500,        # Longer duration for gaze violations
        
        # Object Detection Confidence
        'person_confidence': 0.60,           # Person detection confidence
        'phone_confidence': 0.45,            # Phone detection confidence
        'object_confidence': 0.50,           # Suspicious objects
        
        # Temporal Filtering
        'violation_cooldown_seconds': {
            'speaking': 15,
            'head_movement': 8, 
            'looking_away': 5,
            'phone_detected': 20,
            'multiple_persons': 12
        }
    }
    
    # Email
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    
    # Rate Limiting
    rate_limit_requests: int = 100
    rate_limit_window: int = 900  # 15 minutes
    
    # WebSocket
    ws_max_connections: int = 1000
    ws_heartbeat_interval: int = 30000
    
    # Monitoring
    enable_analytics: bool = True
    log_level: str = "info"
    sentry_dsn: Optional[str] = None
    
    def __init__(self, **kwargs):
        # Load from environment variables
        env_data = {
            'app_name': os.getenv('APP_NAME', 'AI Proctoring System'),
            'version': os.getenv('VERSION', '1.0.0'),
            'debug': os.getenv('DEBUG', 'false').lower() == 'true',
            'database_url': os.getenv('DATABASE_URL', 'mssql+aioodbc:///?odbc_connect=DRIVER%3D%7BODBC+Driver+17+for+SQL+Server%7D%3BSERVER%3Dlpc%3A.%3BTrusted_Connection%3Dyes%3BDATABASE%3Dproctoring%3BEncrypt%3Dno%3BTrustServerCertificate%3Dyes'),
            # 'database_url': os.getenv('DATABASE_URL', 'sqlite+aiosqlite:///./proctoring.db'),
            'redis_url': os.getenv('REDIS_URL'),
            'secret_key': os.getenv('SECRET_KEY', 'change-this-in-production'),
            'jwt_secret': os.getenv('JWT_SECRET', 'change-this-in-production'),
            'jwt_algorithm': os.getenv('JWT_ALGORITHM', 'HS256'),
            'access_token_expire_minutes': int(os.getenv('ACCESS_TOKEN_EXPIRE_MINUTES', '480')),
            'cors_origins': os.getenv('CORS_ORIGINS', 'http://localhost:3000,http://localhost:4200').split(','),
            'upload_path': os.getenv('UPLOAD_PATH', './uploads'),
            'max_file_size': int(os.getenv('MAX_FILE_SIZE', '10485760')),
            'face_recognition_threshold': float(os.getenv('FACE_RECOGNITION_THRESHOLD', '0.85')),
            'anti_spoofing_enabled': os.getenv('ANTI_SPOOFING_ENABLED', 'true').lower() == 'true',
            'violation_sensitivity': os.getenv('VIOLATION_SENSITIVITY', 'medium'),
            'detection_thresholds': {
                'services_enabled': {
                    'speech_detection': os.getenv('SPEECH_DETECTION_ENABLED', 'true').lower() == 'true',
                    'head_movement_detection': os.getenv('HEAD_MOVEMENT_DETECTION_ENABLED', 'true').lower() == 'true',
                    'gaze_detection': os.getenv('GAZE_DETECTION_ENABLED', 'true').lower() == 'true',
                    'object_detection': os.getenv('OBJECT_DETECTION_ENABLED', 'true').lower() == 'true',
                    'phone_detection': os.getenv('PHONE_DETECTION_ENABLED', 'true').lower() == 'true',
                    'multiple_person_detection': os.getenv('MULTIPLE_PERSON_DETECTION_ENABLED', 'true').lower() == 'true',
                    'no_person_detection': os.getenv('NO_PERSON_DETECTION_ENABLED', 'true').lower() == 'true',
                    'hand_covering_detection': os.getenv('HAND_COVERING_DETECTION_ENABLED', 'true').lower() == 'true'
                },
                'speech_mar_outer_enter': float(os.getenv('SPEECH_MAR_OUTER_ENTER', '0.32')),
                'speech_mar_outer_exit': float(os.getenv('SPEECH_MAR_OUTER_EXIT', '0.24')),
                'speech_mar_inner_enter': float(os.getenv('SPEECH_MAR_INNER_ENTER', '0.20')),
                'speech_variance_min': float(os.getenv('SPEECH_VARIANCE_MIN', '0.002')),
                'speech_min_duration_ms': int(os.getenv('SPEECH_MIN_DURATION_MS', '1500')),
                'head_movement_std_enter': float(os.getenv('HEAD_MOVEMENT_STD_ENTER', '40.0')),
                'head_movement_std_exit': float(os.getenv('HEAD_MOVEMENT_STD_EXIT', '30.0')),
                'head_min_duration_ms': int(os.getenv('HEAD_MIN_DURATION_MS', '3000')),
                'gaze_deviation_enter': float(os.getenv('GAZE_DEVIATION_ENTER', '0.40')),
                'gaze_deviation_exit': float(os.getenv('GAZE_DEVIATION_EXIT', '0.30')),
                'gaze_min_duration_ms': int(os.getenv('GAZE_MIN_DURATION_MS', '2500')),
                'person_confidence': float(os.getenv('PERSON_CONFIDENCE', '0.60')),
                'phone_confidence': float(os.getenv('PHONE_CONFIDENCE', '0.45')),
                'object_confidence': float(os.getenv('OBJECT_CONFIDENCE', '0.50')),
                'violation_cooldown_seconds': {
                    'speaking': int(os.getenv('SPEAKING_COOLDOWN_SEC', '15')),
                    'head_movement': int(os.getenv('HEAD_MOVEMENT_COOLDOWN_SEC', '8')),
                    'looking_away': int(os.getenv('LOOKING_AWAY_COOLDOWN_SEC', '5')),
                    'phone_detected': int(os.getenv('PHONE_DETECTED_COOLDOWN_SEC', '20')),
                    'multiple_persons': int(os.getenv('MULTIPLE_PERSONS_COOLDOWN_SEC', '12'))
                }
            },
            'smtp_host': os.getenv('SMTP_HOST'),
            'smtp_port': int(os.getenv('SMTP_PORT', '587')),
            'smtp_user': os.getenv('SMTP_USER'),
            'smtp_password': os.getenv('SMTP_PASSWORD'),
            'rate_limit_requests': int(os.getenv('RATE_LIMIT_REQUESTS', '100')),
            'rate_limit_window': int(os.getenv('RATE_LIMIT_WINDOW', '900')),
            'ws_max_connections': int(os.getenv('WS_MAX_CONNECTIONS', '1000')),
            'ws_heartbeat_interval': int(os.getenv('WS_HEARTBEAT_INTERVAL', '30000')),
            'enable_analytics': os.getenv('ENABLE_ANALYTICS', 'true').lower() == 'true',
            'log_level': os.getenv('LOG_LEVEL', 'info'),
            'sentry_dsn': os.getenv('SENTRY_DSN')
        }
        super().__init__(**{**env_data, **kwargs})

# Global settings instance
settings = Settings()

# Create upload directory
Path(settings.upload_path).mkdir(parents=True, exist_ok=True)