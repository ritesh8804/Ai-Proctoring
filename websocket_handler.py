"""
WebSocket Handler - Legacy compatibility wrapper
"""
from websocket_manager import manager

# Export manager for backward compatibility
__all__ = ['manager']