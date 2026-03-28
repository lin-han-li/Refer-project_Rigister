"""
ChatGPT 批量自动注册工具 (并发版) - 支持 DuckMail / TempMail.lol / CF 自建邮箱
依赖: pip install curl_cffi
"""

import os
import re
import uuid
import json
import random
import string
import time
import sys
import math
import shutil
import builtins
import threading
import traceback
import secrets
import hashlib
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse, parse_qs, urlencode
from dataclasses import dataclass
from typing import Any, Dict, Optional

from curl_cffi import requests as curl_requests


def _configure_console_streams() -> None:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if not stream or not hasattr(stream, "reconfigure"):
            continue
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass


_configure_console_streams()


def _get_bundle_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.abspath(__file__))


def _default_packaged_runtime_dir() -> str:
    if sys.platform.startswith("win"):
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return os.path.join(local_app_data, "NCS Register")

    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~/Library/Application Support"), "NCS Register")

    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    if xdg_data_home:
        return os.path.join(xdg_data_home, "ncs-register")
    return os.path.join(os.path.expanduser("~/.local/share"), "ncs-register")


def _get_runtime_dir() -> str:
    env_runtime_dir = os.environ.get("NCS_REGISTER_RUNTIME_DIR", "").strip()
    if env_runtime_dir:
        return os.path.abspath(env_runtime_dir)

    if getattr(sys, "frozen", False):
        return _default_packaged_runtime_dir()
    return os.path.dirname(os.path.abspath(__file__))


APP_BUNDLE_DIR = _get_bundle_dir()
APP_RUNTIME_DIR = _get_runtime_dir()


def _resolve_input_path(path: str) -> str:
    value = str(path or "").strip()
    if not value:
        return APP_RUNTIME_DIR
    if os.path.isabs(value):
        return value

    runtime_path = os.path.join(APP_RUNTIME_DIR, value)
    if os.path.exists(runtime_path):
        return runtime_path

    bundle_path = os.path.join(APP_BUNDLE_DIR, value)
    if os.path.exists(bundle_path):
        return bundle_path

    return runtime_path


def _resolve_output_path(path: str) -> str:
    value = str(path or "").strip()
    if not value:
        return APP_RUNTIME_DIR
    if os.path.isabs(value):
        return value
    return os.path.join(APP_RUNTIME_DIR, value)


def _ensure_parent_dir(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


# ================= 加载配置 =================
def _load_config():
    config = {
        "total_accounts": 3,
        "mail_provider": "duckmail",
        "cfmail_config_path": "zhuce5_cfmail_accounts.json",
        "cfmail_profile": "auto",
        "duckmail_api_base": "https://api.duckmail.sbs",
        "duckmail_bearer": "",
        "tempmail_lol_api_base": "https://api.tempmail.lol/v2",
        "proxy": "http://127.0.0.1:7890",
        "output_file": "registered_accounts.txt",
        "enable_oauth": True,
        "oauth_required": True,
        "oauth_issuer": "https://auth.openai.com",
        "oauth_client_id": "app_EMoamEEZ73f0CkXaXp7hrann",
        "oauth_redirect_uri": "http://localhost:1455/auth/callback",
        "ak_file": "ak.txt",
        "rk_file": "rk.txt",
        "token_json_dir": "codex_tokens",
        "upload_api_url": "",
        "upload_api_token": "",
        "cpa_cleanup_enabled": True,
        "cpa_upload_every_n": 3,
    }

    config_path = _resolve_input_path("config.json")
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                file_config = json.load(f)
                config.update(file_config)
        except Exception as e:
            print(f"⚠️ 加载 config.json 失败: {e}")

    config["duckmail_api_base"] = os.environ.get("DUCKMAIL_API_BASE", config["duckmail_api_base"])
    config["duckmail_bearer"] = os.environ.get("DUCKMAIL_BEARER", config["duckmail_bearer"])
    config["tempmail_lol_api_base"] = os.environ.get("TEMPMAIL_LOL_API_BASE", config["tempmail_lol_api_base"])
    config["proxy"] = os.environ.get("PROXY", config["proxy"])
    config["total_accounts"] = int(os.environ.get("TOTAL_ACCOUNTS", config["total_accounts"]))
    config["enable_oauth"] = os.environ.get("ENABLE_OAUTH", config["enable_oauth"])
    config["oauth_required"] = os.environ.get("OAUTH_REQUIRED", config["oauth_required"])
    config["oauth_issuer"] = os.environ.get("OAUTH_ISSUER", config["oauth_issuer"])
    config["oauth_client_id"] = os.environ.get("OAUTH_CLIENT_ID", config["oauth_client_id"])
    config["oauth_redirect_uri"] = os.environ.get("OAUTH_REDIRECT_URI", config["oauth_redirect_uri"])
    config["ak_file"] = os.environ.get("AK_FILE", config["ak_file"])
    config["rk_file"] = os.environ.get("RK_FILE", config["rk_file"])
    config["token_json_dir"] = os.environ.get("TOKEN_JSON_DIR", config["token_json_dir"])
    config["upload_api_url"] = os.environ.get("UPLOAD_API_URL", config["upload_api_url"])
    config["upload_api_token"] = os.environ.get("UPLOAD_API_TOKEN", config["upload_api_token"])
    config["mail_provider"] = os.environ.get("MAIL_PROVIDER", config["mail_provider"])
    config["cfmail_config_path"] = os.environ.get("CFMAIL_CONFIG_PATH", config["cfmail_config_path"])
    config["cfmail_profile"] = os.environ.get("CFMAIL_PROFILE", config["cfmail_profile"])
    config["cpa_upload_every_n"] = int(os.environ.get("CPA_UPLOAD_EVERY_N", config["cpa_upload_every_n"]))

    return config


def _as_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


_CONFIG = _load_config()
DUCKMAIL_API_BASE = _CONFIG["duckmail_api_base"]
DUCKMAIL_BEARER = _CONFIG["duckmail_bearer"]
TEMPMAIL_LOL_API_BASE = _CONFIG.get("tempmail_lol_api_base", "https://api.tempmail.lol/v2").rstrip("/")
DEFAULT_TOTAL_ACCOUNTS = _CONFIG["total_accounts"]
DEFAULT_PROXY = _CONFIG["proxy"]
DEFAULT_OUTPUT_FILE = _resolve_output_path(_CONFIG["output_file"])
ENABLE_OAUTH = _as_bool(_CONFIG.get("enable_oauth", True))
OAUTH_REQUIRED = _as_bool(_CONFIG.get("oauth_required", True))
OAUTH_ISSUER = _CONFIG["oauth_issuer"].rstrip("/")
OAUTH_CLIENT_ID = _CONFIG["oauth_client_id"]
OAUTH_REDIRECT_URI = _CONFIG["oauth_redirect_uri"]
AK_FILE = _resolve_output_path(_CONFIG["ak_file"])
RK_FILE = _resolve_output_path(_CONFIG["rk_file"])
TOKEN_JSON_DIR = _resolve_output_path(_CONFIG["token_json_dir"])
UPLOAD_API_URL = _CONFIG["upload_api_url"]
UPLOAD_API_TOKEN = _CONFIG["upload_api_token"]
CPA_CLEANUP_ENABLED = _as_bool(_CONFIG.get("cpa_cleanup_enabled", True))
CPA_UPLOAD_EVERY_N = max(1, int(_CONFIG.get("cpa_upload_every_n", 3) or 3))
MAIL_PROVIDER = str(_CONFIG.get("mail_provider", "duckmail")).strip().lower()

# 全局线程锁
_print_lock = threading.RLock()
_file_lock = threading.Lock()
_original_print = builtins.print

_progress_state = {
    "active": False,
    "done": 0,
    "total": 1,
    "success": 0,
    "fail": 0,
    "start_time": 0.0,
}


def _clear_progress_line_unlocked():
    cols = shutil.get_terminal_size((110, 20)).columns
    _original_print("\r" + " " * max(10, cols - 1) + "\r", end="", flush=True)


def _render_apt_like_progress(done: int, total: int, success: int, fail: int, start_time: float):
    """在终端底部输出类似 apt install 的单行进度条。"""
    total = max(1, int(total or 1))
    done = max(0, min(int(done or 0), total))
    success = max(0, int(success or 0))
    fail = max(0, int(fail or 0))

    with _print_lock:
        _progress_state.update({
            "active": done < total,
            "done": done,
            "total": total,
            "success": success,
            "fail": fail,
            "start_time": float(start_time or time.time()),
        })

        percent = (done / total) * 100
        cols = shutil.get_terminal_size((110, 20)).columns
        elapsed = max(0.0, time.time() - _progress_state["start_time"])
        speed = (done / elapsed) if elapsed > 0 else 0.0

        right_text = f" {percent:6.2f}% [{done}/{total}] 成功:{success} 失败:{fail} 速率:{speed:.2f}/s"
        bar_width = max(12, min(50, cols - len(right_text) - 8))
        filled = int((done / total) * bar_width)

        if done >= total:
            bar = "=" * bar_width
        elif filled <= 0:
            bar = ">" + " " * (bar_width - 1)
        else:
            bar = "=" * (filled - 1) + ">" + " " * (bar_width - filled)

        line = f"\r进度: [{bar}]" + right_text
        _original_print(line, end="", flush=True)


def _print_with_progress(*args, **kwargs):
    with _print_lock:
        if _progress_state["active"]:
            _clear_progress_line_unlocked()

        _original_print(*args, **kwargs)

        if _progress_state["active"]:
            _render_apt_like_progress(
                _progress_state["done"],
                _progress_state["total"],
                _progress_state["success"],
                _progress_state["fail"],
                _progress_state["start_time"],
            )


# 全局接管 print，保证日志输出后能恢复底部进度条
builtins.print = _print_with_progress


# ================= CF 自建邮箱 (cfmail) 支持 =================

@dataclass(frozen=True)
class CfmailAccount:
    name: str
    worker_domain: str
    email_domain: str
    admin_password: str


def _normalize_host(value: str) -> str:
    value = str(value or "").strip()
    if value.startswith("https://"):
        value = value[len("https://"):]
    elif value.startswith("http://"):
        value = value[len("http://"):]
    return value.strip().strip("/")


def _normalize_cfmail_account(raw: Dict[str, Any]) -> Optional[CfmailAccount]:
    if not isinstance(raw, dict):
        return None
    if not raw.get("enabled", True):
        return None
    name = str(raw.get("name") or "").strip()
    worker_domain = _normalize_host(raw.get("worker_domain") or raw.get("WORKER_DOMAIN") or "")
    email_domain = _normalize_host(raw.get("email_domain") or raw.get("EMAIL_DOMAIN") or "")
    admin_password = str(raw.get("admin_password") or raw.get("ADMIN_PASSWORD") or "").strip()
    if not name or not worker_domain or not email_domain or not admin_password:
        return None
    return CfmailAccount(name=name, worker_domain=worker_domain,
                         email_domain=email_domain, admin_password=admin_password)


def _load_cfmail_accounts_from_file(config_path: str, *, silent: bool = False) -> list:
    path = _resolve_input_path(config_path)
    if not path or not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        if not silent:
            print(f"[警告] 读取 cfmail 配置文件失败: {path}，错误: {e}")
        return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        accounts = data.get("accounts")
        if isinstance(accounts, list):
            return accounts
    if not silent:
        print(f"[警告] cfmail 配置文件格式无效: {path}")
    return []


def _build_cfmail_accounts(raw_accounts: list) -> list:
    accounts = []
    seen_names = set()
    for item in raw_accounts:
        account = _normalize_cfmail_account(item)
        if not account:
            continue
        key = account.name.lower()
        if key in seen_names:
            continue
        seen_names.add(key)
        accounts.append(account)

    env_worker_domain = _normalize_host(os.getenv("CFMAIL_WORKER_DOMAIN", ""))
    env_email_domain = _normalize_host(os.getenv("CFMAIL_EMAIL_DOMAIN", ""))
    env_admin_password = str(os.getenv("CFMAIL_ADMIN_PASSWORD", "")).strip()
    env_profile_name = str(os.getenv("CFMAIL_PROFILE_NAME", "default")).strip() or "default"

    if env_worker_domain and env_email_domain and env_admin_password:
        env_account = CfmailAccount(
            name=env_profile_name,
            worker_domain=env_worker_domain,
            email_domain=env_email_domain,
            admin_password=env_admin_password,
        )
        env_key = env_account.name.lower()
        accounts = [acc for acc in accounts if acc.name.lower() != env_key]
        accounts.insert(0, env_account)

    return accounts


# cfmail 全局状态
_cfmail_account_lock = threading.Lock()
_cfmail_account_index = 0
_cfmail_reload_lock = threading.Lock()
_cfmail_failure_lock = threading.Lock()

_CFMAIL_CONFIG_PATH = _resolve_input_path(_CONFIG.get("cfmail_config_path", "zhuce5_cfmail_accounts.json"))
CFMAIL_PROFILE_MODE = str(_CONFIG.get("cfmail_profile", "auto")).strip() or "auto"
CFMAIL_ACCOUNTS: list = _build_cfmail_accounts(
    _load_cfmail_accounts_from_file(_CFMAIL_CONFIG_PATH, silent=True)
)
CFMAIL_HOT_RELOAD_ENABLED = True
CFMAIL_CONFIG_MTIME = (
    os.path.getmtime(_CFMAIL_CONFIG_PATH) if os.path.exists(_CFMAIL_CONFIG_PATH) else None
)
CFMAIL_FAIL_THRESHOLD = 3
CFMAIL_COOLDOWN_SECONDS = 1800
CFMAIL_FAILURE_STATE: Dict[str, Dict[str, Any]] = {}


def _cfmail_skip_remaining_seconds(account_name: str) -> int:
    key = str(account_name or "").strip().lower()
    if not key:
        return 0
    with _cfmail_failure_lock:
        state = CFMAIL_FAILURE_STATE.get(key) or {}
        cooldown_until = float(state.get("cooldown_until") or 0)
    remaining = int(math.ceil(cooldown_until - time.time()))
    return max(0, remaining)


def _record_cfmail_success(account_name: str) -> None:
    key = str(account_name or "").strip().lower()
    if not key:
        return
    with _cfmail_failure_lock:
        state = CFMAIL_FAILURE_STATE.setdefault(key, {"name": account_name})
        state["consecutive_failures"] = 0
        state["cooldown_until"] = 0
        state["last_error"] = ""
        state["last_success_at"] = time.time()


def _record_cfmail_failure(account_name: str, reason: str = "") -> None:
    key = str(account_name or "").strip().lower()
    if not key:
        return
    now = time.time()
    with _cfmail_failure_lock:
        state = CFMAIL_FAILURE_STATE.setdefault(key, {"name": account_name})
        state["consecutive_failures"] = int(state.get("consecutive_failures") or 0) + 1
        state["last_error"] = str(reason or "")[:300]
        state["last_failed_at"] = now
        if state["consecutive_failures"] >= CFMAIL_FAIL_THRESHOLD:
            state["cooldown_until"] = max(
                float(state.get("cooldown_until") or 0),
                now + CFMAIL_COOLDOWN_SECONDS,
            )
            state["consecutive_failures"] = 0
            remaining = int(math.ceil(state["cooldown_until"] - now))
            print(f"[警告] cfmail 配置 {account_name} 连续失败，已跳过 {remaining} 秒")


def _reload_cfmail_accounts_if_needed(force: bool = False) -> bool:
    global CFMAIL_CONFIG_MTIME
    if not CFMAIL_HOT_RELOAD_ENABLED:
        return False
    config_path = _CFMAIL_CONFIG_PATH
    if not config_path:
        return False
    try:
        mtime = os.path.getmtime(config_path)
    except OSError:
        return False
    with _cfmail_reload_lock:
        if not force and CFMAIL_CONFIG_MTIME == mtime:
            return False
        raw_accounts = _load_cfmail_accounts_from_file(config_path)
        new_accounts = _build_cfmail_accounts(raw_accounts)
        if not new_accounts:
            CFMAIL_CONFIG_MTIME = mtime
            return False
        global CFMAIL_ACCOUNTS, _cfmail_account_index
        CFMAIL_ACCOUNTS = new_accounts
        _cfmail_account_index = 0
        CFMAIL_CONFIG_MTIME = mtime
        return True


def _select_cfmail_account(profile_name: str = "auto") -> Optional[CfmailAccount]:
    global _cfmail_account_index
    accounts = CFMAIL_ACCOUNTS
    if not accounts:
        return None

    selected_name = str(profile_name or "auto").strip()
    if selected_name and selected_name.lower() != "auto":
        for account in accounts:
            if account.name.lower() == selected_name.lower():
                return account
        return None

    with _cfmail_account_lock:
        start_index = _cfmail_account_index % len(accounts)
        for offset in range(len(accounts)):
            index = (start_index + offset) % len(accounts)
            account = accounts[index]
            if _cfmail_skip_remaining_seconds(account.name) > 0:
                continue
            _cfmail_account_index = (index + 1) % len(accounts)
            return account
    return None


def _cfmail_headers(*, jwt: str = "", use_json: bool = False) -> Dict[str, str]:
    headers = {"Accept": "application/json"}
    if use_json:
        headers["Content-Type"] = "application/json"
    if jwt:
        headers["Authorization"] = f"Bearer {jwt}"
    return headers


# ================= 高级 Chrome 指纹库（curl_cffi 可用 TLS 内核） =================
# HTTP 层 UA / Client Hints 可展示更新版本（参照 AdsPower 等「智能匹配」行为）；
# TLS 仍使用下方 impersonate，二者不完全一致属行业常见折中。

_CHROME_PROFILES = [
    {"major": 99,  "impersonate": "chrome99",  "build": 5708, "patch_range": (80, 260)},
    {"major": 100, "impersonate": "chrome100", "build": 5724, "patch_range": (40, 220)},
    {"major": 101, "impersonate": "chrome101", "build": 5758, "patch_range": (35, 200)},
    {"major": 104, "impersonate": "chrome104", "build": 5874, "patch_range": (45, 180)},
    {"major": 107, "impersonate": "chrome107", "build": 6015, "patch_range": (40, 165)},
    {"major": 110, "impersonate": "chrome110", "build": 6135, "patch_range": (35, 160)},
    {"major": 116, "impersonate": "chrome116", "build": 6254, "patch_range": (30, 155)},
    {"major": 119, "impersonate": "chrome119", "build": 6345, "patch_range": (25, 148)},
    {"major": 120, "impersonate": "chrome120", "build": 6435, "patch_range": (20, 140)},
    {"major": 123, "impersonate": "chrome123", "build": 6575, "patch_range": (18, 135)},
    {"major": 124, "impersonate": "chrome124", "build": 6635, "patch_range": (15, 130)},
    {"major": 131, "impersonate": "chrome131", "build": 6878, "patch_range": (12, 125)},
    {"major": 133, "impersonate": "chrome133a", "build": 7128, "patch_range": (10, 120)},
    {"major": 136, "impersonate": "chrome136", "build": 7305, "patch_range": (8, 115)},
    {"major": 142, "impersonate": "chrome142", "build": 7540, "patch_range": (5, 110)},
]

_CHROME_ANDROID_PROFILES = [
    {"major": 99,  "impersonate": "chrome99_android",  "build": 5708, "patch_range": (80, 260)},
    {"major": 131, "impersonate": "chrome131_android", "build": 6878, "patch_range": (12, 125)},
]

# Android 设备 + 系统版本（防指纹浏览器常见池）
_ANDROID_DEVICE_ROWS = [
    ("15", "Pixel 9"), ("15", "SM-S928B"), ("14", "Pixel 8"), ("14", "SM-S918B"),
    ("13", "Pixel 7"), ("13", "SM-G998B"), ("12", "Pixel 6"), ("12", "SM-A536B"),
    ("11", "Pixel 5"), ("11", "Redmi Note 11"), ("10", "SM-A515F"), ("10", "Pixel 4a"),
    ("9", "SM-G960F"),
]

# 区域 → 语言/时区（模拟「基于 IP」一致化；可用环境变量 NCS_FINGERPRINT_REGION 锁定）
# tz_offset 采用与常见浏览器一致的分钟制（与旧版脚本字段兼容）
_REGION_PACKS = [
    ("us", "en-US,en;q=0.9", "en-US", "en-US,en", "America/New_York", 300, 14),
    ("us", "en-US,en;q=0.9", "en-US", "en-US,en", "America/Chicago", 360, 14),
    ("us", "en-US,en;q=0.9", "en-US", "en-US,en", "America/Los_Angeles", 480, 12),
    ("us", "en-US,en;q=0.9,es-US;q=0.8", "en-US", "en-US,en;q=0.9,es-US;q=0.8", "America/Denver", 420, 7),
    ("uk", "en-GB,en;q=0.9", "en-GB", "en-GB,en", "Europe/London", 0, 10),
    ("eu", "en-GB,en;q=0.9,de;q=0.7", "en-GB", "en-GB,en;q=0.9,de;q=0.7", "Europe/Paris", -60, 7),
    ("eu", "de-DE,de;q=0.9,en;q=0.8", "de-DE", "de-DE,de,en", "Europe/Berlin", -60, 6),
    ("asia", "en-US,en;q=0.9,ja;q=0.8", "en-US", "en-US,en;q=0.9,ja;q=0.8", "Asia/Tokyo", -540, 6),
    ("asia", "en-GB,en;q=0.9,zh-CN;q=0.8", "en-GB", "en-GB,en;q=0.9,zh-CN;q=0.8", "Asia/Singapore", -480, 5),
]

# 桌面：CPU / 内存 / 常见分辨率（与 AdsPower 等设备档一致）
_DESKTOP_HW_PROFILES = [
    {"cores": 12, "ram": 8, "screens": [("1920x1080", 1), ("2560x1440", 1)], "w": 22},
    {"cores": 8, "ram": 8, "screens": [("1920x1080", 1), ("1536x864", 1), ("1366x768", 1)], "w": 24},
    {"cores": 16, "ram": 16, "screens": [("2560x1440", 1), ("3840x2160", 1)], "w": 8},
    {"cores": 6, "ram": 8, "screens": [("1920x1080", 1), ("1600x900", 1)], "w": 12},
    {"cores": 4, "ram": 4, "screens": [("1366x768", 1), ("1536x864", 1)], "w": 10},
    {"cores": 8, "ram": 16, "screens": [("2560x1440", 1), ("1920x1080", 1)], "w": 8},
    {"cores": 20, "ram": 32, "screens": [("3840x2160", 1), ("3440x1440", 1)], "w": 4},
]

# WebGL Vendor + Renderer 成对出现（参照指纹浏览器「自定义元数据」）
_WEBGL_PAIRS = [
    ("Google Inc. (Intel)", "ANGLE (Intel, Intel(R) UHD Graphics (0x00009BA4) Direct3D11 vs_5_0 ps_5_0, D3D11-27.20.100.8280)"),
    ("Google Inc. (Intel)", "ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0)"),
    ("Google Inc. (Intel)", "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0)"),
    ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce RTX 2080 Direct3D11 vs_5_0 ps_5_0)"),
    ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Laptop GPU Direct3D11 vs_5_0 ps_5_0)"),
    ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce GTX 1650 Direct3D11 vs_5_0 ps_5_0)"),
    ("Google Inc. (AMD)", "ANGLE (AMD, AMD Radeon RX 6600 Direct3D11 vs_5_0 ps_5_0)"),
    ("Google Inc. (Microsoft)", "ANGLE (Microsoft, Microsoft Basic Render Driver Direct3D11 vs_5_0 ps_5_0)"),
]


