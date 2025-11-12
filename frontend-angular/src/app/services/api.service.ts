import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { Exam, Session, Violation } from '../models/exam.model';

export interface FaceVerificationRequest {
  session_id: string;
  reference_image: string;
  current_image: string;
}

export interface FaceVerificationResult {
  verified: boolean;
  confidence: number;
  similarity_score: number;
  face_detected: boolean;
  current_face_count: number;
  verification_time_ms: number;
  error_message?: string;
  timestamp: string;
  session_id: string;
}
import { environment } from '../../environments/environment';

@Injectable({
  providedIn: 'root'
})
export class ApiService {
  private readonly API_URL = `${environment.backendUrl}/api`;

  constructor(private http: HttpClient) {}

  // Exam API
  getExams(): Observable<Exam[]> {
    return this.http.get<Exam[]>(`${this.API_URL}/exams`);
  }

  getExam(id: string): Observable<Exam> {
    return this.http.get<Exam>(`${this.API_URL}/exams/${id}`);
  }

  createExam(exam: Partial<Exam>): Observable<Exam> {
    // Convert datetime-local to ISO format with timezone
    const examData = { ...exam };
    if (examData.start_time) {
      examData.start_time = this.convertToISOString(examData.start_time);
    }
    if (examData.end_time) {
      examData.end_time = this.convertToISOString(examData.end_time);
    }
    return this.http.post<Exam>(`${this.API_URL}/exams`, examData);
  }

  updateExam(id: string, exam: Partial<Exam>): Observable<Exam> {
    // Convert datetime-local to ISO format with timezone
    const examData = { ...exam };
    if (examData.start_time) {
      examData.start_time = this.convertToISOString(examData.start_time);
    }
    if (examData.end_time) {
      examData.end_time = this.convertToISOString(examData.end_time);
    }
    return this.http.put<Exam>(`${this.API_URL}/exams/${id}`, examData);
  }

  deleteExam(id: string): Observable<void> {
    return this.http.delete<void>(`${this.API_URL}/exams/${id}`);
  }

  // Helper to convert datetime-local string to ISO string with timezone
  private convertToISOString(dtString: string): string {
    // If already in ISO format with timezone, return as is
    if (dtString.includes('Z') || dtString.includes('+') || dtString.includes('-', 10)) {
      return dtString;
    }
    // datetime-local format: "YYYY-MM-DDTHH:mm"
    // Convert to ISO format with local timezone
    const date = new Date(dtString);
    return date.toISOString();
  }

  // Session API
  getSessions(): Observable<Session[]> {
    return this.http.get<Session[]>(`${this.API_URL}/sessions`);
  }

  getSession(id: string): Observable<Session> {
    return this.http.get<Session>(`${this.API_URL}/sessions/${id}`);
  }

  createSession(session: Partial<Session>): Observable<Session> {
    return this.http.post<Session>(`${this.API_URL}/sessions`, session);
  }

  endSession(id: string): Observable<Session> {
    return this.http.patch<Session>(`${this.API_URL}/sessions/${id}/end`, {});
  }

  // Violation API
  getViolations(sessionId?: string): Observable<Violation[]> {
    const params = sessionId ? `?session_id=${sessionId}` : '';
    return this.http.get<Violation[]>(`${this.API_URL}/violations${params}`);
  }

  deleteViolation(violationId: string): Observable<any> {
    return this.http.delete(`${this.API_URL}/violations/${violationId}`);
  }

  // Stats API
  getStats(): Observable<any> {
    return this.http.get<any>(`${this.API_URL}/stats`);
  }

  // Face API
  addFaceSample(data: { image_data: string; sample_number: number }): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/face/add-sample`, data);
  }

  trainFaceModel(): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/face/train-model`, {});
  }

  verifyFace(data: { image_data: string }): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/face/verify`, data);
  }

  // Challenge-Response Anti-Spoofing
  startLivenessChallenge(): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/face/start-challenge`, {});
  }

  processChallengeFrame(data: { image_data: string }): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/face/challenge-frame`, data);
  }

  verifyFaceAfterChallenge(data: { image_data: string }): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/face/verify-after-challenge`, data);
  }

  // Enhanced Proctoring
  analyzeFrame(data: { session_id: string; frame_data: string }): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/proctoring/analyze`, data);
  }

  // Admin Face Verification
  getActiveSessionsForVerification(): Observable<any[]> {
    return this.http.get<any[]>(`${this.API_URL}/admin/sessions/active`);
  }

  getStudentReferenceImage(studentId: string): Observable<any> {
    return this.http.get<any>(`${this.API_URL}/admin/students/${studentId}/reference-image`);
  }

  performLiveFaceVerification(data: { session_id: string; reference_image: string; current_image: string }): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/admin/face-verification/live`, data);
  }

  performBatchFaceVerification(data: { session_id: string; reference_image: string; image_batch: string[] }): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/admin/face-verification/batch`, data);
  }

  setVerificationThreshold(threshold: number): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/admin/face-verification/set-threshold?threshold=${threshold}`, {});
  }

  getFaceVerificationStatus(): Observable<any> {
    return this.http.get<any>(`${this.API_URL}/admin/face-verification/status`);
  }

  checkFaceVerificationSystem(): Observable<any> {
    return this.http.get<any>(`${this.API_URL}/admin/face-verification/system-check`);
  }

  // Detection Threshold Management
  getDetectionThresholds(): Observable<any> {
    return this.http.get<any>(`${this.API_URL}/admin/detection-thresholds`);
  }

  updateDetectionThresholds(thresholds: any): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/admin/detection-thresholds`, thresholds);
  }

  applyPresetThresholds(presetName: string): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/admin/detection-thresholds/preset/${presetName}`, {});
  }
}