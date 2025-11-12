import { Component, OnInit, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../services/api.service';
import { Violation, Session } from '../../models/exam.model';
import { LucideAngularModule, AlertTriangle, Clock, XCircle, RefreshCw, Pause, Play } from 'lucide-angular';
import { DomSanitizer } from '@angular/platform-browser';
import { environment } from '../../../environments/environment';
import { interval, Subscription } from 'rxjs';
import { switchMap } from 'rxjs/operators';

@Component({
  selector: 'app-violations-viewer',
  standalone: true,
  imports: [CommonModule, FormsModule, LucideAngularModule],
  template: `
    <div>
      <div class="mb-8">
        <h2 class="text-3xl font-bold text-gray-900 mb-2">Violations Monitor</h2>
        <p class="text-gray-600">Track detected proctoring violations, grouped by student</p>
      </div>

      <div class="mb-4 flex items-center justify-between">
        <div class="flex items-center gap-3">
          <label class="text-sm text-gray-700">Filter by student</label>
          <select
            class="border rounded px-2 py-1 text-sm"
            [(ngModel)]="selectedStudent"
            (ngModelChange)="onStudentChange()"
          >
            <option value="">All students</option>
            <option *ngFor="let s of students" [value]="s.student_id">
              {{ s.student_name || getSessionId(s.student_id) }}
            </option>
          </select>
        </div>
        
        <div class="flex items-center gap-3">
          <div class="flex items-center gap-2 text-sm text-gray-600">
            <span>Auto-refresh:</span>
            <button 
              (click)="toggleAutoRefresh()"
              class="flex items-center gap-1 px-2 py-1 rounded text-xs"
              [class]="autoRefreshEnabled ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-700'"
            >
              <lucide-icon [img]="autoRefreshEnabled ? PauseIcon : PlayIcon" class="w-3 h-3"></lucide-icon>
              {{ autoRefreshEnabled ? 'Pause' : 'Resume' }}
            </button>
          </div>
          
          <button 
            (click)="manualRefresh()"
            [disabled]="loading"
            class="flex items-center gap-1 px-3 py-1 bg-blue-600 text-white rounded text-sm hover:bg-blue-700 disabled:opacity-50"
          >
            <lucide-icon [img]="RefreshIcon" class="w-4 h-4" [class.animate-spin]="loading"></lucide-icon>
            Refresh
          </button>
          
          <div *ngIf="lastRefreshTime" class="text-xs text-gray-500">
            Last updated: {{ formatTime(lastRefreshTime) }}
          </div>
        </div>
      </div>

      <div class="bg-white rounded-lg shadow">
        <div class="p-6 border-b">
          <h3 class="text-lg font-semibold flex items-center gap-2">
            <lucide-icon [img]="AlertTriangleIcon" class="w-5 h-5"></lucide-icon>
            Violations
          </h3>
        </div>
        <div class="p-6">
          <div *ngIf="loading" class="flex items-center justify-center py-12">
            <div class="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
          </div>

          <div *ngIf="!loading && getViolationsCount() === 0" class="text-center py-12">
            <lucide-icon [img]="XCircleIcon" class="w-12 h-12 text-gray-400 mx-auto mb-4"></lucide-icon>
            <p class="text-gray-500">No violations detected</p>
          </div>

          <div *ngIf="!loading" class="space-y-8">
            <div *ngFor="let group of getStudentSessionGroups()" class="">
              <div class="flex items-center justify-between mb-2">
                <h3 class="text-md font-semibold">Session: {{ getSessionId(group.sessionId) }} ({{ group.violations.length }} records)</h3>
              </div>
              <div class="overflow-x-auto">
                <table class="min-w-full text-sm">
                  <thead>
                    <tr class="text-left text-gray-600 border-b">
                      <th class="py-2 pr-3">S.No</th>
                      <th class="py-2 pr-3">Description</th>
                      <th class="py-2 pr-3">Severity</th>
                      <th class="py-2 pr-3">Confidence</th>
                      <th class="py-2 pr-3">Time</th>
                      <th class="py-2 pr-3">Evidence</th>
                      <th class="py-2 pr-3">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr *ngFor="let v of group.violations; let i = index" class="border-b">
                      <td class="py-2 pr-3 select-text">{{ i + 1 }}</td>
                      <td class="py-2 pr-3 select-text">
                        <div class="font-medium select-text">{{ formatViolationType(v.type) }}</div>
                        <div class="text-xs text-gray-600 select-text">{{ v.description }}</div>
                      </td>
                      <td class="py-2 pr-3 select-text">
                        <span class="px-2 py-1 rounded text-xs font-medium select-text" [class]="getSeverityBadgeClass(v.severity)">
                          {{ v.severity.toUpperCase() || 'MEDIUM' }}
                        </span>
                      </td>
                      <td class="py-2 pr-3 select-text">
                        <div class="flex items-center gap-2">
                          <div class="w-16 bg-gray-200 rounded-full h-2 select-none">
                            <div class="h-2 rounded-full select-none" [class]="getConfidenceBarClass(v)" [style.width.%]="getConfidenceValue(v)"></div>
                          </div>
                          <span class="text-sm font-medium select-text">{{ getConfidencePct(v) }}</span>
                        </div>
                      </td>
                      <td class="py-2 pr-3 select-text">{{ formatDate(v.timestamp) }}</td>
                      <td class="py-2 pr-3">
                        <img *ngIf="hasEvidence(v)"
                             [src]="getEvidenceUrl(v)"
                             alt="Evidence"
                             class="w-16 h-16 object-cover rounded cursor-pointer"
                             (click)="openImageModal(getEvidenceUrl(v))"/>
                      </td>
                      <td class="py-2 pr-3">
                        <button class="px-2 py-1 text-xs bg-red-600 text-white rounded"
                                (click)="onDeleteViolation(v)">Delete</button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Image modal -->
      <div *ngIf="showModal" class="fixed inset-0 z-50 bg-black/70 flex items-center justify-center" (click)="closeModal()">
        <img [src]="modalImageUrl" class="max-h-[80vh] max-w-[90vw] rounded shadow-lg" (click)="$event.stopPropagation()" />
      </div>
    </div>
  `
})
export class ViolationsViewerComponent implements OnInit, OnDestroy {
  students: { student_id: string; student_name: string }[] = [];
  violationsByStudent: { [key: string]: Violation[] } = {};
  selectedStudent: string = '';
  loading = true;
  showModal = false;
  modalImageUrl = '';

  readonly AlertTriangleIcon = AlertTriangle;
  readonly ClockIcon = Clock;
  readonly XCircleIcon = XCircle;
  readonly RefreshIcon = RefreshCw;
  readonly PauseIcon = Pause;
  readonly PlayIcon = Play;

  // Auto-refresh properties
  private refreshSubscription?: Subscription;
  private websocketSubscription?: Subscription;
  autoRefreshEnabled = true;
  refreshInterval = 5000; // 5 seconds - less aggressive since we have WebSocket
  lastRefreshTime?: Date;
  private websocket?: WebSocket;

  constructor(private apiService: ApiService, private sanitizer: DomSanitizer) { }

  ngOnDestroy(): void {
    this.stopAutoRefresh();
    this.disconnectWebSocket();
  }

  async ngOnInit(): Promise<void> {
    await this.loadViolations();
    this.startAutoRefresh();
    this.connectWebSocket();
  }

  async loadViolations(): Promise<void> {
    this.loading = true;
    try {
      const sessions = await this.apiService.getSessions().toPromise() || [];
      // Get list of unique students with names
      const studentMap: { [key: string]: { name: string; sessionIds: string[] } } = {};
      sessions.forEach((s: any) => {
        if (!s.student_id) return;
        if (!studentMap[s.student_id]) studentMap[s.student_id] = { name: s.student_name || s.student_id, sessionIds: [] };
        if (s.id) studentMap[s.student_id].sessionIds.push(s.id);
      });
      this.students = Object.entries(studentMap).map(([student_id, info]) => ({ student_id, student_name: info.name }));
      if (!this.selectedStudent && this.students.length) {
        this.selectedStudent = this.students[0].student_id;
      }
      
      // Store existing violation IDs to avoid duplicates
      const existingViolationIds = new Set<string>();
      Object.values(this.violationsByStudent).forEach(violations => {
        violations.forEach(v => existingViolationIds.add(v.id));
      });
      
      // Fetch all violations, grouped per student (aggregate across sessions)
      for (const [studentId, info] of Object.entries(studentMap)) {
        const aggregated: Violation[] = this.violationsByStudent[studentId] || [];
        
        for (const sid of info.sessionIds) {
          const v = await this.apiService.getViolations(sid).toPromise();
          if (v && v.length) {
            // Only add new violations that we haven't seen before
            const newViolations = v.filter((violation: any) => !existingViolationIds.has(violation.id));
            if (newViolations.length > 0) {
              aggregated.push(...newViolations);
              console.log(`Added ${newViolations.length} new violations for student ${studentId}`);
            }
          }
        }
        
        // Sort all violations by timestamp (newest first)
        aggregated.sort((a: any, b: any) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime());
        this.violationsByStudent[studentId] = aggregated;
      }
      
      this.lastRefreshTime = new Date();
      console.log('Violations updated:', Object.keys(this.violationsByStudent).length, 'students');
    } catch (e) { 
      console.error('Error loading violations:', e); 
    }
    this.loading = false;
  }

  selectStudent(student_id: string): void {
    this.selectedStudent = student_id;
  }

  getCurrentViolations(): Violation[] {
    return this.violationsByStudent[this.selectedStudent] || [];
  }

  openImageModal(url: string): void {
    this.modalImageUrl = url;
    this.showModal = true;
  }

  closeModal(): void {
    this.showModal = false;
    this.modalImageUrl = '';
  }

  getEvidenceUrl(v: Violation): string {
    // Prefer evidence_url returned by backend; it is a path like /evidence/<id>.jpg
    if (v.evidence_url) return `${environment.backendUrl}${v.evidence_url}`;
    const anyV: any = v as any;
    if (anyV && anyV.evidence_path) return `${environment.backendUrl}${anyV.evidence_path}`;
    return '';
  }

  hasEvidence(v: Violation): boolean {
    return !!(v.evidence_url || (v as any)?.evidence_path);
  }

  getConfidencePct(v: Violation): string {
    // Try multiple possible fields for confidence
    const c = (v as any)?.confidence ?? (v as any)?.confidence_score ?? 
              (v as any)?.speech_metrics?.confidence ?? 
              (v as any)?.gaze_metrics?.confidence ??
              (v as any)?.head_metrics?.confidence;
    
    if (typeof c === 'number') {
      // Ensure confidence is between 0 and 1, then convert to percentage
      const normalizedConf = Math.max(0, Math.min(1, c));
      return `${(normalizedConf * 100).toFixed(1)}%`;
    }
    return '—';
  }

  onStudentChange(): void {
    // Filter is handled in template
  }

  getFilteredViolations(): { studentId: string; violations: Violation[] }[] {
    return Object.entries(this.violationsByStudent)
      .filter(([studentId]) => !this.selectedStudent || this.selectedStudent === studentId)
      .map(([studentId, violations]) => ({ studentId, violations }));
  }

  getSeverityClass(severity: string): string {
    switch (severity) {
      case 'critical': return 'bg-red-100 border-red-500 text-red-900';
      case 'high': return 'bg-orange-100 border-orange-500 text-orange-900';
      case 'medium': return 'bg-yellow-100 border-yellow-500 text-yellow-900';
      default: return 'bg-blue-100 border-blue-500 text-blue-900';
    }
  }

  getSeverityBadgeClass(severity: string): string {
    switch (severity) {
      case 'critical': return 'bg-red-100 text-red-800';
      case 'high': return 'bg-orange-100 text-orange-800';
      case 'medium': return 'bg-yellow-100 text-yellow-800';
      case 'low': return 'bg-blue-100 text-blue-800';
      default: return 'bg-gray-100 text-gray-800';
    }
  }

  getConfidenceValue(v: Violation): number {
    // Try multiple possible fields for confidence
    const c = (v as any)?.confidence ?? (v as any)?.confidence_score ?? 
              (v as any)?.speech_metrics?.confidence ?? 
              (v as any)?.gaze_metrics?.confidence ??
              (v as any)?.head_metrics?.confidence;
    
    if (typeof c === 'number') {
      // Ensure confidence is between 0 and 1, then convert to percentage
      const normalizedConf = Math.max(0, Math.min(1, c));
      return normalizedConf * 100;
    }
    return 0;
  }

  getConfidenceBarClass(v: Violation): string {
    const confidence = this.getConfidenceValue(v);
    if (confidence >= 80) return 'bg-green-500';
    if (confidence >= 60) return 'bg-yellow-500';
    if (confidence >= 40) return 'bg-orange-500';
    return 'bg-red-500';
  }

  // Group current student's violations by session
  getStudentSessionGroups(): { sessionId: string; violations: Violation[] }[] {
    const entries = this.getFilteredViolations();
    const map: { [sessionId: string]: Violation[] } = {};
    entries.forEach(entry => {
      entry.violations.forEach(v => {
        const sid = (v as any).session_id || 'unknown';
        if (!map[sid]) map[sid] = [];
        map[sid].push(v);
      });
    });
    return Object.entries(map).map(([sessionId, violations]) => ({ sessionId, violations }));
  }

  onDeleteViolation(v: Violation): void {
    if (!v?.id) return;
    const ok = confirm('Are you sure you want to delete this violation? This action cannot be undone.');
    if (!ok) return;
    
    this.apiService.deleteViolation(v.id).subscribe({
      next: () => {
        // Remove from local map
        Object.keys(this.violationsByStudent).forEach(studentId => {
          this.violationsByStudent[studentId] = (this.violationsByStudent[studentId] || []).filter(x => x.id !== v.id);
        });
        console.log('Violation deleted successfully');
      },
      error: (error) => {
        console.error('Error deleting violation:', error);
        alert('Failed to delete violation. Please try again.');
      }
    });
  }

  startAutoRefresh(): void {
    if (this.refreshSubscription) {
      this.refreshSubscription.unsubscribe();
    }
    
    if (this.autoRefreshEnabled) {
      this.refreshSubscription = interval(this.refreshInterval)
        .pipe(
          switchMap(() => {
            if (!this.loading && this.autoRefreshEnabled) {
              return this.loadViolationsAsync();
            }
            return [];
          })
        )
        .subscribe();
    }
  }

  stopAutoRefresh(): void {
    if (this.refreshSubscription) {
      this.refreshSubscription.unsubscribe();
      this.refreshSubscription = undefined;
    }
  }

  toggleAutoRefresh(): void {
    this.autoRefreshEnabled = !this.autoRefreshEnabled;
    if (this.autoRefreshEnabled) {
      this.startAutoRefresh();
    } else {
      this.stopAutoRefresh();
    }
  }

  // Force a complete refresh (clear and reload all)
  async forceRefresh(): Promise<void> {
    this.violationsByStudent = {}; // Clear all data
    await this.loadViolations();
  }

  async manualRefresh(): Promise<void> {
    await this.loadViolations();
  }

  private async loadViolationsAsync(): Promise<void> {
    try {
      const sessions = await this.apiService.getSessions().toPromise() || [];
      const studentMap: { [key: string]: { name: string; sessionIds: string[] } } = {};
      sessions.forEach((s: any) => {
        if (!s.student_id) return;
        if (!studentMap[s.student_id]) studentMap[s.student_id] = { name: s.student_name || s.student_id, sessionIds: [] };
        if (s.id) studentMap[s.student_id].sessionIds.push(s.id);
      });
      
      // Store existing violation IDs to avoid duplicates
      const existingViolationIds = new Set<string>();
      Object.values(this.violationsByStudent).forEach(violations => {
        violations.forEach(v => existingViolationIds.add(v.id));
      });
      
      let newViolationsCount = 0;
      
      for (const [studentId, info] of Object.entries(studentMap)) {
        const existing = this.violationsByStudent[studentId] || [];
        
        for (const sid of info.sessionIds) {
          const v = await this.apiService.getViolations(sid).toPromise();
          if (v && v.length) {
            // Only add new violations
            const newViolations = v.filter((violation: any) => !existingViolationIds.has(violation.id));
            if (newViolations.length > 0) {
              existing.push(...newViolations);
              newViolationsCount += newViolations.length;
            }
          }
        }
        
        // Sort by timestamp (newest first)
        existing.sort((a: any, b: any) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime());
        this.violationsByStudent[studentId] = existing;
      }
      
      if (newViolationsCount > 0) {
        console.log(`Auto-refresh: Added ${newViolationsCount} new violations`);
      }
      
      this.lastRefreshTime = new Date();
    } catch (e) {
      console.error('Error refreshing violations:', e);
    }
  }

  formatTime(date: Date): string {
    if (!date) return 'N/A';
    return date.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: true
    });
  }

  formatDate(dateString: string): string {
    if (!dateString) return 'N/A';
    
    try {
      // Handle both ISO string and timestamp formats
      let date: Date;
      
      if (typeof dateString === 'string') {
        // If it's already a valid ISO string with timezone, parse directly
        if (dateString.includes('T') || dateString.includes('Z') || dateString.includes('+')) {
          // ISO format - parse as is (handles timezone automatically)
          date = new Date(dateString);
        } else if (!isNaN(Number(dateString))) {
          // Numeric timestamp
          date = new Date(Number(dateString));
        } else {
          // Try parsing as is
          date = new Date(dateString);
        }
      } else {
        date = new Date(dateString);
      }
      
      // Check if date is valid
      if (isNaN(date.getTime())) {
        console.warn('Invalid date string:', dateString);
        return 'Invalid Date';
      }
      
      // Format in local timezone
      return date.toLocaleString('en-US', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: true
      });
    } catch (error) {
      console.error('Error formatting date:', dateString, error);
      return 'Invalid Date';
    }
  }

  hasMetrics(metrics: any): boolean {
    return metrics && Object.keys(metrics).length > 0;
  }

  getViolationsCount(): number {
    return Object.keys(this.violationsByStudent).length;
  }

  formatViolationType(type: string): string {
    return type.replace(/_/g, ' ').toUpperCase();
  }

  getSessionId(sessionId: string): string {
    return sessionId.substring(0, 8);
  }

  formatNumber(value: number, decimals: number): string {
    return value.toFixed(decimals);
  }

  formatGazeOffset(offset: number[]): string {
    if (!offset || offset.length < 2) return 'N/A';
    return `(${offset[0].toFixed(1)}, ${offset[1].toFixed(1)})`;
  }

  private connectWebSocket(): void {
    try {
      const wsUrl = `ws://127.0.0.1:8000/ws/admin/admin-${Date.now()}`;
      this.websocket = new WebSocket(wsUrl);
      
      this.websocket.onopen = () => {
        console.log('Admin WebSocket connected for violations monitoring');
      };
      
      this.websocket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.type === 'violation_detected') {
            console.log('Real-time violation received:', data);
            this.handleRealTimeViolation(data);
          }
        } catch (e) {
          console.error('Error parsing WebSocket message:', e);
        }
      };
      
      this.websocket.onerror = (error) => {
        console.error('WebSocket error:', error);
      };
      
      this.websocket.onclose = () => {
        console.log('WebSocket connection closed');
        // Reconnect after 3 seconds
        setTimeout(() => {
          if (!this.websocket || this.websocket.readyState === WebSocket.CLOSED) {
            this.connectWebSocket();
          }
        }, 3000);
      };
    } catch (e) {
      console.error('Error connecting WebSocket:', e);
    }
  }

  private disconnectWebSocket(): void {
    if (this.websocket) {
      this.websocket.close();
      this.websocket = undefined;
    }
  }

  private handleRealTimeViolation(data: any): void {
    if (data.violations && Array.isArray(data.violations)) {
      const sessionId = data.session_id;
      
      // Find which student this session belongs to
      let targetStudentId: string | null = null;
      for (const [studentId, violations] of Object.entries(this.violationsByStudent)) {
        if (violations.some((v: any) => v.session_id === sessionId)) {
          targetStudentId = studentId;
          break;
        }
      }
      
      if (targetStudentId) {
        const existingViolations = this.violationsByStudent[targetStudentId] || [];
        const existingIds = new Set(existingViolations.map(v => v.id));
        
        // Add new violations that we haven't seen
        const newViolations = data.violations.filter((v: any) => !existingIds.has(v.id));
        if (newViolations.length > 0) {
          existingViolations.unshift(...newViolations); // Add to beginning (newest first)
          this.violationsByStudent[targetStudentId] = existingViolations;
          console.log(`Real-time: Added ${newViolations.length} violations for student ${targetStudentId}`);
        }
      }
    }
  }
}