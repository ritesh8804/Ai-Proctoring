import { Component, OnInit, OnDestroy, HostListener } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../services/api.service';
import { ToastService } from '../../services/toast.service';
import { Session } from '../../models/exam.model';
import { LucideAngularModule, Eye, EyeOff, AlertTriangle, Activity, Monitor, Zap, Camera, Scan, UserCheck, CheckCircle, XCircle, RefreshCw } from 'lucide-angular';
import { environment } from '../../../environments/environment';

interface ViolationAlert {
  id: string;
  type: string;
  description: string;
  severity: string;
  confidence: number;
  timestamp: string;
  sessionId: string;
  userId: string;
  evidenceFrame?: string;
  boundingBoxes?: any[];
  metrics?: any;
}

interface ActiveSession {
  session_id: string;
  student_id: string;
  student_name: string;
  student_email: string;
  exam_title: string;
  started_at: string;
  violations_count: number;
  face_verified: boolean;
}

interface FaceVerificationResult {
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

interface EvidenceModal {
  show: boolean;
  imageData: string;
  violationType: string;
  timestamp: string;
}

@Component({
  selector: 'app-admin-monitoring',
  standalone: true,
  imports: [CommonModule, FormsModule, LucideAngularModule],
  template: `
    <div class="space-y-6">
      <div class="flex items-center justify-between">
        <div>
          <h2 class="text-3xl font-bold text-gray-900 mb-2">Real-Time Monitoring</h2>
          <p class="text-gray-600">Monitor active exam sessions in real-time</p>
        </div>
        <!-- Manual Start/Stop removed: Proctoring now auto-starts! -->
        <!--
        <button
          (click)="toggleMonitoring()"
          [class]="monitoringEnabled ? 'bg-red-600 hover:bg-red-700' : 'bg-green-600 hover:bg-green-700'"
          class="text-white px-4 py-2 rounded-md flex items-center gap-2"
        >
          <lucide-icon [img]="monitoringEnabled ? EyeOffIcon : EyeIcon" class="w-4 h-4"></lucide-icon>
          {{ monitoringEnabled ? 'Stop Monitoring' : 'Start Monitoring' }}
        </button>
        -->
      </div>

      <!-- Stats Overview -->
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div class="bg-white p-4 rounded-lg shadow">
          <div class="flex items-center justify-between">
            <div>
              <p class="text-sm font-medium text-gray-600">Active Sessions</p>
              <p class="text-2xl font-bold">{{ sessionStats.total || 0 }}</p>
            </div>
            <lucide-icon [img]="ActivityIcon" class="w-8 h-8 text-blue-600"></lucide-icon>
          </div>
        </div>
        <div class="bg-white p-4 rounded-lg shadow">
          <div class="flex items-center justify-between">
            <div>
              <p class="text-sm font-medium text-gray-600">Sessions with Violations</p>
              <p class="text-2xl font-bold">{{ sessionStats.withViolations || 0 }}</p>
            </div>
            <lucide-icon [img]="AlertTriangleIcon" class="w-8 h-8 text-orange-600"></lucide-icon>
          </div>
        </div>
        <div class="bg-white p-4 rounded-lg shadow">
          <div class="flex items-center justify-between">
            <div>
              <p class="text-sm font-medium text-gray-600">Critical Violations</p>
              <p class="text-2xl font-bold">{{ getCriticalViolationsCount() }}</p>
            </div>
            <lucide-icon [img]="ZapIcon" class="w-8 h-8 text-red-600"></lucide-icon>
          </div>
        </div>
      </div>

      <!-- Active Sessions -->
      <div class="bg-white rounded-lg shadow">
        <div class="p-6 border-b">
          <h3 class="text-lg font-semibold flex items-center gap-2">
            <lucide-icon [img]="MonitorIcon" class="w-5 h-5"></lucide-icon>
            Active Sessions ({{ activeSessions.length }})
          </h3>
        </div>
        <div class="p-6">
          <div *ngIf="activeSessions.length === 0" class="text-center py-8">
            <lucide-icon [img]="MonitorIcon" class="w-12 h-12 text-gray-400 mx-auto mb-4"></lucide-icon>
            <p class="text-gray-500">No active sessions</p>
          </div>
          <div *ngIf="activeSessionsForVerification.length > 0" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <div *ngFor="let session of activeSessionsForVerification" class="border border-l-4 border-l-green-500 rounded-lg p-4 bg-green-50">
              <div class="flex items-center justify-between mb-2">
                <div class="flex items-center gap-2">
                  <div class="w-3 h-3 bg-green-500 rounded-full animate-pulse"></div>
                  <span class="font-medium text-sm">Live</span>
                </div>
                <div class="flex items-center gap-2">
                  <span [ngClass]="getViolationBadgeClass(session)">
                    {{ session.violations_count }} violations
                  </span>
                  <lucide-icon *ngIf="session.face_verified" [img]="UserCheckIcon" class="w-4 h-4 text-green-600" title="Face Verified"></lucide-icon>
                </div>
              </div>
              
              <div class="space-y-2 mb-4">
                <p class="text-sm"><strong>Student:</strong> {{ session.student_name }}</p>
                <p class="text-sm"><strong>Exam:</strong> {{ session.exam_title }}</p>
                <p class="text-sm"><strong>Started:</strong> {{ formatTime(session.started_at) }}</p>
              </div>
              
              <div class="flex space-x-2">
                <button 
                  (click)="startFaceVerification(session)"
                  [disabled]="verificationLoading && selectedSession?.session_id === session.session_id"
                  class="flex-1 bg-blue-600 hover:bg-blue-700 text-white px-3 py-2 rounded text-sm flex items-center justify-center gap-1 disabled:opacity-50"
                >
                  <lucide-icon [img]="verificationLoading && selectedSession?.session_id === session.session_id ? RefreshCwIcon : ScanIcon" 
                               [class]="'w-4 h-4 ' + (verificationLoading && selectedSession?.session_id === session.session_id ? 'animate-spin' : '')"></lucide-icon>
                  {{ verificationLoading && selectedSession?.session_id === session.session_id ? 'Verifying...' : 'Verify Face' }}
                </button>
                <button class="px-3 py-2 border border-gray-300 rounded text-sm hover:bg-gray-50 flex items-center gap-1">
                  <lucide-icon [img]="EyeIcon" class="w-4 h-4"></lucide-icon>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Real-Time Violations -->
      <div *ngIf="monitoringEnabled" class="bg-white rounded-lg shadow">
        <div class="p-6 border-b">
          <h3 class="text-lg font-semibold flex items-center gap-2">
            <lucide-icon [img]="AlertTriangleIcon" class="w-5 h-5"></lucide-icon>
            Real-Time Violations ({{ realTimeViolations.length }})
          </h3>
        </div>
        <div class="p-6">
          <div *ngIf="realTimeViolations.length === 0" class="text-center py-8">
            <lucide-icon [img]="AlertTriangleIcon" class="w-12 h-12 text-green-400 mx-auto mb-4"></lucide-icon>
            <p class="text-gray-500">No violations detected</p>
          </div>
          <div *ngIf="realTimeViolations.length > 0" class="space-y-3 max-h-96 overflow-y-auto">
            <div *ngFor="let violation of realTimeViolations" 
                 [ngClass]="'border-l-4 rounded-lg p-4 ' + getSeverityClass(violation.severity)">
              <div class="flex items-start justify-between gap-4">
                <div class="flex-1">
                  <p class="font-medium">{{ violation.description }}</p>
                  <p class="text-sm text-gray-600">
                    Session: {{ getSessionId(violation.sessionId) }} | 
                    Confidence: {{ (violation.confidence * 100).toFixed(1) }}% |
                    {{ formatTime(violation.timestamp) }}
                  </p>
                  <div *ngIf="violation.boundingBoxes && violation.boundingBoxes.length > 0" class="text-xs text-gray-500 mt-1">
                    <p>Objects detected: {{ violation.boundingBoxes.length }}</p>
                  </div>
                  <div *ngIf="violation.metrics && hasMetrics(violation.metrics)" class="mt-2 text-xs text-gray-500">
                    <p *ngIf="violation.metrics.mar_outer">Speech MAR: {{ violation.metrics.mar_outer.toFixed(3) }}</p>
                    <p *ngIf="violation.metrics.average_deviation">Gaze deviation: {{ violation.metrics.average_deviation.toFixed(2) }}</p>
                  </div>
                </div>
                <div class="flex flex-col items-end gap-2">
                  <span [ngClass]="'px-2 py-1 rounded text-xs font-medium ' + getSeverityTextColor(violation.severity)">
                    {{ violation.severity.toUpperCase() }}
                  </span>
                  <img *ngIf="violation.evidenceFrame" 
                       [src]="getEvidenceImageSrc(violation.evidenceFrame)"
                       alt="Violation Evidence"
                       class="w-24 h-18 object-cover rounded border cursor-pointer hover:opacity-80 transition-opacity"
                       title="Click to view full evidence"
                       (click)="openEvidenceModal(violation.evidenceFrame, violation.type, violation.timestamp)"
                       loading="lazy" />
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Evidence Modal -->
      <div *ngIf="evidenceModal.show" class="fixed inset-0 bg-black bg-opacity-75 flex items-center justify-center z-50" (click)="closeEvidenceModal()">
        <div class="relative max-w-4xl max-h-full p-4" (click)="$event.stopPropagation()">
          <div class="bg-white rounded-lg shadow-xl">
            <div class="flex items-center justify-between p-4 border-b">
              <div>
                <h3 class="text-lg font-semibold">Violation Evidence</h3>
                <p class="text-sm text-gray-600">{{ evidenceModal.violationType }} - {{ formatTime(evidenceModal.timestamp) }}</p>
              </div>
              <button (click)="closeEvidenceModal()" class="text-gray-400 hover:text-gray-600">
                <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"></path>
                </svg>
              </button>
            </div>
            <div class="p-4">
              <img [src]="getEvidenceImageSrc(evidenceModal.imageData)" 
                   alt="Violation Evidence" 
                   class="max-w-full max-h-96 mx-auto rounded" 
                   style="max-height: 70vh;" />
            </div>
            <div class="flex justify-end gap-2 p-4 border-t">
              <button (click)="downloadEvidence()" class="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700">
                Download
              </button>
              <button (click)="closeEvidenceModal()" class="px-4 py-2 border border-gray-300 rounded hover:bg-gray-50">
                Close
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Face Verification Modal -->
      <div *ngIf="showVerificationModal && selectedSession" class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
        <div class="bg-white rounded-lg shadow-xl w-full max-w-md mx-4">
          <div class="p-6 border-b">
            <h3 class="text-lg font-semibold flex items-center gap-2">
              <lucide-icon [img]="ScanIcon" class="w-5 h-5 text-blue-600"></lucide-icon>
              Face Verification
            </h3>
          </div>
          
          <div class="p-6 space-y-4">
            <div class="text-center">
              <div class="bg-gray-100 rounded-lg p-4 mb-4">
                <lucide-icon [img]="CameraIcon" class="w-12 h-12 text-gray-400 mx-auto mb-2"></lucide-icon>
                <p class="text-sm text-gray-600">Verifying identity for:</p>
                <p class="font-semibold">{{ selectedSession.student_name }}</p>
                <p class="text-xs text-gray-500">{{ selectedSession.exam_title }}</p>
              </div>
              
              <div *ngIf="verificationResult" [ngClass]="'p-4 rounded-lg mb-4 ' + (verificationResult.verified ? 'bg-green-100 border border-green-200' : 'bg-red-100 border border-red-200')">
                <div class="flex items-center justify-center gap-2 mb-2">
                  <lucide-icon [img]="verificationResult.verified ? CheckCircleIcon : XCircleIcon" 
                               [class]="'w-6 h-6 ' + (verificationResult.verified ? 'text-green-600' : 'text-red-600')"></lucide-icon>
                  <span [class]="'font-semibold ' + (verificationResult.verified ? 'text-green-800' : 'text-red-800')">
                    {{ verificationResult.verified ? 'Identity Verified' : 'Verification Failed' }}
                  </span>
                </div>
                
                <div class="text-sm space-y-1">
                  <p><strong>Confidence:</strong> {{ (verificationResult.confidence * 100).toFixed(1) }}%</p>
                  <p><strong>Similarity:</strong> {{ (verificationResult.similarity_score * 100).toFixed(1) }}%</p>
                  <p><strong>Faces Detected:</strong> {{ verificationResult.current_face_count }}</p>
                  <p><strong>Verification Time:</strong> {{ verificationResult.verification_time_ms.toFixed(0) }}ms</p>
                  <p *ngIf="verificationResult.error_message" class="text-red-600">
                    <strong>Error:</strong> {{ verificationResult.error_message }}
                  </p>
                </div>
              </div>
              
              <div class="flex space-x-3">
                <button 
                  (click)="performFaceVerification()"
                  [disabled]="verificationLoading"
                  class="flex-1 bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  <lucide-icon [img]="verificationLoading ? RefreshCwIcon : ScanIcon" 
                               [class]="'w-4 h-4 ' + (verificationLoading ? 'animate-spin' : '')"></lucide-icon>
                  {{ verificationLoading ? 'Verifying...' : 'Start Verification' }}
                </button>
                <button 
                  (click)="closeVerificationModal()"
                  class="px-4 py-2 border border-gray-300 rounded hover:bg-gray-50"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  `
})
export class AdminMonitoringComponent implements OnInit, OnDestroy {
  activeSessions: Session[] = [];
  activeSessionsForVerification: ActiveSession[] = [];
  realTimeViolations: ViolationAlert[] = [];
  monitoringEnabled = false;
  sessionStats = { total: 0, withViolations: 0 };
  