def _pick_locale_pack(region_hint: Optional[str] = None):
    cands = [p for p in _REGION_PACKS if not region_hint or p[0] == region_hint]
    if not cands:
        cands = list(_REGION_PACKS)
    return random.choices(cands, weights=[p[-1] for p in cands])[0]


def _resolve_fingerprint_region_hint() -> Optional[str]:
    v = os.environ.get("NCS_FINGERPRINT_REGION", "").strip().lower()
    if not v or v in ("auto", "any", "0", "off", "none"):
        return None
    return v


def _maybe_lift_display_chrome_version(impersonate: str, major: int, build: int, patch: int):
    """较高概率在 HTTP 层展示 143–145（TLS 仍为 chrome131+ 内核）。"""
    if impersonate not in {"chrome131", "chrome133a", "chrome136", "chrome142"}:
        return major, build, patch
    if random.random() > 0.38:
        return major, build, patch
    dm = random.choice([143, 144, 145])
    base = {143: 7318, 144: 7488, 145: 7632}.get(dm, 7632)
    nb = base + random.randint(-24, 42)
    np = random.randint(48, 198)
    return dm, nb, np


def _build_windows_chrome_ua(full_ver: str) -> str:
    roll = random.random()
    if roll < 0.07:
        oss = "Windows NT 10.0; WOW64"
    else:
        oss = "Windows NT 10.0; Win64; x64"
    return (
        f"Mozilla/5.0 ({oss}) AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{full_ver} Safari/537.36"
    )


def _build_android_chrome_ua(full_ver: str) -> str:
    a_ver, model = random.choice(_ANDROID_DEVICE_ROWS)
    return (
        f"Mozilla/5.0 (Linux; Android {a_ver}; {model}) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{full_ver} Mobile Safari/537.36"
    )


def _random_chrome_version(android: bool = False):
    """返回 (impersonate, display_major, full_ver, ua, sec_ch_ua) — display_major 与 UA/sec-ch-ua 一致"""
    pool = _CHROME_ANDROID_PROFILES if android else _CHROME_PROFILES
    profile = random.choice(pool)
    major = profile["major"]
    build = profile["build"]
    patch = random.randint(*profile["patch_range"])
    if android:
        disp_m, disp_b, disp_p = major, build, patch
    else:
        disp_m, disp_b, disp_p = _maybe_lift_display_chrome_version(
            profile["impersonate"], major, build, patch
        )
    full_ver = f"{disp_m}.0.{disp_b}.{disp_p}"
    ua = _build_android_chrome_ua(full_ver) if android else _build_windows_chrome_ua(full_ver)
    # sec-ch-ua 由调用方用 _build_sec_ch_ua(display_major) 生成，避免前向引用
    return profile["impersonate"], disp_m, full_ver, ua, ""


def _pick_desktop_hw_bundle():
    rows = _DESKTOP_HW_PROFILES
    return random.choices(rows, weights=[r["w"] for r in rows])[0]


def _noise_hex8() -> str:
    return secrets.token_hex(4).upper()


# ================= 高级浏览器指纹生成器（与防指纹浏览器策略对齐） =================
class AdvancedFingerprint:
    """语言/时区/硬件/WebGL/噪音字段单会话内保持一致。"""

    def __init__(
        self,
        chrome_full: str,
        chrome_major: int,
        impersonate: str,
        *,
        android: bool = False,
        region_hint: Optional[str] = None,
    ):
        self.impersonate = impersonate
        self.chrome_major = chrome_major
        self.chrome_full = chrome_full
        self.is_android = android

        pack = _pick_locale_pack(region_hint)
        self.locale_region = pack[0]
        self.accept_language = pack[1]
        self.navigator_language = pack[2]
        self.navigator_languages = pack[3]
        self.timezone = pack[4]
        self.timezone_offset = pack[5]

        vnd, ren = random.choice(_WEBGL_PAIRS)
        self._webgl_vendor = vnd
        self._webgl_renderer = ren
        self._canvas_noise = random.uniform(0.08, 2.85)
        self.audiocontext_noise_id = _noise_hex8()
        self.client_rects_noise_id = _noise_hex8()
        self.speech_voices_seed = secrets.token_hex(6)
        self.device_label = f"DESKTOP-{secrets.token_hex(4).upper()}"
        self.webgpu_mode = "based_on_webgl"

        if android:
            self.sec_ch_ua_mobile = "?1"
            self.sec_ch_ua_platform = '"Android"'
            self.sec_ch_ua_platform_version = f'"{random.randint(11, 15)}.0.0"'
            self.sec_ch_ua_arch = '"arm"'
            self.sec_ch_ua_bitness = '"64"'
            res = random.choice(["390x844", "414x896", "360x780", "412x915", "393x852", "430x932"])
            self.screen_resolution = res
            self.device_pixel_ratio = random.choice([2.0, 2.625, 2.75, 3.0, 3.5])
            self.screen_width = int(res.split("x")[0])
            self.screen_height = int(res.split("x")[1])
            self.screen_color_depth = random.choice([24, 24, 30])
            self.hardware_concurrency = random.choice([6, 8, 8, 12])
            self.device_memory = random.choice([4, 6, 8, 8])
            self.touch_support = True
            self.max_touch_points = random.randint(5, 10)
        else:
            self.sec_ch_ua_mobile = "?0"
            self.sec_ch_ua_platform = random.choice(['"Windows"', '"Windows NT 10.0"'])
            if random.random() < 0.44:
                self.sec_ch_ua_platform_version = '"15.0.0"'
            else:
                self.sec_ch_ua_platform_version = f'"{random.randint(10, 15)}.0.0"'
            self.sec_ch_ua_arch = random.choice(['"x86"', '"x64"'])
            self.sec_ch_ua_bitness = '"64"'
            bundle = _pick_desktop_hw_bundle()
            self.hardware_concurrency = bundle["cores"]
            self.device_memory = bundle["ram"]
            res, dppx = random.choice(bundle["screens"])
            self.screen_resolution = res
            self.device_pixel_ratio = dppx
            self.screen_width = int(res.split("x")[0])
            self.screen_height = int(res.split("x")[1])
            self.screen_color_depth = random.choice([24, 24, 30, 32])
            self.touch_support = random.randint(0, 10) < 2
            self.max_touch_points = self.touch_support and random.randint(1, 10) or 0

        self.dnt = random.choices(["1", "0", ""], weights=[35, 25, 40])[0]
        self.webdriver = ""
        self.navigator_webdriver = "undefined"
        if not android:
            self.sec_ch_ua_full_version = f'"{chrome_full}"'
            self.sec_ch_ua_model = ""
        else:
            self.sec_ch_ua_full_version = f'"{chrome_full}"'
            self.sec_ch_ua_model = '""'

        self.connection_type = random.choices(
            ["wifi", "wired", "unknown"], weights=[45, 35, 20]
        )[0]
        self.downlink = round(random.uniform(2.5, 45.0), 1)
        self.rtt = random.randint(8, 180)
        self.save_data = random.random() < 0.04

        self.plugins = random.choice([
            "internal-pdf-viewer: Portable Document Format",
            "internal-pdf-viewer: Chrome PDF Plugin",
            "internal-pdf-viewer: Chromium PDF Plugin",
            "internal-nacl-plugin: Native Client",
            "mhjfbmdgcfjbbpaeojofohoefgiehjai: 1.0.0.150",
        ])

        self.permission_camera = random.choice(["prompt", "denied", "granted"])
        self.permission_microphone = random.choice(["prompt", "denied", "granted"])
        self.permission_geolocation = "prompt"
        self.permission_notification = random.choice(["prompt", "denied", "granted"])
        self.pdf_viewer_enabled = random.choice(["true", "false"])
        self.vendor_sub = "20030107"
        self.product_sub = "20030107"
        self.ink = "{}"

        self.nav_properties = [
            "vendorSub", "productSub", "vendor", "maxTouchPoints",
            "scheduling", "userActivation", "doNotTrack", "geolocation",
            "connection", "plugins", "mimeTypes", "pdfViewerEnabled",
            "webkitTemporaryStorage", "webkitPersistentStorage",
            "hardwareConcurrency", "cookieEnabled", "credentials",
            "mediaDevices", "permissions", "locks", "ink",
            "bluetooth", "clipboard", "keyboardLock",
        ]
        self.nav_property = random.choice(self.nav_properties)
        self.nav_value = f"{self.nav_property}-undefined"
        self.doc_prop = random.choice([
            "location", "implementation", "URL", "documentURI", "compatMode",
            "visibilityState", "readyState", "charset", "referrer",
        ])
        self.win_prop = random.choice([
            "Object", "Function", "Array", "Number", "parseFloat",
            "undefined", "parseInt", "Boolean", "Symbol",
        ])


def _build_random_browser_fingerprint(
    chrome_full: str,
    android: bool = False,
    *,
    chrome_major: Optional[int] = None,
    impersonate: Optional[str] = None,
    region_hint: Optional[str] = None,
) -> AdvancedFingerprint:
    """必须与当前 Session 的 impersonate / chrome_major 一致，避免 UA 与指纹分裂。"""
    if chrome_major is None or not impersonate:
        prof = random.choice(_CHROME_ANDROID_PROFILES if android else _CHROME_PROFILES)
        chrome_major = prof["major"]
        impersonate = prof["impersonate"]
    return AdvancedFingerprint(
        chrome_full,
        chrome_major,
        impersonate,
        android=android,
        region_hint=region_hint,
    )


def _human_delay(low: float = 0.5, high: float = 2.0, jitter: bool = True):
    """拟人化随机延迟，加入微小抖动"""
    base = random.uniform(low, high)
    if jitter:
        base += random.uniform(-0.15, 0.15)
    base = max(0.1, base)
    time.sleep(base)


def _random_delay(low=0.3, high=1.0):
    _human_delay(low, high)


def _make_trace_headers():
    """增强版 Trace/Datadog 头生成（高度随机化）"""
    trace_id = random.randint(10**17, 10**18 - 1)
    parent_id = random.randint(10**17, 10**18 - 1)
    tp = f"00-{uuid.uuid4().hex}-{format(parent_id, '016x')}-01"
    tracestate_parts = [
        f"dd=s:{(1 if random.random() > 0.05 else 2)}",
        f"o:{'rum' if random.random() > 0.1 else 'launcher'}",
        f"up:{'1' if random.random() > 0.1 else '0'}",
    ]
    tracestate = ";".join(tracestate_parts[:random.randint(1, 3)])
    return {
        "traceparent": tp,
        "tracestate": tracestate,
        "x-datadog-origin": random.choice(["rum", "appsec", "ci-visibility"]),
        "x-datadog-sampling-priority": random.choice(["0", "1", "2"]),
        "x-datadog-trace-id": str(trace_id),
        "x-datadog-parent-id": str(parent_id),
        "cf-ray": f"{random.randint(10**11, 10**12):x}-{random.choice(['SEA', 'LAX', 'SFO', 'NYC', 'DFW', 'ORD'])}",
        "cf-cache-status": random.choice(["DYNAMIC", "BYPASS", "HIT", "MISS"]),
        "cf-request-id": uuid.uuid4().hex,
    }


def _generate_pkce():
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


# ================= Sentinel Token（增强版） =================

