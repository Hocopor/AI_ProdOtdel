"""
Cloud Storage — архивация опубликованных медиафайлов.
После публикации медиа уходит на Google Drive или Яндекс.Диск, с сервера удаляется.
"""
import json
import structlog
from pathlib import Path

log = structlog.get_logger()


async def upload_file(local_path: Path) -> str | None:
    """
    Загрузить файл на облако. Пробует Google Drive, затем Яндекс.Диск.
    Возвращает URL или None.
    """
    from app.core.config import settings

    if settings.GOOGLE_DRIVE_CREDENTIALS_JSON:
        url = await _upload_to_gdrive(local_path, settings.GOOGLE_DRIVE_CREDENTIALS_JSON)
        if url:
            return url

    if settings.YANDEX_DISK_TOKEN:
        url = await _upload_to_yadisk(local_path, settings.YANDEX_DISK_TOKEN)
        if url:
            return url

    return None


async def _upload_to_gdrive(local_path: Path, credentials_json: str) -> str | None:
    """Загрузить на Google Drive в папку 'Promo Dept Archive'."""
    try:
        import json as _json
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        import asyncio

        creds_dict = _json.loads(credentials_json)
        creds = Credentials.from_service_account_info(
            creds_dict,
            scopes=["https://www.googleapis.com/auth/drive.file"],
        )

        def _upload():
            service = build("drive", "v3", credentials=creds)

            # Создаём/находим папку
            folder_name = "Promo Dept Archive"
            results = service.files().list(
                q=f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder'",
                fields="files(id)",
            ).execute()
            folders = results.get("files", [])

            if folders:
                folder_id = folders[0]["id"]
            else:
                folder_meta = {"name": folder_name, "mimeType": "application/vnd.google-apps.folder"}
                folder = service.files().create(body=folder_meta, fields="id").execute()
                folder_id = folder["id"]

            # Загружаем файл
            media = MediaFileUpload(str(local_path), resumable=True)
            file_meta = {"name": local_path.name, "parents": [folder_id]}
            file = service.files().create(body=file_meta, media_body=media, fields="id,webViewLink").execute()

            # Открываем доступ (чтобы был url)
            service.permissions().create(fileId=file["id"], body={"type": "anyone", "role": "reader"}).execute()
            return file.get("webViewLink", f"https://drive.google.com/file/d/{file['id']}/view")

        url = await asyncio.get_event_loop().run_in_executor(None, _upload)
        log.info("Uploaded to Google Drive", path=str(local_path), url=url)
        return url

    except Exception as e:
        log.warning("Google Drive upload failed", error=str(e))
        return None


async def _upload_to_yadisk(local_path: Path, token: str) -> str | None:
    """Загрузить на Яндекс.Диск."""
    try:
        import yadisk
        import asyncio

        def _upload():
            disk = yadisk.YaDisk(token=token)
            remote_path = f"/Promo Dept Archive/{local_path.name}"

            try:
                disk.mkdir("/Promo Dept Archive")
            except yadisk.exceptions.PathExistsError:
                pass

            disk.upload(str(local_path), remote_path, overwrite=True)
            meta = disk.get_meta(remote_path)
            return meta.file or f"https://disk.yandex.ru"

        url = await asyncio.get_event_loop().run_in_executor(None, _upload)
        log.info("Uploaded to Yandex Disk", path=str(local_path))
        return url

    except Exception as e:
        log.warning("Yandex Disk upload failed", error=str(e))
        return None
