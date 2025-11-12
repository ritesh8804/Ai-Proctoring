import json
import asyncio
import numpy as np
from typing import Dict, List, Optional
from fastapi import WebSocket, WebSocketDisconnect
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class ConnectionManager:
    """WebSocket connection manager for real-time proctoring"""
    
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.user_roles: Dict[str, str] = {}
        self.session_connections: Dict[str, List[str]] = {}
    
    async def connect(self, websocket: WebSocket, connection_id: str, user_role: str = "student") -> bool:
        """Connect a new WebSocket client"""
        try:
            await websocket.accept()
            self.active_connections[connection_id] = websocket
            self.user_roles[connection_id] = user_role
            
            logger.info(f"WebSocket connected: {connection_id} ({user_role})")
            
            # Send connection confirmation
            await self.send_personal_message({
                "type": "connection_established",
                "connection_id": connection_id,
                "role": user_role,
                "timestamp": datetime.now().isoformat()
            }, connection_id)
            
            return True
        except Exception as e:
            logger.error(f"WebSocket connection error: {e}")
            return False
    
    def disconnect(self, connection_id: str):
        """Disconnect a WebSocket client"""
        if connection_id in self.active_connections:
            del self.active_connections[connection_id]
        if connection_id in self.user_roles:
            del self.user_roles[connection_id]
        
        # Remove from session connections
        for session_id, connections in self.session_connections.items():
            if connection_id in connections:
                connections.remove(connection_id)
        
        logger.info(f"WebSocket disconnected: {connection_id}")
    
    async def send_personal_message(self, message: dict, connection_id: str):
        """Send message to specific connection"""
        if connection_id in self.active_connections:
            try:
                await self.active_connections[connection_id].send_text(json.dumps(message))
            except Exception as e:
                logger.error(f"Send error {connection_id}: {e}")
                self.disconnect(connection_id)
    
    async def broadcast_to_admins(self, message: dict):
        """Broadcast message to all admin connections"""
        admin_connections = [
            conn_id for conn_id, role in self.user_roles.items() 
            if role == "admin"
        ]
        
        # Only broadcast non-violation messages (violations are saved to DB)
        if message.get('type') != 'violation_detected':
            for conn_id in admin_connections:
                await self.send_personal_message(message, conn_id)
    
    async def broadcast_to_session(self, message: dict, session_id: str):
        """Broadcast message to all connections in a session"""
        if session_id in self.session_connections:
            for conn_id in self.session_connections[session_id]:
                await self.send_personal_message(message, conn_id)
    
    def get_connection_stats(self) -> dict:
        """Get connection statistics"""
        return {
            "total_connections": len(self.active_connections),
            "student_connections": len([r for r in self.user_roles.values() if r == "student"]),
            "admin_connections": len([r for r in self.user_roles.values() if r == "admin"]),
            "active_sessions": len(self.session_connections),
            "timestamp": datetime.now().isoformat()
        }

# Global connection manager
manager = ConnectionManager()