class SentinelTokenGenerator:
    MAX_ATTEMPTS = 500000
    ERROR_PREFIX = "wQ8Lk5FbGpA2NcR9dShT6gYjU7VxZ4D"

    def __init__(self, device_id=None, user_agent=None, fingerprint: Optional[AdvancedFingerprint] = None):
        self.device_id = device_id or str(uuid.uuid4())
        self.user_agent = user_agent or (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
        self.requirements_seed = str(random.random())
        self.sid = str(uuid.uuid4())
        self.fingerprint = fingerprint

    @staticmethod
    def _fnv1a_32(text: str):
        h = 2166136261
        for ch in text:
            h ^= ord(ch)
            h = (h * 16777619) & 0xFFFFFFFF
        h ^= (h >> 16)
        h = (h * 2246822507) & 0xFFFFFFFF
        h ^= (h >> 13)
        h = (h * 3266489909) & 0xFFFFFFFF
        h ^= (h >> 16)
        h &= 0xFFFFFFFF
        return format(h, "08x")

    def _get_config(self):
        now_str = time.strftime(
            "%a %b %d %Y %H:%M:%S GMT+0000 (Coordinated Universal Time)",
            time.gmtime(),
        )
        perf_now = random.uniform(1000, 50000)
        time_origin = time.time() * 1000 - perf_now

        fp = self.fingerprint
        if fp:
            screen_res = fp.screen_resolution
            nav_lang = fp.navigator_language
            nav_langs = fp.navigator_languages
            nav_prop = fp.nav_property
            nav_val = fp.nav_value
            doc_prop = fp.doc_prop
            win_prop = fp.win_prop
            hw_conc = fp.hardware_concurrency
        else:
            screen_res = "1920x1080"
            nav_lang = "en-US"
            nav_langs = "en-US,en"
            nav_prop = random.choice([
                "vendorSub", "productSub", "vendor", "maxTouchPoints",
                "scheduling", "userActivation", "doNotTrack", "geolocation",
            ])
            nav_val = f"{nav_prop}-undefined"
            doc_prop = random.choice(["location", "implementation", "URL", "documentURI"])
            win_prop = random.choice(["Object", "Function", "Array", "Number", "parseFloat"])
            hw_conc = random.choice([4, 8, 12, 16])

        return [
            screen_res,
            now_str,
            4294705152,
            random.random(),
            self.user_agent,
            "https://sentinel.openai.com/sentinel/20260124ceb8/sdk.js",
            None,
            None,
            nav_lang,
            nav_langs,
            random.random(),
            nav_val,
            doc_prop,
            win_prop,
            perf_now,
            self.sid,
            "",
            hw_conc,
            time_origin,
        ]

    @staticmethod
    def _base64_encode(data):
        raw = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return base64.b64encode(raw).decode("ascii")

    def _run_check(self, start_time, seed, difficulty, config, nonce):
        config[3] = nonce
        config[9] = round((time.time() - start_time) * 1000)
        data = self._base64_encode(config)
        hash_hex = self._fnv1a_32(seed + data)
        diff_len = len(difficulty)
        if hash_hex[:diff_len] <= difficulty:
            return data + "~S"
        return None

    def generate_token(self, seed=None, difficulty=None):
        seed = seed if seed is not None else self.requirements_seed
        difficulty = str(difficulty or "0")
        start_time = time.time()
        config = self._get_config()
        for i in range(self.MAX_ATTEMPTS):
            result = self._run_check(start_time, seed, difficulty, config, i)
            if result:
                return "gAAAAAB" + result
        return "gAAAAAB" + self.ERROR_PREFIX + self._base64_encode(str(None))

    def generate_requirements_token(self):
        config = self._get_config()
        config[3] = 0
        return "gAAAAAB" + self._base64_encode(config) + "~S"


def fetch_sentinel_challenge(session, device_id, flow="authorize_continue", user_agent=None,
                             sec_ch_ua=None, impersonate=None, fingerprint: Optional[AdvancedFingerprint] = None):
    generator = SentinelTokenGenerator(device_id=device_id, user_agent=user_agent, fingerprint=fingerprint)
    req_body = {"p": generator.generate_requirements_token(), "id": device_id, "flow": flow}
    if fingerprint and not sec_ch_ua:
        major = fingerprint.chrome_major
        sec_ch_ua = _build_sec_ch_ua(major, android=(fingerprint.sec_ch_ua_mobile == "?1"))
    headers = {
        "Content-Type": "text/plain;charset=UTF-8",
        "Referer": "https://sentinel.openai.com/backend-api/sentinel/frame.html",
        "Origin": "https://sentinel.openai.com",
        "User-Agent": user_agent or "Mozilla/5.0",
        "Accept-Language": fingerprint.accept_language if fingerprint else "en-US,en;q=0.9",
        "sec-ch-ua": sec_ch_ua or '"Not:A-Brand";v="99", "Google Chrome";v="120", "Chromium";v="120"',
        "sec-ch-ua-mobile": fingerprint.sec_ch_ua_mobile if fingerprint else "?0",
        "sec-ch-ua-platform": fingerprint.sec_ch_ua_platform if fingerprint else '"Windows"',
    }
    kwargs = {"data": json.dumps(req_body), "headers": headers, "timeout": 25}
    if impersonate:
        kwargs["impersonate"] = impersonate
    try:
        resp = session.post("https://sentinel.openai.com/backend-api/sentinel/req", **kwargs)
    except Exception:
        return None
    if resp.status_code != 200:
        return None
    try:
        return resp.json()
    except Exception:
        return None


def _build_sec_ch_ua(major: int, android: bool = False) -> str:
    """根据 Chrome 主版本动态生成 sec-ch-ua（与 Chromium 品牌字段常见变体一致）。"""
    not_v = random.choice(["99", "8", "24", "27"])
    brands = [
        ("Not_A Brand", not_v),
        ("Google Chrome", str(major)),
        ("Chromium", str(major)),
    ]
    if android and random.random() < 0.48:
        brands = [brands[0], brands[2], brands[1]]
    elif random.random() < 0.28:
        random.shuffle(brands)
    parts = [f'"{b}";v="{v}"' for b, v in brands]
    return ", ".join(parts)


def build_sentinel_token(session, device_id, flow="authorize_continue", user_agent=None,
                         sec_ch_ua=None, impersonate=None, fingerprint: Optional[AdvancedFingerprint] = None):
    generator = SentinelTokenGenerator(device_id=device_id, user_agent=user_agent, fingerprint=fingerprint)
    req_body = {"p": generator.generate_requirements_token(), "id": device_id, "flow": flow}
    if fingerprint and not sec_ch_ua:
        major = fingerprint.chrome_major
        sec_ch_ua = _build_sec_ch_ua(major, android=(fingerprint.sec_ch_ua_mobile == "?1"))
    headers = {
        "Content-Type": "text/plain;charset=UTF-8",
        "Referer": "https://sentinel.openai.com/backend-api/sentinel/frame.html",
        "Origin": "https://sentinel.openai.com",
        "User-Agent": user_agent or "Mozilla/5.0",
        "Accept-Language": fingerprint.accept_language if fingerprint else "en-US,en;q=0.9",
        "sec-ch-ua": sec_ch_ua or '"Not:A-Brand";v="99", "Google Chrome";v="120", "Chromium";v="120"',
        "sec-ch-ua-mobile": fingerprint.sec_ch_ua_mobile if fingerprint else "?0",
        "sec-ch-ua-platform": fingerprint.sec_ch_ua_platform if fingerprint else '"Windows"',
    }
    kwargs = {"data": json.dumps(req_body), "headers": headers, "timeout": 25}
    if impersonate:
        kwargs["impersonate"] = impersonate
    try:
        resp = session.post("https://sentinel.openai.com/backend-api/sentinel/req", **kwargs)
        if resp.status_code == 200:
            data = resp.json()
            c_value = data.get("token", "")
            pow_data = data.get("proofofwork") or {}
            if pow_data.get("required") and pow_data.get("seed"):
                p_value = generator.generate_token(
                    seed=pow_data.get("seed"),
                    difficulty=pow_data.get("difficulty", "0"),
                )
            else:
                p_value = generator.generate_requirements_token()
            return json.dumps(
                {"p": p_value, "t": "", "c": c_value, "id": device_id, "flow": flow},
                separators=(",", ":"),
            )
    except Exception:
        pass
    return ""


def _extract_code_from_url(url: str):
    if not url or "code=" not in url:
        return None
    try:
        return parse_qs(urlparse(url).query).get("code", [None])[0]
    except Exception:
        return None


def _decode_jwt_payload(token: str):
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return {}
        payload = parts[1]
        padding = 4 - len(payload) % 4
        if padding != 4:
            payload += "=" * padding
        decoded = base64.urlsafe_b64decode(payload)
        return json.loads(decoded)
    except Exception:
        return {}


def _save_codex_tokens(email: str, tokens: dict):
    access_token = tokens.get("access_token", "")
    refresh_token = tokens.get("refresh_token", "")
    id_token = tokens.get("id_token", "")

    if access_token:
        with _file_lock:
            _ensure_parent_dir(AK_FILE)
            with open(AK_FILE, "a", encoding="utf-8") as f:
                f.write(f"{access_token}\n")

    if refresh_token:
        with _file_lock:
            _ensure_parent_dir(RK_FILE)
            with open(RK_FILE, "a", encoding="utf-8") as f:
                f.write(f"{refresh_token}\n")

    if not access_token:
        return

    payload = _decode_jwt_payload(access_token)
    auth_info = payload.get("https://api.openai.com/auth", {})
    account_id = auth_info.get("chatgpt_account_id", "")
    exp_timestamp = payload.get("exp")
    expired_str = ""
    if isinstance(exp_timestamp, int) and exp_timestamp > 0:
        from datetime import datetime, timezone, timedelta
        exp_dt = datetime.fromtimestamp(exp_timestamp, tz=timezone(timedelta(hours=8)))
        expired_str = exp_dt.strftime("%Y-%m-%dT%H:%M:%S+08:00")

    from datetime import datetime, timezone, timedelta
    now = datetime.now(tz=timezone(timedelta(hours=8)))
    token_data = {
        "type": "codex", "email": email, "expired": expired_str,
        "id_token": id_token, "account_id": account_id,
        "access_token": access_token,
        "last_refresh": now.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "refresh_token": refresh_token,
    }

    token_dir = TOKEN_JSON_DIR
    os.makedirs(token_dir, exist_ok=True)
    token_path = os.path.join(token_dir, f"{email}.json")
    with _file_lock:
        with open(token_path, "w", encoding="utf-8") as f:
            json.dump(token_data, f, ensure_ascii=False)


def _upload_token_json(filepath):
    mp = None
    try:
        from curl_cffi import CurlMime
        filename = os.path.basename(filepath)
        mp = CurlMime()
        mp.addpart(name="file", content_type="application/json",
                   filename=filename, local_path=filepath)
        session = curl_requests.Session()
        if DEFAULT_PROXY:
            session.proxies = {"http": DEFAULT_PROXY, "https": DEFAULT_PROXY}
        resp = session.post(UPLOAD_API_URL, multipart=mp,
                            headers={"Authorization": f"Bearer {UPLOAD_API_TOKEN}"},
                            verify=False, timeout=30)
        if resp.status_code == 200:
            print(f"  [CPA] ✅ {filename} 已上传到 CPA 管理平台")
            return True
        else:
            print(f"  [CPA] ❌ {filename} 上传失败: {resp.status_code} - {resp.text[:200]}")
            return False
    except Exception as e:
        print(f"  [CPA] ❌ {os.path.basename(filepath)} 上传异常: {e}")
        return False
    finally:
        if mp:
            mp.close()


def _upload_all_tokens_to_cpa():
    if not UPLOAD_API_URL:
        print("\n[CPA] ⚠️ 未配置 upload_api_url，跳过 CPA 上传")
        return
    token_dir = TOKEN_JSON_DIR
    if not os.path.isdir(token_dir):
        return
    json_files = [f for f in os.listdir(token_dir) if f.endswith(".json")]
    if not json_files:
        return
    print(f"\n{'='*60}\n  [CPA] 开始上传 {len(json_files)} 个账号到 CPA 管理平台\n{'='*60}")
    uploaded = 0
    failed = 0
    for filename in json_files:
        filepath = os.path.join(token_dir, filename)
        if _upload_token_json(filepath):
            try:
                os.remove(filepath)
            except Exception:
                pass
            uploaded += 1
        else:
            failed += 1
    print(f"\n  [CPA] 上传完成: 成功 {uploaded} 个, 失败 {failed} 个\n{'='*60}")


# ================= CPA Codex 清理引擎 =================

from datetime import datetime as _cpa_datetime
from urllib.parse import urlparse as _cpa_urlparse, urlunparse as _cpa_urlunparse

_CPA_STATUS_KEYWORDS = {"token_invalidated", "token_revoked", "usage_limit_reached"}
_CPA_MESSAGE_KEYWORDS = [
    "额度获取失败：401", '"status":401', '"status": 401',
    "your authentication token has been invalidated.",
    "encountered invalidated oauth token for user",
    "token_invalidated", "token_revoked", "usage_limit_reached",
]
_CPA_PROBE_TARGET_URL = "https://chatgpt.com/backend-api/codex/responses/compact"
_CPA_PROBE_MODEL = "gpt-5.1-codex"


def _cpa_normalize_api_root(raw_url):
    value = (raw_url or "").strip()
    if not value:
        return ""
    parsed = _cpa_urlparse(value)
    path = parsed.path or ""
    if path.endswith("/management.html"):
        path = path[:-len("/management.html")] + "/v0/management"
    for suffix in ("/api-call", "/auth-files"):
        if path.endswith(suffix):
            path = path[:-len(suffix)]
    normalized = _cpa_urlunparse((parsed.scheme, parsed.netloc, path.rstrip("/"), "", "", ""))
    return normalized.rstrip("/")


class _CpaCleanupConfig:
    def __init__(self, management_url, management_token, management_timeout=15,
                 active_probe=True, probe_timeout=8, probe_workers=12,
                 delete_workers=8, max_active_probes=120):
        self.management_url = management_url
        self.management_token = management_token
        self.management_timeout = management_timeout
        self.active_probe = active_probe
        self.probe_timeout = probe_timeout
        self.probe_workers = probe_workers
        self.delete_workers = delete_workers
        self.max_active_probes = max_active_probes

    @classmethod
    def from_mapping(cls, data):
        def to_int(name, default, minimum):
            try:
                parsed = int(data.get(name, default))
            except Exception:
                parsed = default
            return max(minimum, parsed)

        def to_bool(name, default):
            raw = data.get(name, default)
            if isinstance(raw, bool):
                return raw
            text = str(raw).strip().lower()
            if text in {"1", "true", "yes", "on"}:
                return True
            if text in {"0", "false", "no", "off"}:
                return False
            return default

        return cls(
            management_url=_cpa_normalize_api_root(str(data.get("management_url", "") or "")),
            management_token=str(data.get("management_token", "") or "").strip(),
            management_timeout=to_int("management_timeout", 15, 1),
            active_probe=to_bool("active_probe", True),
            probe_timeout=to_int("probe_timeout", 8, 1),
            probe_workers=to_int("probe_workers", 12, 1),
            delete_workers=to_int("delete_workers", 8, 1),
            max_active_probes=to_int("max_active_probes", 120, 0),
        )

    def validate(self):
        if not self.management_url:
            return False, "management_url 不能为空"
        if not self.management_token:
            return False, "management_token 不能为空"
        if not self.management_url.startswith(("http://", "https://")):
            return False, "management_url 必须以 http:// 或 https:// 开头"
        return True, ""


class _CpaManagementGateway:
    def __init__(self, config):
        self.config = config

    @property
    def _headers(self):
        return {"Authorization": f"Bearer {self.config.management_token}"}

    @property
    def auth_files_endpoint(self):
        return self.config.management_url.rstrip("/") + "/auth-files"

    @property
    def api_call_endpoint(self):
        return self.config.management_url.rstrip("/") + "/api-call"

    def list_auth_files(self):
        resp = curl_requests.get(self.auth_files_endpoint, headers=self._headers,
                                 timeout=self.config.management_timeout)
        if resp.status_code == 404:
            raise RuntimeError(f"auth-files 接口不存在: {self.auth_files_endpoint}")
        resp.raise_for_status()
        payload = resp.json()
        files = payload.get("files", []) if isinstance(payload, dict) else []
        return files if isinstance(files, list) else []

    def delete_auth_file(self, name):
        resp = curl_requests.delete(
            self.auth_files_endpoint, params={"name": name},
            headers=self._headers, timeout=self.config.management_timeout,
        )
        if 200 <= resp.status_code < 300:
            return True, ""
        detail = ""
        try:
            detail = json.dumps(resp.json(), ensure_ascii=False)
        except Exception:
            detail = resp.text
        return False, f"HTTP {resp.status_code}: {detail}"

    def probe_auth_index(self, auth_index):
        payload = {
            "auth_index": auth_index, "method": "POST",
            "url": _CPA_PROBE_TARGET_URL,
            "header": {
                "Authorization": "Bearer $TOKEN$",
                "Content-Type": "application/json",
                "User-Agent": "codex_cli_rs/0.101.0",
            },
            "data": json.dumps(
                {"model": _CPA_PROBE_MODEL, "input": [{"role": "user", "content": "ping"}]},
                ensure_ascii=False,
            ),
        }
        resp = curl_requests.post(self.api_call_endpoint, headers=self._headers,
                                  json=payload, timeout=self.config.probe_timeout)
        resp.raise_for_status()
        body = resp.json()
        if not isinstance(body, dict):
            return 0, ""
        return int(body.get("status_code", 0) or 0), str(body.get("body", "") or "")


def _cpa_safe_status_message(file_obj):
    return str(file_obj.get("status_message", "") or "")


def _cpa_reason_from_status(file_obj):
    status_message = _cpa_safe_status_message(file_obj)
    if not status_message:
        return ""
    lower_msg = status_message.lower()
    for keyword in _CPA_MESSAGE_KEYWORDS:
        if keyword in lower_msg:
            return keyword
    try:
        parsed = json.loads(status_message)
    except Exception:
        parsed = None
    if isinstance(parsed, dict):
        if int(parsed.get("status", 0) or 0) == 401:
            return "status_401"
        err = parsed.get("error", {})
        if isinstance(err, dict):
            code = str(err.get("code", "") or "")
            if code in _CPA_STATUS_KEYWORDS:
                return code
    return ""


def _cpa_looks_401(file_obj):
    try:
        if int(file_obj.get("status", 0) or 0) == 401:
            return True
    except Exception:
        pass
    text = _cpa_safe_status_message(file_obj).lower()
    return "401" in text or "unauthorized" in text


class _CpaCleanupOrchestrator:
    def __init__(self, config, log=None):
        self.config = config
        self.gateway = _CpaManagementGateway(config)
        self.log = log or (lambda msg: None)

    def _log(self, message):
        self.log(message)

    def _probe_one(self, file_obj):
        name = str(file_obj.get("name", "") or "")
        auth_index = str(file_obj.get("auth_index", "") or "").strip()
        if not auth_index:
            return name, ""
        try:
            status_code, body = self.gateway.probe_auth_index(auth_index)
        except Exception as exc:
            return name, f"probe_error:{exc}"
        body_lower = body.lower()
        if status_code == 401:
            return name, "probe_status_401"
        if "401" in body_lower or "unauthorized" in body_lower:
            return name, "probe_body_401"
        for keyword in _CPA_MESSAGE_KEYWORDS:
            if keyword in body_lower:
                return name, f"probe_{keyword}"
        return name, ""

    def _delete_batch(self, hits):
        deleted = 0
        failures = []
        total = len(hits)

        def task(item):
            ok, err = self.gateway.delete_auth_file(item["name"])
            return item["name"], ok, err

        with ThreadPoolExecutor(max_workers=self.config.delete_workers) as pool:
            future_map = {pool.submit(task, item): item for item in hits}
            done = 0
            for future in as_completed(future_map):
                done += 1
                name, ok, err = future.result()
                if ok:
                    deleted += 1
                    self._log(f"[CPA清理] 删除成功: {name} ({done}/{total})")
                else:
                    failures.append({"name": name, "error": err})
                    self._log(f"[CPA清理] 删除失败: {name} -> {err}")
        return deleted, failures

    def _cleanup_401_only(self, exclude_names):
        try:
            files = self.gateway.list_auth_files()
        except Exception as exc:
            self._log(f"[CPA清理] 401补删列表读取失败: {exc}")
            return 0, [{"name": "<list>", "error": str(exc)}]
        targets = []
        for file_obj in files:
            name = str(file_obj.get("name", "") or "")
            if not name or name in exclude_names:
                continue
            if _cpa_looks_401(file_obj):
                targets.append({"name": name, "keyword": "status_401",
                                "status_message": _cpa_safe_status_message(file_obj)})
        if not targets:
            return 0, []
        deleted, failures = self._delete_batch(targets)
        return deleted, failures

    def run(self):
        self._log("[CPA清理] 开始清理")
        files = self.gateway.list_auth_files()
        self._log(f"[CPA清理] 拉取 auth-files 成功，总数: {len(files)}")

        fixed_hits = []
        probe_candidates = []

        for file_obj in files:
            reason = _cpa_reason_from_status(file_obj)
            name = str(file_obj.get("name", "") or "")
            if not name:
                continue
            if reason:
                fixed_hits.append({"name": name, "keyword": reason,
                                   "status_message": _cpa_safe_status_message(file_obj)})
                continue
            provider = str(file_obj.get("provider", "") or "").strip().lower()
            auth_index = str(file_obj.get("auth_index", "") or "").strip()
            if self.config.active_probe and provider == "codex" and auth_index:
                probe_candidates.append(file_obj)

        if (self.config.active_probe and self.config.max_active_probes > 0
                and len(probe_candidates) > self.config.max_active_probes):
            probe_candidates = probe_candidates[:self.config.max_active_probes]

        probed_hits = []
        if self.config.active_probe and self.config.max_active_probes != 0 and probe_candidates:
            self._log(f"[CPA清理] 开始主动探测，候选 {len(probe_candidates)} 个")
            with ThreadPoolExecutor(max_workers=self.config.probe_workers) as pool:
                future_map = {pool.submit(self._probe_one, item): item for item in probe_candidates}
                done = 0
                total = len(probe_candidates)
                for future in as_completed(future_map):
                    done += 1
                    name, reason = future.result()
                    if reason and not reason.startswith("probe_error"):
                        status_message = _cpa_safe_status_message(future_map[future])
                        probed_hits.append({"name": name, "keyword": reason,
                                            "status_message": status_message})

        merged_by_name = {}
        for item in fixed_hits + probed_hits:
            if item["name"] not in merged_by_name:
                merged_by_name[item["name"]] = item

        matched = list(merged_by_name.values())
        deleted_main = 0
        failures = []
        if matched:
            deleted_main, failures = self._delete_batch(matched)

        deleted_401, failures_401 = self._cleanup_401_only(set(merged_by_name.keys()))
        failures.extend(failures_401)

        result = {
            "scanned_total": len(files), "matched_total": len(matched),
            "deleted_main": deleted_main, "deleted_401": deleted_401,
            "deleted_total": deleted_main + deleted_401, "failures": failures,
        }
        self._log(f"[CPA清理] 完成: scanned={result['scanned_total']}, "
                  f"deleted_total={result['deleted_total']}")
        return result


def _cpa_execute_cleanup(payload, log=None):
    config = _CpaCleanupConfig.from_mapping(payload)
    ok, msg = config.validate()
    if not ok:
        raise ValueError(msg)
    orchestrator = _CpaCleanupOrchestrator(config=config, log=log)
    return orchestrator.run()


def _run_cpa_cleanup_before_register():
    print(f"\n{'='*60}\n  [CPA清理] 注册前清理 CPA 无效号...\n{'='*60}")
    try:
        payload = {
            "management_url": UPLOAD_API_URL,
            "management_token": UPLOAD_API_TOKEN,
            "active_probe": True, "probe_workers": 12,
            "delete_workers": 8, "max_active_probes": 120,
        }
        result = _cpa_execute_cleanup(payload, log=lambda msg: print(f"  {msg}"))
        print(f"\n  [CPA清理] 清理完成: 扫描 {result['scanned_total']} 个, "
              f"删除 {result['deleted_total']} 个")
    except Exception as e:
        print(f"  [CPA清理] ⚠️ 清理失败 (不影响注册): {e}")
    print(f"{'='*60}\n")


def _generate_password(length=14):
    lower = string.ascii_lowercase
    upper = string.ascii_uppercase
    digits = string.digits
    special = "!@#$%&*"
    pwd = [random.choice(lower), random.choice(upper),
           random.choice(digits), random.choice(special)]
    all_chars = lower + upper + digits + special
    pwd += [random.choice(all_chars) for _ in range(length - 4)]
    random.shuffle(pwd)
    return "".join(pwd)


# ================= DuckMail 邮箱函数 =================

def _create_duckmail_session():
    session = curl_requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
        "Content-Type": "application/json",
    })
    return session


