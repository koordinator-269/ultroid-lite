"""Полная автоматизация деплоя: GitHub -> Render -> UptimeRobot.

Что делает скрипт:
1. Создаёт репозитории на GitHub (код + приватное хранилище настроек).
2. Заливает код из локальной папки.
3. Создаёт Web Service на Render (Free, авто-деплой выключен) со всеми переменными.
4. Печатает ссылку для входа в Telegram через браузер.
5. При наличии ключа UptimeRobot создаёт пингер, чтобы сервис не засыпал.

Нужны два ключа:
    GITHUB_TOKEN   — classic PAT с правом repo
    RENDER_API_KEY — Settings -> API Keys на Render

Запуск:
    python deploy.py
"""

from __future__ import annotations

import getpass
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"

CODE_REPO = os.environ.get("CODE_REPO", "ultroid-lite")
STATE_REPO = os.environ.get("STATE_REPO", "ultroid-state")
SERVICE_NAME = os.environ.get("SERVICE_NAME", "ultroid-lite")
REGION = os.environ.get("RENDER_REGION", "oregon")
PRIVATE_CODE_REPO = os.environ.get("PRIVATE_CODE_REPO", "0") == "1"
GIT = os.environ.get("GIT_BIN", "git")


def git_bin() -> str:
    """Найти git: в PATH или в стандартных папках Windows."""
    import shutil

    found = shutil.which(GIT)
    if found:
        return found
    for candidate in (
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files (x86)\Git\cmd\git.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Git\cmd\git.exe"),
    ):
        if os.path.exists(candidate):
            return candidate
    fail("Не найден git. Установи его или задай GIT_BIN.")


# ---------------------------------------------------------------- утилиты


def read_env() -> dict[str, str]:
    data: dict[str, str] = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            data[key.strip()] = value.strip()
    return data


def api(method: str, url: str, token: str, body: dict | list | None = None) -> dict:
    request = urllib.request.Request(url, method=method)
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("Accept", "application/json")
    request.add_header("User-Agent", "ultroid-lite-deploy")
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        request.add_header("Content-Type", "application/json")

    try:
        with urllib.request.urlopen(request, data=data, timeout=60) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"{method} {url} -> {exc.code}: {detail}") from exc


def step(text: str) -> None:
    print(f"\n=== {text}")


def fail(text: str) -> None:
    print(f"\nОШИБКА: {text}")
    sys.exit(1)


# ---------------------------------------------------------------- GitHub


def github_login(token: str) -> str:
    return api("GET", "https://api.github.com/user", token)["login"]


def ensure_repo(token: str, name: str, private: bool, auto_init: bool) -> str:
    url = "https://api.github.com/user/repos"
    body = {
        "name": name,
        "private": private,
        "auto_init": auto_init,
        "description": "ultroid-lite state" if private else "ultroid-lite userbot",
    }
    try:
        api("POST", url, token, body)
        print(f"  создан репозиторий {name} ({'приватный' if private else 'публичный'})")
    except RuntimeError as exc:
        if "422" not in str(exc):
            raise
        print(f"  репозиторий {name} уже существует")
    return name


def push_code(token: str, login: str) -> None:
    git = git_bin()
    remote = f"https://x-access-token:{token}@github.com/{login}/{CODE_REPO}.git"
    subprocess.run(
        [git, "-C", str(ROOT), "push", remote, "main:main", "--force"],
        check=True,
    )
    subprocess.run(
        [git, "-C", str(ROOT), "remote", "remove", "origin"],
        capture_output=True,
    )
    subprocess.run(
        [git, "-C", str(ROOT), "remote", "add", "origin",
         f"https://github.com/{login}/{CODE_REPO}.git"],
        check=True,
    )
    print(f"  код залит в github.com/{login}/{CODE_REPO}")


# ---------------------------------------------------------------- Render


def render_owner(render_key: str) -> str:
    data = api("GET", "https://api.render.com/v1/owners?limit=10", render_key)
    items = data if isinstance(data, list) else data.get("items", [])
    if not items:
        fail("Не найден workspace Render. Проверь RENDER_API_KEY.")
    owner = items[0].get("owner", items[0])
    print(f"  workspace: {owner.get('name')} ({owner.get('id')})")
    return owner["id"]


def create_service(render_key: str, owner_id: str, login: str, env: dict[str, str]) -> dict:
    env_vars = [
        {"key": "API_ID", "value": env["API_ID"]},
        {"key": "API_HASH", "value": env["API_HASH"]},
        {"key": "PHONE", "value": env.get("PHONE", "")},
        {"key": "PREFIX", "value": env.get("PREFIX", ".")},
        {"key": "LOGIN_SECRET", "value": env["LOGIN_SECRET"]},
        {"key": "GITHUB_TOKEN", "value": env["GITHUB_TOKEN"]},
        {"key": "GITHUB_REPO", "value": f"{login}/{STATE_REPO}"},
        {"key": "GITHUB_BRANCH", "value": "main"},
    ]
    if env.get("OWNER_ID"):
        env_vars.append({"key": "OWNER_ID", "value": env["OWNER_ID"]})

    body = {
        "type": "web_service",
        "name": SERVICE_NAME,
        "ownerId": owner_id,
        "repo": f"https://github.com/{login}/{CODE_REPO}",
        "branch": "main",
        "autoDeployTrigger": "off",
        "envVars": env_vars,
        "serviceDetails": {
            "runtime": "python",
            "plan": "free",
            "region": REGION,
            "numInstances": 1,
            "healthCheckPath": "/health",
            "envSpecificDetails": {
                "buildCommand": "pip install -r requirements.txt",
                "startCommand": "python main.py",
            },
        },
    }
    result = api("POST", "https://api.render.com/v1/services", render_key, body)
    return result.get("service", result)


