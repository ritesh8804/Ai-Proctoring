from fastapi import FastAPI, APIRouter, HTTPException, Depends, WebSocket, WebSocketDisconnect, UploadFile, File, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
import logging
# Suppress all AI library messages
import silent_startup
from logging_config import setup_minimal_logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone, timedelta
import base64
import io
from PIL import Image
import numpy as np
from contextlib import asynccontextmanager
import json
import time
from sqlalchemy.orm import selectinload



# Import our modules
from config import settings
from security import security, check_rate_limit
from models import Base, User as DBUser, Exam as DBExam, Session as DBSession, Violation as DBViolation, AuditLog, SystemConfig
from sqlalchemy import select, update, delete, func
from simple_face_recognition import face_service
from advanced_proctoring import proctoring_engine
from face_verification import face_verification_engine

try:
    from websocket_handler import manager
    WEBSOCKET_AVAILABLE = True
except ImportError as e:
    print(f"WebSocket handler not available: {e}")
    WEBSOCKET_AVAILABLE = False

# Setup minimal logging
logger = setup_minimal_logging()

# Database setup
try:
    engine = create_async_engine(
        settings.database_url,
        echo=False,  # Disable SQL logging to reduce noise
        pool_pre_ping=True,
        pool_recycle=3600
    )
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    # Database connected silently
except Exception as e:
    logger.error(f"Database connection error: {e}")
    raise

# Security setup
security_bearer = HTTPBearer()