def create_temp_email():
    if not DUCKMAIL_BEARER:
        raise Exception("DUCKMAIL_BEARER 未设置，无法创建临时邮箱")
    chars = string.ascii_lowercase + string.digits
    length = random.randint(8, 13)
    email_local = "".join(random.choice(chars) for _ in range(length))
    email = f"{email_local}@duckmail.sbs"
    password = _generate_password()
    api_base = DUCKMAIL_API_BASE.rstrip("/")
    headers = {"Authorization": f"Bearer {DUCKMAIL_BEARER}"}
    session = _create_duckmail_session()
    try:
        res = session.post(f"{api_base}/accounts", json={"address": email, "password": password},
                           headers=headers, timeout=15, impersonate="chrome131")
        if res.status_code not in [200, 201]:
            raise Exception(f"创建邮箱失败: {res.status_code} - {res.text[:200]}")
        time.sleep(0.5)
        token_res = session.post(f"{api_base}/token",
                                  json={"address": email, "password": password},
                                  timeout=15, impersonate="chrome131")
        if token_res.status_code == 200:
            mail_token = token_res.json().get("token")
            if mail_token:
                return email, password, mail_token
        raise Exception(f"获取邮件 Token 失败: {token_res.status_code}")
    except Exception as e:
        raise Exception(f"DuckMail 创建邮箱失败: {e}")


def _fetch_emails_duckmail(mail_token: str):
    try:
        api_base = DUCKMAIL_API_BASE.rstrip("/")
        headers = {"Authorization": f"Bearer {mail_token}"}
        session = _create_duckmail_session()
        res = session.get(f"{api_base}/messages", headers=headers, timeout=15, impersonate="chrome131")
        if res.status_code == 200:
            data = res.json()
            return data.get("hydra:member") or data.get("member") or data.get("data") or []
        return []
    except Exception:
        return []


def _fetch_email_detail_duckmail(mail_token: str, msg_id: str):
    try:
        api_base = DUCKMAIL_API_BASE.rstrip("/")
        headers = {"Authorization": f"Bearer {mail_token}"}
        session = _create_duckmail_session()
        if isinstance(msg_id, str) and msg_id.startswith("/messages/"):
            msg_id = msg_id.split("/")[-1]
        res = session.get(f"{api_base}/messages/{msg_id}", headers=headers, timeout=15, impersonate="chrome131")
        if res.status_code == 200:
            return res.json()
    except Exception:
        pass
    return None


def _extract_verification_code(email_content: str):
    if not email_content:
        return None
    patterns = [
        r"Verification code:?\s*(\d{6})",
        r"code is\s*(\d{6})",
        r"代码为[:：]?\s*(\d{6})",
        r"验证码[:：]?\s*(\d{6})",
        r">\s*(\d{6})\s*<",
        r"(?<![#&])\b(\d{6})\b",
    ]
    for pattern in patterns:
        matches = re.findall(pattern, email_content, re.IGNORECASE)
        for code in matches:
            if code == "177010":
                continue
            return code
    return None


def wait_for_verification_email(mail_token: str, timeout: int = 120):
    start_time = time.time()
    while time.time() - start_time < timeout:
        messages = _fetch_emails_duckmail(mail_token)
        if messages:
            first_msg = messages[0]
            msg_id = first_msg.get("id") or first_msg.get("@id")
            if msg_id:
                detail = _fetch_email_detail_duckmail(mail_token, msg_id)
                if detail:
                    content = detail.get("text") or detail.get("html") or ""
                    code = _extract_verification_code(content)
                    if code:
                        return code
        time.sleep(3)
    return None


def _random_name():
    first = random.choice([
        "James", "Emma", "Liam", "Olivia", "Noah", "Ava", "Ethan", "Sophia",
        "Lucas", "Mia", "Mason", "Isabella", "Logan", "Charlotte", "Alexander",
        "Amelia", "Benjamin", "Harper", "William", "Evelyn", "Henry", "Abigail",
        "Sebastian", "Emily", "Jack", "Elizabeth",
    ])
    last = random.choice([
        "Smith", "Johnson", "Brown", "Davis", "Wilson", "Moore", "Taylor",
        "Clark", "Hall", "Young", "Anderson", "Thomas", "Jackson", "White",
        "Harris", "Martin", "Thompson", "Garcia", "Robinson", "Lewis",
        "Walker", "Allen", "King", "Wright", "Scott", "Green",
    ])
    return f"{first} {last}"


def _random_birthdate():
    y = random.randint(1985, 2002)
    m = random.randint(1, 12)
    d = random.randint(1, 28)
    return f"{y}-{m:02d}-{d:02d}"


def _quick_preflight(proxy: str = None, provider: str = "duckmail") -> bool:
    """启动前连通性检查，避免跑到中途才发现被拦截。"""
    print("\n[Preflight] 开始连通性检查...")
    sess = curl_requests.Session(impersonate="chrome131")
    if proxy:
        sess.proxies = {"http": proxy, "https": proxy}

    checks = []

    def _record(name: str, ok: bool, detail: str):
        checks.append((name, ok, detail))
        mark = "✅" if ok else "❌"
        print(f"  {mark} {name}: {detail}")

    # 1) chatgpt 首页
    try:
        r = sess.get("https://chatgpt.com/", timeout=20, allow_redirects=True)
        ok = r.status_code != 403
        _record("chatgpt.com", ok, f"status={r.status_code}")
    except Exception as e:
        _record("chatgpt.com", False, f"异常: {e}")

    # 2) CSRF 接口（必须是 JSON 且有 csrfToken）
    try:
        r = sess.get(
            "https://chatgpt.com/api/auth/csrf",
            headers={"Accept": "application/json", "Referer": "https://chatgpt.com/"},
            timeout=20,
        )
        data = r.json()
        token = data.get("csrfToken", "") if isinstance(data, dict) else ""
        ok = bool(token)
        _record("chatgpt csrf", ok, f"status={r.status_code}, token={'yes' if token else 'no'}")
    except Exception as e:
        _record("chatgpt csrf", False, f"非 JSON 或异常: {e}")

    # 3) auth.openai.com 可达性
    try:
        r = sess.get("https://auth.openai.com/", timeout=20, allow_redirects=True)
        ok = r.status_code < 500
        _record("auth.openai.com", ok, f"status={r.status_code}")
    except Exception as e:
        _record("auth.openai.com", False, f"异常: {e}")

    # 4) TempMail.lol 可达性（仅 tempmail_lol 时检查）
    if provider == "tempmail_lol":
        try:
            r = sess.get(f"{TEMPMAIL_LOL_API_BASE}/", timeout=20, allow_redirects=True)
            ok = r.status_code < 500
            _record("tempmail.lol api", ok, f"status={r.status_code}")
        except Exception as e:
            _record("tempmail.lol api", False, f"异常: {e}")

    all_ok = all(ok for _, ok, _ in checks)
    if all_ok:
        print("[Preflight] 通过，开始注册。")
    else:
        print("[Preflight] 未通过，建议先更换代理或降低并发后再试。")
    return all_ok


# ================= ChatGPTRegister 主类 =================

