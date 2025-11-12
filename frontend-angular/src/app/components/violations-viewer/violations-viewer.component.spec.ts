import { ComponentFixture, TestBed } from '@angular/core/testing';
import { HttpClientTestingModule } from '@angular/common/http/testing';
import { of } from 'rxjs';
import { ViolationsViewerComponent } from './violations-viewer.component';
import { ApiService } from '../../services/api.service';

describe('ViolationsViewerComponent', () => {
  let component: ViolationsViewerComponent;
  let fixture: ComponentFixture<ViolationsViewerComponent>;
  let apiService: jasmine.SpyObj<ApiService>;

  const mockViolations = [
    {
      id: '1',
      session_id: 'session1',
      type: 'speaking',
      description: 'Unauthorized speaking detected',
      timestamp: '2024-01-01T10:00:00Z',
      severity: 'high',
      evidence_url: '/evidence/1.jpg'
    }
  ];

  const mockSessions = [
    {
      id: 'session1',
      student_id: 'student1',
      student_name: 'John Doe',
      exam_id: 'exam1',
      status: 'active',
      start_time: '2024-01-01T09:00:00Z',
      started_at: '2024-01-01T09:00:00Z'
    }
  ];

  beforeEach(async () => {
    const apiServiceSpy = jasmine.createSpyObj('ApiService', [
      'getSessions',
      'getViolations',
      'deleteViolation'
    ]);

    await TestBed.configureTestingModule({
      imports: [ViolationsViewerComponent, HttpClientTestingModule],
      providers: [
        { provide: ApiService, useValue: apiServiceSpy }
      ]
    }).compileComponents();

    fixture = TestBed.createComponent(ViolationsViewerComponent);
    component = fixture.componentInstance;
    apiService = TestBed.inject(ApiService) as jasmine.SpyObj<ApiService>;

    // Setup default mock responses
    apiService.getSessions.and.returnValue(of(mockSessions));
    apiService.getViolations.and.returnValue(of(mockViolations));
    apiService.deleteViolation.and.returnValue(of({}));
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('should load violations on init', async () => {
    await component.ngOnInit();
    expect(apiService.getSessions).toHaveBeenCalled();
    expect(apiService.getViolations).toHaveBeenCalled();
    expect(component.loading).toBeFalse();
  });

  it('should start auto-refresh by default', () => {
    expect(component.autoRefreshEnabled).toBeTrue();
    spyOn(component, 'startAutoRefresh');
    component.ngOnInit();
    expect(component.startAutoRefresh).toHaveBeenCalled();
  });

  it('should toggle auto-refresh', () => {
    component.autoRefreshEnabled = true;
    spyOn(component, 'stopAutoRefresh');
    spyOn(component, 'startAutoRefresh');

    component.toggleAutoRefresh();
    expect(component.autoRefreshEnabled).toBeFalse();
    expect(component.stopAutoRefresh).toHaveBeenCalled();

    component.toggleAutoRefresh();
    expect(component.autoRefreshEnabled).toBeTrue();
    expect(component.startAutoRefresh).toHaveBeenCalled();
  });

  it('should delete violation with confirmation', () => {
    spyOn(window, 'confirm').and.returnValue(true);
    const violation = mockViolations[0];
    
    component.violationsByStudent = {
      'student1': [violation]
    };

    component.onDeleteViolation(violation);

    expect(window.confirm).toHaveBeenCalledWith(
      'Are you sure you want to delete this violation? This action cannot be undone.'
    );
    expect(apiService.deleteViolation).toHaveBeenCalledWith('1');
  });

  it('should not delete violation without confirmation', () => {
    spyOn(window, 'confirm').and.returnValue(false);
    const violation = mockViolations[0];

    component.onDeleteViolation(violation);

    expect(window.confirm).toHaveBeenCalled();
    expect(apiService.deleteViolation).not.toHaveBeenCalled();
  });

  it('should format time correctly', () => {
    const date = new Date('2024-01-01T10:30:45Z');
    const formatted = component.formatTime(date);
    expect(formatted).toContain('10:30:45');
  });

  it('should get evidence URL correctly', () => {
    const violation = mockViolations[0];
    const url = component.getEvidenceUrl(violation);
    expect(url).toContain('/evidence/1.jpg');
  });

  it('should clean up subscriptions on destroy', () => {
    spyOn(component, 'stopAutoRefresh');
    component.ngOnDestroy();
    expect(component.stopAutoRefresh).toHaveBeenCalled();
  });

  it('should handle manual refresh', async () => {
    spyOn(component, 'loadViolations');
    await component.manualRefresh();
    expect(component.loadViolations).toHaveBeenCalled();
  });

  it('should group violations by session correctly', () => {
    component.violationsByStudent = {
      'student1': mockViolations
    };
    
    const groups = component.getStudentSessionGroups();
    expect(groups.length).toBe(1);
    expect(groups[0].sessionId).toBe('session1');
    expect(groups[0].violations.length).toBe(1);
  });
});