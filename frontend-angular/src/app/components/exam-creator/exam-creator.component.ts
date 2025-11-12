import { Component, Output, EventEmitter, Input, OnInit, OnChanges, SimpleChanges } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, Validators, ReactiveFormsModule, FormsModule } from '@angular/forms';
import { ApiService } from '../../services/api.service';
import { ToastService } from '../../services/toast.service';
import { LucideAngularModule, Plus, X, Trash2 } from 'lucide-angular';
import { Exam } from '../../models/exam.model';

@Component({
  selector: 'app-exam-creator',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, FormsModule, LucideAngularModule],
  template: `
    <div class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-lg w-full max-w-3xl max-h-[90vh] overflow-y-auto">
        <div class="p-6 border-b flex items-center justify-between">
          <h2 class="text-xl font-semibold">{{ isEditMode ? 'Edit Exam' : 'Create New Exam' }}</h2>
          <button (click)="onClose()" class="p-2 hover:bg-gray-100 rounded">
            <lucide-icon [img]="XIcon" class="w-4 h-4"></lucide-icon>
          </button>
        </div>
        <div class="p-6">
          <form [formGroup]="examForm" (ngSubmit)="onSubmit()" class="space-y-6">
            <div class="space-y-4">
              <div>
                <label class="block text-sm font-medium text-gray-700 mb-1">Exam Title</label>
                <input
                  formControlName="title"
                  placeholder="e.g., Mathematics Final Exam"
                  class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>

              <div>
                <label class="block text-sm font-medium text-gray-700 mb-1">Description</label>
                <textarea
                  formControlName="description"
                  placeholder="Brief description of the exam"
                  rows="3"
                  class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                ></textarea>
              </div>

              <div class="grid grid-cols-3 gap-4">
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-1">Duration (minutes)</label>
                  <input
                    type="number"
                    formControlName="duration_minutes"
                    min="1"
                    class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-1">Start Time</label>
                  <input
                    type="datetime-local"
                    formControlName="start_time"
                    class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-1">End Time</label>
                  <input
                    type="datetime-local"
                    formControlName="end_time"
                    class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                </div>
              </div>
            </div>

            <div class="border-t pt-6">
              <h3 class="font-semibold mb-4">Add Question</h3>
              <div class="space-y-3">
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-1">Question Text</label>
                  <textarea
                    [(ngModel)]="currentQuestion.text"
                    [ngModelOptions]="{standalone: true}"
                    placeholder="Enter your question"
                    rows="2"
                    class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                  ></textarea>
                </div>
                <div class="space-y-2">
                  <label class="block text-sm font-medium text-gray-700">Answer Options</label>
                  <div *ngFor="let option of currentQuestion.options; let i = index" class="flex items-center gap-2">
                    <input
                      type="radio"
                      [name]="'correct_' + i"
                      [value]="i"
                      [(ngModel)]="currentQuestion.correct_answer"
                      [ngModelOptions]="{standalone: true}"
                      class="text-blue-600"
                    />
                    <input
                      [(ngModel)]="currentQuestion.options[i]"
                      [ngModelOptions]="{standalone: true}"
                      [placeholder]="'Option ' + (i + 1)"
                      class="flex-1 px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                    />
                  </div>
                  <p class="text-xs text-gray-500">Select the radio button next to the correct answer</p>
                </div>
                <button
                  type="button"
                  (click)="addQuestion()"
                  class="w-full px-4 py-2 border border-gray-300 rounded-md hover:bg-gray-50 flex items-center justify-center gap-2"
                >
                  <lucide-icon [img]="PlusIcon" class="w-4 h-4"></lucide-icon>
                  Add Question
                </button>
              </div>
            </div>

            <div *ngIf="questions.length > 0" class="border-t pt-6">
              <h3 class="font-semibold mb-4">Questions Added ({{ questions.length }})</h3>
              <div class="space-y-3">
                <div *ngFor="let q of questions; let i = index" class="p-4 bg-gray-50 rounded-lg flex justify-between items-start">
                  <div class="flex-1">
                    <p class="font-medium">{{ i + 1 }}. {{ q.text }}</p>
                    <ul class="mt-2 space-y-1 text-sm text-gray-600">
                      <li *ngFor="let opt of q.options; let j = index" [class]="j === q.correct_answer ? 'font-semibold text-green-600' : ''">
                        {{ j === q.correct_answer ? '✓' : '•' }} {{ opt }}
                      </li>
                    </ul>
                  </div>
                  <button
                    type="button"
                    (click)="removeQuestion(i)"
                    class="p-2 hover:bg-gray-200 rounded"
                  >
                    <lucide-icon [img]="Trash2Icon" class="w-4 h-4 text-red-600"></lucide-icon>
                  </button>
                </div>
              </div>
            </div>

            <div class="flex gap-3 pt-6 border-t">
              <button type="button" (click)="onClose()" class="flex-1 px-4 py-2 border border-gray-300 rounded-md hover:bg-gray-50">
                Cancel
              </button>
              <button 
                type="submit" 
                [disabled]="loading || examForm.invalid"
                class="flex-1 bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-md disabled:opacity-50"
              >
                {{ loading ? (isEditMode ? 'Updating...' : 'Creating...') : (isEditMode ? 'Update Exam' : 'Create Exam') }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  `
})
export class ExamCreatorComponent implements OnInit, OnChanges {
  @Input() exam: Exam | null = null;
  @Output() close = new EventEmitter<void>();
  @Output() success = new EventEmitter<void>();

