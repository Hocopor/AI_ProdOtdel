#!/usr/bin/env python3
"""
Получение Codex OAuth токенов (как в CodexMonitor / Dimillian).
Запусти: python3 scripts/codex_oauth_setup.py
Следуй инструкциям — откроет браузер, после авторизации выдаст токены.
"""
import asyncio
import hashlib
import base64
import os
import secrets
import urllib.parse
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
import httpx

# ─── Параметры OAuth ───────────────────────────────────────
AUTH_URL   = "https://auth.openai.com/authorize"
TOKEN_URL  = "https://auth.openai.com/oauth/token"
REDIRECT   = "http://localhost:8088/callback"

# Вставь свои из Cloudflare / OpenAI developer portal
CLIENT_ID     = input("Введи CODEX_CLIENT_ID: ").strip()
CLIENT_SECRET = input("Введи CODEX_CLIENT_SECRET: ").strip()

# ─── PKCE ─────────────────────────────────────────────────
code_verifier  = base64.urlsafe_b64encode(os.urandom(32)).rstrip(b"=").decode()
code_challenge = base64.urlsafe_b64encode(
    hashlib.sha256(code_verifier.encode()).digest()
).rstrip(b"=").decode()
state = secrets.token_urlsafe(16)

received_code: dict = {}


class CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = dict(urllib.parse.parse_qsl(parsed.query))
        received_code.update(params)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"<h2>\xe2\x9c\x93 \xd0\x90\xd0\xb2\xd1\x82\xd0\xbe\xd1\x80\xd0\xb8\xd0\xb7\xd0\xb0\xd1\x86\xd0\xb8\xd1\x8f \xd1\x83\xd1\x81\xd0\xbf\xd0\xb5\xd1\x88\xd0\xbd\xd0\xb0. \xd0\x92\xd0\xb5\xd1\x80\xd0\xbd\xd0\xb8\xd1\x81\xd1\x8c \xd0\xb2 \xd1\x82\xd0\xb5\xd1\x80\xd0\xbc\xd0\xb8\xd0\xbd\xd0\xb0\xd0\xbb.</h2>")

    def log_message(self, *args):
        pass  # тихий режим


async def main():
    # 1. Формируем URL авторизации
    params = {
        "client_id":             CLIENT_ID,
        "redirect_uri":          REDIRECT,
        "response_type":         "code",
        "scope":                 "openid profile email",
        "state":                 state,
        "code_challenge":        code_challenge,
        "code_challenge_method": "S256",
    }
    auth_url = AUTH_URL + "?" + urllib.parse.urlencode(params)

    print(f"\nОткрываю браузер для авторизации...")
    webbrowser.open(auth_url)
    print(f"Если браузер не открылся, перейди по ссылке:\n{auth_url}\n")

    # 2. Запускаем локальный сервер для получения callback
    server = HTTPServer(("localhost", 8088), CallbackHandler)
    print("Ожидаю callback на http://localhost:8088...")

    while not received_code:
        server.handle_request()

    server.server_close()

    code  = received_code.get("code")
    s_got = received_code.get("state")

    if s_got != state:
        print("❌ Ошибка: state не совпадает!")
        return

    if not code:
        print(f"❌ Код не получен. Параметры: {received_code}")
        return

    print(f"✓ Код получен, обмениваю на токены...")

    # 3. Обмениваем code на токены
    async with httpx.AsyncClient() as client:
        resp = await client.post(TOKEN_URL, json={
            "grant_type":    "authorization_code",
            "code":          code,
            "redirect_uri":  REDIRECT,
            "client_id":     CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "code_verifier": code_verifier,
        })
        data = resp.json()

    if "error" in data:
        print(f"❌ Ошибка получения токена: {data}")
        return

    access_token  = data.get("access_token", "")
    refresh_token = data.get("refresh_token", "")

    print("\n" + "="*60)
    print("✅ Токены получены! Добавь в .env:")
    print("="*60)
    print(f"CODEX_CLIENT_ID={CLIENT_ID}")
    print(f"CODEX_CLIENT_SECRET={CLIENT_SECRET}")
    print(f"CODEX_REFRESH_TOKEN={refresh_token}")
    print("="*60)
    print(f"\nAccess token (временный, ~1ч): {access_token[:40]}...")
    print(f"Refresh token (постоянный):    {refresh_token[:40]}...")

    # Сохраняем в файл
    with open(".codex_tokens", "w") as f:
        f.write(f"CODEX_CLIENT_ID={CLIENT_ID}\n")
        f.write(f"CODEX_CLIENT_SECRET={CLIENT_SECRET}\n")
        f.write(f"CODEX_REFRESH_TOKEN={refresh_token}\n")
    print("\nТокены также сохранены в .codex_tokens")


if __name__ == "__main__":
    asyncio.run(main())
