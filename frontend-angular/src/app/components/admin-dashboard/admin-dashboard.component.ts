import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterModule } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../../services/auth.service';
import { ApiService } from '../../services/api.service';
import { ToastService } from '../../services/toast.service';
import { Exam, Session, Violation } from '../../models/exam.model';
import { User } from '../../models/user.model';
import { LucideAngularModule, LogOut, BookOpen, Users, AlertTriangle, TrendingUp, LayoutDashboard, FileText, Activity, UserCheck, Plus, Trash2, Eye, Monitor, Edit, Settings } from 'lucide-angular';
import { ExamCreatorComponent } from '../exam-creator/exam-creator.component';
import { ViolationsViewerComponent } from '../violations-viewer/violations-viewer.component';
import { AdminMonitoringComponent } from '../admin-monitoring/admin-monitoring.component';
import { ExamViewerComponent } from '../exam-viewer/exam-viewer.component';

@Component({
  selector: 'app-admin-dashboard',
  standalone: true,
  imports: [CommonModule, RouterModule, FormsModule, LucideAngularModule, ExamCreatorComponent, ViolationsViewerComponent, AdminMonitoringComponent, ExamViewerComponent],
  template: `
    <div class="min-h-screen bg-gradient-to-br from-gray-50 to-gray-100">
      <div class="flex">
        <!-- Sidebar -->
        <div class="w-64 bg-white shadow-lg min-h-screen">
          <div class="p-6 border-b">
            <h1 class="text-2xl font-bold gradient-text">ExamGuard</h1>
            <p class="text-sm text-gray-600 mt-1">{{ user?.full_name }}</p>
          </div>

          <nav class="p-4">
            <button *ngFor="let item of navItems" 
               (click)="setCurrentView(item.view)"
               [class]="'flex items-center gap-3 px-4 py-3 rounded-lg mb-2 transition-all w-full text-left ' + (currentView === item.view ? 'bg-blue-50 text-blue-600 font-medium' : 'text-gray-700 hover:bg-gray-100')">
              <lucide-icon [img]="item.icon" class="w-5 h-5"></lucide-icon>
              {{ item.label }}
            </button>

            <button
              (click)="logout()"
              class="flex items-center gap-3 px-4 py-3 rounded-lg mb-2 text-red-600 hover:bg-red-50 w-full mt-8 transition-all"
            >
              <lucide-icon [img]="LogOutIcon" class="w-5 h-5"></lucide-icon>
              Logout
            </button>
          </nav>
        </div>

        <!-- Main Content -->
        <div class="flex-1 p-8">
          <div [ngSwitch]="currentView">
            <!-- Overview -->
            <div *ngSwitchCase="'overview'">
              <div class="mb-8">
                <h2 class="text-3xl font-bold text-gray-900 mb-2">Admin Dashboard</h2>
                <p class="text-gray-600">Monitor and manage all proctoring activities</p>
              </div>

              <!-- Stats Cards -->
              <div class="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
                <div class="bg-white p-6 rounded-lg shadow card-hover">
                  <div class="flex items-center justify-between mb-2">
                    <h3 class="text-sm font-medium text-gray-700">Total Exams</h3>
                    <lucide-icon [img]="BookOpenIcon" class="h-4 w-4 text-blue-600"></lucide-icon>
                  </div>
                  <div class="text-3xl font-bold">{{ stats?.total_exams || 0 }}</div>
                  <p class="text-xs text-gray-600 mt-1">Created exams</p>
                </div>

                <div class="bg-white p-6 rounded-lg shadow card-hover">
                  <div class="flex items-center justify-between mb-2">
                    <h3 class="text-sm font-medium text-gray-700">Active Sessions</h3>
                    <lucide-icon [img]="ActivityIcon" class="h-4 w-4 text-green-600"></lucide-icon>
                  </div>
                  <div class="text-3xl font-bold">{{ stats?.active_sessions || 0 }}</div>
                  <p class="text-xs text-gray-600 mt-1">Ongoing exams</p>
                </div>

                <div class="bg-white p-6 rounded-lg shadow card-hover">
                  <div class="flex items-center justify-between mb-2">
                    <h3 class="text-sm font-medium text-gray-700">Total Violations</h3>
                    <lucide-icon [img]="AlertTriangleIcon" class="h-4 w-4 text-orange-600"></lucide-icon>
                  </div>
                  <div class="text-3xl font-bold">{{ stats?.total_violations || 0 }}</div>
                  <p class="text-xs text-gray-600 mt-1">Detected issues</p>
                </div>

                <div class="bg-white p-6 rounded-lg shadow card-hover">
                  <div class="flex items-center justify-between mb-2">
                    <h3 class="text-sm font-medium text-gray-700">Total Students</h3>
                    <lucide-icon [img]="UsersIcon" class="h-4 w-4 text-indigo-600"></lucide-icon>
                  </div>
                  <div class="text-3xl font-bold">{{ stats?.total_students || 0 }}</div>
                  <p class="text-xs text-gray-600 mt-1">Registered users</p>
                </div>
              </div>

              <!-- Recent Sessions -->
              <div class="bg-white p-6 rounded-lg shadow">
                <div class="border-b pb-4 mb-4">
                  <h3 class="text-lg font-semibold">Recent Sessions</h3>
                  <p class="text-gray-600 text-sm">Latest proctoring sessions</p>
                </div>
                <div *ngIf="sessions.length === 0" class="text-gray-500 text-center py-8">
                  No sessions yet
                </div>
                <div *ngIf="sessions.length > 0" class="space-y-3">
                  <div *ngFor="let session of sessions.slice(0, 5)" 
                       class="flex items-center justify-between p-4 bg-gray-50 rounded-lg">
                    <div>
                      <p class="font-medium">Session: {{ session.id.substring(0, 8) }}</p>
                      <p class="text-sm text-gray-600">Started: {{ formatDate(session.started_at || session.start_time) }}</p>
                    </div>
                    <div class="flex items-center gap-3">
                      <span [class]="'px-3 py-1 rounded-full text-xs font-medium ' + getStatusClass(session.status)">
                        {{ session.status }}
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- Exams Management -->
            <div *ngSwitchCase="'exams'">
              <div class="flex items-center justify-between mb-6">
                <div>
                  <h2 class="text-3xl font-bold text-gray-900 mb-2">Exams Management</h2>
                  <p class="text-gray-600">Create and manage exam schedules</p>
                </div>
                <button 
                  (click)="createNewExam()"
                  class="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-md flex items-center gap-2"
                >
                  <lucide-icon [img]="PlusIcon" class="w-4 h-4"></lucide-icon>
                  Create Exam
                </button>
              </div>

              <div class="grid grid-cols-1 gap-4">
                <div *ngFor="let exam of exams" class="bg-white p-6 rounded-lg shadow card-hover">
                  <div class="flex items-start justify-between">
                    <div class="flex-1">
                      <h3 class="text-xl font-semibold mb-2">{{ exam.title }}</h3>
                      <p class="text-gray-600 mb-3">{{ exam.description }}</p>
                      <div class="flex gap-4 text-sm text-gray-500">
                        <span>Duration: {{ exam.duration_minutes }} min</span>
                        <span>Questions: {{ exam.questions?.length || 0 }}</span>
                        <span>Start: {{ formatDate(exam.start_time) }}</span>
                      </div>
                    </div>
                    <div class="flex gap-2">
                      <button 
                        (click)="viewExam(exam)"
                        class="px-3 py-1 text-sm border border-gray-300 rounded hover:bg-gray-50 flex items-center gap-1"
                        title="View Exam"
                      >
                        <lucide-icon [img]="EyeIcon" class="w-4 h-4"></lucide-icon>
                      </button>
                      <button 
                        (click)="editExam(exam)"
                        class="px-3 py-1 text-sm border border-blue-300 text-blue-700 rounded hover:bg-blue-50 flex items-center gap-1"
                        title="Edit Exam"
                      >
                        <lucide-icon [img]="EditIcon" class="w-4 h-4"></lucide-icon>
                      </button>
                      <button 
                        (click)="deleteExam(exam.id)"
                        class="px-3 py-1 text-sm bg-red-100 text-red-700 rounded hover:bg-red-200 flex items-center gap-1"
                        title="Delete Exam"
                      >
                        <lucide-icon [img]="Trash2Icon" class="w-4 h-4"></lucide-icon>
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- Sessions Management -->
            <div *ngSwitchCase="'sessions'">
              <div class="mb-8">
                <h2 class="text-3xl font-bold text-gray-900 mb-2">Sessions Management</h2>
                <p class="text-gray-600">View and manage all exam sessions</p>
              </div>

              <div class="bg-white rounded-lg shadow">
                <div class="p-6 border-b">
                  <h3 class="text-lg font-semibold">All Sessions</h3>
                  <p class="text-gray-600 text-sm">Complete list of exam sessions</p>
                </div>
                
                <div *ngIf="sessions.length === 0" class="p-8 text-center text-gray-500">
                  No sessions found
                </div>
                
                <div *ngIf="sessions.length > 0" class="overflow-x-auto">
                  <table class="w-full">
                    <thead class="bg-gray-50">
                      <tr>
                        <th class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Session ID</th>
                        <th class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Student</th>
                        <th class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Exam ID</th>
                        <th class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Started</th>
                        <th class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Ended</th>
                        <th class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                        <th class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Violations</th>
                      </tr>
                    </thead>
                    <tbody class="bg-white divide-y divide-gray-200">
                      <tr *ngFor="let session of sessions" class="hover:bg-gray-50">
                        <td class="px-6 py-4 whitespace-nowrap text-sm font-mono text-gray-900">
                          {{ session.id.substring(0, 8) }}...
                        </td>
                        <td class="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                          {{ getStudentName(session) }}
                        </td>
                        <td class="px-6 py-4 whitespace-nowrap text-sm font-mono text-gray-500">
                          {{ session.exam_id.substring(0, 8) }}...
                        </td>
                        <td class="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                          {{ getStartDate(session) }}
                        </td>
                        <td class="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                          {{ getEndDate(session) }}
                        </td>
                        <td class="px-6 py-4 whitespace-nowrap">
                          <span [class]="'px-2 py-1 text-xs font-medium rounded-full ' + getStatusClass(session.status)">
                            {{ session.status }}
                          </span>
                        </td>
                        <td class="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                          <span class="font-medium">{{ session.violations_count || 0 }}</span>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            <!-- Violations -->
            <div *ngSwitchCase="'violations'">
              <app-violations-viewer></app-violations-viewer>
            </div>

            

            <!-- Detection Settings -->
            <div *ngSwitchCase="'detection-settings'">
              <div class="mb-8">
                <h2 class="text-3xl font-bold text-gray-900 mb-2">Detection Threshold Settings</h2>
                <p class="text-gray-600">Configure detection sensitivity and thresholds for proctoring violations</p>
              </div>

              <!-- Service Enable/Disable Toggles -->
              <div class="bg-white p-6 rounded-lg shadow mb-6" *ngIf="thresholdData">
                <div class="border-b pb-4 mb-4">
                  <h3 class="text-lg font-semibold flex items-center gap-2">
                    <lucide-icon [img]="SettingsIcon" class="w-5 h-5"></lucide-icon>
                    Detection Services
                  </h3>
                  <p class="text-gray-600 text-sm mt-1">Enable or disable specific detection services</p>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div *ngFor="let serviceKey of serviceKeys" class="flex items-center justify-between p-4 border rounded-lg hover:bg-gray-50 transition-colors">
                    <div class="flex-1">
                      <h4 class="font-medium text-gray-900">{{ getServiceInfo(serviceKey)?.name || serviceKey }}</h4>
                      <p class="text-sm text-gray-500 mt-1">{{ getServiceInfo(serviceKey)?.description }}</p>
                    </div>
                    <label class="relative inline-flex items-center cursor-pointer ml-4">
                      <input
                        type="checkbox"
                        [(ngModel)]="currentThresholds.services_enabled[serviceKey]"
                        class="sr-only peer"
                        [name]="'service_' + serviceKey"
                      >
                      <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-600"></div>
                    </label>
                  </div>
                </div>
              </div>

              <!-- Preset Configurations -->
              <div class="bg-white p-6 rounded-lg shadow mb-6">
                <div class="border-b pb-4 mb-4">
                  <h3 class="text-lg font-semibold flex items-center gap-2">
                    <lucide-icon [img]="SettingsIcon" class="w-5 h-5"></lucide-icon>
                    Preset Configurations
                  </h3>
                  <p class="text-gray-600 text-sm mt-1">Quickly apply pre-configured threshold settings</p>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
                  <div *ngFor="let preset of presets" class="border rounded-lg p-4 hover:border-blue-500 transition-colors">
                    <h4 class="font-semibold text-lg mb-2">{{ preset.name }}</h4>
                    <p class="text-sm text-gray-600 mb-4">{{ preset.description }}</p>
                    <button
                      (click)="applyPreset(preset.key)"
                      [disabled]="applyingPreset === preset.key"
                      class="w-full bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-md disabled:opacity-50 text-sm"
                    >
                      {{ applyingPreset === preset.key ? 'Applying...' : 'Apply Preset' }}
                    </button>
                  </div>
                </div>
              </div>

              <!-- Current Thresholds Display -->
              <div class="bg-white p-6 rounded-lg shadow mb-6" *ngIf="thresholdData">
                <div class="border-b pb-4 mb-4">
                  <h3 class="text-lg font-semibold">Current Threshold Settings</h3>
                  <p class="text-gray-600 text-sm">Adjust individual thresholds or use presets above</p>
                </div>

                <!-- Speech Detection -->
                <div class="mb-6" [class.opacity-50]="!currentThresholds.services_enabled?.speech_detection">
                  <div class="flex items-center justify-between mb-4">
                    <h4 class="font-semibold text-md text-gray-800">Speech Detection</h4>
                    <span class="text-xs px-2 py-1 rounded" [class]="currentThresholds.services_enabled?.speech_detection ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'">
                      {{ currentThresholds.services_enabled?.speech_detection ? 'Enabled' : 'Disabled' }}
                    </span>
                  </div>
                  <div class="space-y-4" [class.pointer-events-none]="!currentThresholds.services_enabled?.speech_detection">
                    <div *ngFor="let key of speechThresholds" class="border-l-4 border-blue-500 pl-4">
                      <div class="flex items-center justify-between mb-2">
                        <div>
                          <label class="text-sm font-medium text-gray-700">{{ getThresholdInfo(key)?.name || key }}</label>
                          <p class="text-xs text-gray-500">{{ getThresholdInfo(key)?.description }}</p>
                        </div>
                        <span class="text-sm font-mono bg-gray-100 px-2 py-1 rounded">{{ currentThresholds[key] }}</span>
                      </div>
                      <input
                        type="range"
                        [min]="getRange(key).min"
                        [max]="getRange(key).max"
                        [step]="getRange(key).step"
                        [(ngModel)]="currentThresholds[key]"
                        class="w-full"
                        [name]="key"
                      />
                      <div class="flex justify-between text-xs text-gray-500 mt-1">
                        <span>Min: {{ getRange(key).min }}</span>
                        <span class="text-blue-600">Recommended: {{ getThresholdInfo(key)?.recommended }}</span>
                        <span>Max: {{ getRange(key).max }}</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- Head Movement Detection -->
                <div class="mb-6" [class.opacity-50]="!currentThresholds.services_enabled?.head_movement_detection">
                  <div class="flex items-center justify-between mb-4">
                    <h4 class="font-semibold text-md text-gray-800">Head Movement Detection</h4>
                    <span class="text-xs px-2 py-1 rounded" [class]="currentThresholds.services_enabled?.head_movement_detection ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'">
                      {{ currentThresholds.services_enabled?.head_movement_detection ? 'Enabled' : 'Disabled' }}
                    </span>
                  </div>
                  <div class="space-y-4" [class.pointer-events-none]="!currentThresholds.services_enabled?.head_movement_detection">
                    <div *ngFor="let key of headMovementThresholds" class="border-l-4 border-green-500 pl-4">
                      <div class="flex items-center justify-between mb-2">
                        <div>
                          <label class="text-sm font-medium text-gray-700">{{ getThresholdInfo(key)?.name || key }}</label>
                          <p class="text-xs text-gray-500">{{ getThresholdInfo(key)?.description }}</p>
                        </div>
                        <span class="text-sm font-mono bg-gray-100 px-2 py-1 rounded">{{ currentThresholds[key] }}</span>
                      </div>
                      <input
                        type="range"
                        [min]="getRange(key).min"
                        [max]="getRange(key).max"
                        [step]="getRange(key).step"
                        [(ngModel)]="currentThresholds[key]"
                        class="w-full"
                        [name]="key"
                      />
                      <div class="flex justify-between text-xs text-gray-500 mt-1">
                        <span>Min: {{ getRange(key).min }}</span>
                        <span class="text-blue-600">Recommended: {{ getThresholdInfo(key)?.recommended }}</span>
                        <span>Max: {{ getRange(key).max }}</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- Gaze Detection -->
                <div class="mb-6" [class.opacity-50]="!currentThresholds.services_enabled?.gaze_detection">
                  <div class="flex items-center justify-between mb-4">
                    <h4 class="font-semibold text-md text-gray-800">Gaze Detection</h4>
                    <span class="text-xs px-2 py-1 rounded" [class]="currentThresholds.services_enabled?.gaze_detection ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'">
                      {{ currentThresholds.services_enabled?.gaze_detection ? 'Enabled' : 'Disabled' }}
                    </span>
                  </div>
                  <div class="space-y-4" [class.pointer-events-none]="!currentThresholds.services_enabled?.gaze_detection">
                    <div *ngFor="let key of gazeThresholds" class="border-l-4 border-purple-500 pl-4">
                      <div class="flex items-center justify-between mb-2">
                        <div>
                          <label class="text-sm font-medium text-gray-700">{{ getThresholdInfo(key)?.name || key }}</label>
                          <p class="text-xs text-gray-500">{{ getThresholdInfo(key)?.description }}</p>
                        </div>
                        <span class="text-sm font-mono bg-gray-100 px-2 py-1 rounded">{{ currentThresholds[key] }}</span>
                      </div>
                      <input
                        type="range"
                        [min]="getRange(key).min"
                        [max]="getRange(key).max"
                        [step]="getRange(key).step"
                        [(ngModel)]="currentThresholds[key]"
                        class="w-full"
                        [name]="key"
                      />
                      <div class="flex justify-between text-xs text-gray-500 mt-1">
                        <span>Min: {{ getRange(key).min }}</span>
                        <span class="text-blue-600">Recommended: {{ getThresholdInfo(key)?.recommended }}</span>
                        <span>Max: {{ getRange(key).max }}</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- Object Detection -->
                <div class="mb-6" [class.opacity-50]="!currentThresholds.services_enabled?.object_detection && !currentThresholds.services_enabled?.phone_detection">
                  <div class="flex items-center justify-between mb-4">
                    <h4 class="font-semibold text-md text-gray-800">Object Detection Confidence</h4>
                    <span class="text-xs px-2 py-1 rounded" [class]="(currentThresholds.services_enabled?.object_detection || currentThresholds.services_enabled?.phone_detection) ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'">
                      {{ (currentThresholds.services_enabled?.object_detection || currentThresholds.services_enabled?.phone_detection) ? 'Enabled' : 'Disabled' }}
                    </span>
                  </div>
                  <div class="space-y-4" [class.pointer-events-none]="!currentThresholds.services_enabled?.object_detection && !currentThresholds.services_enabled?.phone_detection">
                    <div *ngFor="let key of objectDetectionThresholds" class="border-l-4 border-orange-500 pl-4">
                      <div class="flex items-center justify-between mb-2">
                        <div>
                          <label class="text-sm font-medium text-gray-700">{{ getThresholdInfo(key)?.name || key }}</label>
                          <p class="text-xs text-gray-500">{{ getThresholdInfo(key)?.description }}</p>
                        </div>
                        <span class="text-sm font-mono bg-gray-100 px-2 py-1 rounded">{{ currentThresholds[key] }}</span>
                      </div>
                      <input
                        type="range"
                        [min]="getRange(key).min"
                        [max]="getRange(key).max"
                        [step]="getRange(key).step"
                        [(ngModel)]="currentThresholds[key]"
                        class="w-full"
                        [name]="key"
                      />
                      <div class="flex justify-between text-xs text-gray-500 mt-1">
                        <span>Min: {{ getRange(key).min }}</span>
                        <span class="text-blue-600">Recommended: {{ getThresholdInfo(key)?.recommended }}</span>
                        <span>Max: {{ getRange(key).max }}</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- Cooldown Periods -->
                <div class="mb-6">
                  <h4 class="font-semibold text-md mb-4 text-gray-800">Violation Cooldown Periods (seconds)</h4>
                  <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div *ngFor="let key of cooldownKeys" class="border rounded-lg p-3">
                      <div class="flex items-center justify-between mb-2">
                        <label class="text-sm font-medium text-gray-700 capitalize">{{ key.replace('_', ' ') }}</label>
                        <span class="text-sm font-mono bg-gray-100 px-2 py-1 rounded">{{ currentThresholds.violation_cooldown_seconds[key] }}</span>
                      </div>
                      <input
                        type="range"
                        min="1"
                        max="30"
                        step="1"
                        [(ngModel)]="currentThresholds.violation_cooldown_seconds[key]"
                        class="w-full"
                        [name]="'cooldown_' + key"
                      />
                      <div class="flex justify-between text-xs text-gray-500 mt-1">
                        <span>1s</span>
                        <span>30s</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- Save Button -->
                <div class="flex justify-end gap-4 mt-6">
                  <button
                    (click)="resetThresholds()"
                    class="px-4 py-2 border border-gray-300 rounded-md hover:bg-gray-50"
                  >
                    Reset
                  </button>
                  <button
                    (click)="saveThresholds()"
                    [disabled]="savingThresholds"
                    class="bg-blue-600 hover:bg-blue-700 text-white px-6 py-2 rounded-md disabled:opacity-50"
                  >
                    {{ savingThresholds ? 'Saving...' : 'Save Thresholds' }}
                  </button>
                </div>
              </div>
            </div>

            <!-- Face Recognition -->
            <div *ngSwitchCase="'face-recognition'">
              <div class="mb-8">
                <h2 class="text-3xl font-bold text-gray-900 mb-2">Face Verification System</h2>
                <p class="text-gray-600">Manage face verification settings and system status</p>
              </div>

              <!-- System Status -->
              <div class="bg-white p-6 rounded-lg shadow mb-6">
                <div class="border-b pb-4 mb-4">
                  <h3 class="text-lg font-semibold flex items-center gap-2">
                    <lucide-icon [img]="UserCheckIcon" class="w-5 h-5"></lucide-icon>
                    System Status
                  </h3>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <div class="text-center p-4 bg-green-50 rounded-lg">
                    <div class="text-2xl font-bold text-green-600">{{ faceVerificationStatus?.current_threshold || 0.6 }}</div>
                    <div class="text-sm text-gray-600">Current Threshold</div>
                  </div>
                  <div class="text-center p-4 bg-blue-50 rounded-lg">
                    <div class="text-2xl font-bold text-blue-600">{{ faceVerificationStatus?.face_detection_model || 'hog' }}</div>
                    <div class="text-sm text-gray-600">Detection Model</div>
                  </div>
                  <div class="text-center p-4 bg-purple-50 rounded-lg">
                    <div class="text-2xl font-bold text-purple-600">{{ faceVerificationStatus?.system_ready ? 'Ready' : 'Not Ready' }}</div>
                    <div class="text-sm text-gray-600">System Status</div>
                  </div>
                </div>
              </div>

              <!-- Threshold Configuration -->
              <div class="bg-white p-6 rounded-lg shadow mb-6">
                <div class="border-b pb-4 mb-4">
                  <h3 class="text-lg font-semibold">Verification Threshold</h3>
                  <p class="text-gray-600 text-sm">Adjust the similarity threshold for face verification (0.0 - 1.0)</p>
                </div>
                <div class="space-y-4">
                  <div class="flex items-center gap-4">
                    <label class="text-sm font-medium">Threshold:</label>
                    <input 
                      type="range" 
                      min="0.3" 
                      max="0.9" 
                      step="0.05" 
                      [(ngModel)]="newThreshold"
                      class="flex-1"
                    >
                    <span class="text-sm font-mono bg-gray-100 px-2 py-1 rounded">{{ newThreshold }}</span>
                  </div>
                  <div class="text-xs text-gray-500">
                    <p><strong>0.5-0.6:</strong> Lenient (more false positives, fewer false negatives)</p>
                    <p><strong>0.6-0.7:</strong> Balanced (recommended)</p>
                    <p><strong>0.7-0.8:</strong> Strict (fewer false positives, more false negatives)</p>
                  </div>
                  <button
                    (click)="updateVerificationThreshold()"
                    [disabled]="thresholdUpdating"
                    class="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-md disabled:opacity-50"
                  >
                    {{ thresholdUpdating ? 'Updating...' : 'Update Threshold' }}
                  </button>
                </div>
              </div>

              <!-- Model Training -->
              <div class="bg-white p-6 rounded-lg shadow">
                <div class="border-b pb-4 mb-4">
                  <h3 class="text-lg font-semibold">Model Training</h3>
                  <p class="text-gray-600 text-sm">Train the face recognition model with collected student samples</p>
                </div>
                <div class="space-y-4">
                  <p class="text-sm text-gray-600">
                    Click the button below to train the face recognition model with all collected student face samples.
                    This process may take a few minutes depending on the number of samples.
                  </p>
                  <button
                    (click)="trainFaceModel()"
                    [disabled]="faceTraining"
                    class="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-md disabled:opacity-50"
                  >
                    {{ faceTraining ? 'Training Model...' : 'Train Face Recognition Model' }}
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Exam Creator/Editor Modal -->
      <app-exam-creator 
        *ngIf="showExamCreator"
        [exam]="examToEdit"
        (close)="closeExamCreator()"
        (success)="onExamCreated()">
      </app-exam-creator>

      <!-- Exam Viewer Modal -->
      <app-exam-viewer 
        *ngIf="showExamViewer && selectedExam"
        [exam]="selectedExam"
        (close)="closeExamViewer()">
      </app-exam-viewer>
    </div>
  `
})
export class AdminDashboardComponent implements OnInit {
  user: User | null = null;
  exams: Exam[] = [];
  sessions: Session[] = [];
  violations: Violation[] = [];
  stats: any = null;
  loading = true;
  currentView = 'overview';
  showExamCreator = false;
  showExamViewer = false;
  selectedExam: Exam | null = null;
  examToEdit: Exam | null = null;
  faceTraining = false;
  faceVerificationStatus: any = null;
  newThreshold = 0.6;
  thresholdUpdating = false;
  