  // Face Verification
  showVerificationModal = false;
  selectedSession: ActiveSession | null = null;
  verificationResult: FaceVerificationResult | null = null;
  verificationLoading = false;
  
  // Evidence Modal
  evidenceModal: EvidenceModal = {
    show: false,
    imageData: '',
    violationType: '',
    timestamp: ''
  };
  
  private ws: WebSocket | null = null;
  private refreshInterval: any;

  readonly EyeIcon = Eye;
  readonly EyeOffIcon = EyeOff;
  readonly AlertTriangleIcon = AlertTriangle;
  readonly ActivityIcon = Activity;
  readonly MonitorIcon = Monitor;
  readonly ZapIcon = Zap;
  readonly CameraIcon = Camera;
  readonly ScanIcon = Scan;
  readonly UserCheckIcon = UserCheck;
  readonly CheckCircleIcon = CheckCircle;
  readonly XCircleIcon = XCircle;
  readonly RefreshCwIcon = RefreshCw;

  constructor(
    private apiService: ApiService,
    private toastService: ToastService
  ) {}

  ngOnInit(): void {
    this.loadActiveSessions();
    this.loadActiveSessionsForVerification();
    
    // Delay monitoring start to ensure page is loaded
    setTimeout(() => {
      this.startMonitoring();
    }, 1000);
    
    this.refreshInterval = setInterval(() => {
      this.loadActiveSessions();
      this.loadActiveSessionsForVerification();
    }, 30000);
  }

