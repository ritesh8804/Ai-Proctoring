import warnings
import os
import sys
import logging

# Suppress all warnings and messages
warnings.filterwarnings('ignore')
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'
os.environ['PYTHONWARNINGS'] = 'ignore'
os.environ['GLOG_minloglevel'] = '3'
os.environ['ABSL_LOGGING_LEVEL'] = '3'

# Redirect stderr to suppress C++ warnings
class SuppressOutput:
    def __enter__(self):
        self._original_stderr = sys.stderr
        sys.stderr = open(os.devnull, 'w')
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        sys.stderr.close()
        sys.stderr = self._original_stderr

# Disable all logging
logging.disable(logging.CRITICAL)
for logger_name in ['tensorflow', 'mediapipe', 'ultralytics', 'absl', 'face_recognition']:
    logging.getLogger(logger_name).disabled = True