  // Detection Threshold Settings
  thresholdData: any = null;
  currentThresholds: any = {};
  thresholdInfo: any = {};
  savingThresholds = false;
  applyingPreset: string | null = null;
  
  speechThresholds = ['speech_mar_outer_enter', 'speech_mar_outer_exit', 'speech_mar_inner_enter', 'speech_min_duration_ms'];
  headMovementThresholds = ['head_movement_std_enter', 'head_movement_std_exit', 'head_min_duration_ms'];
  gazeThresholds = ['gaze_deviation_enter', 'gaze_deviation_exit', 'gaze_min_duration_ms'];
  objectDetectionThresholds = ['person_confidence', 'phone_confidence', 'object_confidence'];
  cooldownKeys = ['speaking', 'head_movement', 'looking_away', 'phone_detected', 'multiple_persons'];
  
  presets: any[] = [];
  serviceKeys: string[] = [];
  serviceInfo: any = {};
  


  navItems = [
    { view: 'overview', label: 'Overview', icon: LayoutDashboard },
    { view: 'exams', label: 'Exams', icon: FileText },
    { view: 'sessions', label: 'Sessions', icon: Activity },
    { view: 'violations', label: 'Violations', icon: AlertTriangle },
    { view: 'detection-settings', label: 'Detection Settings', icon: Settings },
    { view: 'face-recognition', label: 'Face Verification', icon: UserCheck },
  ];