  @HostListener('document:keydown', ['$event'])
  handleKeyboardEvent(event: KeyboardEvent): void {
    this.onKeyDown(event);
  }

  ngOnDestroy(): void {
    if (this.refreshInterval) clearInterval(this.refreshInterval);
    if (this.ws) this.ws.close();
  }

  loadActiveSessions(): void {
    this.apiService.getSessions().subscribe({
      next: (sessions) => {
        this.activeSessions = sessions.filter(s => s.status === 'active');
        this.sessionStats = {
          total: this.activeSessions.length,
          withViolations: this.activeSessions.filter(s => this.getViolationCount(s) > 0).length
        };
      },
      error: (error) => {
        console.error('Failed to load active sessions:', error);
      }
    });
  }

  loadActiveSessionsForVerification(): void {
    this.apiService.getActiveSessionsForVerification().subscribe({
      next: (sessions) => {
        this.activeSessionsForVerification = sessions;
      },
      error: (error) => {
        console.error('Failed to load active sessions for verification:', error);
      }
    });
  }

  toggleMonitoring(): void {
    if (this.monitoringEnabled) {
      this.stopMonitoring();
    } else {
      this.startMonitoring();
    }
  }

  startMonitoring(): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      console.log('ℹ️ Admin WebSocket already connected');
      return;
    }
    
