import { Component, Input, Output, EventEmitter } from '@angular/core';
import { CommonModule } from '@angular/common';
import { LucideAngularModule, X, Clock, Calendar, FileText, CheckCircle } from 'lucide-angular';
import { Exam } from '../../models/exam.model';

@Component({
  selector: 'app-exam-viewer',
  standalone: true,
  imports: [CommonModule, LucideAngularModule],
  template: `
    <div class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-lg w-full max-w-4xl max-h-[90vh] overflow-y-auto">
        <div class="p-6 border-b flex items-center justify-between">
          <h2 class="text-xl font-semibold">Exam Details</h2>
          <button (click)="close.emit()" class="p-2 hover:bg-gray-100 rounded">
            <lucide-icon [img]="XIcon" class="w-4 h-4"></lucide-icon>
          </button>
        </div>
        
        <div class="p-6 space-y-6">
          <!-- Exam Info -->
          <div class="bg-gray-50 p-4 rounded-lg">
            <h3 class="text-lg font-semibold mb-3">{{ exam.title }}</h3>
            <p class="text-gray-600 mb-4">{{ exam.description }}</p>
            
            <div class="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
              <div class="flex items-center gap-2">
                <lucide-icon [img]="ClockIcon" class="w-4 h-4 text-blue-600"></lucide-icon>
                <span>Duration: {{ exam.duration_minutes }} minutes</span>
              </div>
              <div class="flex items-center gap-2">
                <lucide-icon [img]="CalendarIcon" class="w-4 h-4 text-green-600"></lucide-icon>
                <span>Start: {{ formatDate(exam.start_time) }}</span>
              </div>
              <div class="flex items-center gap-2">
                <lucide-icon [img]="FileTextIcon" class="w-4 h-4 text-purple-600"></lucide-icon>
                <span>Questions: {{ exam.questions?.length || 0 }}</span>
              </div>
            </div>
          </div>

          <!-- Questions -->
          <div *ngIf="exam.questions && exam.questions.length > 0">
            <h3 class="text-lg font-semibold mb-4">Questions</h3>
            <div class="space-y-4">
              <div *ngFor="let question of exam.questions; let i = index" class="border rounded-lg p-4">
                <h4 class="font-medium mb-3">{{ i + 1 }}. {{ question.text }}</h4>
                <div class="space-y-2">
                  <div *ngFor="let option of question.options; let j = index" 
                       class="flex items-center gap-2 p-2 rounded"
                       [class]="j === question.correct_answer ? 'bg-green-50 border border-green-200' : 'bg-gray-50'">
                    <div class="w-6 h-6 rounded-full border-2 flex items-center justify-center"
                         [class]="j === question.correct_answer ? 'border-green-500 bg-green-500' : 'border-gray-300'">
                      <lucide-icon *ngIf="j === question.correct_answer" [img]="CheckCircleIcon" class="w-4 h-4 text-white"></lucide-icon>
                      <span *ngIf="j !== question.correct_answer" class="text-xs text-gray-500">{{ getOptionLabel(j) }}</span>
                    </div>
                    <span [class]="j === question.correct_answer ? 'font-medium text-green-700' : 'text-gray-700'">
                      {{ option }}
                    </span>
                    <span *ngIf="j === question.correct_answer" class="ml-auto text-xs text-green-600 font-medium">
                      Correct Answer
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div *ngIf="!exam.questions || exam.questions.length === 0" class="text-center py-8 text-gray-500">
            No questions added to this exam yet.
          </div>
        </div>

        <div class="p-6 border-t">
          <button 
            (click)="close.emit()" 
            class="w-full bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-md"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  `
})
export class ExamViewerComponent {
  @Input() exam!: Exam;
  @Output() close = new EventEmitter<void>();

  readonly XIcon = X;
  readonly ClockIcon = Clock;
  readonly CalendarIcon = Calendar;
  readonly FileTextIcon = FileText;
  readonly CheckCircleIcon = CheckCircle;

  formatDate(dateString: string): string {
    return new Date(dateString).toLocaleString();
  }

  getOptionLabel(index: number): string {
    return String.fromCharCode(65 + index);
  }
}