  readonly LogOutIcon = LogOut;
  readonly BookOpenIcon = BookOpen;
  readonly UsersIcon = Users;
  readonly AlertTriangleIcon = AlertTriangle;
  readonly TrendingUpIcon = TrendingUp;
  readonly ActivityIcon = Activity;
  readonly PlusIcon = Plus;
  readonly EyeIcon = Eye;
  readonly EditIcon = Edit;
  readonly Trash2Icon = Trash2;
  readonly MonitorIcon = Monitor;
  readonly UserCheckIcon = UserCheck;
  readonly SettingsIcon = Settings;

  constructor(
    private authService: AuthService,
    private apiService: ApiService,
    private toastService: ToastService,
    private router: Router
  ) {}

  ngOnInit(): void {
    this.authService.user$.subscribe(user => this.user = user);
    this.loadData();
    this.loadFaceVerificationStatus();
    this.loadDetectionThresholds();
  }

  loadData(): void {
    Promise.all([
      this.apiService.getStats().toPromise(),
      this.apiService.getExams().toPromise(),
      this.apiService.getSessions().toPromise()
    ]).then(([stats, exams, sessions]) => {
      this.stats = stats;
      this.exams = exams || [];
      this.sessions = sessions || [];

      this.loading = false;
    }).catch(error => {
      this.toastService.error('Failed to load dashboard data');
      console.error('Failed to load data:', error);
      this.loading = false;
    });
  }