def wait_deploy(render_key: str, service_id: str, timeout: int = 900) -> None:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        try:
            data = api(
                "GET",
                f"https://api.render.com/v1/services/{service_id}/deploys?limit=1",
                render_key,
            )
            items = data if isinstance(data, list) else data.get("items", [])
            status = items[0]["deploy"]["status"] if items else "unknown"
        except RuntimeError:
            status = "unknown"
        if status != last:
            print(f"  статус деплоя: {status}")
            last = status
        if status == "live":
            return
        if status in {"build_failed", "update_failed", "canceled", "deactivated"}:
            fail(f"Деплой упал со статусом {status}. Смотри логи в дашборде Render.")
        time.sleep(15)
    print("  деплой ещё идёт, проверь дашборд Render")


# ---------------------------------------------------------------- UptimeRobot


def create_monitor(api_key: str, url: str) -> None:
    body = {
        "api_key": api_key,
        "friendly_name": SERVICE_NAME,
        "url": url,
        "type": 1,
        "interval": 300,
    }
    request = urllib.request.Request(
        "https://api.uptimerobot.com/v2/newMonitor",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
        if result.get("stat") == "ok":
            print("  монитор создан (интервал 5 минут)")
        else:
            print(f"  UptimeRobot ответил: {result}")
    except Exception as exc:  # noqa: BLE001
        print(f"  не удалось создать монитор: {exc}")
        print(f"  добавь вручную: {url}")


# ---------------------------------------------------------------- main


def main() -> None:
    report_path = ROOT / "deploy_report.json"
    report: dict[str, object] = {"status": "running"}
    try:
        _run(report)
        report["status"] = "done"
    except SystemExit:
        report["status"] = "failed"
        raise
    except Exception as exc:  # noqa: BLE001
        report["status"] = "failed"
        report["error"] = str(exc)
        print(f"\nОШИБКА: {exc}")
        raise SystemExit(1) from exc
    finally:
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\nОтчёт: {report_path}")


def _run(report: dict) -> None:
    env = read_env()
    for key in ("API_ID", "API_HASH", "LOGIN_SECRET"):
        if not env.get(key):
            fail(f"В .env нет {key}")

    print("Нужны два ключа.")
    print("  GITHUB_TOKEN   — github.com/settings/tokens (classic, галочка repo)")
    print("  RENDER_API_KEY — dashboard.render.com -> Settings -> API Keys")
    env["GITHUB_TOKEN"] = os.environ.get("GITHUB_TOKEN") or getpass.getpass("GITHUB_TOKEN: ").strip()
    render_key = os.environ.get("RENDER_API_KEY") or getpass.getpass("RENDER_API_KEY: ").strip()
    if not env["GITHUB_TOKEN"] or not render_key:
        fail("Ключи не введены")

    step("GitHub: репозитории")
    login = github_login(env["GITHUB_TOKEN"])
    print(f"  аккаунт: {login}")
    ensure_repo(env["GITHUB_TOKEN"], CODE_REPO, PRIVATE_CODE_REPO, auto_init=False)
    ensure_repo(env["GITHUB_TOKEN"], STATE_REPO, private=True, auto_init=True)

    step("GitHub: заливка кода")
    push_code(env["GITHUB_TOKEN"], login)

    step("Render: создание сервиса")
    owner_id = render_owner(render_key)
    service = create_service(render_key, owner_id, login, env)
    service_id = service["id"]
    url = (service.get("serviceDetails") or {}).get("url") or f"https://{service.get('slug')}.onrender.com"
    print(f"  сервис: {service.get('name')} ({service_id})")
    print(f"  адрес: {url}")
    print(f"  дашборд: {service.get('dashboardUrl')}")

    step("Render: ждём деплой")
    report.update({"service_id": service_id, "url": url, "dashboard": service.get("dashboardUrl")})
    wait_deploy(render_key, service_id)

    step("Готово")
    login_url = f"{url}/login/{env['LOGIN_SECRET']}"
    report.update(
        {
            "github": login,
            "code_repo": f"{login}/{CODE_REPO}",
            "state_repo": f"{login}/{STATE_REPO}",
            "login_url": login_url,
        }
    )
    print(f"Открой страницу входа и введи номер {env.get('PHONE', '')}:")
    print(f"  {login_url}")
    print("Код придёт в приложение Telegram (чат «Telegram», не СМС).")

    uptime_key = os.environ.get("UPTIMEROBOT_API_KEY", "").strip()
    if uptime_key:
        step("UptimeRobot")
        create_monitor(uptime_key, f"{url}/health")
    else:
        print(f"\nЧтобы бот не засыпал, добавь пингер UptimeRobot на {url}/health (5 минут).")


if __name__ == "__main__":
    main()