  examForm: FormGroup;
  loading = false;
  questions: any[] = [];
  currentQuestion = { text: '', options: ['', '', '', ''], correct_answer: 0 };
  isEditMode = false;

  private resetForm(): void {
    this.isEditMode = false;
    this.questions = [];
    this.currentQuestion = { text: '', options: ['', '', '', ''], correct_answer: 0 };
    this.examForm.reset({
      title: '',
      description: '',
      duration_minutes: 60,
      start_time: '',
      end_time: ''
    });
  }

  readonly XIcon = X;
  readonly PlusIcon = Plus;
  readonly Trash2Icon = Trash2;

  constructor(
    private fb: FormBuilder,
    private apiService: ApiService,
    private toastService: ToastService
  ) {
    this.examForm = this.fb.group({
      title: ['', Validators.required],
      description: ['', Validators.required],
      duration_minutes: [60, [Validators.required, Validators.min(1)]],
      start_time: ['', Validators.required],
      end_time: ['', Validators.required]
    });
  }

  ngOnInit(): void {
    if (this.exam) {
      this.loadExamData(this.exam);
    }
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['exam']) {
      if (changes['exam'].currentValue) {
        this.loadExamData(changes['exam'].currentValue);
      } else {
        // Exam was cleared, reset form
        this.resetForm();
      }
    }
  }

  onClose(): void {
    this.resetForm();
    this.close.emit();
  }

  loadExamData(exam: Exam): void {
    this.isEditMode = true;
    this.questions = exam.questions || [];
    
    // Convert ISO datetime to datetime-local format
    const formatForInput = (isoString: string): string => {
      if (!isoString) return '';
      const date = new Date(isoString);
      // Format as YYYY-MM-DDTHH:mm for datetime-local input
      const year = date.getFullYear();
      const month = String(date.getMonth() + 1).padStart(2, '0');
      const day = String(date.getDate()).padStart(2, '0');
      const hours = String(date.getHours()).padStart(2, '0');
      const minutes = String(date.getMinutes()).padStart(2, '0');
      return `${year}-${month}-${day}T${hours}:${minutes}`;
    };

    this.examForm.patchValue({
      title: exam.title,
      description: exam.description,
      duration_minutes: exam.duration_minutes,
      start_time: formatForInput(exam.start_time),
      end_time: formatForInput(exam.end_time)
    });
  }

  addQuestion(): void {
    if (!this.currentQuestion.text || this.currentQuestion.options.some(opt => !opt)) {
      this.toastService.error('Please fill in all question fields');
      return;
    }
    this.questions.push({ ...this.currentQuestion });
    this.currentQuestion = { text: '', options: ['', '', '', ''], correct_answer: 0 };
    this.toastService.success('Question added');
  }

  removeQuestion(index: number): void {
    this.questions.splice(index, 1);
  }

  onSubmit(): void {
    if (this.questions.length === 0) {
      this.toastService.error('Please add at least one question');
      return;
    }
    
    if (this.examForm.valid) {
      this.loading = true;
      const examData = { ...this.examForm.value, questions: this.questions };
      
      if (this.isEditMode && this.exam) {
        // Update existing exam
        this.apiService.updateExam(this.exam.id, examData).subscribe({
          next: () => {
            this.toastService.success('Exam updated successfully!');
            this.loading = false;
            this.resetForm();
            this.success.emit();
          },
          error: (error) => {
            this.toastService.error('Failed to update exam');
            console.error('Failed to update exam:', error);
            this.loading = false;
          }
        });
      } else {
        // Create new exam
        this.apiService.createExam(examData).subscribe({
          next: () => {
            this.toastService.success('Exam created successfully!');
            this.loading = false;
            this.resetForm();
            this.success.emit();
          },
          error: (error) => {
            this.toastService.error('Failed to create exam');
            console.error('Failed to create exam:', error);
            this.loading = false;
          }
        });
      }
    }
  }
}