    const adminId = `admin_${Date.now()}`;
    const wsBase = environment.backendUrl.replace(/^http/, 'ws');
    const wsUrl = `${wsBase}/ws/admin/${adminId}`;
    
    console.log('🔗 Connecting admin to WebSocket:', wsUrl);
    console.log('🔗 Backend URL:', environment.backendUrl);
    
    this.ws = new WebSocket(wsUrl);
    
    this.ws.onopen = () => {
      console.log('✅ Admin WebSocket connected successfully');
      this.monitoringEnabled = true;
      this.toastService.success('📡 Admin monitoring started - Ready for violations');
      
      // Send a test message to confirm connection
      this.ws?.send(JSON.stringify({
        type: 'admin_ready',
        timestamp: new Date().toISOString()
      }));
    };

    this.ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        console.log('📬 Admin received message:', data.type);
        if (data.type === 'violation_detected') {
          console.log('📊 Violation data:', data);
        }
      
      if (data.type === 'admin_confirmed') {
        console.log('✅ Admin monitoring confirmed by backend');
      } else if (data.type === 'violation_detected') {
        console.log('🚨 Admin received violation data:', data);
        
        // Handle single violation from frontend
        if (data.violation) {
          const violation: ViolationAlert = {
            id: `${data.connection_id}_${Date.now()}_${Math.random()}`,
            type: data.violation.type,
            description: data.violation.description || data.violation.type,
            severity: data.violation.severity || 'medium',
            confidence: data.violation.confidence || 0.8,
            timestamp: data.timestamp,
            sessionId: data.connection_id,
            userId: data.connection_id,
            evidenceFrame: data.evidence_frame,
            boundingBoxes: [],
            metrics: {}
          };
          
          this.realTimeViolations = [violation, ...this.realTimeViolations].slice(0, 50);
          this.toastService.error(`🚨 ${violation.severity.toUpperCase()}: ${violation.description}`);
          console.log('✅ Single violation added to admin panel');
        }
        
        // Handle multiple violations from backend AI
        if (data.violations && data.violations.length > 0) {
          console.log(`📊 Processing ${data.violations.length} violations from backend`);
          
          const newViolations: ViolationAlert[] = data.violations.map((v: any, index: number) => ({
            id: `${data.connection_id}_${Date.now()}_${index}`,
            type: v.type,
            description: v.description,
            severity: v.severity,
            confidence: v.confidence,
            timestamp: v.timestamp || data.timestamp,
            sessionId: data.connection_id,
            userId: data.connection_id,
            evidenceFrame: data.evidence_frame,
            boundingBoxes: v.bounding_boxes || [],
            metrics: v.metrics || {}
          }));
          
          this.realTimeViolations = [...newViolations, ...this.realTimeViolations].slice(0, 50);
          
          newViolations.forEach((violation, index) => {
            this.toastService.error(`🚨 ${violation.severity.toUpperCase()}: ${violation.description}`);
            console.log(`✅ Violation ${index + 1} added:`, violation.type);
          });
          
          console.log(`📋 Total violations in panel: ${this.realTimeViolations.length}`);
        }
        
        // Force change detection
        setTimeout(() => {
          console.log('🔄 Triggering change detection for violations panel');
        }, 100);
      }
      } catch (error) {
        console.error('❌ Error parsing WebSocket message:', error);
      }
    };

    this.ws.onclose = (event) => {
      console.log('❌ Admin WebSocket closed:', event.code, event.reason);
      this.monitoringEnabled = false;
      
      // Auto-reconnect after 3 seconds
      setTimeout(() => {
        console.log('🔄 Attempting to reconnect admin WebSocket...');
        this.startMonitoring();
      }, 3000);
    };

    this.ws.onerror = (error) => {
      console.error('❌ Admin WebSocket error:', error);
      this.toastService.error('❌ Admin connection failed - Check backend');
      this.monitoringEnabled = false;
    };
  }

  stopMonitoring(): void {
    if (this.ws) {
      this.ws.close();
    }
    this.monitoringEnabled = false;
    this.realTimeViolations = [];
    this.toastService.info('Monitoring stopped');
  }

  getSeverityClass(severity: string): string {
    switch (severity) {
      case 'critical': return 'bg-red-50 border-red-500';
      case 'high': return 'bg-orange-50 border-orange-500';
      case 'medium': return 'bg-yellow-50 border-yellow-500';
      default: return 'bg-blue-50 border-blue-500';
    }
  }

  getSeverityTextColor(severity: string): string {
    switch (severity) {
      case 'critical': return 'bg-red-100 text-red-800';
      case 'high': return 'bg-orange-100 text-orange-800';
      case 'medium': return 'bg-yellow-100 text-yellow-800';
      default: return 'bg-blue-100 text-blue-800';
    }
  }

  hasMetrics(metrics: any): boolean {
    return metrics && Object.keys(metrics).length > 0;
  }

  getSessionId(sessionId: string): string {
    return sessionId.substring(0, 8);
  }

  formatDate(dateString: string): string {
    return new Date(dateString).toLocaleString();
  }

  formatTime(timestamp: string): string {
    return new Date(timestamp).toLocaleTimeString();
  }

  formatTimeShort(timestamp: string): string {
    return new Date(timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }

  getCriticalViolationsCount(): number {
    return this.realTimeViolations.filter(v => v.severity === 'critical').length;
  }

  getViolationCount(session: Session): number {
    return session.violations_count || 0;
  }

  getViolationBadgeClass(session: Session | ActiveSession): string {
    const count = 'violations_count' in session ? session.violations_count : this.getViolationCount(session as Session);
    return (count || 0) > 0 ? 'bg-red-100 text-red-800 px-2 py-1 rounded text-xs' : 'bg-gray-100 text-gray-800 px-2 py-1 rounded text-xs';
  }

  getEvidenceImageSrc(evidenceFrame: string): string {
    if (!evidenceFrame) return '';
    return evidenceFrame.startsWith('data:') ? evidenceFrame : `data:image/jpeg;base64,${evidenceFrame}`;
  }

  openEvidenceModal(evidenceFrame: string, violationType: string, timestamp: string): void {
    this.evidenceModal = {
      show: true,
      imageData: evidenceFrame,
      violationType: violationType,
      timestamp: timestamp
    };
  }

  closeEvidenceModal(): void {
    this.evidenceModal.show = false;
  }

  downloadEvidence(): void {
    if (!this.evidenceModal.imageData) return;
    
    const link = document.createElement('a');
    link.href = this.getEvidenceImageSrc(this.evidenceModal.imageData);
    link.download = `violation-evidence-${this.evidenceModal.violationType}-${Date.now()}.jpg`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }

  // Face Verification Methods
  startFaceVerification(session: ActiveSession): void {
    this.selectedSession = session;
    this.showVerificationModal = true;
    this.verificationResult = null;
  }

  async performFaceVerification(): Promise<void> {
    if (!this.selectedSession) return;
    
    this.verificationLoading = true;
    
    try {
      // Get student's reference image
      const referenceResponse = await this.apiService.getStudentReferenceImage(this.selectedSession.student_id).toPromise();
      
      // Get current webcam frame (simulated for demo)
      const currentImage = await this.getCurrentWebcamFrame();
      
      // Perform verification
      const verificationData = {
        session_id: this.selectedSession.session_id,
        reference_image: referenceResponse.reference_image,
        current_image: currentImage
      };
      
      const result = await this.apiService.performLiveFaceVerification(verificationData).toPromise();
      this.verificationResult = result;
      
      if (result.verified) {
        this.toastService.success(`✅ Identity Verified! Confidence: ${(result.confidence * 100).toFixed(1)}%`);
      } else {
        this.toastService.error(`❌ Identity Verification Failed! ${result.error_message || 'Face mismatch detected'}`);
      }
      
    } catch (error: any) {
      this.toastService.error('Face verification failed: ' + (error.error?.detail || error.message));
      console.error('Face verification error:', error);
    } finally {
      this.verificationLoading = false;
    }
  }

  private async getCurrentWebcamFrame(): Promise<string> {
    // This would normally capture from webcam, for demo we'll use a placeholder
    return new Promise((resolve) => {
      const canvas = document.createElement('canvas');
      const ctx = canvas.getContext('2d')!;
      canvas.width = 640;
      canvas.height = 480;
      
      // Create a simple placeholder image
      ctx.fillStyle = '#f0f0f0';
      ctx.fillRect(0, 0, 640, 480);
      ctx.fillStyle = '#333';
      ctx.font = '20px Arial';
      ctx.textAlign = 'center';
      ctx.fillText('Live Webcam Frame', 320, 240);
      ctx.fillText('(Demo Mode)', 320, 270);
      
      const dataURL = canvas.toDataURL('image/jpeg', 0.8);
      resolve(dataURL);
    });
  }

  closeVerificationModal(): void {
    this.showVerificationModal = false;
    this.selectedSession = null;
    this.verificationResult = null;
  }

  // Keyboard event handler for modals
  private onKeyDown(event: KeyboardEvent): void {
    if (event.key === 'Escape') {
      event.preventDefault();
      if (this.evidenceModal.show) {
        this.closeEvidenceModal();
      } else if (this.showVerificationModal) {
        this.closeVerificationModal();
      }
    }
  }
}