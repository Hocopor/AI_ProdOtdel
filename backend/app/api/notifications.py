"""notifications.py — VK-уведомления + WebSocket real-time обновления."""
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.core.security import get_current_user, decrypt_credentials
from app.services.vk_notifier import validate_vk_config, send_vk_notify, NotifyLevel

router = APIRouter()

# Активные WebSocket соединения (только одно — владелец)
_ws_connections: list[WebSocket] = []


class VKNotifyConfig(BaseModel):
    group_token: str
    owner_user_id: str


@router.post("/vk/validate")
async def validate_vk(body: VKNotifyConfig, _=Depends(get_current_user)):
    """Проверить VK токен перед сохранением."""
    from app.core.config import settings
    # Временно подставляем для проверки
    import os
    os.environ["VK_NOTIFY_GROUP_TOKEN"] = body.group_token
    os.environ["VK_OWNER_USER_ID"] = body.owner_user_id
    # Перезагружаем settings — в продакшне лучше передавать явно
    result = await validate_vk_config()
    return result


@router.post("/test")
async def test_notification(_=Depends(get_current_user)):
    """Отправить тестовое уведомление."""
    ok = await send_vk_notify(
        "Тестовое уведомление от Отдела продвижения. Система работает!",
        NotifyLevel.SUCCESS,
    )
    return {"sent": ok}


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket для real-time обновлений дашборда.
    Дашборд подключается сюда и получает события без перезагрузки.
    """
    await websocket.accept()
    _ws_connections.append(websocket)
    try:
        while True:
            # Ждём сообщений (ping/pong keepalive)
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        _ws_connections.remove(websocket)


async def broadcast(event_type: str, data: dict):
    """Отправить событие всем подключённым клиентам."""
    import json
    message = json.dumps({"type": event_type, "data": data})
    dead = []
    for ws in _ws_connections:
        try:
            await ws.send_text(message)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _ws_connections.remove(ws)