# Database initialization
async def init_database(engine):
    """Initialize database tables"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

# Lifespan context manager for startup/shutdown events
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_database(engine)
    Path(settings.upload_path).mkdir(parents=True, exist_ok=True)
    evidence_dir = Path(settings.upload_path) / "evidence"
    evidence_dir.mkdir(exist_ok=True)
    
    # Load detection thresholds from database on startup
    async with async_session() as session:
        try:
            result = await session.execute(
                select(SystemConfig).where(SystemConfig.key == 'detection_thresholds')
            )
            config_record = result.scalar_one_or_none()
            
            if config_record and config_record.value:
                try:
                    db_thresholds = json.loads(config_record.value)
                    # Merge database values with defaults (database takes precedence)
                    settings.detection_thresholds.update(db_thresholds)
                    logger.info("Loaded detection thresholds from database")
                    
                    # Reload thresholds in proctoring service to ensure it uses database settings
                    if hasattr(proctoring_engine.proctoring_service, 'load_thresholds'):
                        proctoring_engine.proctoring_service.load_thresholds()
                        logger.info("Reloaded thresholds in proctoring service from database")
                except json.JSONDecodeError:
                    logger.error("Error parsing detection thresholds from database on startup")
        except Exception as e:
            logger.error(f"Error loading detection thresholds from database on startup: {e}")
    
    yield
    
    # Shutdown
    await engine.dispose()

# Create FastAPI app with enhanced configuration
app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description="Professional AI-powered online exam proctoring system",
    lifespan=lifespan,
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None
)

# Add security middleware
if not settings.debug:
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["*"]  # Configure properly in production
    )

# Add compression middleware
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["*"],
)

# Rate limiting middleware
@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host
    
    # Skip rate limiting for health checks and in debug mode
    if request.url.path in ["/health", "/api/health"] or settings.debug:
        response = await call_next(request)
        return response
    
    if not check_rate_limit(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded"
        )
    
    response = await call_next(request)
    return response

api_router = APIRouter(prefix="/api")

# Pydantic Models
class FrameAnalysis(BaseModel):
    session_id: str
    frame_data: str

class FaceSample(BaseModel):
    image_data: str
    sample_number: int

class FaceVerification(BaseModel):
    image_data: str

class FaceVerificationRequest(BaseModel):
    session_id: str
    reference_image: str
    current_image: str

class BatchFaceVerification(BaseModel):
    session_id: str
    reference_image: str
    image_batch: List[str]

class SessionCreateWithVerification(BaseModel):
    exam_id: str
    student_id: str
    image_data: str
class UserRegister(BaseModel):
    email: str
    password: str
    full_name: str
    role: str = "student"  # student or admin

class UserLogin(BaseModel):
    email: str
    password: str

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    email: str
    full_name: str
    role: str
    face_verified: bool = False
    face_samples_count: int = 0
    is_active: bool = True
    created_at: str

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: User

class ExamCreate(BaseModel):
    title: str
    description: str
    duration_minutes: int
    start_time: str
    end_time: str
    questions: List[dict] = []

class Exam(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    title: str
    description: str
    duration_minutes: int
    start_time: str
    end_time: str
    questions: List[dict]
    created_by: str
    created_at: str

class SessionCreate(BaseModel):
    exam_id: str
    student_id: str

class Session(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    exam_id: str
    student_id: str
    started_at: str
    ended_at: Optional[str] = None
    status: str = "active"  # active, completed, terminated
    violations_count: int = 0

class Violation(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    session_id: str
    type: str
    description: str
    timestamp: str
    evidence_url: Optional[str] = None
    severity: str = "medium"  # low, medium, high
    confidence: Optional[float] = None  # Add confidence field
    bounding_boxes: List[dict] = []
    speech_metrics: dict = {}
    gaze_metrics: dict = {}
    head_metrics: dict = {}
    hand_positions: List[dict] = []

# Helper functions
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security_bearer)):
    """Get current authenticated user"""
    try:
        token = credentials.credentials
        payload = security.verify_token(token)
        user_id = payload.get("sub")
        
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        async with async_session() as session:
            result = await session.execute(select(DBUser).where(DBUser.id == user_id))
            db_user = result.scalar_one_or_none()
            
            if db_user is None:
                raise HTTPException(status_code=401, detail="User not found")
            
            if not db_user.is_active:
                raise HTTPException(status_code=401, detail="User account is disabled")
            
            return User(
                id=db_user.id,
                email=db_user.email,
                full_name=db_user.full_name,
                role=db_user.role,
                face_verified=db_user.face_verified,
                face_samples_count=db_user.face_samples_count,
                is_active=db_user.is_active,
                created_at=db_user.created_at.isoformat()
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Authentication error: {e}")
        raise HTTPException(status_code=401, detail="Authentication failed")

async def log_audit_event(user_id: str, event_type: str, event_data: Dict[str, Any], 
                         session_id: str = None, request: Request = None):
    """Log audit event"""
    try:
        async with async_session() as session:
            audit_log = AuditLog(
                user_id=user_id,
                session_id=session_id,
                event_type=event_type,
                event_data=json.dumps(event_data),
                ip_address=request.client.host if request else None,
                user_agent=request.headers.get("user-agent") if request else None
            )
            session.add(audit_log)
            await session.commit()
    except Exception as e:
        logger.error(f"Audit logging error: {e}")

def require_role(allowed_roles: List[str]):
    """Decorator to require specific user roles"""
    def role_checker(current_user: User = Depends(get_current_user)):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=403, 
                detail=f"Access denied. Required roles: {allowed_roles}"
            )
        return current_user
    return role_checker

# Health check
@api_router.get("/health")
async def health_check():
    return {"status": "ok", "message": "Server is running"}

# Authentication Routes
@api_router.post("/auth/register", response_model=Token)
async def register(user_data: UserRegister, request: Request):
    """Register a new user with enhanced security"""
    async with async_session() as session:
        # Check if user exists
        result = await session.execute(select(DBUser).where(DBUser.email == user_data.email))
        existing_user = result.scalar_one_or_none()
        if existing_user:
            raise HTTPException(status_code=400, detail="Email already registered")
        
        # Validate password strength
        if len(user_data.password) < 8:
            raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
        
        user_id = str(uuid.uuid4())
        hashed_password = security.get_password_hash(user_data.password)
        
        db_user = DBUser(
            id=user_id,
            email=user_data.email.lower().strip(),
            password=hashed_password,
            full_name=security.sanitize_input(user_data.full_name),
            role=user_data.role
        )
        
        session.add(db_user)
        await session.commit()
        
        # Create access token
        access_token = security.create_access_token(data={"sub": user_id})
        
        # Log registration event
        await log_audit_event(
            user_id=user_id,
            event_type="user_registered",
            event_data={"email": user_data.email, "role": user_data.role},
            request=request
        )
        
        user_response = User(
            id=db_user.id,
            email=db_user.email,
            full_name=db_user.full_name,
            role=db_user.role,
            face_verified=db_user.face_verified,
            face_samples_count=db_user.face_samples_count,
            is_active=db_user.is_active,
            created_at=db_user.created_at.isoformat()
        )
        
        return Token(access_token=access_token, user=user_response)

@api_router.post("/auth/login", response_model=Token)
async def login(user_data: UserLogin, request: Request):
    """Enhanced login with security features"""
    async with async_session() as session:
        # Find user by email
        result = await session.execute(select(DBUser).where(DBUser.email == user_data.email.lower().strip()))
        db_user = result.scalar_one_or_none()
        
        # Check if user exists and account is not locked
        if not db_user:
            await log_audit_event(
                user_id="unknown",
                event_type="login_failed",
                event_data={"email": user_data.email, "reason": "user_not_found"},
                request=request
            )
            raise HTTPException(status_code=401, detail="Invalid email or password")
        
        # Check if account is locked
        if db_user.locked_until and db_user.locked_until > datetime.now(timezone.utc):
            raise HTTPException(status_code=423, detail="Account temporarily locked due to failed login attempts")
        
        # Verify password
        if not security.verify_password(user_data.password, db_user.password):
            # Increment failed attempts
            failed_attempts = db_user.failed_login_attempts + 1
            locked_until = None
            
            if failed_attempts >= 5:
                locked_until = datetime.now(timezone.utc) + timedelta(minutes=30)
            
            await session.execute(
                update(DBUser)
                .where(DBUser.id == db_user.id)
                .values(
                    failed_login_attempts=failed_attempts,
                    locked_until=locked_until
                )
            )
            await session.commit()
            
            await log_audit_event(
                user_id=db_user.id,
                event_type="login_failed",
                event_data={"email": user_data.email, "reason": "invalid_password", "attempts": failed_attempts},
                request=request
            )
            
            raise HTTPException(status_code=401, detail="Invalid email or password")
        
        # Check if account is active
        if not db_user.is_active:
            raise HTTPException(status_code=401, detail="Account is disabled")
        
        # Reset failed attempts and update last login
        await session.execute(
            update(DBUser)
            .where(DBUser.id == db_user.id)
            .values(
                failed_login_attempts=0,
                locked_until=None,
                last_login=datetime.now(timezone.utc)
            )
        )
        await session.commit()
        
        # Create access token
        access_token = security.create_access_token(data={"sub": db_user.id})
        
        # Log successful login
        await log_audit_event(
            user_id=db_user.id,
            event_type="login_success",
            event_data={"email": user_data.email},
            request=request
        )
        
        user_response = User(
            id=db_user.id,
            email=db_user.email,
            full_name=db_user.full_name,
            role=db_user.role,
            face_verified=db_user.face_verified,
            face_samples_count=db_user.face_samples_count,
            is_active=db_user.is_active,
            created_at=db_user.created_at.isoformat()
        )
        
        return Token(access_token=access_token, user=user_response)

@api_router.get("/auth/me", response_model=User)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user

# Helper function to parse datetime from frontend
def parse_datetime_local(dt_string: str) -> datetime:
    """Parse datetime string from frontend and convert to UTC.
    Frontend now sends ISO format strings with timezone (e.g., '2024-01-15T11:00:00.000Z').
    If no timezone is provided, we assume UTC."""
    try:
        # Replace 'Z' with '+00:00' for proper parsing
        if dt_string.endswith('Z'):
            dt_string = dt_string.replace('Z', '+00:00')
        
        # Parse ISO format datetime
        dt = datetime.fromisoformat(dt_string)
        
        # If no timezone info, assume UTC
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        
        # Convert to UTC
        return dt.astimezone(timezone.utc)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid datetime format: {e}")

# Exam Routes
@api_router.post("/exams", response_model=Exam)
async def create_exam(exam_data: ExamCreate, current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can create exams")
    
    # Parse datetime strings with proper timezone handling
    start_time = parse_datetime_local(exam_data.start_time)
    end_time = parse_datetime_local(exam_data.end_time)
    
    async with async_session() as session:
        db_exam = DBExam(
            title=exam_data.title,
            description=exam_data.description,
            duration_minutes=exam_data.duration_minutes,
            start_time=start_time,
            end_time=end_time,
            questions=json.dumps(exam_data.questions),
            created_by=current_user.id
        )
        session.add(db_exam)
        await session.commit()
        
        return Exam(
            id=db_exam.id,
            title=db_exam.title,
            description=db_exam.description,
            duration_minutes=db_exam.duration_minutes,
            start_time=db_exam.start_time.isoformat(),
            end_time=db_exam.end_time.isoformat(),
            questions=json.loads(db_exam.questions),
            created_by=db_exam.created_by,
            created_at=db_exam.created_at.isoformat()
        )

@api_router.get("/exams", response_model=List[Exam])
async def get_exams(current_user: User = Depends(get_current_user)):
    async with async_session() as session:
        result = await session.execute(select(DBExam))
        db_exams = result.scalars().all()
        return [Exam(
            id=exam.id,
            title=exam.title,
            description=exam.description,
            duration_minutes=exam.duration_minutes,
            start_time=exam.start_time.isoformat(),
            end_time=exam.end_time.isoformat(),
            questions=json.loads(exam.questions),
            created_by=exam.created_by,
            created_at=exam.created_at.isoformat()
        ) for exam in db_exams]

@api_router.get("/exams/{exam_id}", response_model=Exam)
async def get_exam(exam_id: str, current_user: User = Depends(get_current_user)):
    async with async_session() as session:
        result = await session.execute(select(DBExam).where(DBExam.id == exam_id))
        db_exam = result.scalar_one_or_none()
        if not db_exam:
            raise HTTPException(status_code=404, detail="Exam not found")
        return Exam(
            id=db_exam.id,
            title=db_exam.title,
            description=db_exam.description,
            duration_minutes=db_exam.duration_minutes,
            start_time=db_exam.start_time.isoformat(),
            end_time=db_exam.end_time.isoformat(),
            questions=json.loads(db_exam.questions),
            created_by=db_exam.created_by,
            created_at=db_exam.created_at.isoformat()
        )

@api_router.put("/exams/{exam_id}", response_model=Exam)
async def update_exam(exam_id: str, exam_data: ExamCreate, current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can update exams")
    
    # Parse datetime strings with proper timezone handling
    start_time = parse_datetime_local(exam_data.start_time)
    end_time = parse_datetime_local(exam_data.end_time)
    
    async with async_session() as session:
        # Check if exam exists
        result = await session.execute(select(DBExam).where(DBExam.id == exam_id))
        db_exam = result.scalar_one_or_none()
        if not db_exam:
            raise HTTPException(status_code=404, detail="Exam not found")
        
        # Update exam fields
        db_exam.title = exam_data.title
        db_exam.description = exam_data.description
        db_exam.duration_minutes = exam_data.duration_minutes
        db_exam.start_time = start_time
        db_exam.end_time = end_time
        db_exam.questions = json.dumps(exam_data.questions)
        db_exam.updated_at = datetime.now(timezone.utc)
        
        await session.commit()
        await session.refresh(db_exam)
        
        return Exam(
            id=db_exam.id,
            title=db_exam.title,
            description=db_exam.description,
            duration_minutes=db_exam.duration_minutes,
            start_time=db_exam.start_time.isoformat(),
            end_time=db_exam.end_time.isoformat(),
            questions=json.loads(db_exam.questions),
            created_by=db_exam.created_by,
            created_at=db_exam.created_at.isoformat()
        )

@api_router.delete("/exams/{exam_id}")
async def delete_exam(exam_id: str, current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can delete exams")
    
    async with async_session() as session:
        result = await session.execute(delete(DBExam).where(DBExam.id == exam_id))
        await session.commit()
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Exam not found")
        return {"message": "Exam deleted successfully"}

# Session Routes
@api_router.post("/sessions/start-with-verification")
async def start_session_with_verification(data: SessionCreateWithVerification, current_user: User = Depends(get_current_user)):
    verified, confidence, message = face_service.verify_face(current_user.id, data.image_data)
    
    if not verified:
        raise HTTPException(status_code=401, detail=f"Face verification failed: {message}")
    
    async with async_session() as session:
        result = await session.execute(select(DBExam).where(DBExam.id == data.exam_id))
        exam = result.scalar_one_or_none()
        if not exam:
            raise HTTPException(status_code=404, detail="Exam not found")
        
        db_session = DBSession(
            exam_id=data.exam_id,
            student_id=current_user.id
        )
        session.add(db_session)
        await session.commit()
        
        return {
            "session": Session(
                id=db_session.id,
                exam_id=db_session.exam_id,
                student_id=db_session.student_id,
                started_at=db_session.started_at.isoformat(),
                ended_at=db_session.ended_at.isoformat() if db_session.ended_at else None,
                status=db_session.status,
                violations_count=db_session.violations_count
            ),
            "face_verification": {
                "verified": verified,
                "confidence": confidence,
                "message": message
            }
        }

@api_router.post("/sessions", response_model=Session)
async def create_session(session_data: SessionCreate, current_user: User = Depends(get_current_user)):
    async with async_session() as session:
        # Check if exam exists
        result = await session.execute(select(DBExam).where(DBExam.id == session_data.exam_id))
        exam = result.scalar_one_or_none()
        if not exam:
            raise HTTPException(status_code=404, detail="Exam not found")
        
        db_session = DBSession(
            exam_id=session_data.exam_id,
            student_id=current_user.id
        )
        session.add(db_session)
        await session.commit()
        
        return Session(
            id=db_session.id,
            exam_id=db_session.exam_id,
            student_id=db_session.student_id,
            started_at=db_session.started_at.isoformat(),
            ended_at=db_session.ended_at.isoformat() if db_session.ended_at else None,
            status=db_session.status,
            violations_count=db_session.violations_count
        )

@api_router.get("/sessions", response_model=List[dict])
async def get_sessions(current_user: User = Depends(get_current_user)):
    async with async_session() as session:
        query = select(DBSession).options(selectinload(DBSession.student))
        if current_user.role == "student":
            query = query.where(DBSession.student_id == current_user.id)
        result = await session.execute(query)
        db_sessions = result.scalars().all()
        # Attach user full_name to each session returned
        return [
            {
                'id': s.id,
                'exam_id': s.exam_id,
                'student_id': s.student_id,
                'student_name': s.student.full_name if s.student else '',
                'started_at': s.started_at.isoformat() if s.started_at else None,
                'ended_at': s.ended_at.isoformat() if s.ended_at else None,
                'status': s.status,
                'violations_count': s.violations_count
            } for s in db_sessions
        ]

@api_router.get("/sessions/{session_id}", response_model=Session)
async def get_session(session_id: str, current_user: User = Depends(get_current_user)):
    async with async_session() as session:
        result = await session.execute(select(DBSession).where(DBSession.id == session_id))
        db_session = result.scalar_one_or_none()
        if not db_session:
            raise HTTPException(status_code=404, detail="Session not found")
        return Session(
            id=db_session.id,
            exam_id=db_session.exam_id,
            student_id=db_session.student_id,
            started_at=db_session.started_at.isoformat(),
            ended_at=db_session.ended_at.isoformat() if db_session.ended_at else None,
            status=db_session.status,
            violations_count=db_session.violations_count
        )

@api_router.patch("/sessions/{session_id}/end")
async def end_session(session_id: str, current_user: User = Depends(get_current_user)):
    async with async_session() as session:
        result = await session.execute(select(DBSession).where(DBSession.id == session_id))
        db_session = result.scalar_one_or_none()
        if not db_session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        await session.execute(
            update(DBSession)
            .where(DBSession.id == session_id)
            .values(ended_at=datetime.now(timezone.utc), status="completed")
        )
        await session.commit()
        return {"message": "Session ended successfully"}

@api_router.post("/sessions/{session_id}/submit")
async def submit_exam(session_id: str, answers: dict = None, current_user: User = Depends(get_current_user)):
    """Submit exam and get complete violation report"""
    async with async_session() as session:
        # Get session
        result = await session.execute(select(DBSession).where(DBSession.id == session_id))
        db_session = result.scalar_one_or_none()
        if not db_session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        # Get all violations for this session
        violations_result = await session.execute(
            select(DBViolation).where(DBViolation.session_id == session_id)
            .order_by(DBViolation.timestamp)
        )
        violations = violations_result.scalars().all()
        
        # Update session with answers and completion
        await session.execute(
            update(DBSession)
            .where(DBSession.id == session_id)
            .values(
                ended_at=datetime.now(timezone.utc),
                status="completed",
                answers=json.dumps(answers or {})
            )
        )
        await session.commit()
        
        # Prepare violation report
        violation_report = []
        for v in violations:
            violation_report.append({
                "id": v.id,
                "type": v.type,
                "description": v.description,
                "severity": v.severity,
                "confidence": v.confidence_score,
                "timestamp": v.timestamp.isoformat(),
                "evidence_url": v.evidence_url,
                "bounding_boxes": json.loads(v.bounding_boxes) if v.bounding_boxes else [],
                "metrics": {
                    "speech": json.loads(v.speech_metrics) if v.speech_metrics else {},
                    "gaze": json.loads(v.gaze_metrics) if v.gaze_metrics else {},
                    "head": json.loads(v.head_metrics) if v.head_metrics else {}
                }
            })
        
        return {
            "message": "Exam submitted successfully",
            "session_id": session_id,
            "total_violations": len(violations),
            "violation_summary": {
                "critical": len([v for v in violations if v.severity == "critical"]),
                "high": len([v for v in violations if v.severity == "high"]),
                "medium": len([v for v in violations if v.severity == "medium"]),
                "low": len([v for v in violations if v.severity == "low"])
            },
            "violations": violation_report,
            "submitted_at": datetime.now(timezone.utc).isoformat()
        }

# Violation Routes
@api_router.get("/violations", response_model=List[Violation])
async def get_violations(session_id: Optional[str] = None, current_user: User = Depends(get_current_user)):
    async with async_session() as session:
        query = select(DBViolation)
        if session_id:
            query = query.where(DBViolation.session_id == session_id)
        query = query.order_by(DBViolation.timestamp.desc())
        
        result = await session.execute(query)
        db_violations = result.scalars().all()
        violations_list = []
        for v in db_violations:
            # Convert bounding boxes from list format to dict format
            bboxes = json.loads(v.bounding_boxes) if v.bounding_boxes else []
            formatted_bboxes = []
            for bbox in bboxes:
                if isinstance(bbox, list) and len(bbox) >= 4:
                    formatted_bboxes.append({"x1": bbox[0], "y1": bbox[1], "x2": bbox[2], "y2": bbox[3]})
                elif isinstance(bbox, dict):
                    formatted_bboxes.append(bbox)
            
            violation_dict = {
                "id": v.id,
                "session_id": v.session_id,
                "type": v.type,
                "description": v.description,
                "timestamp": v.timestamp.isoformat(),
                "evidence_url": v.evidence_url,
                "severity": v.severity,
                "confidence": v.confidence_score,
                "bounding_boxes": formatted_bboxes,
                "speech_metrics": json.loads(v.speech_metrics) if v.speech_metrics else {},
                "gaze_metrics": json.loads(v.gaze_metrics) if v.gaze_metrics else {},
                "head_metrics": json.loads(v.head_metrics) if v.head_metrics else {},
                "hand_positions": [{"x": pos[0], "y": pos[1]} if isinstance(pos, list) and len(pos) == 2 else pos for pos in (json.loads(v.hand_positions) if v.hand_positions else [])]
            }
            violations_list.append(Violation(**violation_dict))
        return violations_list


@api_router.delete("/violations/{violation_id}")
async def delete_violation(violation_id: str, current_user: User = Depends(require_role(["admin"]))):
    """Delete a violation by id (admin only)."""
    async with async_session() as session:
        result = await session.execute(select(DBViolation).where(DBViolation.id == violation_id))
        v = result.scalar_one_or_none()
        if not v:
            raise HTTPException(status_code=404, detail="Violation not found")
        await session.execute(delete(DBViolation).where(DBViolation.id == violation_id))
        # Optionally decrement session count if > 0
        await session.commit()
    return {"message": "Violation deleted"}
@api_router.get("/sessions/{session_id}/violations/live")
async def get_live_violations(session_id: str, current_user: User = Depends(get_current_user)):
    """Get real-time violation count and latest violations for ongoing session"""
    async with async_session() as session:
        # Get session status
        session_result = await session.execute(select(DBSession).where(DBSession.id == session_id))
        db_session = session_result.scalar_one_or_none()
        if not db_session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        # Get latest violations (last 10)
        violations_result = await session.execute(
            select(DBViolation)
            .where(DBViolation.session_id == session_id)
            .order_by(DBViolation.timestamp.desc())
            .limit(10)
        )
        latest_violations = violations_result.scalars().all()
        
        # Get violation counts by severity
        total_violations = await session.scalar(
            select(func.count(DBViolation.id)).where(DBViolation.session_id == session_id)
        )
        
        return {
            "session_id": session_id,
            "session_status": db_session.status,
            "total_violations": total_violations or 0,
            "latest_violations": [{
                "id": v.id,
                "type": v.type,
                "severity": v.severity,
                "timestamp": v.timestamp.isoformat(),
                "evidence_url": v.evidence_url
            } for v in latest_violations],
            "monitoring_active": db_session.status == "active"
        }

# Face Recognition Routes
@api_router.post("/face/add-sample")
async def add_face_sample(data: FaceSample, current_user: User = Depends(get_current_user)):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can add face samples")
    
    success, message = face_service.save_face_sample(current_user.id, data.image_data, data.sample_number)
    if not success:
        raise HTTPException(status_code=400, detail=message)
    
    async with async_session() as session:
        await session.execute(
            update(DBUser)
            .where(DBUser.id == current_user.id)
            .values(face_samples_count=DBUser.face_samples_count + 1)
        )
        await session.commit()
    
    return {"message": message}

@api_router.post("/face/auto-collect")
async def auto_collect_face_samples(current_user: User = Depends(get_current_user)):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can collect face samples")
    
    success, message = face_service.auto_collect_samples(current_user.id, num_samples=40)
    if not success:
        raise HTTPException(status_code=400, detail=message)
    
    # Get actual sample count from the message
    sample_count = 40  # Default, but could parse from message
    
    async with async_session() as session:
        await session.execute(
            update(DBUser)
            .where(DBUser.id == current_user.id)
            .values(face_samples_count=sample_count, face_verified=True)
        )
        await session.commit()
    
    return {"message": message, "samples_collected": sample_count}

@api_router.post("/face/train-model")
async def train_face_model(current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can train the model")
    
    success, message = face_service.train_model()
    return {"success": success, "message": message}

@api_router.post("/face/start-challenge")
async def start_liveness_challenge(current_user: User = Depends(get_current_user)):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can start liveness challenge")
    
    result = face_service.start_liveness_challenge()
    return result

@api_router.post("/face/challenge-frame")
async def process_challenge_frame(data: FaceVerification, current_user: User = Depends(get_current_user)):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can process challenge frames")
    
    result = face_service.process_liveness_frame(data.image_data)
    return result

@api_router.post("/face/verify-after-challenge")
async def verify_face_after_challenge(data: FaceVerification, current_user: User = Depends(get_current_user)):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can verify face")
    
    verified, confidence, message = face_service.verify_face_with_challenge(current_user.id, data.image_data)
    
    if verified:
        async with async_session() as session:
            await session.execute(
                update(DBUser)
                .where(DBUser.id == current_user.id)
                .values(face_verified=True)
            )
            await session.commit()
    
    return {
        "verified": verified,
        "confidence": confidence,
        "message": message
    }

@api_router.post("/face/verify")
async def verify_face(data: FaceVerification, current_user: User = Depends(get_current_user)):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can verify face")
    
    verified, confidence, message = face_service.verify_face(current_user.id, data.image_data)
    
    if verified:
        async with async_session() as session:
            await session.execute(
                update(DBUser)
                .where(DBUser.id == current_user.id)
                .values(face_verified=True)
            )
            await session.commit()
    
    return {
        "verified": verified,
        "confidence": confidence,
        "message": message
    }

# Professional Face Verification Routes for Admin
@api_router.post("/admin/face-verification/live")
async def admin_live_face_verification(data: FaceVerificationRequest, current_user: User = Depends(require_role(["admin"]))):
    """Live face verification during exam for admin monitoring"""
    try:
        # Encode reference face
        reference_encoding = face_verification_engine.encode_reference_face(data.reference_image)
        if reference_encoding is None:
            raise HTTPException(status_code=400, detail="Failed to encode reference face - no face detected")
        
        # Verify current face
        result = face_verification_engine.verify_face_live(reference_encoding, data.current_image)
        
        # Log verification event
        await log_audit_event(
            user_id=current_user.id,
            session_id=data.session_id,
            event_type="admin_face_verification",
            event_data={
                "verified": result.verified,
                "confidence": result.confidence,
                "similarity_score": result.similarity_score,
                "verification_time": result.verification_time
            }
        )
        
        return {
            "verified": result.verified,
            "confidence": result.confidence,
            "similarity_score": result.similarity_score,
            "face_detected": result.face_detected,
            "current_face_count": result.current_face_count,
            "verification_time_ms": result.verification_time * 1000,
            "error_message": result.error_message,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": data.session_id
        }
        
    except Exception as e:
        logger.error(f"Live face verification error: {e}")
        raise HTTPException(status_code=500, detail="Face verification failed")

@api_router.post("/admin/face-verification/batch")
async def admin_batch_face_verification(data: BatchFaceVerification, current_user: User = Depends(require_role(["admin"]))):
    """Batch face verification for multiple frames"""
    try:
        # Encode reference face
        reference_encoding = face_verification_engine.encode_reference_face(data.reference_image)
        if reference_encoding is None:
            raise HTTPException(status_code=400, detail="Failed to encode reference face - no face detected")
        
        # Verify batch of images
        results = face_verification_engine.batch_verify_faces(reference_encoding, data.image_batch)
        
        # Calculate accuracy metrics
        result_list = list(results.values())
        metrics = face_verification_engine.get_verification_accuracy_metrics(result_list)
        
        # Log batch verification
        await log_audit_event(
            user_id=current_user.id,
            session_id=data.session_id,
            event_type="admin_batch_face_verification",
            event_data={
                "batch_size": len(data.image_batch),
                "accuracy_rate": metrics["accuracy_rate"],
                "average_confidence": metrics["average_confidence"]
            }
        )
        
        return {
            "batch_results": results,
            "accuracy_metrics": metrics,
            "session_id": data.session_id,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Batch face verification error: {e}")
        raise HTTPException(status_code=500, detail="Batch face verification failed")

@api_router.post("/admin/face-verification/set-threshold")
async def set_verification_threshold(threshold: float, current_user: User = Depends(require_role(["admin"]))):
    """Set face verification threshold (admin only)"""
    if not 0.0 <= threshold <= 1.0:
        raise HTTPException(status_code=400, detail="Threshold must be between 0.0 and 1.0")
    
    face_verification_engine.set_verification_threshold(threshold)
    
    await log_audit_event(
        user_id=current_user.id,
        event_type="verification_threshold_changed",
        event_data={"new_threshold": threshold}
    )
    
    return {
        "message": f"Verification threshold set to {threshold}",
        "threshold": threshold
    }

@api_router.get("/admin/face-verification/status")
async def get_verification_status(current_user: User = Depends(require_role(["admin"]))):
    """Get current face verification system status"""
    return {
        "current_threshold": face_verification_engine.verification_threshold,
        "face_detection_model": face_verification_engine.face_detection_model,
        "system_ready": True,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

# Get student reference image for verification
@api_router.get("/admin/students/{student_id}/reference-image")
async def get_student_reference_image(student_id: str, current_user: User = Depends(require_role(["admin"]))):
    """Get student's reference face image for verification"""
    try:
        # Get the first face sample as reference
        reference_path = Path(f"face_samples/{student_id}/sample_0.jpg")
        
        if not reference_path.exists():
            raise HTTPException(status_code=404, detail="No reference image found for student")
        
        # Read and encode image
        with open(reference_path, 'rb') as f:
            img_data = f.read()
        
        img_base64 = base64.b64encode(img_data).decode('utf-8')
        
        return {
            "student_id": student_id,
            "reference_image": f"data:image/jpeg;base64,{img_base64}",
            "image_path": str(reference_path)
        }
        
    except Exception as e:
        logger.error(f"Error getting reference image: {e}")
        raise HTTPException(status_code=500, detail="Failed to get reference image")