async def handle_websocket_message(websocket: WebSocket, connection_id: str, data: dict):
    """Handle incoming WebSocket messages"""
    try:
        message_type = data.get("type")
        
        if message_type == "ping":
            await manager.send_personal_message({
                "type": "pong",
                "timestamp": datetime.now().isoformat()
            }, connection_id)
        
        elif message_type == "admin_ready":
            await manager.send_personal_message({
                "type": "admin_confirmed",
                "message": "Admin monitoring active",
                "timestamp": datetime.now().isoformat()
            }, connection_id)
        
        elif message_type == "join_session":
            session_id = data.get("session_id")
            if session_id:
                if session_id not in manager.session_connections:
                    manager.session_connections[session_id] = []
                if connection_id not in manager.session_connections[session_id]:
                    manager.session_connections[session_id].append(connection_id)
                
                await manager.send_personal_message({
                    "type": "session_joined",
                    "session_id": session_id,
                    "timestamp": datetime.now().isoformat()
                }, connection_id)
        
        elif message_type == "violation":
            # Handle violation reported from frontend
            violation_data = data.get("violation_data", {})
        
        elif message_type == "heartbeat":
            # Respond to heartbeat
            await manager.send_personal_message({
                "type": "heartbeat_response",
                "timestamp": datetime.now().isoformat()
            }, connection_id)
        
        elif message_type == "frame_analysis":
            # Handle frame analysis results
            session_id = data.get("session_id")
            if session_id:
                await manager.broadcast_to_session({
                    "type": "analysis_result",
                    "data": data.get("data", {}),
                    "timestamp": datetime.now().isoformat()
                }, session_id)
        
        elif message_type == "frame":
            # Handle video frame for proctoring analysis
            try:
                from advanced_proctoring import proctoring_engine
                
                frame_data = data.get("frame_data")
                
                if frame_data:
                    # Decode and validate frame first
                    frame = proctoring_engine.decode_frame(frame_data)
                    if frame is None:
                        return
                    
                    # Skip black/empty frames
                    frame_mean = np.mean(frame)
                    if frame_mean < 20:
                        return
                    
                    # Analyze frame for violations
                    violations = await proctoring_engine.analyze_frame(frame_data, user_id=connection_id)
                    
                    clean_frame_data = None
                    person_detected = True
                    
                    # Create clean monitoring frame (no bounding boxes)
                    clean_frame, person_detected = proctoring_engine.create_clean_monitoring_frame(frame)
                    if clean_frame is not None:
                        clean_frame_data = proctoring_engine.encode_frame(clean_frame)
                    
                    # Send clean monitoring status back to student
                    await manager.send_personal_message({
                        "type": "monitoring_status",
                        "annotated_frame": clean_frame_data,
                        "violations_count": len(violations) if violations else 0,
                        "person_detected": person_detected,
                        "timestamp": datetime.now().isoformat()
                    }, connection_id)
                    
                    # Save violations to database if any detected
                    if violations and len(violations) > 0:
                        from server import async_session, DBViolation, DBSession
                        from sqlalchemy import select, update
                        import uuid
                        import json
                        
                        try:
                            async with async_session() as db_session:
                                session_result = await db_session.execute(
                                    select(DBSession).where(DBSession.id == connection_id)
                                )
                                db_session_obj = session_result.scalar_one_or_none()
                                
                                if db_session_obj:
                                    annotated_frame_data = None
                                    if frame is not None:
                                        annotated_frame = proctoring_engine.create_annotated_frame(frame, violations)
                                        if annotated_frame is not None:
                                            annotated_frame_data = proctoring_engine.encode_frame(annotated_frame)
                                    
                                    for v in violations:
                                        violation_id = str(uuid.uuid4())
                                        
                                        evidence_url = None
                                        if annotated_frame_data:
                                            from pathlib import Path
                                            evidence_dir = Path("uploads/evidence")
                                            evidence_dir.mkdir(parents=True, exist_ok=True)
                                            evidence_path = evidence_dir / f"{violation_id}.jpg"
                                            
                                            import base64
                                            img_data = base64.b64decode(
                                                annotated_frame_data.split(',')[1] if ',' in annotated_frame_data else annotated_frame_data
                                            )
                                            with open(evidence_path, 'wb') as f:
                                                f.write(img_data)
                                            evidence_url = f"/evidence/{violation_id}.jpg"
                                        
                                        db_violation = DBViolation(
                                            id=violation_id,
                                            session_id=connection_id,
                                            type=v.type,
                                            description=v.description,
                                            severity=v.severity,
                                            confidence_score=v.confidence,
                                            evidence_url=evidence_url,
                                            bounding_boxes=json.dumps(getattr(v, 'bounding_boxes', [])),
                                            speech_metrics=json.dumps(getattr(v, 'metrics', {}) if v.type == 'speaking' else {}),
                                            gaze_metrics=json.dumps(getattr(v, 'metrics', {}) if v.type == 'looking_away' else {}),
                                            head_metrics=json.dumps(getattr(v, 'metrics', {}) if v.type == 'head_movement' else {})
                                        )
                                        db_session.add(db_violation)
                                    
                                    await db_session.execute(
                                        update(DBSession)
                                        .where(DBSession.id == connection_id)
                                        .values(violations_count=DBSession.violations_count + len(violations))
                                    )
                                    
                                    await db_session.commit()
                                
                        except Exception as e:
                            logger.error(f"Database error: {e}")
                    
            except Exception as e:
                logger.error(f"Frame analysis error: {e}")
                # Send error response
                await manager.send_personal_message({
                    "type": "analysis_error",
                    "message": "Frame analysis failed",
                    "timestamp": datetime.now().isoformat()
                }, connection_id)
        
        else:
            logger.warning(f"Unknown message type: {message_type}")
    
    except Exception as e:
        logger.error(f"Error handling WebSocket message: {e}")
        await manager.send_personal_message({
            "type": "error",
            "message": "Failed to process message",
            "timestamp": datetime.now().isoformat()
        }, connection_id)