class ChatGPTRegister:
    BASE = "https://chatgpt.com"
    AUTH = "https://auth.openai.com"

    def __init__(self, proxy: str = None, tag: str = ""):
        self.tag = tag
        self.device_id = str(uuid.uuid4())
        self.auth_session_logging_id = str(uuid.uuid4())
        self._is_android = random.random() < 0.05  # 5% 概率使用 Android 指纹
        self.impersonate, self.chrome_major, self.chrome_full, self.ua, _ = _random_chrome_version(
            android=self._is_android
        )
        self.sec_ch_ua = _build_sec_ch_ua(self.chrome_major, android=self._is_android)
        self.fingerprint = _build_random_browser_fingerprint(
            self.chrome_full,
            android=self._is_android,
            chrome_major=self.chrome_major,
            impersonate=self.impersonate,
            region_hint=_resolve_fingerprint_region_hint(),
        )

        self.proxy = proxy
        self.session = self._create_browser_session()
        self._callback_url = None

        # Referer 链（模拟用户在页面间跳转）
        self._referer_chain: list = [self.BASE + "/"]

        # cfmail 状态（仅在使用 cfmail 时填充）
        self._cfmail_api_base = ""
        self._cfmail_account_name = ""
        self._cfmail_mail_token = ""

    def _log(self, step, method, url, status, body=None):
        prefix = f"[{self.tag}] " if self.tag else ""
        lines = [f"\n{'='*60}", f"{prefix}[Step] {step}",
                 f"{prefix}[{method}] {url}", f"{prefix}[Status] {status}"]
        if body:
            try:
                lines.append(f"{prefix}[Response] {json.dumps(body, indent=2, ensure_ascii=False)[:1000]}")
            except Exception:
                lines.append(f"{prefix}[Response] {str(body)[:1000]}")
        lines.append(f"{'='*60}")
        with _print_lock:
            print("\n".join(lines))

    def _print(self, msg):
        prefix = f"[{self.tag}] " if self.tag else ""
        with _print_lock:
            print(f"{prefix}{msg}")

    def _set_cookie_for_domains(self, name: str, value: str, domains, session=None) -> None:
        target_session = session or self.session
        for domain in domains:
            try:
                target_session.cookies.set(name, value, domain=domain)
            except Exception:
                pass

    def _init_browser_cookies(self, session=None):
        target_session = session or self.session
        ts = int(time.time())
        self._set_cookie_for_domains("__cf_bm", f"fake_{secrets.token_hex(16)}-{ts}",
                                     [".openai.com", ".auth.openai.com", "auth.openai.com"],
                                     session=target_session)
        self._set_cookie_for_domains("_cfuvid", f"fake_{secrets.token_hex(20)}-{ts}",
                                     [".openai.com", ".auth.openai.com", "auth.openai.com"],
                                     session=target_session)
        self._set_cookie_for_domains("oai-did", self.device_id,
                                     [".openai.com", "chatgpt.com", ".chatgpt.com",
                                      ".auth.openai.com", "auth.openai.com"],
                                     session=target_session)
        self._set_cookie_for_domains("rg_context", "prim", [".openai.com", ".auth.openai.com"],
                                     session=target_session)
        self._set_cookie_for_domains("iss_context", "default", [".openai.com", ".auth.openai.com"],
                                     session=target_session)
        self._set_cookie_for_domains("__cflb", f"0H{secrets.token_hex(16)}", [".openai.com", ".auth.openai.com"],
                                     session=target_session)
        self._set_cookie_for_domains("dclid", secrets.token_hex(16), [".openai.com"],
                                     session=target_session)
        self._set_cookie_for_domains("g_state", f"0_l:{ts}", [".openai.com"],
                                     session=target_session)
        self._set_cookie_for_domains(
            "__Secure-next-auth.callback-url",
            self.BASE,
            [".auth.openai.com", "auth.openai.com"],
            session=target_session,
        )
        self._set_cookie_for_domains(
            "__Secure-next-auth.session-token",
            secrets.token_hex(32),
            [".auth.openai.com", "auth.openai.com"],
            session=target_session,
        )

    def _client_hint_headers(self) -> Dict[str, str]:
        """与分辨率/内存一致的 Client Hints（参照指纹浏览器「基于 UA」策略）。"""
        fp = self.fingerprint
        vw = max(320, fp.screen_width + random.randint(-4, 4))
        vh = max(240, fp.screen_height + random.randint(-6, 6))
        dpr = round(fp.device_pixel_ratio + random.uniform(-0.02, 0.02), 2)
        dpr = max(0.5, min(4.0, dpr))
        mem = max(0.25, float(fp.device_memory))
        h = {
            "Sec-CH-Viewport-Width": str(vw),
            "Sec-CH-Viewport-Height": str(vh),
            "Sec-CH-DPR": str(dpr),
            "Sec-CH-Device-Memory": str(int(mem)),
        }
        if not getattr(fp, "is_android", False):
            h["Sec-CH-UA-Form-Factors"] = '"Desktop"'
        if random.random() < 0.32:
            h["Priority"] = "u=0, i"
        return h

    def _headers_base(self, referer: str = None, extra_accept: str = None) -> Dict[str, str]:
        headers = {
            "Accept": extra_accept or (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,image/apng,*/*;q=0.8,"
                "application/signed-exchange;v=b3;q=0.7"
            ),
            "Accept-Language": self.fingerprint.accept_language,
            "Accept-Encoding": "gzip, deflate, br",
            "Sec-Ch-Ua": self.sec_ch_ua,
            "Sec-Ch-Ua-Mobile": self.fingerprint.sec_ch_ua_mobile,
            "Sec-Ch-Ua-Platform": self.fingerprint.sec_ch_ua_platform,
            "Sec-Ch-Ua-Platform-Version": self.fingerprint.sec_ch_ua_platform_version,
            "Sec-Ch-Ua-Arch": self.fingerprint.sec_ch_ua_arch,
            "Sec-Ch-Ua-Bitness": self.fingerprint.sec_ch_ua_bitness,
            "Sec-Ch-Ua-Full-Version": self.fingerprint.sec_ch_ua_full_version,
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
            "User-Agent": self.ua,
            "Connection": random.choice(["keep-alive", "close"]),
        }
        if self.fingerprint.dnt in ("0", "1"):
            headers["DNT"] = self.fingerprint.dnt
        headers.update(self._client_hint_headers())
        if referer:
            headers["Referer"] = referer
        return headers

    def _create_browser_session(self):
        session = curl_requests.Session(impersonate=self.impersonate)
        if self.proxy:
            session.proxies = {"http": self.proxy, "https": self.proxy}
        session.headers.update(self._build_request_headers())
        self._init_browser_cookies(session=session)
        return session

    def _reset_oauth_session(self):
        self.session = self._create_browser_session()
        self._callback_url = None
        self._warm_cookies()
        self._referer_chain = [self.BASE + "/"]

    @staticmethod
    def _is_transient_tls_error(exc: Exception) -> bool:
        text = str(exc or "").lower()
        markers = [
            "curl: (35)",
            "tls connect error",
            "ssl connect error",
            "openssl_internal",
            "failed to perform",
        ]
        return any(marker in text for marker in markers)

    def _session_get_with_retry(self, url: str, *, step: str, max_attempts: int = 3, **kwargs):
        last_exc = None
        for attempt in range(1, max_attempts + 1):
            try:
                return self.session.get(url, **kwargs)
            except Exception as exc:
                last_exc = exc
                if attempt >= max_attempts or not self._is_transient_tls_error(exc):
                    raise
                self._print(f"[{step}] TLS 连接波动，准备重试 ({attempt}/{max_attempts - 1})")
                time.sleep(min(2.5, 0.6 * attempt + random.uniform(0.2, 0.5)))
        raise last_exc

    def _reset_session(self):
        """重置 session（模拟新浏览器标签页）"""
        self.session = self._create_browser_session()
        self._callback_url = None
        self._warm_cookies()
        self._referer_chain = [self.BASE + "/"]

    @staticmethod
    def _oauth_requires_password_verify(continue_url: str, page_type: str) -> bool:
        page = str(page_type or "").strip().lower()
        url = str(continue_url or "").strip().lower()
        later_step_page_hints = (
            "email_otp_verification",
            "about_you",
            "consent",
            "organization",
            "workspace",
        )
        later_step_url_hints = (
            "/email-verification",
            "/email-otp",
            "/about-you",
            "/sign-in-with-chatgpt",
            "/workspace",
            "/organization",
            "/consent",
        )
        if any(hint in page for hint in later_step_page_hints):
            return False
        if any(hint in url for hint in later_step_url_hints):
            return False
        if "password" in page:
            return True
        if "/log-in/password" in url or "/password" in url:
            return True
        return True

    def _build_request_headers(self, *, referer: str = None, origin: str = None,
                               accept: str = None, content_type: str = None,
                               upgrade_insecure: bool = False,
                               fetch_dest: str = None, fetch_mode: str = None,
                               fetch_site: str = None, include_trace: bool = False,
                               include_device_id: bool = False,
                               extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers = {
            "User-Agent": self.ua,
            "Accept-Language": self.fingerprint.accept_language,
            "sec-ch-ua": self.sec_ch_ua,
            "sec-ch-ua-mobile": self.fingerprint.sec_ch_ua_mobile,
            "sec-ch-ua-platform": self.fingerprint.sec_ch_ua_platform,
            "sec-ch-ua-arch": self.fingerprint.sec_ch_ua_arch,
            "sec-ch-ua-bitness": self.fingerprint.sec_ch_ua_bitness,
            "sec-ch-ua-full-version": self.fingerprint.sec_ch_ua_full_version,
            "sec-ch-ua-platform-version": self.fingerprint.sec_ch_ua_platform_version,
        }
        if self.fingerprint.dnt in ("0", "1"):
            headers["DNT"] = self.fingerprint.dnt
        headers.update({k.lower(): v for k, v in self._client_hint_headers().items()})
        if accept:
            headers["Accept"] = accept
        if content_type:
            headers["Content-Type"] = content_type
        if referer:
            headers["Referer"] = referer
        if origin:
            headers["Origin"] = origin
        if upgrade_insecure:
            headers["Upgrade-Insecure-Requests"] = "1"
        if fetch_dest:
            headers["Sec-Fetch-Dest"] = fetch_dest
        if fetch_mode:
            headers["Sec-Fetch-Mode"] = fetch_mode
        if fetch_site:
            headers["Sec-Fetch-Site"] = fetch_site
        if include_device_id:
            headers["oai-device-id"] = self.device_id
        if extra:
            headers.update(extra)
        if include_trace:
            headers.update(_make_trace_headers())
        return {key: value for key, value in headers.items() if value is not None}

    # ==================== DuckMail ====================

    def _create_duckmail_session(self):
        session = curl_requests.Session()
        session.headers.update({
            "User-Agent": self.ua,
            "Accept-Language": self.fingerprint.accept_language,
            "Accept": "application/json",
            "Content-Type": "application/json",
        })
        if self.proxy:
            session.proxies = {"http": self.proxy, "https": self.proxy}
        return session

    def create_temp_email(self):
        """创建 DuckMail 临时邮箱，返回 (email, password, mail_token)"""
        if not DUCKMAIL_BEARER:
            raise Exception("DUCKMAIL_BEARER 未设置，无法创建临时邮箱")
        chars = string.ascii_lowercase + string.digits
        length = random.randint(8, 13)
        email_local = "".join(random.choice(chars) for _ in range(length))
        email = f"{email_local}@duckmail.sbs"
        password = _generate_password()
        api_base = DUCKMAIL_API_BASE.rstrip("/")
        headers = {"Authorization": f"Bearer {DUCKMAIL_BEARER}"}
        session = self._create_duckmail_session()
        try:
            res = session.post(f"{api_base}/accounts",
                               json={"address": email, "password": password},
                               headers=headers, timeout=15, impersonate=self.impersonate)
            if res.status_code not in [200, 201]:
                raise Exception(f"创建邮箱失败: {res.status_code} - {res.text[:200]}")
            time.sleep(0.5)
            token_res = session.post(f"{api_base}/token",
                                     json={"address": email, "password": password},
                                     timeout=15, impersonate=self.impersonate)
            if token_res.status_code == 200:
                mail_token = token_res.json().get("token")
                if mail_token:
                    return email, password, mail_token
            raise Exception(f"获取邮件 Token 失败: {token_res.status_code}")
        except Exception as e:
            raise Exception(f"DuckMail 创建邮箱失败: {e}")

    def _fetch_emails_duckmail(self, mail_token: str):
        try:
            api_base = DUCKMAIL_API_BASE.rstrip("/")
            headers = {"Authorization": f"Bearer {mail_token}"}
            session = self._create_duckmail_session()
            res = session.get(f"{api_base}/messages", headers=headers,
                              timeout=15, impersonate=self.impersonate)
            if res.status_code == 200:
                data = res.json()
                return data.get("hydra:member") or data.get("member") or data.get("data") or []
            return []
        except Exception:
            return []

    def _fetch_email_detail_duckmail(self, mail_token: str, msg_id: str):
        try:
            api_base = DUCKMAIL_API_BASE.rstrip("/")
            headers = {"Authorization": f"Bearer {mail_token}"}
            session = self._create_duckmail_session()
            if isinstance(msg_id, str) and msg_id.startswith("/messages/"):
                msg_id = msg_id.split("/")[-1]
            res = session.get(f"{api_base}/messages/{msg_id}", headers=headers,
                              timeout=15, impersonate=self.impersonate)
            if res.status_code == 200:
                return res.json()
        except Exception:
            pass
        return None

    def _extract_verification_code(self, email_content: str):
        if not email_content:
            return None
        patterns = [
            r"Verification code:?\s*(\d{6})",
            r"code is\s*(\d{6})",
            r"代码为[:：]?\s*(\d{6})",
            r"验证码[:：]?\s*(\d{6})",
            r">\s*(\d{6})\s*<",
            r"(?<![#&])\b(\d{6})\b",
        ]
        for pattern in patterns:
            matches = re.findall(pattern, email_content, re.IGNORECASE)
            for code in matches:
                if code == "177010":
                    continue
                return code
        return None

    # ==================== TempMail.lol ====================

    def create_tempmail_lol_email(self):
        """创建 TempMail.lol 临时邮箱，返回 (email, password, mail_token)"""
        api_base = TEMPMAIL_LOL_API_BASE.rstrip("/")
        payload = {}
        proxies = {"http": self.proxy, "https": self.proxy} if self.proxy else None
        try:
            resp = curl_requests.post(
                f"{api_base}/inbox/create",
                json=payload,
                proxies=proxies,
                timeout=15,
                impersonate=self.impersonate,
            )
        except Exception as e:
            raise Exception(f"TempMail.lol 请求异常: {e}")

        if resp.status_code not in (200, 201):
            raise Exception(f"TempMail.lol 创建失败: {resp.status_code} - {resp.text[:200]}")

        data = resp.json() if resp.content else {}
        email = str(data.get("address") or data.get("email") or "").strip()
        token = str(data.get("token") or "").strip()
        if not email or not token:
            raise Exception("TempMail.lol 返回数据不完整（address/email 或 token 为空）")

        self._print(f"[tempmail_lol] 创建邮箱成功: {email}")
        return email, "", token

    def _fetch_emails_tempmail_lol(self, mail_token: str):
        api_base = TEMPMAIL_LOL_API_BASE.rstrip("/")
        proxies = {"http": self.proxy, "https": self.proxy} if self.proxy else None
        try:
            resp = curl_requests.get(
                f"{api_base}/inbox",
                params={"token": mail_token},
                proxies=proxies,
                timeout=15,
                impersonate=self.impersonate,
            )
            if resp.status_code != 200:
                return []
            data = resp.json() if resp.content else {}
            emails = data.get("emails") if isinstance(data, dict) else []
            return emails if isinstance(emails, list) else []
        except Exception:
            return []

    def _extract_tempmail_lol_code(self, messages: list) -> Optional[str]:
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            content = " ".join([
                str(msg.get("subject") or ""),
                str(msg.get("body") or ""),
                str(msg.get("html") or ""),
                str(msg.get("from") or ""),
            ])
            if "openai" not in content.lower() and "chatgpt" not in content.lower():
                continue
            code = self._extract_verification_code(content)
            if code:
                return code
        return None

    # ==================== CF 自建邮箱 (cfmail) ====================

    def create_cfmail_email(self):
        """创建 CF 自建邮箱，返回 (email, password, mail_token)"""
        _reload_cfmail_accounts_if_needed()
        account = _select_cfmail_account(CFMAIL_PROFILE_MODE)
        if not account:
            raise Exception(
                f"没有可用的 cfmail 配置，请检查 {_CFMAIL_CONFIG_PATH}；"
                f"当前已加载配置数: {len(CFMAIL_ACCOUNTS)}"
            )

        proxies = {"http": self.proxy, "https": self.proxy} if self.proxy else None
        local = f"oc{secrets.token_hex(5)}"

        try:
            resp = curl_requests.post(
                f"https://{account.worker_domain}/admin/new_address",
                headers={
                    "x-admin-auth": account.admin_password,
                    **_cfmail_headers(use_json=True),
                },
                json={"enablePrefix": True, "name": local, "domain": account.email_domain},
                proxies=proxies,
                impersonate=self.impersonate,
                timeout=15,
            )
        except Exception as e:
            _record_cfmail_failure(account.name, f"new_address exception: {e}")
            raise Exception(f"cfmail 请求异常: {e}")

        if resp.status_code != 200:
            _record_cfmail_failure(account.name, f"new_address status={resp.status_code}")
            raise Exception(f"cfmail 创建失败: {resp.status_code} - {resp.text[:200]}")

        data = resp.json()
        email = str(data.get("address") or "").strip()
        jwt = str(data.get("jwt") or "").strip()

        if not email or not jwt:
            _record_cfmail_failure(account.name, "new_address incomplete data")
            raise Exception("cfmail 返回数据不完整（address 或 jwt 为空）")

        # 保存 cfmail 状态供后续轮询使用
        self._cfmail_api_base = f"https://{account.worker_domain}"
        self._cfmail_account_name = account.name
        self._cfmail_mail_token = jwt

        self._print(f"[cfmail] 创建邮箱成功: {email} (配置: {account.name})")
        # cfmail 没有独立密码概念，返回空串占位
        return email, "", jwt

    def _fetch_emails_cfmail(self, mail_token: str):
        """从 cfmail 拉取邮件列表"""
        if not self._cfmail_api_base:
            return []
        proxies = {"http": self.proxy, "https": self.proxy} if self.proxy else None
        try:
            resp = curl_requests.get(
                f"{self._cfmail_api_base}/api/mails",
                params={"limit": 10, "offset": 0},
                headers=_cfmail_headers(jwt=mail_token, use_json=True),
                proxies=proxies,
                impersonate=self.impersonate,
                timeout=15,
            )
            if resp.status_code != 200:
                return []
            data = resp.json() if resp.content else {}
            messages = data.get("results", []) if isinstance(data, dict) else []
            return messages if isinstance(messages, list) else []
        except Exception:
            return []

    def _extract_cfmail_code(self, messages: list, email: str) -> Optional[str]:
        """从 cfmail 邮件列表中提取验证码"""
        patterns = [
            r"Subject:\s*Your ChatGPT code is\s*(\d{6})",
            r"Your ChatGPT code is\s*(\d{6})",
            r"temporary verification code to continue:\s*(\d{6})",
            r"(?<![#&])\b(\d{6})\b",
        ]
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            recipient = str(msg.get("address") or "").strip().lower()
            if recipient and recipient != email.strip().lower():
                continue
            raw = str(msg.get("raw") or "")
            metadata = msg.get("metadata") or {}
            metadata_text = json.dumps(metadata, ensure_ascii=False)
            content = "\n".join([recipient, raw, metadata_text])
            if "openai" not in content.lower():
                continue
            for pattern in patterns:
                m = re.search(pattern, content, re.I | re.S)
                if m:
                    return m.group(1)
        return None

    # ==================== 统一等待验证码接口 ====================

    def wait_for_verification_email(self, mail_token: str, timeout: int = 120,
                                     email: str = "", provider: str = ""):
        """等待并提取 OpenAI 验证码，自动根据 provider 选择轮询方式"""
        effective_provider = provider or MAIL_PROVIDER
        self._print(f"[OTP] 等待验证码邮件 (最多 {timeout}s, provider={effective_provider})...")
        start_time = time.time()
        seen_ids: set = set()

        while time.time() - start_time < timeout:
            code = None

            if effective_provider == "cfmail":
                messages = self._fetch_emails_cfmail(mail_token)
                # 过滤已见过的消息
                new_messages = []
                for msg in messages:
                    msg_id = str(msg.get("id") or msg.get("createdAt") or "").strip()
                    if msg_id and msg_id not in seen_ids:
                        seen_ids.add(msg_id)
                        new_messages.append(msg)
                if new_messages:
                    code = self._extract_cfmail_code(new_messages, email)
            elif effective_provider == "tempmail_lol":
                messages = self._fetch_emails_tempmail_lol(mail_token)
                new_messages = []
                for msg in sorted(messages, key=lambda x: x.get("date", 0), reverse=True):
                    msg_id = str(msg.get("id") or msg.get("date") or msg.get("createdAt") or "").strip()
                    if msg_id and msg_id not in seen_ids:
                        seen_ids.add(msg_id)
                        new_messages.append(msg)
                if new_messages:
                    code = self._extract_tempmail_lol_code(new_messages)
            else:
                # DuckMail
                messages = self._fetch_emails_duckmail(mail_token)
                if messages:
                    first_msg = messages[0]
                    msg_id = first_msg.get("id") or first_msg.get("@id")
                    if msg_id:
                        detail = self._fetch_email_detail_duckmail(mail_token, msg_id)
                        if detail:
                            content = detail.get("text") or detail.get("html") or ""
                            code = self._extract_verification_code(content)

            if code:
                self._print(f"[OTP] 验证码: {code}")
                return code

            elapsed = int(time.time() - start_time)
            self._print(f"[OTP] 等待中... ({elapsed}s/{timeout}s)")
            time.sleep(3)

        self._print(f"[OTP] 超时 ({timeout}s)")
        return None

    # ==================== 注册流程 ====================

    def _update_referer(self, url: str) -> None:
        """维护 Referer 链"""
        self._referer_chain.append(url)
        if len(self._referer_chain) > 5:
            self._referer_chain.pop(0)

    def _warm_cookies(self):
        """访问 Google 等网站预热 cookies（降低检测）"""
        _human_delay(0.3, 0.8)
        try:
            self.session.get(
                "https://www.google.com/",
                headers={"User-Agent": self.ua, "Accept": "text/html"},
                timeout=8,
                impersonate=self.impersonate,
            )
        except Exception:
            pass

    def _pre_auth_sequence(self):
        """预认证序列：访问多个页面，模拟用户浏览行为"""
        pages = [
            (f"{self.BASE}/", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"),
            (f"{self.BASE}/models", "application/json"),
            (f"{self.BASE}/", "text/html"),
        ]
        for page_url, accept in pages:
            _human_delay(0.4, 1.2)
            try:
                self.session.get(
                    page_url,
                    headers=self._headers_base(referer=self._referer_chain[-1], extra_accept=accept),
                    timeout=10,
                    impersonate=self.impersonate,
                )
            except Exception:
                pass
            self._update_referer(page_url)

    def visit_homepage(self):
        url = f"{self.BASE}/"
        headers = self._build_request_headers(
            accept="text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            referer=self._referer_chain[-1] if self._referer_chain else None,
            upgrade_insecure=True,
            fetch_dest="document",
            fetch_mode="navigate",
            fetch_site="none",
        )
        r = self.session.get(url, headers=headers, allow_redirects=True)
        self._log("0. Visit homepage", "GET", url, r.status_code,
                   {"cookies_count": len(self.session.cookies)})
        self._update_referer(url)

    def get_csrf(self) -> str:
        url = f"{self.BASE}/api/auth/csrf"
        headers = self._build_request_headers(
            accept="application/json",
            referer=f"{self.BASE}/",
            fetch_dest="empty",
            fetch_mode="cors",
            fetch_site="same-origin",
        )

        for attempt in range(2):
            r = self.session.get(url, headers=headers)
            try:
                data = r.json()
            except Exception:
                body = (r.text or "")[:220].replace("\n", " ")
                ctype = r.headers.get("content-type", "")
                if attempt == 0:
                    self._print(f"[CSRF] 非 JSON 响应，准备重试一次: status={r.status_code}, content-type={ctype}")
                    _human_delay(0.4, 1.0)
                    self.visit_homepage()
                    continue
                raise Exception(
                    f"获取 CSRF 失败: 非 JSON 响应 (status={r.status_code}, content-type={ctype}, body={body})"
                )

            token = data.get("csrfToken", "") if isinstance(data, dict) else ""
            self._log("1. Get CSRF", "GET", url, r.status_code, data)
            if token:
                self._update_referer(url)
                return token

            if attempt == 0:
                self._print("[CSRF] 响应中缺少 csrfToken，准备重试一次")
                _human_delay(0.4, 1.0)
                self.visit_homepage()
                continue
            raise Exception(f"获取 CSRF 失败: 响应缺少 csrfToken, data={data}")

        raise Exception("获取 CSRF 失败: 未知错误")

    def signin(self, email: str, csrf: str) -> str:
        url = f"{self.BASE}/api/auth/signin/openai"
        params = {
            "prompt": "login", "ext-oai-did": self.device_id,
            "auth_session_logging_id": self.auth_session_logging_id,
            "screen_hint": "login_or_signup", "login_hint": email,
        }
        form_data = {"callbackUrl": f"{self.BASE}/", "csrfToken": csrf, "json": "true"}
        headers = self._build_request_headers(
            accept="application/json",
            content_type="application/x-www-form-urlencoded",
            referer=f"{self.BASE}/",
            origin=self.BASE,
            fetch_dest="empty",
            fetch_mode="cors",
            fetch_site="same-origin",
        )
        r = self.session.post(url, params=params, data=form_data, headers=headers)
        try:
            data = r.json()
        except Exception:
            body = (r.text or "")[:220].replace("\n", " ")
            ctype = r.headers.get("content-type", "")
            raise Exception(
                f"Signin 返回非 JSON (status={r.status_code}, content-type={ctype}, body={body})"
            )
        authorize_url = data.get("url", "") if isinstance(data, dict) else ""
        self._log("2. Signin", "POST", url, r.status_code, data)
        if not authorize_url:
            raise Exception(f"Failed to get authorize URL: {data}")
        self._update_referer(authorize_url)
        return authorize_url

    def authorize(self, url: str) -> str:
        headers = self._build_request_headers(
            accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            referer=self._referer_chain[-1] if self._referer_chain else f"{self.BASE}/",
            upgrade_insecure=True,
            fetch_dest="document",
            fetch_mode="navigate",
            fetch_site="cross-site",
        )
        r = self._session_get_with_retry(
            url,
            step="Authorize",
            headers=headers,
            allow_redirects=True,
            timeout=30,
            impersonate=self.impersonate,
        )
        final_url = str(r.url)
        self._log("3. Authorize", "GET", url, r.status_code, {"final_url": final_url})
        self._update_referer(final_url)
        return final_url

    def register(self, email: str, password: str):
        url = f"{self.AUTH}/api/accounts/user/register"
        headers = self._headers_base(self.AUTH, "application/json")
        headers["Content-Type"] = "application/json"
        headers["Origin"] = self.AUTH
        headers.update(_make_trace_headers())
        r = self.session.post(url, json={"username": email, "password": password}, headers=headers, timeout=15)
        try:
            data = r.json()
        except Exception:
            data = {"text": r.text[:500]}
        self._log("4. Register", "POST", url, r.status_code, data)
        return r.status_code, data

    def send_otp(self):
        url = f"{self.AUTH}/api/accounts/email-otp/send"
        headers = self._build_request_headers(
            accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            referer=f"{self.AUTH}/create-account/password",
            upgrade_insecure=True,
            fetch_dest="document",
            fetch_mode="navigate",
            fetch_site="same-origin",
        )
        r = self.session.get(url, headers=headers, allow_redirects=True)
        try:
            data = r.json()
        except Exception:
            data = {"final_url": str(r.url), "status": r.status_code}
        self._log("5. Send OTP", "GET", url, r.status_code, data)
        return r.status_code, data

    def validate_otp(self, code: str):
        url = f"{self.AUTH}/api/accounts/email-otp/validate"
        headers = self._headers_base(self.AUTH, "application/json")
        headers["Content-Type"] = "application/json"
        headers["Origin"] = self.AUTH
        headers.update(_make_trace_headers())
        r = self.session.post(url, json={"code": code}, headers=headers, timeout=15)
        try:
            data = r.json()
        except Exception:
            data = {"text": r.text[:500]}
        self._log("6. Validate OTP", "POST", url, r.status_code, data)
        return r.status_code, data

    def create_account(self, name: str, birthdate: str):
        url = f"{self.AUTH}/api/accounts/create_account"
        last_status = 0
        last_data = {}

        for create_retry in range(4):
            headers = self._headers_base(self.AUTH, "application/json")
            headers["Content-Type"] = "application/json"
            headers["Origin"] = self.AUTH
            headers.update(_make_trace_headers())

            sentinel_token = build_sentinel_token(
                self.session,
                self.device_id,
                flow="signup",
                user_agent=self.ua,
                sec_ch_ua=self.sec_ch_ua,
                impersonate=self.impersonate,
                fingerprint=self.fingerprint,
            )
            if sentinel_token:
                headers["openai-sentinel-token"] = sentinel_token

            try:
                response = self.session.post(
                    url,
                    json={"name": name, "birthdate": birthdate},
                    headers=headers,
                    timeout=15,
                    impersonate=self.impersonate,
                )
            except Exception as exc:
                last_status = 0
                last_data = {"text": f"Create Account 异常: {exc}"}
                self._print(f"[Register] Create Account 异常: {exc}")
                if create_retry < 2:
                    _random_delay(1.5, 2.5)
                    continue
                break

            raw_text = response.text[:500]
            try:
                data = response.json()
            except Exception:
                data = {"text": raw_text}

            self._log("7. Create Account", "POST", url, response.status_code, data)
            last_status = response.status_code
            last_data = data

            if isinstance(data, dict):
                callback_url = data.get("continue_url") or data.get("url") or data.get("redirect_url")
                if callback_url:
                    self._callback_url = callback_url

            if response.status_code == 200:
                return response.status_code, data

            if "already" in (response.text or "").lower():
                self._print("[Register] 账号已存在，视为成功")
                return 200, data

            if create_retry < 2:
                _random_delay(1.5, 2.5)

        return last_status, last_data

    def callback(self, url: str = None):
        if not url:
            url = self._callback_url
        if not url:
            self._print("[!] No callback URL, skipping.")
            return None, None
        headers = self._build_request_headers(
            accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            upgrade_insecure=True,
            fetch_dest="document",
            fetch_mode="navigate",
            fetch_site="same-origin",
        )
        r = self.session.get(url, headers=headers, allow_redirects=True)
        self._log("8. Callback", "GET", url, r.status_code, {"final_url": str(r.url)})
        return r.status_code, {"final_url": str(r.url)}

    # ==================== 自动注册主流程 ====================

    def run_register(self, email, password, name, birthdate, mail_token, provider="duckmail"):
        """注册流程，provider 决定验证码收取方式。"""
        # 启动前随机等待（模拟用户准备时间）
        time.sleep(random.uniform(2.0, 6.0))

        # 初始化 cookies 预热
        self._warm_cookies()
        _human_delay(0.5, 1.5)

        # 预认证序列
        self._pre_auth_sequence()
        _human_delay(0.8, 1.8)
        if random.random() < 0.22:
            time.sleep(random.uniform(2.8, 7.5))

        self.visit_homepage()
        _human_delay(1.0, 2.0)
        csrf = self.get_csrf()
        _human_delay(0.8, 1.5)
        auth_url = self.signin(email, csrf)
        _human_delay(1.0, 2.0)

        need_otp = False
        authorize_retry = 3

        while authorize_retry > 0:
            final_url = self.authorize(auth_url)
            final_path = urlparse(final_url).path
            self._print(f"Authorize → {final_path}")
            _random_delay(1.0, 2.0)

            if "create-account/password" in final_path:
                self._print("全新注册流程...")
                status, data = self.register(email, password)
                if status == 200:
                    need_otp = True
                    break

                self._print(f"Register 失败 ({status}): {data}")
                authorize_retry -= 1
                if authorize_retry > 0:
                    self._print(f"等待 10 秒后重试 Step 3 ({authorize_retry} 次)...")
                    time.sleep(10)
                continue

            if "email-verification" in final_path or "email-otp" in final_path:
                self._print("跳到 OTP 验证阶段")
                need_otp = True
                break

            if "callback" in final_path or "chatgpt.com" in final_url:
                self._print("账号已完成注册")
                return True

            authorize_retry -= 1
            self._print(f"未知跳转: {final_path}, 重试中 ({authorize_retry} 次)...")
            if authorize_retry > 0:
                time.sleep(10)

        if authorize_retry == 0 or not need_otp:
            raise Exception("Step 3 重试耗尽")

        if need_otp:
            _random_delay(1.0, 2.0)
            self.send_otp()
            _random_delay(2.0, 4.0)
            otp_code = self.wait_for_verification_email(
                mail_token, timeout=120, email=email, provider=provider
            )
            if not otp_code:
                raise Exception("未能获取验证码")

            _random_delay(0.8, 1.5)
            status, data = self.validate_otp(otp_code)
            if status != 200:
                self._print("验证码失败，重试...")
                self.send_otp()
                _random_delay(1.0, 2.0)
                otp_code = self.wait_for_verification_email(
                    mail_token, timeout=60, email=email, provider=provider
                )
                if not otp_code:
                    raise Exception("重试后仍未获取验证码")
                _random_delay(0.8, 1.5)
                status, data = self.validate_otp(otp_code)
                if status != 200:
                    raise Exception(f"验证码失败 ({status}): {data}")

            # cfmail 成功标记
            if provider == "cfmail" and self._cfmail_account_name:
                _record_cfmail_success(self._cfmail_account_name)

        _random_delay(1.0, 2.0)
        status, data = self.create_account(name, birthdate)
        if status != 200:
            raise Exception(f"Create account 失败 ({status}): {data}")

        _random_delay(0.2, 0.5)
        try:
            self.callback()
        except Exception as exc:
            self._print(f"[Register] Callback 跳转失败，已忽略: {exc}")
        return True

    def _decode_oauth_session_cookie(self):
        jar = getattr(self.session.cookies, "jar", None)
        if jar is not None:
            cookie_items = list(jar)
        else:
            cookie_items = []

        for c in cookie_items:
            name = getattr(c, "name", "") or ""
            if "oai-client-auth-session" not in name:
                continue
            raw_val = (getattr(c, "value", "") or "").strip()
            if not raw_val:
                continue
            candidates = [raw_val]
            try:
                from urllib.parse import unquote
                decoded = unquote(raw_val)
                if decoded != raw_val:
                    candidates.append(decoded)
            except Exception:
                pass
            for val in candidates:
                try:
                    if (val.startswith('"') and val.endswith('"')) or \
                       (val.startswith("'") and val.endswith("'")):
                        val = val[1:-1]
                    part = val.split(".")[0] if "." in val else val
                    pad = 4 - len(part) % 4
                    if pad != 4:
                        part += "=" * pad
                    raw = base64.urlsafe_b64decode(part)
                    data = json.loads(raw.decode("utf-8"))
                    if isinstance(data, dict):
                        return data
                except Exception:
                    continue
        return None

    def _oauth_allow_redirect_extract_code(self, url: str, referer: str = None):
        headers = self._headers_base(referer, "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")
        headers["Upgrade-Insecure-Requests"] = "1"
        try:
            resp = self.session.get(url, headers=headers, allow_redirects=True,
                                    timeout=30, impersonate=self.impersonate)
            final_url = str(resp.url)
            code = _extract_code_from_url(final_url)
            if code:
                return code
            for r in getattr(resp, "history", []) or []:
                loc = r.headers.get("Location", "")
                code = _extract_code_from_url(loc)
                if code:
                    return code
                code = _extract_code_from_url(str(r.url))
                if code:
                    return code
        except Exception as e:
            maybe_localhost = re.search(r'(https?://localhost[^\s\'"]+)', str(e))
            if maybe_localhost:
                code = _extract_code_from_url(maybe_localhost.group(1))
                if code:
                    return code
        return None

    def _oauth_follow_for_code(self, start_url: str, referer: str = None, max_hops: int = 16):
        headers = self._headers_base(referer, "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")
        headers["Upgrade-Insecure-Requests"] = "1"
        current_url = start_url
        last_url = start_url
        for hop in range(max_hops):
            try:
                resp = self._session_get_with_retry(
                    current_url,
                    step="OAuth Follow",
                    headers=headers,
                    allow_redirects=False,
                    timeout=30,
                    impersonate=self.impersonate,
                )
            except Exception as e:
                maybe_localhost = re.search(r'(https?://localhost[^\s\'\"]+)', str(e))
                if maybe_localhost:
                    code = _extract_code_from_url(maybe_localhost.group(1))
                    if code:
                        return code, maybe_localhost.group(1)
                return None, last_url
            last_url = str(resp.url)
            code = _extract_code_from_url(last_url)
            if code:
                return code, last_url
            if resp.status_code in (301, 302, 303, 307, 308):
                loc = resp.headers.get("Location", "")
                if not loc:
                    return None, last_url
                if loc.startswith("/"):
                    loc = f"{OAUTH_ISSUER}{loc}"
                code = _extract_code_from_url(loc)
                if code:
                    return code, loc
                current_url = loc
                headers["Referer"] = last_url
                _random_delay(0.3, 0.8)
                continue
            return None, last_url
        return None, last_url

    def _oauth_submit_workspace_and_org(self, consent_url: str):
        session_data = self._decode_oauth_session_cookie()
        if not session_data:
            return None
        workspaces = session_data.get("workspaces", [])
        if not workspaces:
            return None
        workspace_id = (workspaces[0] or {}).get("id")
        if not workspace_id:
            return None

        h = self._build_request_headers(
            accept="application/json",
            content_type="application/json",
            origin=OAUTH_ISSUER,
            referer=consent_url,
            fetch_dest="empty",
            fetch_mode="cors",
            fetch_site="same-origin",
            include_trace=True,
            include_device_id=True,
        )

        resp = self.session.post(
            f"{OAUTH_ISSUER}/api/accounts/workspace/select",
            json={"workspace_id": workspace_id}, headers=h,
            allow_redirects=False, timeout=30, impersonate=self.impersonate,
        )
        self._print(f"[OAuth] workspace/select -> {resp.status_code}")

        if resp.status_code in (301, 302, 303, 307, 308):
            loc = resp.headers.get("Location", "")
            if loc.startswith("/"):
                loc = f"{OAUTH_ISSUER}{loc}"
            code = _extract_code_from_url(loc)
            if code:
                return code
            code, _ = self._oauth_follow_for_code(loc, referer=consent_url)
            if not code:
                code = self._oauth_allow_redirect_extract_code(loc, referer=consent_url)
            return code

        if resp.status_code != 200:
            return None

        try:
            ws_data = resp.json()
        except Exception:
            return None

        ws_next = ws_data.get("continue_url", "")
        orgs = ws_data.get("data", {}).get("orgs", [])

        org_id = None
        project_id = None
        if orgs:
            org_id = (orgs[0] or {}).get("id")
            projects = (orgs[0] or {}).get("projects", [])
            if projects:
                project_id = (projects[0] or {}).get("id")

        if org_id:
            org_body = {"org_id": org_id}
            if project_id:
                org_body["project_id"] = project_id
            h_org = dict(h)
            if ws_next:
                h_org["Referer"] = ws_next if ws_next.startswith("http") else f"{OAUTH_ISSUER}{ws_next}"
            resp_org = self.session.post(
                f"{OAUTH_ISSUER}/api/accounts/organization/select",
                json=org_body, headers=h_org, allow_redirects=False,
                timeout=30, impersonate=self.impersonate,
            )
            self._print(f"[OAuth] organization/select -> {resp_org.status_code}")
            if resp_org.status_code in (301, 302, 303, 307, 308):
                loc = resp_org.headers.get("Location", "")
                if loc.startswith("/"):
                    loc = f"{OAUTH_ISSUER}{loc}"
                code = _extract_code_from_url(loc)
                if code:
                    return code
                code, _ = self._oauth_follow_for_code(loc, referer=h_org.get("Referer"))
                if not code:
                    code = self._oauth_allow_redirect_extract_code(loc, referer=h_org.get("Referer"))
                return code
            if resp_org.status_code == 200:
                try:
                    org_data = resp_org.json()
                except Exception:
                    return None
                org_next = org_data.get("continue_url", "")
                if org_next:
                    if org_next.startswith("/"):
                        org_next = f"{OAUTH_ISSUER}{org_next}"
                    code, _ = self._oauth_follow_for_code(org_next, referer=h_org.get("Referer"))
                    if not code:
                        code = self._oauth_allow_redirect_extract_code(org_next, referer=h_org.get("Referer"))
                    return code

        if ws_next:
            if ws_next.startswith("/"):
                ws_next = f"{OAUTH_ISSUER}{ws_next}"
            code, _ = self._oauth_follow_for_code(ws_next, referer=consent_url)
            if not code:
                code = self._oauth_allow_redirect_extract_code(ws_next, referer=consent_url)
            return code

        return None

    def perform_codex_oauth_login_http(self, email: str, password: str, mail_token: str = None,
                                        provider: str = "duckmail", name: str = "OpenAI User",
                                        birthdate: str = "1995-01-01", _allow_restart: bool = True):
        self._print("[OAuth] 开始执行 Codex OAuth 纯协议流程...")
        self._reset_oauth_session()

        code_verifier, code_challenge = _generate_pkce()
        state = secrets.token_urlsafe(24)

        authorize_params = {
            "response_type": "code", "client_id": OAUTH_CLIENT_ID,
            "redirect_uri": OAUTH_REDIRECT_URI,
            "scope": "openid profile email offline_access",
            "code_challenge": code_challenge, "code_challenge_method": "S256",
            "state": state,
            "prompt": "login",
            "id_token_add_organizations": "true",
            "codex_cli_simplified_flow": "true",
        }
        authorize_url = f"{OAUTH_ISSUER}/oauth/authorize?{urlencode(authorize_params)}"

        def _oauth_json_headers(referer: str):
            return self._build_request_headers(
                accept="application/json",
                content_type="application/json",
                origin=OAUTH_ISSUER,
                referer=referer,
                fetch_dest="empty",
                fetch_mode="cors",
                fetch_site="same-origin",
                include_trace=True,
                include_device_id=True,
            )

        def _bootstrap_oauth_session():
            self._print("[OAuth] 1/7 GET /oauth/authorize")
            try:
                headers = self._build_request_headers(
                    accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    referer=f"{self.BASE}/",
                    upgrade_insecure=True,
                    fetch_dest="document",
                    fetch_mode="navigate",
                    fetch_site="cross-site",
                )
                r = self._session_get_with_retry(
                    authorize_url,
                    step="OAuth Authorize",
                    headers=headers,
                    allow_redirects=True,
                    timeout=30,
                    impersonate=self.impersonate,
                )
            except Exception as e:
                self._print(f"[OAuth] /oauth/authorize 异常: {e}")
                return False, ""

            final_url = str(r.url)
            has_login = any(getattr(c, "name", "") == "login_session" for c in self.session.cookies)

            if not has_login:
                oauth2_url = f"{OAUTH_ISSUER}/api/oauth/oauth2/auth"
                try:
                    headers_oauth2 = self._build_request_headers(
                        accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        referer=authorize_url,
                        upgrade_insecure=True,
                        fetch_dest="document",
                        fetch_mode="navigate",
                        fetch_site="same-origin",
                    )
                    r2 = self._session_get_with_retry(
                        oauth2_url,
                        step="OAuth OAuth2",
                        headers=headers_oauth2,
                        params=authorize_params,
                        allow_redirects=True,
                        timeout=30,
                        impersonate=self.impersonate,
                    )
                    final_url = str(r2.url)
                except Exception as e:
                    self._print(f"[OAuth] /api/oauth/oauth2/auth 异常: {e}")
                has_login = any(getattr(c, "name", "") == "login_session" for c in self.session.cookies)

            return has_login, final_url

        def _post_authorize_continue(referer_url: str):
            sentinel_authorize = build_sentinel_token(
                self.session, self.device_id, flow="authorize_continue",
                user_agent=self.ua, sec_ch_ua=self.sec_ch_ua, impersonate=self.impersonate,
                fingerprint=self.fingerprint,
            )
            if not sentinel_authorize:
                self._print("[OAuth] sentinel authorize token 生成失败")
                return None
            headers_continue = _oauth_json_headers(referer_url)
            headers_continue["openai-sentinel-token"] = sentinel_authorize
            try:
                return self.session.post(
                    f"{OAUTH_ISSUER}/api/accounts/authorize/continue",
                    json={"username": {"kind": "email", "value": email}},
                    headers=headers_continue, timeout=30,
                    allow_redirects=False, impersonate=self.impersonate,
                )
            except Exception as e:
                self._print(f"[OAuth] authorize/continue 异常: {e}")
                return None

        has_login_session, authorize_final_url = _bootstrap_oauth_session()
        if not authorize_final_url:
            return None

        _random_delay(1.0, 2.0)
        continue_referer = (authorize_final_url if authorize_final_url.startswith(OAUTH_ISSUER)
                            else f"{OAUTH_ISSUER}/log-in")

        self._print("[OAuth] 2/7 POST /api/accounts/authorize/continue")
        resp_continue = _post_authorize_continue(continue_referer)
        if resp_continue is None:
            self._print("[OAuth] authorize/continue 请求未发出或失败")
            return None

        self._print(f"[OAuth] /authorize/continue -> {resp_continue.status_code}")
        if resp_continue.status_code == 400 and "invalid_auth_step" in (resp_continue.text or ""):
            _random_delay(1.0, 2.0)
            has_login_session, authorize_final_url = _bootstrap_oauth_session()
            if not authorize_final_url:
                return None
            continue_referer = (authorize_final_url if authorize_final_url.startswith(OAUTH_ISSUER)
                                else f"{OAUTH_ISSUER}/log-in")
            resp_continue = _post_authorize_continue(continue_referer)
            if resp_continue is None:
                self._print("[OAuth] authorize/continue 重试失败")
                return None

        if resp_continue.status_code != 200:
            self._print(f"[OAuth] authorize/continue 非200: {resp_continue.status_code}, body={resp_continue.text[:220]}")
            return None

        try:
            continue_data = resp_continue.json()
        except Exception:
            self._print(f"[OAuth] authorize/continue JSON 解析失败: {resp_continue.text[:220]}")
            return None

        continue_url = continue_data.get("continue_url", "")
        page_type = (continue_data.get("page") or {}).get("type", "")
        password_step_required = self._oauth_requires_password_verify(continue_url, page_type)

        if password_step_required:
            self._print("[OAuth] 3/7 POST /api/accounts/password/verify")
            sentinel_pwd = build_sentinel_token(
                self.session, self.device_id, flow="password_verify",
                user_agent=self.ua, sec_ch_ua=self.sec_ch_ua, impersonate=self.impersonate,
                fingerprint=self.fingerprint,
            )
            if not sentinel_pwd:
                self._print("[OAuth] sentinel password token 生成失败")
                return None

            headers_verify = _oauth_json_headers(f"{OAUTH_ISSUER}/log-in/password")
            headers_verify["openai-sentinel-token"] = sentinel_pwd

            try:
                resp_verify = self.session.post(
                    f"{OAUTH_ISSUER}/api/accounts/password/verify",
                    json={"password": password}, headers=headers_verify,
                    timeout=30, allow_redirects=False, impersonate=self.impersonate,
                )
            except Exception as e:
                self._print(f"[OAuth] password/verify 异常: {e}")
                return None

            if resp_verify.status_code == 409 and "invalid_state" in (resp_verify.text or "").lower():
                self._print("[OAuth] password/verify invalid_state, restart OAuth session and retry once")
                if _allow_restart:
                    _random_delay(0.8, 1.4)
                    return self.perform_codex_oauth_login_http(
                        email, password, mail_token=mail_token, provider=provider,
                        name=name, birthdate=birthdate, _allow_restart=False,
                    )
                return None

            if resp_verify.status_code != 200:
                self._print(f"[OAuth] password/verify 非200: {resp_verify.status_code}, body={resp_verify.text[:220]}")
                return None

            try:
                verify_data = resp_verify.json()
            except Exception:
                self._print(f"[OAuth] password/verify JSON 解析失败: {resp_verify.text[:220]}")
                return None

            continue_url = verify_data.get("continue_url", "") or continue_url
            page_type = (verify_data.get("page") or {}).get("type", "") or page_type
        else:
            self._print(f"[OAuth] 3/7 skip password/verify, page={page_type or '-'}, continue_url={str(continue_url)[:80]}")

        need_oauth_otp = (
            page_type == "email_otp_verification"
            or "email-verification" in (continue_url or "")
            or "email-otp" in (continue_url or "")
        )

        if need_oauth_otp:
            self._print("[OAuth] 4/7 检测到邮箱 OTP 验证")
            if not mail_token:
                self._print("[OAuth] OAuth 阶段需要邮箱 OTP，但未提供 mail_token")
                return None

            headers_otp = _oauth_json_headers(f"{OAUTH_ISSUER}/email-verification")
            tried_codes: set = set()
            otp_success = False
            otp_deadline = time.time() + 120

            while time.time() < otp_deadline and not otp_success:
                # 根据 provider 选择邮件拉取方式
                candidate_codes = []
                if provider == "cfmail":
                    messages = self._fetch_emails_cfmail(mail_token)
                    for msg in messages[:12]:
                        msg_id = str(msg.get("id") or msg.get("createdAt") or "").strip()
                        if not msg_id:
                            continue
                        recipient = str(msg.get("address") or "").strip().lower()
                        if recipient and recipient != email.strip().lower():
                            continue
                        raw = str(msg.get("raw") or "")
                        metadata = msg.get("metadata") or {}
                        content = "\n".join([recipient, raw, json.dumps(metadata, ensure_ascii=False)])
                        if "openai" not in content.lower():
                            continue
                        for pattern in [
                            r"Subject:\s*Your ChatGPT code is\s*(\d{6})",
                            r"Your ChatGPT code is\s*(\d{6})",
                            r"temporary verification code to continue:\s*(\d{6})",
                            r"(?<![#&])\b(\d{6})\b",
                        ]:
                            m = re.search(pattern, content, re.I | re.S)
                            if m and m.group(1) not in tried_codes:
                                candidate_codes.append(m.group(1))
                                break
                elif provider == "tempmail_lol":
                    messages = self._fetch_emails_tempmail_lol(mail_token) or []
                    for msg in messages[:20]:
                        content = " ".join([
                            str(msg.get("subject") or ""),
                            str(msg.get("body") or ""),
                            str(msg.get("html") or ""),
                            str(msg.get("from") or ""),
                        ])
                        if "openai" not in content.lower() and "chatgpt" not in content.lower():
                            continue
                        code = self._extract_verification_code(content)
                        if code and code not in tried_codes:
                            candidate_codes.append(code)
                else:
                    messages = self._fetch_emails_duckmail(mail_token) or []
                    for msg in messages[:12]:
                        msg_id = msg.get("id") or msg.get("@id")
                        if not msg_id:
                            continue
                        detail = self._fetch_email_detail_duckmail(mail_token, msg_id)
                        if not detail:
                            continue
                        content = detail.get("text") or detail.get("html") or ""
                        code = self._extract_verification_code(content)
                        if code and code not in tried_codes:
                            candidate_codes.append(code)

                if not candidate_codes:
                    elapsed = int(120 - max(0, otp_deadline - time.time()))
                    self._print(f"[OAuth] OTP 等待中... ({elapsed}s/120s)")
                    time.sleep(2)
                    continue

                for otp_code in candidate_codes:
                    tried_codes.add(otp_code)
                    self._print(f"[OAuth] 尝试 OTP: {otp_code}")
                    try:
                        resp_otp = self.session.post(
                            f"{OAUTH_ISSUER}/api/accounts/email-otp/validate",
                            json={"code": otp_code}, headers=headers_otp,
                            timeout=30, allow_redirects=False, impersonate=self.impersonate,
                        )
                    except Exception as e:
                        self._print(f"[OAuth] email-otp/validate 异常: {e}")
                        continue
                    if resp_otp.status_code != 200:
                        continue
                    try:
                        otp_data = resp_otp.json()
                    except Exception:
                        continue
                    continue_url = otp_data.get("continue_url", "") or continue_url
                    page_type = (otp_data.get("page") or {}).get("type", "") or page_type
                    otp_success = True
                    break

                if not otp_success:
                    time.sleep(2)

            if not otp_success:
                self._print(f"[OAuth] OAuth 阶段 OTP 验证失败")
                return None

        needs_about_you = (
            page_type == "about_you"
            or "/about-you" in (continue_url or "")
        )
        if needs_about_you:
            self._print("[OAuth] 4b/7 检测到 about-you，需提交账户信息")
            for ay_retry in range(3):
                h_ay = _oauth_json_headers(f"{OAUTH_ISSUER}/about-you")
                sen_ay = build_sentinel_token(
                    self.session, self.device_id, flow="about_you",
                    user_agent=self.ua, sec_ch_ua=self.sec_ch_ua, impersonate=self.impersonate,
                    fingerprint=self.fingerprint,
                )
                if sen_ay:
                    h_ay["openai-sentinel-token"] = sen_ay
                try:
                    resp_ay = self.session.post(
                        f"{OAUTH_ISSUER}/api/accounts/create_account",
                        json={"name": name, "birthdate": birthdate},
                        headers=h_ay, timeout=30, allow_redirects=False,
                        impersonate=self.impersonate,
                    )
                    self._print(f"[OAuth] about-you POST -> {resp_ay.status_code}")
                    if resp_ay.status_code == 200:
                        try:
                            ay_d = resp_ay.json()
                            new_cont = ay_d.get("continue_url", "")
                            new_page = (ay_d.get("page") or {}).get("type", "")
                            self._print(f"[OAuth] about-you JSON: continue_url={str(new_cont)[:60]}, page={new_page}")
                            if new_cont:
                                continue_url = new_cont
                                if new_cont.startswith("/"):
                                    new_cont = f"{OAUTH_ISSUER}{new_cont}"
                                self._oauth_follow_for_code(new_cont, referer=f"{OAUTH_ISSUER}/about-you")
                            if new_page:
                                page_type = new_page
                        except Exception:
                            pass
                        break
                    elif resp_ay.status_code in (301, 302, 303, 307, 308):
                        loc = resp_ay.headers.get("Location", "")
                        if loc.startswith("/"):
                            loc = f"{OAUTH_ISSUER}{loc}"
                        self._print(f"[OAuth] about-you redirect: {str(loc)[:100]}")
                        self._oauth_follow_for_code(loc, referer=f"{OAUTH_ISSUER}/about-you")
                        if loc:
                            continue_url = loc
                            page_type = ""
                        break
                    else:
                        self._print(f"[OAuth] about-you 非200: {resp_ay.text[:150]}")
                        if "already" in resp_ay.text.lower():
                            self._print("[OAuth] about-you: 账号已存在，视为成功，继续")
                            break
                        if ay_retry < 2:
                            time.sleep(1.5)
                            continue
                except Exception as e:
                    self._print(f"[OAuth] about-you POST 异常: {e}")
                    if ay_retry < 2:
                        time.sleep(1.5)
                        continue
                break
            time.sleep(0.5)

        code = None
        consent_url = continue_url
        if consent_url and consent_url.startswith("/"):
            consent_url = f"{OAUTH_ISSUER}{consent_url}"
        if not consent_url and "consent" in page_type:
            consent_url = f"{OAUTH_ISSUER}/sign-in-with-chatgpt/codex/consent"
        if consent_url:
            code = _extract_code_from_url(consent_url)

        if not code and consent_url:
            self._print("[OAuth] 5/7 跟随 continue_url 提取 code")
            code, _ = self._oauth_follow_for_code(consent_url, referer=f"{OAUTH_ISSUER}/log-in/password")

        consent_hint = (
                ("consent" in (consent_url or ""))
                or ("sign-in-with-chatgpt" in (consent_url or ""))
                or ("workspace" in (consent_url or ""))
                or ("organization" in (consent_url or ""))
                or ("consent" in page_type)
                or ("organization" in page_type)
        )

        if not code and consent_hint:
            if not consent_url:
                consent_url = f"{OAUTH_ISSUER}/sign-in-with-chatgpt/codex/consent"
            self._print("[OAuth] 6/7 执行 workspace/org 选择")
            code = self._oauth_submit_workspace_and_org(consent_url)

        if not code:
            fallback_consent = f"{OAUTH_ISSUER}/sign-in-with-chatgpt/codex/consent"
            self._print("[OAuth] 6/7 回退 consent 路径重试")
            code = self._oauth_submit_workspace_and_org(fallback_consent)
            if not code:
                code, _ = self._oauth_follow_for_code(fallback_consent, referer=f"{OAUTH_ISSUER}/log-in/password")

        if not code:
            self._print("[OAuth] 未获取到 authorization code")
            return None

        _random_delay(0.5, 1.0)
        self._print("[OAuth] 7/7 POST /oauth/token")
        token_headers = self._headers_base(OAUTH_ISSUER)
        token_headers["Content-Type"] = "application/x-www-form-urlencoded"
        token_resp = self.session.post(
            f"{OAUTH_ISSUER}/oauth/token",
            headers=token_headers,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": OAUTH_REDIRECT_URI,
                "client_id": OAUTH_CLIENT_ID,
                "code_verifier": code_verifier,
            },
            timeout=60,
            impersonate=self.impersonate,
        )
        self._print(f"[OAuth] /oauth/token -> {token_resp.status_code}")

        if token_resp.status_code != 200:
            self._print(f"[OAuth] token 交换失败: {token_resp.status_code} {token_resp.text[:200]}")
            return None

        try:
            data = token_resp.json()
        except Exception:
            self._print("[OAuth] token 响应解析失败")
            return None

        if not data.get("access_token"):
            self._print("[OAuth] token 响应缺少 access_token")
            return None

        self._print("[OAuth] Codex Token 获取成功")
        return data

    # ==================== 并发批量注册 ====================

def _register_one(idx, total, proxy, output_file):
    """单个注册任务，根据 MAIL_PROVIDER 选择邮箱服务"""
    reg = None
    try:
        reg = ChatGPTRegister(proxy=proxy, tag=f"{idx}")
        provider = MAIL_PROVIDER

        # 根据邮箱服务创建临时邮箱
        if provider == "cfmail":
            reg._print("[cfmail] 创建 CF 自建邮箱...")
            email, email_pwd, mail_token = reg.create_cfmail_email()
        elif provider == "tempmail_lol":
            reg._print("[tempmail_lol] 创建临时邮箱...")
            email, email_pwd, mail_token = reg.create_tempmail_lol_email()
        else:
            reg._print("[DuckMail] 创建临时邮箱...")
            if not DUCKMAIL_BEARER:
                raise Exception("DUCKMAIL_BEARER 未设置，请在 config.json 中配置或改用 cfmail/tempmail_lol")
            email, email_pwd, mail_token = reg.create_temp_email()

        tag = email.split("@")[0]
        reg.tag = tag

        chatgpt_password = _generate_password()
        name = _random_name()
        birthdate = _random_birthdate()

        with _print_lock:
            print(f"\n{'=' * 60}")
            print(f"  [{idx}/{total}] 注册: {email}")
            print(f"  邮箱服务: {provider}")
            print(f"  ChatGPT密码: {chatgpt_password}")
            if email_pwd:
                print(f"  邮箱密码: {email_pwd}")
            print(f"  姓名: {name} | 生日: {birthdate}")
            print(f"{'=' * 60}")

        # 执行注册流程
        reg.run_register(email, chatgpt_password, name, birthdate, mail_token, provider=provider)

        # OAuth（可选）
        oauth_ok = True
        if ENABLE_OAUTH:
            reg._print("[OAuth] 开始获取 Codex Token...")
            tokens = reg.perform_codex_oauth_login_http(
                email, chatgpt_password, mail_token=mail_token, provider=provider,
                name=name, birthdate=birthdate,
            )
            oauth_ok = bool(tokens and tokens.get("access_token"))
            if oauth_ok:
                _save_codex_tokens(email, tokens)
                reg._print("[OAuth] Token 已保存")
            else:
                msg = "OAuth 获取失败"
                if OAUTH_REQUIRED:
                    raise Exception(f"{msg}（oauth_required=true）")
                reg._print(f"[OAuth] {msg}（按配置继续）")

        # 线程安全写入结果
        with _file_lock:
            _ensure_parent_dir(output_file)
            with open(output_file, "a", encoding="utf-8") as out:
                line = f"{email}----{chatgpt_password}"
                if email_pwd:
                    line += f"----{email_pwd}"
                line += f"----oauth={'ok' if oauth_ok else 'fail'}\n"
                out.write(line)

        with _print_lock:
            print(f"\n[OK] [{tag}] {email} 注册成功!")
        return True, email, None

    except Exception as e:
        error_msg = str(e)
        with _print_lock:
            print(f"\n[FAIL] [{idx}] 注册失败: {error_msg}")
            traceback.print_exc()
        return False, None, error_msg

def run_batch(total_accounts: int = 3, output_file="registered_accounts.txt",
              max_workers=3, proxy=None, cpa_cleanup=None, cpa_upload_every_n: int = 3):
    """并发批量注册"""
    total_accounts = max(1, int(total_accounts or 1))
    max_workers = max(1, int(max_workers or 1))
    provider = MAIL_PROVIDER
    output_file = _resolve_output_path(output_file)

    # 检查邮箱服务配置
    if provider == "cfmail":
        if not CFMAIL_ACCOUNTS:
            print(f"❌ 错误: mail_provider=cfmail 但未找到可用的 cfmail 配置")
            print(f"   请检查配置文件: {_CFMAIL_CONFIG_PATH}")
            return
    elif provider == "duckmail":
        if not DUCKMAIL_BEARER:
            print("❌ 错误: mail_provider=duckmail 但未设置 DUCKMAIL_BEARER")
            print("   请在 config.json 中设置 duckmail_bearer，或将 mail_provider 改为 cfmail/tempmail_lol")
            return
    elif provider != "tempmail_lol":
        print(f"❌ 错误: 不支持的 mail_provider={provider}")
        print("   可选值: duckmail / cfmail / tempmail_lol")
        return

    actual_workers = max(1, min(max_workers, total_accounts))
    print(f"\n{'#' * 60}")
    print(f"  ChatGPT 批量自动注册")
    print(f"  注册数量: {total_accounts} | 并发数: {actual_workers}")
    print(f"  邮箱服务: {provider}")
    if provider == "cfmail":
        cfmail_names = ", ".join(a.name for a in CFMAIL_ACCOUNTS)
        print(f"  cfmail 配置: {cfmail_names}")
        print(f"  cfmail 模式: {CFMAIL_PROFILE_MODE}")
    elif provider == "duckmail":
        print(f"  DuckMail: {DUCKMAIL_API_BASE}")
    elif provider == "tempmail_lol":
        print(f"  TempMail.lol: {TEMPMAIL_LOL_API_BASE}")
    print(f"  OAuth: {'开启' if ENABLE_OAUTH else '关闭'} | required: {'是' if OAUTH_REQUIRED else '否'}")
    if ENABLE_OAUTH:
        print(f"  Token输出: {TOKEN_JSON_DIR}/, {AK_FILE}, {RK_FILE}")
    print(f"  CPA分批上传: 每 {max(1, int(cpa_upload_every_n))} 个成功账号触发一次")
    print(f"  输出文件: {output_file}")
    print(f"{'#' * 60}\n")

    # 注册前清理 CPA 无效号
    do_cleanup = cpa_cleanup if cpa_cleanup is not None else CPA_CLEANUP_ENABLED
    if do_cleanup and UPLOAD_API_URL:
        _run_cpa_cleanup_before_register()

    success_count = 0
    fail_count = 0
    completed_count = 0
    start_time = time.time()
    upload_every_n = max(1, int(cpa_upload_every_n or 1))
    since_last_upload = 0

    # 初始化底部进度条
    _render_apt_like_progress(completed_count, total_accounts, success_count, fail_count, start_time)

    with ThreadPoolExecutor(max_workers=actual_workers) as executor:
        futures = {}
        for idx in range(1, total_accounts + 1):
            future = executor.submit(_register_one, idx, total_accounts, proxy, output_file)
            futures[future] = idx

        for future in as_completed(futures):
            idx = futures[future]
            try:
                ok, email, err = future.result()
                if ok:
                    success_count += 1
                    since_last_upload += 1
                    if UPLOAD_API_URL and since_last_upload >= upload_every_n:
                        print(f"\n[CPA] 达到分批上传阈值: {since_last_upload}/{upload_every_n}，开始上传...")
                        _upload_all_tokens_to_cpa()
                        since_last_upload = 0
                else:
                    fail_count += 1
                    print(f"  [账号 {idx}] 失败: {err}")
            except Exception as e:
                fail_count += 1
                with _print_lock:
                    print(f"[FAIL] 账号 {idx} 线程异常: {e}")
            finally:
                completed_count += 1
                _render_apt_like_progress(completed_count, total_accounts, success_count, fail_count, start_time)

    # 结束进度条占用行
    with _print_lock:
        print()

    elapsed = time.time() - start_time
    avg = elapsed / total_accounts if total_accounts else 0
    print(f"\n{'#' * 60}")
    print(f"  注册完成! 耗时 {elapsed:.1f} 秒")
    print(f"  总数: {total_accounts} | 成功: {success_count} | 失败: {fail_count}")
    print(f"  平均速度: {avg:.1f} 秒/个")
    if success_count > 0:
        print(f"  结果文件: {output_file}")
    print(f"{'#' * 60}")

    if success_count > 0:
        if UPLOAD_API_URL and since_last_upload > 0:
            print(f"\n[CPA] 收尾上传剩余 {since_last_upload} 个成功账号对应 token...")
        _upload_all_tokens_to_cpa()
    return success_count, fail_count

def _parse_positive_int_cli_arg(flag_name: str, argv=None) -> Optional[int]:
    args = list(sys.argv[1:] if argv is None else argv)
    for index, arg in enumerate(args):
        value = None
        if arg == flag_name:
            if index + 1 >= len(args):
                raise ValueError(f"{flag_name} 缺少参数值")
            value = str(args[index + 1]).strip()
        elif arg.startswith(flag_name + "="):
            value = arg.split("=", 1)[1].strip()

        if value is None:
            continue
        if value.isdigit() and int(value) > 0:
            return int(value)
        raise ValueError(f"{flag_name} 需要传入大于 0 的整数，当前值: {value!r}")
    return None


def _has_cli_flag(flag_name: str, argv=None) -> bool:
    args = list(sys.argv[1:] if argv is None else argv)
    return flag_name in args


def _pause_before_exit_if_needed() -> None:
    if not getattr(sys, "frozen", False):
        return
    if _has_cli_flag("--no-pause"):
        return
    if os.environ.get("NCS_NO_PAUSE", "").strip().lower() in {"1", "true", "yes", "y", "on"}:
        return
    try:
        input("\n按 Enter 键退出...")
    except EOFError:
        pass
    except KeyboardInterrupt:
        pass


def main():
    try:
        cli_total_accounts = _parse_positive_int_cli_arg("--count")
    except ValueError as e:
        print(f"\n❌ 参数错误: {e}")
        return

    print("=" * 60)
    print("  ChatGPT 批量自动注册工具")
    print(f"  邮箱服务: {MAIL_PROVIDER}")
    print("=" * 60)

    provider = MAIL_PROVIDER

    # 检查配置
    if provider == "cfmail":
        if not CFMAIL_ACCOUNTS:
            print(f"\n⚠️  警告: mail_provider=cfmail 但未找到可用配置")
            print(f"   配置文件: {_CFMAIL_CONFIG_PATH}")
            print(f"   请参考 zhuce5_cfmail_accounts.json 格式补充配置")
            print("\n   按 Enter 继续尝试运行 (可能会失败)...")
            input()
        else:
            cfmail_names = ", ".join(a.name for a in CFMAIL_ACCOUNTS)
            print(f"\n[Info] cfmail 配置已加载: {cfmail_names}")
    elif provider == "duckmail":
        if not DUCKMAIL_BEARER:
            print("\n⚠️  警告: 未设置 DUCKMAIL_BEARER")
            print("   请编辑 config.json 设置 duckmail_bearer，或将 mail_provider 改为 cfmail/tempmail_lol")
            print("\n   按 Enter 继续尝试运行 (可能会失败)...")
            input()
    elif provider == "tempmail_lol":
        print(f"\n[Info] TempMail.lol 已启用: {TEMPMAIL_LOL_API_BASE}")
    else:
        print(f"\n❌ 错误: 不支持的 mail_provider={provider}")
        print("   可选值: duckmail / cfmail / tempmail_lol")
        return

    # 代理配置
    proxy = DEFAULT_PROXY
    if proxy:
        print(f"[Info] 检测到默认代理: {proxy}")
        use_default = input("使用此代理? (Y/n): ").strip().lower()
        if use_default == "n":
            proxy = input("输入代理地址 (留空=不使用代理): ").strip() or None
    else:
        env_proxy = (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
                     or os.environ.get("ALL_PROXY") or os.environ.get("all_proxy"))
        if env_proxy:
            print(f"[Info] 检测到环境变量代理: {env_proxy}")
            use_env = input("使用此代理? (Y/n): ").strip().lower()
            proxy = None if use_env == "n" else env_proxy
            if use_env == "n":
                proxy = input("输入代理地址 (留空=不使用代理): ").strip() or None
        else:
            proxy = input("输入代理地址 (如 http://127.0.0.1:7890，留空=不使用代理): ").strip() or None

    print(f"[Info] {'使用代理: ' + proxy if proxy else '不使用代理'}")

    # 启动前网络预检（可选）
    preflight_input = input("\n执行启动前连通性预检? (Y/n): ").strip().lower()
    if preflight_input != "n":
        if not _quick_preflight(proxy=proxy, provider=provider):
            print("\n⚠️  预检失败，按 Enter 退出；输入 c 可继续强制运行")
            action = input("继续? (c/Enter): ").strip().lower()
            if action != "c":
                return

    # CPA 清理
    cpa_cleanup = False
    if UPLOAD_API_URL:
        cleanup_input = input("\n注册前清理 CPA 无效号? (Y/n): ").strip().lower()
        cpa_cleanup = cleanup_input != "n"

    # 注册数量
    if cli_total_accounts is not None:
        total_accounts = cli_total_accounts
        print(f"[Info] 已通过启动参数指定注册数量: {total_accounts}")
    else:
        count_input = input(f"\n注册账号数量 (默认 {DEFAULT_TOTAL_ACCOUNTS}): ").strip()
        total_accounts = (int(count_input) if count_input.isdigit() and int(count_input) > 0
                          else DEFAULT_TOTAL_ACCOUNTS)

    workers_input = input("并发数 (默认 3): ").strip()
    max_workers = int(workers_input) if workers_input.isdigit() and int(workers_input) > 0 else 3

    upload_n_input = input(f"每成功多少个账号触发 CPA 上传 (默认 {CPA_UPLOAD_EVERY_N}): ").strip()
    cpa_upload_every_n = (int(upload_n_input)
                          if upload_n_input.isdigit() and int(upload_n_input) > 0
                          else CPA_UPLOAD_EVERY_N)

    run_batch(total_accounts=total_accounts, output_file=DEFAULT_OUTPUT_FILE,
              max_workers=max_workers, proxy=proxy, cpa_cleanup=cpa_cleanup,
              cpa_upload_every_n=cpa_upload_every_n)

if __name__ == "__main__":
    try:
        main()
    finally:
        _pause_before_exit_if_needed()