# Detection Threshold Management
@api_router.get("/admin/detection-thresholds")
async def get_detection_thresholds(current_user: User = Depends(require_role(["admin"]))):
    """Get current detection thresholds"""
    # Load from database first, fallback to settings
    detection_thresholds = settings.detection_thresholds.copy()
    
    async with async_session() as session:
        try:
            result = await session.execute(
                select(SystemConfig).where(SystemConfig.key == 'detection_thresholds')
            )
            config_record = result.scalar_one_or_none()
            
            if config_record and config_record.value:
                try:
                    db_thresholds = json.loads(config_record.value)
                    # Merge database values with defaults (database takes precedence)
                    detection_thresholds.update(db_thresholds)
                    # Also update in-memory settings for consistency
                    settings.detection_thresholds = detection_thresholds
                except json.JSONDecodeError:
                    logger.error("Error parsing detection thresholds from database")
        except Exception as e:
            logger.error(f"Error loading detection thresholds from database: {e}")
    
    services_enabled = detection_thresholds.get('services_enabled', {
        'speech_detection': True,
        'head_movement_detection': True,
        'gaze_detection': True,
        'object_detection': True,
        'phone_detection': True,
        'multiple_person_detection': True,
        'no_person_detection': True,
        'hand_covering_detection': True
    })
    
    return {
        "thresholds": detection_thresholds,
        "services_enabled": services_enabled,
        "service_info": {
            "speech_detection": {
                "name": "Speech Detection",
                "description": "Detects when the examinee is speaking or talking during the exam",
                "violation_type": "speaking"
            },
            "head_movement_detection": {
                "name": "Head Movement Detection",
                "description": "Detects excessive head movements and head turns",
                "violation_type": "excessive_head_movement"
            },
            "gaze_detection": {
                "name": "Gaze Detection",
                "description": "Detects when the examinee is looking away from the screen",
                "violation_type": "looking_away"
            },
            "object_detection": {
                "name": "Object Detection",
                "description": "Detects suspicious objects in the frame",
                "violation_type": "suspicious_object"
            },
            "phone_detection": {
                "name": "Phone Detection",
                "description": "Detects mobile phones and unauthorized devices",
                "violation_type": "unauthorized_device"
            },
            "multiple_person_detection": {
                "name": "Multiple Person Detection",
                "description": "Detects when multiple people are present in the frame",
                "violation_type": "multiple_persons"
            },
            "no_person_detection": {
                "name": "No Person Detection",
                "description": "Detects when no person is present in the frame",
                "violation_type": "no_person"
            },
            "hand_covering_detection": {
                "name": "Hand Covering Detection",
                "description": "Detects when hands are covering face or mouth",
                "violation_type": "hand_covering"
            }
        },
        "presets": {
            "lenient": {
                "name": "Lenient",
                "description": "Lower sensitivity, fewer false positives but may miss some violations",
                "thresholds": {
                    "services_enabled": {
                        "speech_detection": True,
                        "head_movement_detection": True,
                        "gaze_detection": True,
                        "object_detection": True,
                        "phone_detection": True,
                        "multiple_person_detection": True,
                        "no_person_detection": True,
                        "hand_covering_detection": True
                    },
                    "speech_mar_outer_enter": 0.38,
                    "speech_mar_outer_exit": 0.28,
                    "speech_mar_inner_enter": 0.25,
                    "speech_variance_min": 0.003,
                    "speech_min_duration_ms": 2000,
                    "head_movement_std_enter": 50.0,
                    "head_movement_std_exit": 35.0,
                    "head_min_duration_ms": 4000,
                    "gaze_deviation_enter": 0.50,
                    "gaze_deviation_exit": 0.35,
                    "gaze_min_duration_ms": 3500,
                    "person_confidence": 0.50,
                    "phone_confidence": 0.40,
                    "object_confidence": 0.45,
                    "violation_cooldown_seconds": {
                        "speaking": 20,
                        "head_movement": 10,
                        "looking_away": 7,
                        "phone_detected": 25,
                        "multiple_persons": 15
                    }
                }
            },
            "balanced": {
                "name": "Balanced (Recommended)",
                "description": "Optimal balance between accuracy and false positive rate",
                "thresholds": {
                    "services_enabled": {
                        "speech_detection": True,
                        "head_movement_detection": True,
                        "gaze_detection": True,
                        "object_detection": True,
                        "phone_detection": True,
                        "multiple_person_detection": True,
                        "no_person_detection": True,
                        "hand_covering_detection": True
                    },
                    "speech_mar_outer_enter": 0.32,
                    "speech_mar_outer_exit": 0.24,
                    "speech_mar_inner_enter": 0.20,
                    "speech_variance_min": 0.002,
                    "speech_min_duration_ms": 1500,
                    "head_movement_std_enter": 40.0,
                    "head_movement_std_exit": 30.0,
                    "head_min_duration_ms": 3000,
                    "gaze_deviation_enter": 0.40,
                    "gaze_deviation_exit": 0.30,
                    "gaze_min_duration_ms": 2500,
                    "person_confidence": 0.60,
                    "phone_confidence": 0.45,
                    "object_confidence": 0.50,
                    "violation_cooldown_seconds": {
                        "speaking": 15,
                        "head_movement": 8,
                        "looking_away": 5,
                        "phone_detected": 20,
                        "multiple_persons": 12
                    }
                }
            },
            "strict": {
                "name": "Strict",
                "description": "Higher sensitivity, catches more violations but may have more false positives",
                "thresholds": {
                    "services_enabled": {
                        "speech_detection": True,
                        "head_movement_detection": True,
                        "gaze_detection": True,
                        "object_detection": True,
                        "phone_detection": True,
                        "multiple_person_detection": True,
                        "no_person_detection": True,
                        "hand_covering_detection": True
                    },
                    "speech_mar_outer_enter": 0.28,
                    "speech_mar_outer_exit": 0.20,
                    "speech_mar_inner_enter": 0.16,
                    "speech_variance_min": 0.0015,
                    "speech_min_duration_ms": 1000,
                    "head_movement_std_enter": 30.0,
                    "head_movement_std_exit": 22.0,
                    "head_min_duration_ms": 2000,
                    "gaze_deviation_enter": 0.32,
                    "gaze_deviation_exit": 0.24,
                    "gaze_min_duration_ms": 1800,
                    "person_confidence": 0.70,
                    "phone_confidence": 0.50,
                    "object_confidence": 0.55,
                    "violation_cooldown_seconds": {
                        "speaking": 10,
                        "head_movement": 5,
                        "looking_away": 3,
                        "phone_detected": 15,
                        "multiple_persons": 8
                    }
                }
            }
        },
        "threshold_info": {
            "speech_mar_outer_enter": {
                "name": "Speech Detection - Outer MAR Enter",
                "description": "Mouth Aspect Ratio (outer) threshold for detecting speech start",
                "range": "0.20 - 0.50",
                "recommended": "0.28 - 0.38",
                "unit": "ratio"
            },
            "speech_mar_outer_exit": {
                "name": "Speech Detection - Outer MAR Exit",
                "description": "Mouth Aspect Ratio (outer) threshold for detecting speech end (hysteresis)",
                "range": "0.15 - 0.35",
                "recommended": "0.20 - 0.28",
                "unit": "ratio"
            },
            "speech_mar_inner_enter": {
                "name": "Speech Detection - Inner MAR Enter",
                "description": "Mouth Aspect Ratio (inner) threshold for detecting speech",
                "range": "0.12 - 0.30",
                "recommended": "0.16 - 0.25",
                "unit": "ratio"
            },
            "speech_min_duration_ms": {
                "name": "Speech Detection - Minimum Duration",
                "description": "Minimum duration (ms) of speech before flagging as violation",
                "range": "500 - 3000",
                "recommended": "1000 - 2000",
                "unit": "milliseconds"
            },
            "head_movement_std_enter": {
                "name": "Head Movement - Standard Deviation Enter",
                "description": "Head movement standard deviation threshold for detecting head turns",
                "range": "20.0 - 60.0",
                "recommended": "30.0 - 50.0",
                "unit": "degrees"
            },
            "head_movement_std_exit": {
                "name": "Head Movement - Standard Deviation Exit",
                "description": "Head movement standard deviation exit threshold (hysteresis)",
                "range": "15.0 - 40.0",
                "recommended": "22.0 - 35.0",
                "unit": "degrees"
            },
            "head_min_duration_ms": {
                "name": "Head Movement - Minimum Duration",
                "description": "Minimum duration (ms) of head movement before flagging",
                "range": "1000 - 5000",
                "recommended": "2000 - 4000",
                "unit": "milliseconds"
            },
            "gaze_deviation_enter": {
                "name": "Gaze Detection - Deviation Enter",
                "description": "Eye gaze deviation threshold for detecting looking away",
                "range": "0.25 - 0.60",
                "recommended": "0.32 - 0.50",
                "unit": "ratio"
            },
            "gaze_deviation_exit": {
                "name": "Gaze Detection - Deviation Exit",
                "description": "Eye gaze deviation exit threshold (hysteresis)",
                "range": "0.20 - 0.40",
                "recommended": "0.24 - 0.35",
                "unit": "ratio"
            },
            "gaze_min_duration_ms": {
                "name": "Gaze Detection - Minimum Duration",
                "description": "Minimum duration (ms) of gaze deviation before flagging",
                "range": "1000 - 4000",
                "recommended": "1800 - 3500",
                "unit": "milliseconds"
            },
            "person_confidence": {
                "name": "Person Detection - Confidence",
                "description": "Minimum confidence threshold for person detection",
                "range": "0.30 - 0.80",
                "recommended": "0.50 - 0.70",
                "unit": "confidence (0-1)"
            },
            "phone_confidence": {
                "name": "Phone Detection - Confidence",
                "description": "Minimum confidence threshold for phone detection",
                "range": "0.30 - 0.60",
                "recommended": "0.40 - 0.50",
                "unit": "confidence (0-1)"
            },
            "object_confidence": {
                "name": "Object Detection - Confidence",
                "description": "Minimum confidence threshold for suspicious object detection",
                "range": "0.35 - 0.65",
                "recommended": "0.45 - 0.55",
                "unit": "confidence (0-1)"
            }
        },
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

@api_router.post("/admin/detection-thresholds")
async def update_detection_thresholds(
    thresholds: Dict[str, Any],
    current_user: User = Depends(require_role(["admin"]))
):
    """Update detection thresholds (admin only)"""
    try:
        # Validate thresholds
        valid_keys = [
            'speech_mar_outer_enter', 'speech_mar_outer_exit', 'speech_mar_inner_enter',
            'speech_variance_min', 'speech_min_duration_ms',
            'head_movement_std_enter', 'head_movement_std_exit', 'head_min_duration_ms',
            'gaze_deviation_enter', 'gaze_deviation_exit', 'gaze_min_duration_ms',
            'person_confidence', 'phone_confidence', 'object_confidence',
            'violation_cooldown_seconds', 'services_enabled'
        ]
        
        # Update only valid keys
        updated_thresholds = settings.detection_thresholds.copy()
        for key, value in thresholds.items():
            if key in valid_keys:
                if key == 'violation_cooldown_seconds' and isinstance(value, dict):
                    updated_thresholds[key].update(value)
                elif key == 'services_enabled' and isinstance(value, dict):
                    # Update services_enabled
                    if 'services_enabled' not in updated_thresholds:
                        updated_thresholds['services_enabled'] = {}
                    updated_thresholds['services_enabled'].update(value)
                else:
                    updated_thresholds[key] = value
        
        # Update settings in memory
        settings.detection_thresholds = updated_thresholds
        
        # Persist to database
        async with async_session() as session:
            try:
                # Save detection thresholds to database
                result = await session.execute(
                    select(SystemConfig).where(SystemConfig.key == 'detection_thresholds')
                )
                config_record = result.scalar_one_or_none()
                
                if config_record:
                    config_record.value = json.dumps(updated_thresholds)
                    config_record.updated_at = datetime.now(timezone.utc)
                else:
                    config_record = SystemConfig(
                        key='detection_thresholds',
                        value=json.dumps(updated_thresholds),
                        description='Detection thresholds and service enable/disable settings'
                    )
                    session.add(config_record)
                
                await session.commit()
            except Exception as e:
                logger.error(f"Error saving detection thresholds to database: {e}")
                await session.rollback()
        
        # Update proctoring service - reload thresholds to ensure it uses latest database settings
        # This prevents misinformation/interference from stale settings
        if hasattr(proctoring_engine.proctoring_service, 'load_thresholds'):
            # Reload from settings (which now has database values)
            proctoring_engine.proctoring_service.load_thresholds()
            logger.info("Reloaded proctoring service thresholds from database")
        elif hasattr(proctoring_engine.proctoring_service, 'update_thresholds'):
            # Fallback to update method if load_thresholds doesn't exist
            proctoring_engine.proctoring_service.update_thresholds(updated_thresholds)
        
        # Log audit event
        await log_audit_event(
            user_id=current_user.id,
            event_type="detection_thresholds_changed",
            event_data={"thresholds": updated_thresholds}
        )
        
        return {
            "message": "Detection thresholds updated successfully",
            "thresholds": updated_thresholds,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    except Exception as e:
        logger.error(f"Error updating detection thresholds: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to update thresholds: {str(e)}")

@api_router.post("/admin/detection-thresholds/preset/{preset_name}")
async def apply_preset_thresholds(
    preset_name: str,
    current_user: User = Depends(require_role(["admin"]))
):
    """Apply preset detection thresholds (lenient, balanced, strict)"""
    presets = {
        "lenient": {
            "services_enabled": {
                "speech_detection": True,
                "head_movement_detection": True,
                "gaze_detection": True,
                "object_detection": True,
                "phone_detection": True,
                "multiple_person_detection": True,
                "no_person_detection": True,
                "hand_covering_detection": True
            },
            "speech_mar_outer_enter": 0.38,
            "speech_mar_outer_exit": 0.28,
            "speech_mar_inner_enter": 0.25,
            "speech_variance_min": 0.003,
            "speech_min_duration_ms": 2000,
            "head_movement_std_enter": 50.0,
            "head_movement_std_exit": 35.0,
            "head_min_duration_ms": 4000,
            "gaze_deviation_enter": 0.50,
            "gaze_deviation_exit": 0.35,
            "gaze_min_duration_ms": 3500,
            "person_confidence": 0.50,
            "phone_confidence": 0.40,
            "object_confidence": 0.45,
            "violation_cooldown_seconds": {
                "speaking": 20,
                "head_movement": 10,
                "looking_away": 7,
                "phone_detected": 25,
                "multiple_persons": 15
            }
        },
        "balanced": {
            "services_enabled": {
                "speech_detection": True,
                "head_movement_detection": True,
                "gaze_detection": True,
                "object_detection": True,
                "phone_detection": True,
                "multiple_person_detection": True,
                "no_person_detection": True,
                "hand_covering_detection": True
            },
            "speech_mar_outer_enter": 0.32,
            "speech_mar_outer_exit": 0.24,
            "speech_mar_inner_enter": 0.20,
            "speech_variance_min": 0.002,
            "speech_min_duration_ms": 1500,
            "head_movement_std_enter": 40.0,
            "head_movement_std_exit": 30.0,
            "head_min_duration_ms": 3000,
            "gaze_deviation_enter": 0.40,
            "gaze_deviation_exit": 0.30,
            "gaze_min_duration_ms": 2500,
            "person_confidence": 0.60,
            "phone_confidence": 0.45,
            "object_confidence": 0.50,
            "violation_cooldown_seconds": {
                "speaking": 15,
                "head_movement": 8,
                "looking_away": 5,
                "phone_detected": 20,
                "multiple_persons": 12
            }
        },
        "strict": {
            "services_enabled": {
                "speech_detection": True,
                "head_movement_detection": True,
                "gaze_detection": True,
                "object_detection": True,
                "phone_detection": True,
                "multiple_person_detection": True,
                "no_person_detection": True,
                "hand_covering_detection": True
            },
            "speech_mar_outer_enter": 0.28,
            "speech_mar_outer_exit": 0.20,
            "speech_mar_inner_enter": 0.16,
            "speech_variance_min": 0.0015,
            "speech_min_duration_ms": 1000,
            "head_movement_std_enter": 30.0,
            "head_movement_std_exit": 22.0,
            "head_min_duration_ms": 2000,
            "gaze_deviation_enter": 0.32,
            "gaze_deviation_exit": 0.24,
            "gaze_min_duration_ms": 1800,
            "person_confidence": 0.70,
            "phone_confidence": 0.50,
            "object_confidence": 0.55,
            "violation_cooldown_seconds": {
                "speaking": 10,
                "head_movement": 5,
                "looking_away": 3,
                "phone_detected": 15,
                "multiple_persons": 8
            }
        }
    }
    
    if preset_name not in presets:
        raise HTTPException(status_code=400, detail=f"Invalid preset name. Must be one of: {', '.join(presets.keys())}")
    
    # Apply preset
    preset_thresholds = presets[preset_name]
    settings.detection_thresholds = preset_thresholds
    
    # Persist to database
    async with async_session() as session:
        try:
            result = await session.execute(
                select(SystemConfig).where(SystemConfig.key == 'detection_thresholds')
            )
            config_record = result.scalar_one_or_none()
            
            if config_record:
                config_record.value = json.dumps(preset_thresholds)
                config_record.updated_at = datetime.now(timezone.utc)
            else:
                config_record = SystemConfig(
                    key='detection_thresholds',
                    value=json.dumps(preset_thresholds),
                    description='Detection thresholds and service enable/disable settings'
                )
                session.add(config_record)
            
            await session.commit()
        except Exception as e:
            logger.error(f"Error saving preset thresholds to database: {e}")
            await session.rollback()
    
    # Update proctoring service - reload thresholds to ensure it uses latest database settings
    if hasattr(proctoring_engine.proctoring_service, 'load_thresholds'):
        # Reload from settings (which now has database values)
        proctoring_engine.proctoring_service.load_thresholds()
    elif hasattr(proctoring_engine.proctoring_service, 'update_thresholds'):
        # Fallback to update method if load_thresholds doesn't exist
        proctoring_engine.proctoring_service.update_thresholds(preset_thresholds)
    
    # Log audit event
    await log_audit_event(
        user_id=current_user.id,
        event_type="detection_thresholds_preset_applied",
        event_data={"preset": preset_name, "thresholds": preset_thresholds}
    )
    
    return {
        "message": f"Preset '{preset_name}' applied successfully",
        "preset": preset_name,
        "thresholds": preset_thresholds,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

# Enhanced Proctoring Analysis Route
@api_router.post("/proctoring/analyze")
async def analyze_frame(data: FrameAnalysis, request: Request, current_user: User = Depends(get_current_user)):
    """Advanced AI-powered frame analysis for proctoring violations"""
    try:
        # Use advanced proctoring engine
        violations = await proctoring_engine.analyze_frame(data.frame_data, user_id=current_user.id)
        
        # Create annotated frame
        frame = proctoring_engine.decode_frame(data.frame_data)
        annotated_frame_data = None
        
        if frame is not None and violations:
            annotated_frame = proctoring_engine.create_annotated_frame(frame, violations)
            annotated_frame_data = proctoring_engine.encode_frame(annotated_frame)
        
        # Process and save violations
        violation_responses = []
        if violations:
            async with async_session() as session:
                for violation in violations:
                    violation_id = str(uuid.uuid4())
                    
                    # Save evidence image
                    evidence_url = None
                    evidence_hash = None
                    
                    if annotated_frame_data:
                        try:
                            evidence_dir = Path(settings.upload_path) / "evidence"
                            evidence_path = evidence_dir / f"{violation_id}.jpg"
                            
                            img_data = base64.b64decode(
                                annotated_frame_data.split(',')[1] if ',' in annotated_frame_data else annotated_frame_data
                            )
                            
                            with open(evidence_path, 'wb') as f:
                                f.write(img_data)
                            
                            evidence_url = f"/evidence/{violation_id}.jpg"
                            evidence_hash = security.hash_file_content(img_data)
                            
                        except Exception as e:
                            logger.error(f"Error saving evidence: {e}")
                    
                    # Create violation record
                    # Split metrics by violation type for correct storage
                    speech_metrics = {}
                    gaze_metrics = {}
                    head_metrics = {}
                    if violation.type == 'speaking' and violation.metrics:
                        speech_metrics = violation.metrics
                    elif violation.type == 'looking_away' and violation.metrics:
                        gaze_metrics = violation.metrics
                    elif violation.type == 'head_movement' and violation.metrics:
                        head_metrics = violation.metrics

                    db_violation = DBViolation(
                        id=violation_id,
                        session_id=data.session_id,
                        type=violation.type,
                        description=violation.description,
                        severity=violation.severity,
                        confidence_score=violation.confidence,
                        evidence_url=evidence_url,
                        evidence_hash=evidence_hash,
                        bounding_boxes=json.dumps(violation.bounding_boxes or []),
                        speech_metrics=json.dumps(speech_metrics),
                        gaze_metrics=json.dumps(gaze_metrics),
                        head_metrics=json.dumps(head_metrics),
                        hand_positions=json.dumps([])
                    )
                    
                    session.add(db_violation)
                    
                    # Ensure timestamp is properly formatted
                    timestamp_str = violation.timestamp
                    if isinstance(timestamp_str, str):
                        # Already a string, use as is
                        pass
                    else:
                        # Convert datetime to ISO string
                        timestamp_str = datetime.now(timezone.utc).isoformat()
                    
                    violation_responses.append({
                        "id": violation_id,
                        "type": violation.type,
                        "description": violation.description,
                        "severity": violation.severity,
                        "confidence": violation.confidence,
                        "timestamp": timestamp_str,
                        "bounding_boxes": violation.bounding_boxes or [],
                        "metrics": violation.metrics or {}
                    })
                
                # Update session violation count
                if violations:
                    await session.execute(
                        update(DBSession)
                        .where(DBSession.id == data.session_id)
                        .values(violations_count=DBSession.violations_count + len(violations))
                    )
                
                await session.commit()
        
        # Log analysis event (but don't stop monitoring)
        await log_audit_event(
            user_id=current_user.id,
            session_id=data.session_id,
            event_type="frame_analyzed",
            event_data={
                "violations_count": len(violations),
                "violation_types": [v.type for v in violations],
                "monitoring_continues": True
            },
            request=request
        )
        
        return {
            "violations": violation_responses,
            "annotated_frame": annotated_frame_data,
            "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
            "total_violations": len(violations),
            "continue_monitoring": True  # Always continue monitoring
        }
        
    except Exception as e:
        logger.error(f"Frame analysis error: {e}")
        raise HTTPException(status_code=500, detail="Frame analysis failed")

# Install face_recognition dependency check
@api_router.get("/admin/face-verification/system-check")
async def face_verification_system_check(current_user: User = Depends(require_role(["admin"]))):
    """Check if face verification system is properly installed"""
    try:
        import face_recognition
        return {
            "face_recognition_available": True,
            "version": getattr(face_recognition, '__version__', 'unknown'),
            "system_ready": True,
            "message": "Face verification system is ready"
        }
    except ImportError:
        return {
            "face_recognition_available": False,
            "system_ready": False,
            "message": "face_recognition library not installed. Run: pip install face_recognition",
            "install_command": "pip install face_recognition"
        }

# Enhanced WebSocket endpoints for real-time proctoring
@app.websocket("/ws/student/{session_id}")
async def student_websocket_endpoint(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for student proctoring"""
    from websocket_manager import manager, handle_websocket_message
    
    # Connect student
    connected = await manager.connect(websocket, session_id, user_role="student")
    if not connected:
        return
    
    try:
        while True:
            data = await websocket.receive_json()
            await handle_websocket_message(websocket, session_id, data)
    except WebSocketDisconnect:
        manager.disconnect(session_id)
    except Exception as e:
        logger.error(f"Student WebSocket error: {e}")
        manager.disconnect(session_id)

@app.websocket("/ws/admin/{admin_id}")
async def admin_websocket_endpoint(websocket: WebSocket, admin_id: str):
    """WebSocket endpoint for admin monitoring"""
    from websocket_manager import manager, handle_websocket_message
    
    # Connect admin
    connected = await manager.connect(websocket, admin_id, user_role="admin")
    if not connected:
        return
    
    try:
        while True:
            data = await websocket.receive_json()
            await handle_websocket_message(websocket, admin_id, data)
    except WebSocketDisconnect:
        manager.disconnect(admin_id)
    except Exception as e:
        logger.error(f"Admin WebSocket error: {e}")
        manager.disconnect(admin_id)

# WebSocket status endpoint
@api_router.get("/websocket/status")
async def websocket_status(current_user: User = Depends(require_role(["admin"]))):
    """Get WebSocket connection status (admin only)"""
    from websocket_manager import manager
    return manager.get_connection_stats()

@api_router.get("/stats")
async def get_stats(current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can view stats")
    
    async with async_session() as session:
        total_exams = await session.scalar(select(func.count(DBExam.id)))
        active_sessions = await session.scalar(select(func.count(DBSession.id)).where(DBSession.status == "active"))
        total_violations = await session.scalar(select(func.count(DBViolation.id)))
        total_students = await session.scalar(select(func.count(DBUser.id)).where(DBUser.role == "student"))
        
        return {
            "total_exams": total_exams or 0,
            "active_sessions": active_sessions or 0,
            "total_violations": total_violations or 0,
            "total_students": total_students or 0
        }

@api_router.get("/admin/sessions/active")
async def get_active_sessions_for_verification(current_user: User = Depends(require_role(["admin"]))):
    """Get active sessions with student info for face verification"""
    async with async_session() as session:
        query = (
            select(DBSession, DBUser, DBExam)
            .join(DBUser, DBSession.student_id == DBUser.id)
            .join(DBExam, DBSession.exam_id == DBExam.id)
            .where(DBSession.status == "active")
            .order_by(DBSession.started_at.desc())
        )
        
        result = await session.execute(query)
        active_sessions = result.all()
        
        return [{
            "session_id": session_data.id,
            "student_id": session_data.student_id,
            "student_name": user_data.full_name,
            "student_email": user_data.email,
            "exam_title": exam_data.title,
            "started_at": session_data.started_at.isoformat(),
            "violations_count": session_data.violations_count,
            "face_verified": user_data.face_verified
        } for session_data, user_data, exam_data in active_sessions]

# Root endpoint
@app.get("/")
async def root():
    return {
        "message": "Proctoring API Server",
        "version": "1.0.0",
        "docs": "/docs",
        "api": "/api"
    }

app.include_router(api_router)

# Mount static files for evidence
evidence_dir = Path(settings.upload_path) / "evidence"
evidence_dir.mkdir(parents=True, exist_ok=True)
app.mount("/evidence", StaticFiles(directory=str(evidence_dir)), name="evidence")

# Create face samples directory
face_samples_dir = Path("face_samples")
face_samples_dir.mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    import uvicorn
    print("Starting Proctoring System on http://localhost:8000")
    
    if settings.debug:
        uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=True, log_level="error")
    else:
        uvicorn.run(app, host="127.0.0.1", port=8000, log_level="error")