import cv2
import pickle
import numpy as np
import os
import base64
from io import BytesIO
from PIL import Image
from sklearn.neighbors import KNeighborsClassifier
from pathlib import Path
from anti_spoofing import AntiSpoofingDetector

class SimpleFaceRecognition:
    def __init__(self):
        self.app_dir = Path(__file__).parent
        self.data_dir = self.app_dir / "data"
        self.data_dir.mkdir(exist_ok=True)
        
        self.faces_file = self.data_dir / "faces_data.pkl"
        self.names_file = self.data_dir / "names.pkl"
        self.model_file = self.data_dir / "knn_model.pkl"
        
        # Copy haarcascade file to data directory
        cascade_path = self.data_dir / "haarcascade_frontalface_default.xml"
        if not cascade_path.exists():
            import shutil
            shutil.copy(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml', str(cascade_path))
        
        self.facedetect = cv2.CascadeClassifier(str(cascade_path))
        self.anti_spoof = AntiSpoofingDetector()

    def decode_base64_image(self, base64_str):
        """Decode base64 image to numpy array"""
        try:
            if ',' in base64_str:
                base64_str = base64_str.split(',')[1]
            img_data = base64.b64decode(base64_str)
            img = Image.open(BytesIO(img_data)).convert('RGB')
            return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        except Exception as e:
            print(f"Error decoding image: {e}")
            return None

    def _enhance_low_light(self, image):
        """Enhance image for low-light conditions"""
        enhanced = image.copy()
        
        # Convert to LAB color space for better luminance handling
        lab = cv2.cvtColor(enhanced, cv2.COLOR_BGR2LAB)
        l_channel, a, b = cv2.split(lab)
        
        # Calculate brightness
        brightness = np.mean(l_channel)
        
        # Apply CLAHE (Contrast Limited Adaptive Histogram Equalization)
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
        l_channel_enhanced = clahe.apply(l_channel)
        
        # Gamma correction for very dark images
        if brightness < 50:
            gamma = 1.5
            inv_gamma = 1.0 / gamma
            table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in np.arange(0, 256)]).astype("uint8")
            l_channel_enhanced = cv2.LUT(l_channel_enhanced, table)
        
        # Merge channels back
        lab_enhanced = cv2.merge([l_channel_enhanced, a, b])
        enhanced = cv2.cvtColor(lab_enhanced, cv2.COLOR_LAB2BGR)
        
        # Noise reduction
        enhanced = cv2.bilateralFilter(enhanced, 9, 75, 75)
        
        # Adaptive brightness adjustment
        if brightness < 80:
            alpha = 1.2  # Contrast control
            beta = 30    # Brightness control
            enhanced = cv2.convertScaleAbs(enhanced, alpha=alpha, beta=beta)
        
        return enhanced

    def extract_face_features(self, image):
        """Extract face features from image with enhanced low-light detection"""
        # Check if image is low-light and enhance if needed
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        brightness = np.mean(gray)
        is_low_light = brightness < 100
        
        if is_low_light:
            # Enhance image for low-light conditions
            enhanced_image = self._enhance_low_light(image)
            gray = cv2.cvtColor(enhanced_image, cv2.COLOR_BGR2GRAY)
        else:
            enhanced_image = image
        
        # Apply histogram equalization for better contrast
        enhanced = cv2.equalizeHist(gray)
        enhanced = cv2.GaussianBlur(enhanced, (3, 3), 0)
        
        # Try multiple detection parameters for better results
        faces = self.facedetect.detectMultiScale(enhanced, 1.1, 3, minSize=(30, 30))
        
        if len(faces) == 0:
            # Try with more aggressive parameters for low light
            faces = self.facedetect.detectMultiScale(enhanced, 1.05, 2, minSize=(20, 20))
        
        if len(faces) == 0:
            # Final attempt with very low threshold
            faces = self.facedetect.detectMultiScale(gray, 1.2, 2, minSize=(25, 25))
        
        if len(faces) == 0:
            return None
            
        # Use the largest face
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        # Use enhanced image if low-light, otherwise use original
        crop_img = enhanced_image[y:y+h, x:x+w, :] if is_low_light else image[y:y+h, x:x+w, :]
        resized_img = cv2.resize(crop_img, (50, 50))
        return resized_img.reshape(-1)

    def save_face_sample(self, user_id, base64_image, sample_number):
        """Save single face sample"""
        try:
            image = self.decode_base64_image(base64_image)
            if image is None:
                return False, "Invalid image"
            
            features = self.extract_face_features(image)
            if features is None:
                return False, "No face detected"
            
            # Load existing data
            if self.faces_file.exists():
                with open(self.faces_file, 'rb') as f:
                    faces_data = pickle.load(f)
                with open(self.names_file, 'rb') as f:
                    names = pickle.load(f)
            else:
                faces_data = np.array([]).reshape(0, 7500)
                names = []
            
            # Add new sample
            faces_data = np.vstack([faces_data, features.reshape(1, -1)])
            names.append(user_id)
            
            # Save updated data
            with open(self.faces_file, 'wb') as f:
                pickle.dump(faces_data, f)
            with open(self.names_file, 'wb') as f:
                pickle.dump(names, f)
            
            return True, f"Sample {sample_number} saved for {user_id}"
        except Exception as e:
            return False, str(e)
    
    def auto_collect_samples(self, user_id, num_samples=40):
        """Auto collect multiple samples via webcam"""
        return self.collect_face_samples(user_id, num_samples)

    def train_model(self):
        """Train KNN model with optimized parameters"""
        try:
            if not self.faces_file.exists() or not self.names_file.exists():
                return False, "No training data found"
            
            with open(self.faces_file, 'rb') as f:
                faces_data = pickle.load(f)
            with open(self.names_file, 'rb') as f:
                names = pickle.load(f)
            
            if len(faces_data) == 0:
                return False, "No face data available"
            
            # Check minimum samples per user
            unique_users = list(set(names))
            for user in unique_users:
                user_count = names.count(user)
                if user_count < 20:
                    print(f"Warning: User {user} has only {user_count} samples (recommended: 30+)")
            
            # Train KNN with optimized parameters for more samples
            n_neighbors = min(7, len(faces_data) // 5)  # Adaptive neighbors
            knn = KNeighborsClassifier(n_neighbors=n_neighbors, weights='distance')
            knn.fit(faces_data, names)
            
            # Save model
            with open(self.model_file, 'wb') as f:
                pickle.dump(knn, f)
            
            return True, f"Model trained with {len(faces_data)} samples from {len(unique_users)} users"
        except Exception as e:
            return False, f"Training error: {e}"

    def recognize_face(self, base64_image):
        """Recognize face using trained model"""
        try:
            if not self.model_file.exists():
                return None, 0.0, "Model not trained"
            
            image = self.decode_base64_image(base64_image)
            if image is None:
                return None, 0.0, "Invalid image"
            
            features = self.extract_face_features(image)
            if features is None:
                return None, 0.0, "No face detected"
            
            # Load model
            with open(self.model_file, 'rb') as f:
                knn = pickle.load(f)
            
            # Predict
            prediction = knn.predict([features])[0]
            probabilities = knn.predict_proba([features])[0]
            confidence = max(probabilities)
            
            return prediction, float(confidence), "Success"
        except Exception:
            # Silently handle errors to reduce log noise
            return None, 0.0, "Recognition failed"

    def start_liveness_challenge(self):
        """Start liveness challenge for verification"""
        challenge_type = self.anti_spoof.start_challenge()
        instructions = {
            'turn_left': 'Please turn your head LEFT slowly',
            'turn_right': 'Please turn your head RIGHT slowly', 
            'nod_up': 'Please nod your head UP slowly',
            'nod_down': 'Please nod your head DOWN slowly'
        }
        return {
            'challenge_started': True,
            'instruction': instructions.get(challenge_type, 'Follow the instruction'),
            'challenge_type': challenge_type
        }
    
    def process_liveness_frame(self, base64_image):
        """Process frame during liveness challenge"""
        image = self.decode_base64_image(base64_image)
        if image is None:
            return {'status': 'error', 'message': 'Invalid image'}
        
        return self.anti_spoof.process_challenge_frame(image)
    
    def verify_face_with_challenge(self, user_id, base64_image, threshold=0.7):
        """Verify face after successful liveness challenge"""
        predicted_id, confidence, msg = self.recognize_face(base64_image)
        
        if predicted_id is None:
            return False, confidence, msg
        
        if str(predicted_id) == str(user_id) and confidence >= threshold:
            return True, confidence, "Face verified successfully after liveness check"
        else:
            return False, confidence, f"Verification failed. Predicted: {predicted_id}, Confidence: {confidence:.2f}"
    
    def verify_face(self, user_id, base64_image, threshold=0.7):
        """Simple verify without anti-spoofing (for backward compatibility)"""
        predicted_id, confidence, msg = self.recognize_face(base64_image)
        
        if predicted_id is None:
            return False, confidence, msg
        
        if str(predicted_id) == str(user_id) and confidence >= threshold:
            return True, confidence, "Face verified successfully"
        else:
            return False, confidence, f"Verification failed. Predicted: {predicted_id}, Confidence: {confidence:.2f}"

    def collect_face_samples(self, user_id, num_samples=40):
        """Collect face samples using webcam"""
        video = cv2.VideoCapture(0)
        faces_data = []
        i = 0
        
        print(f"Collecting {num_samples} samples for {user_id}. Look at camera and move head slightly.")
        print("Collection will start in 3 seconds...")
        
        # Wait 3 seconds before starting
        for countdown in range(3, 0, -1):
            ret, frame = video.read()
            if ret:
                cv2.putText(frame, f"Starting in {countdown}...", (50, 50), cv2.FONT_HERSHEY_COMPLEX, 1, (0, 255, 0), 2)
                cv2.imshow("Face Collection", frame)
                cv2.waitKey(1000)
        
        while True:
            ret, frame = video.read()
            if not ret:
                break
                
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.facedetect.detectMultiScale(gray, 1.3, 5)
            
            for (x, y, w, h) in faces:
                crop_img = frame[y:y+h, x:x+w, :]
                resized_img = cv2.resize(crop_img, (50, 50))
                
                # Collect every 5 frames for more variety
                if len(faces_data) < num_samples and i % 5 == 0:
                    faces_data.append(resized_img)
                
                i += 1
                progress = f"{len(faces_data)}/{num_samples}"
                cv2.putText(frame, progress, (50, 50), cv2.FONT_HERSHEY_COMPLEX, 1, (0, 255, 0), 2)
                cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
            
            cv2.imshow("Face Collection", frame)
            k = cv2.waitKey(1)
            if k == ord('q') or len(faces_data) == num_samples:
                break
        
        video.release()
        cv2.destroyAllWindows()
        
        # Save collected data
        if len(faces_data) > 0:
            faces_data = np.asarray(faces_data)
            faces_data = faces_data.reshape(len(faces_data), -1)
            
            # Load existing data
            if self.faces_file.exists():
                with open(self.faces_file, 'rb') as f:
                    existing_faces = pickle.load(f)
                with open(self.names_file, 'rb') as f:
                    existing_names = pickle.load(f)
                
                faces_data = np.vstack([existing_faces, faces_data])
                names = existing_names + [user_id] * len(faces_data)
            else:
                names = [user_id] * len(faces_data)
            
            # Save data
            with open(self.faces_file, 'wb') as f:
                pickle.dump(faces_data, f)
            with open(self.names_file, 'wb') as f:
                pickle.dump(names, f)
            
            print(f"Successfully collected {len(faces_data)} samples for {user_id}")
            return True, f"Collected {len(faces_data)} samples for {user_id}"
        else:
            return False, "No face samples collected"

# Global instance
face_service = SimpleFaceRecognition()