  setCurrentView(view: string): void {
    this.currentView = view;
  }

  getStatusClass(status: string): string {
    switch (status) {
      case 'active': return 'bg-green-100 text-green-700';
      case 'completed': return 'bg-blue-100 text-blue-700';
      case 'terminated': return 'bg-red-100 text-red-700';
      default: return 'bg-gray-100 text-gray-700';
    }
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

  deleteExam(examId: string): void {
    if (confirm('Are you sure you want to delete this exam?')) {
      this.apiService.deleteExam(examId).subscribe({
        next: () => {
          this.exams = this.exams.filter(e => e.id !== examId);
          this.toastService.success('Exam deleted successfully');
        },
        error: (error) => {
          this.toastService.error('Failed to delete exam');
          console.error('Failed to delete exam:', error);
        }
      });
    }
  }

  onExamCreated(): void {
    this.closeExamCreator();
    this.loadData();
  }

  closeExamCreator(): void {
    this.showExamCreator = false;
    this.examToEdit = null;
  }

  createNewExam(): void {
    this.examToEdit = null;
    this.showExamCreator = true;
  }

  editExam(exam: Exam): void {
    this.examToEdit = exam;
    this.showExamCreator = true;
  }

  viewExam(exam: Exam): void {
    this.selectedExam = exam;
    this.showExamViewer = true;
  }

  closeExamViewer(): void {
    this.showExamViewer = false;
    this.selectedExam = null;
  }

  trainFaceModel(): void {
    this.faceTraining = true;
    this.apiService.trainFaceModel().subscribe({
      next: (response: any) => {
        if (response.success) {
          this.toastService.success('Face recognition model trained successfully!');
        } else {
          this.toastService.error('Training failed: ' + response.message);
        }
        this.faceTraining = false;
      },
      error: (error) => {
        this.toastService.error('Failed to train model: ' + (error.error?.detail || error.message));
        this.faceTraining = false;
      }
    });
  }

  loadFaceVerificationStatus(): void {
    this.apiService.getFaceVerificationStatus().subscribe({
      next: (status) => {
        this.faceVerificationStatus = status;
        this.newThreshold = status.current_threshold || 0.6;
      },
      error: (error) => {
        console.error('Failed to load face verification status:', error);
      }
    });
  }

  updateVerificationThreshold(): void {
    this.thresholdUpdating = true;
    this.apiService.setVerificationThreshold(this.newThreshold).subscribe({
      next: (response) => {
        this.toastService.success(`Verification threshold updated to ${this.newThreshold}`);
        this.loadFaceVerificationStatus();
        this.thresholdUpdating = false;
      },
      error: (error) => {
        this.toastService.error('Failed to update threshold: ' + (error.error?.detail || error.message));
        this.thresholdUpdating = false;
      }
    });
  }

  logout(): void {
    this.authService.logout();
    this.router.navigate(['/login']);
  }

  loadDetectionThresholds(): void {
    this.apiService.getDetectionThresholds().subscribe({
      next: (data) => {
        this.thresholdData = data;
        this.currentThresholds = JSON.parse(JSON.stringify(data.thresholds));
        this.thresholdInfo = data.threshold_info || {};
        this.serviceInfo = data.service_info || {};
        this.serviceKeys = Object.keys(data.services_enabled || {});
        this.presets = Object.keys(data.presets || {}).map(key => ({
          key,
          name: data.presets[key].name,
          description: data.presets[key].description
        }));
        
        // Ensure services_enabled exists in currentThresholds
        if (!this.currentThresholds.services_enabled) {
          this.currentThresholds.services_enabled = data.services_enabled || {};
        }
      },
      error: (error) => {
        console.error('Failed to load detection thresholds:', error);
        this.toastService.error('Failed to load detection thresholds');
      }
    });
  }

  getServiceInfo(key: string): any {
    return this.serviceInfo[key] || {};
  }

  getThresholdInfo(key: string): any {
    return this.thresholdInfo[key] || {};
  }

  getRange(key: string): { min: number; max: number; step: number } {
    const info = this.getThresholdInfo(key);
    if (info.range) {
      const [min, max] = info.range.split(' - ').map(Number);
      if (key.includes('ms') || key.includes('duration')) {
        return { min, max, step: 100 };
      } else if (key.includes('confidence')) {
        return { min, max, step: 0.05 };
      } else {
        return { min, max, step: 0.01 };
      }
    }
    // Default ranges
    if (key.includes('mar') || key.includes('deviation')) {
      return { min: 0.1, max: 0.6, step: 0.01 };
    } else if (key.includes('std')) {
      return { min: 10, max: 60, step: 1 };
    } else if (key.includes('ms') || key.includes('duration')) {
      return { min: 500, max: 5000, step: 100 };
    } else if (key.includes('confidence')) {
      return { min: 0.3, max: 0.8, step: 0.05 };
    }
    return { min: 0, max: 1, step: 0.01 };
  }

  applyPreset(presetName: string): void {
    this.applyingPreset = presetName;
    this.apiService.applyPresetThresholds(presetName).subscribe({
      next: (response) => {
        this.toastService.success(`Preset '${presetName}' applied successfully`);
        this.loadDetectionThresholds();
        this.applyingPreset = null;
      },
      error: (error) => {
        this.toastService.error('Failed to apply preset: ' + (error.error?.detail || error.message));
        this.applyingPreset = null;
      }
    });
  }

  saveThresholds(): void {
    this.savingThresholds = true;
    this.apiService.updateDetectionThresholds(this.currentThresholds).subscribe({
      next: (response) => {
        this.toastService.success('Detection thresholds updated successfully');
        this.loadDetectionThresholds();
        this.savingThresholds = false;
      },
      error: (error) => {
        this.toastService.error('Failed to update thresholds: ' + (error.error?.detail || error.message));
        this.savingThresholds = false;
      }
    });
  }

  resetThresholds(): void {
    if (this.thresholdData) {
      this.currentThresholds = JSON.parse(JSON.stringify(this.thresholdData.thresholds));
      this.toastService.info('Thresholds reset to current saved values');
    }
  }

  getStudentName(session: any): string {
    return session.student_name || session.student_id.substring(0, 8);
  }

  getStartDate(session: Session): string {
    if (session.started_at) return this.formatDate(session.started_at);
    if (session.start_time) return this.formatDate(session.start_time);
    return 'N/A';
  }

  getEndDate(session: Session): string {
    if (session.ended_at) return this.formatDate(session.ended_at);
    if (session.end_time) return this.formatDate(session.end_time);
    return 'N/A';
  }
}