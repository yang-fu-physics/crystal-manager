# -*- coding: utf-8 -*-
"""Microsoft To Do 集成模块 — 烧制结束时间提醒"""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from contextlib import closing
import json
import logging
from datetime import datetime

import msal
from msal.exceptions import MsalError
import requests as http_requests

import config

logger = logging.getLogger(__name__)

# ============================================================
# MSAL Token Cache (持久化到文件)
# ============================================================

_cache_lock = Lock()


def _save_cache(cache):
    if not cache.has_state_changed:
        return
    path = Path(config.MS_TOKEN_CACHE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(cache.serialize())
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


class CacheError(ValueError):
    """Existing credentials require explicit operator cleanup."""


def _get_msal_app(cache=None):
    if cache is None:
        cache = msal.SerializableTokenCache()
        path = Path(config.MS_TOKEN_CACHE_PATH)
        try:
            contents = path.read_text(encoding='utf-8')
            data = json.loads(contents)
            if not isinstance(data, dict) or not isinstance(data.get('Account', {}), dict):
                raise ValueError('Invalid cache structure')
            if any(not isinstance(entry, dict) or not entry.get('home_account_id')
                   for entry in data.get('Account', {}).values()):
                raise ValueError('Invalid cached account')
            cache.deserialize(contents)
        except FileNotFoundError:
            logger.debug('Microsoft cache not yet created')
        except (OSError, ValueError) as exc:
            logger.warning('Microsoft cache unreadable (%s)', type(exc).__name__)
            raise CacheError('请先断开异常缓存') from exc
    return msal.ConfidentialClientApplication(
        client_id=config.MS_CLIENT_ID,
        client_credential=config.MS_CLIENT_SECRET,
        authority=config.MS_AUTHORITY,
        token_cache=cache,
    )


# ============================================================
# OAuth2 Flow
# ============================================================

def is_configured():
    """检查是否已配置 MS Client ID 和 Secret"""
    return bool(getattr(config, "MS_CLIENT_ID", "") and getattr(config, "MS_CLIENT_SECRET", ""))


def get_auth_url(state=None):
    """生成 Microsoft 登录 URL"""
    app = _get_msal_app(msal.SerializableTokenCache())
    result = app.get_authorization_request_url(
        scopes=config.MS_SCOPES,
        redirect_uri=config.MS_REDIRECT_URI,
        state=state,
    )
    return result


def acquire_token_by_code(code):
    """用授权码换取 access token"""
    cache = msal.SerializableTokenCache()
    app = _get_msal_app(cache)
    result = app.acquire_token_by_authorization_code(
        code, scopes=config.MS_SCOPES, redirect_uri=config.MS_REDIRECT_URI,
    )
    accounts = app.get_accounts()
    if "access_token" not in result or len(accounts) != 1 or not accounts[0].get('home_account_id'):
        logger.warning("Microsoft authorization rejected (token missing or invalid account)")
        return False, "授权失败"
    with _cache_lock:
        try:
            previous = _get_msal_app().get_accounts()
        except CacheError:
            return False, "请先断开异常缓存"
        if previous and (len(previous) != 1 or
                         previous[0].get('home_account_id') != accounts[0]['home_account_id']):
            return False, "请先断开已有账户"
        _save_cache(cache)
    return True, None


def get_access_token():
    """串行刷新，避免断开连接后旧缓存被写回。"""
    with _cache_lock:
        try:
            app = _get_msal_app()
        except CacheError:
            return None
        accounts = app.get_accounts()
        if len(accounts) != 1:
            return None
        result = app.acquire_token_silent(scopes=config.MS_SCOPES, account=accounts[0])
        _save_cache(app.token_cache)
    if result and 'access_token' in result:
        return result['access_token']
    logger.warning("无法刷新 Microsoft access token，需要重新授权")
    return None


def is_connected():
    return connection_status()['connected']


def connection_status():
    if not is_configured():
        return dict(configured=False, connected=False, needs_reset=False)
    with _cache_lock:
        try:
            accounts = _get_msal_app().get_accounts()
        except CacheError:
            return dict(configured=True, connected=False, needs_reset=True)
    connected = len(accounts) == 1 and bool(accounts[0].get('home_account_id'))
    return dict(configured=True, connected=connected, needs_reset=bool(accounts) and not connected)


def disconnect():
    with _cache_lock:
        Path(config.MS_TOKEN_CACHE_PATH).unlink(missing_ok=True)
    logger.info("已断开 Microsoft To Do 连接")


# ============================================================
# Microsoft Graph API — To Do Tasks
# ============================================================

GRAPH_BASE = "https://graph.microsoft.com/v1.0"


def _get_default_task_list_id(token):
    """获取默认的 To Do 任务列表 ID"""
    headers = {"Authorization": f"Bearer {token}"}
    resp = http_requests.get(f"{GRAPH_BASE}/me/todo/lists", headers=headers, timeout=15)
    resp.raise_for_status()
    lists = resp.json().get("value", [])
    if not lists:
        return None
    # 查找 wellknownListName == "defaultList"，否则用第一个
    for lst in lists:
        if lst.get("wellknownListName") == "defaultList":
            return lst["id"]
    return lists[0]["id"]


def create_todo_task(token, list_id, sample_id, sintering_end, target_product=""):
    """创建一个 To Do 任务并设置提醒

    Args:
        token: access token
        list_id: 任务列表 ID
        sample_id: 样品编号
        sintering_end: 烧制结束时间字符串 (如 "2026-04-18 14:30  周六")

    Returns:
        task_id: 创建的任务 ID
    """
    reminder_dt = _parse_sintering_end(sintering_end)
    if not reminder_dt:
        logger.warning(f"无法解析烧制结束时间: {sintering_end}")
        return None

    task_body = {
        "title": f"样品 {sample_id} {target_product} 烧制".strip(),
        "body": {
            "content": f"样品 {sample_id} 的烧制预计在此时间完成，请及时处理。",
            "contentType": "text",
        },
        "isReminderOn": True,
        "reminderDateTime": {
            "dateTime": reminder_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "timeZone": "China Standard Time",
        },
        "dueDateTime": {
            "dateTime": reminder_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "timeZone": "China Standard Time",
        },
    }

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    resp = http_requests.post(
        f"{GRAPH_BASE}/me/todo/lists/{list_id}/tasks",
        headers=headers,
        json=task_body,
        timeout=15,
    )
    resp.raise_for_status()
    task = resp.json()
    logger.info(f"已创建 To Do 任务: {task['id']} (样品 {sample_id})")
    return task["id"]


def update_todo_task(token, list_id, task_id, sample_id, sintering_end, target_product=""):
    """更新已有的 To Do 任务的提醒时间

    Returns:
        True if successful
    """
    reminder_dt = _parse_sintering_end(sintering_end)
    if not reminder_dt:
        logger.warning(f"无法解析烧制结束时间: {sintering_end}")
        return False

    patch_body = {
        "title": f"样品 {sample_id} {target_product} 烧制".strip(),
        "isReminderOn": True,
        "reminderDateTime": {
            "dateTime": reminder_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "timeZone": "China Standard Time",
        },
        "dueDateTime": {
            "dateTime": reminder_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "timeZone": "China Standard Time",
        },
        # 更新时确保任务未完成，否则提醒不会触发
        "status": "notStarted",
    }

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    resp = http_requests.patch(
        f"{GRAPH_BASE}/me/todo/lists/{list_id}/tasks/{task_id}",
        headers=headers,
        json=patch_body,
        timeout=15,
    )
    resp.raise_for_status()
    logger.info(f"已更新 To Do 任务: {task_id} (样品 {sample_id})")
    return True


def delete_todo_task(token, list_id, task_id):
    """删除一个 To Do 任务"""
    headers = {"Authorization": f"Bearer {token}"}
    resp = http_requests.delete(
        f"{GRAPH_BASE}/me/todo/lists/{list_id}/tasks/{task_id}",
        headers=headers,
        timeout=15,
    )
    # 404 is fine (task may have been manually deleted)
    if resp.status_code == 404:
        return True
    resp.raise_for_status()
    return True


# ============================================================
# 高级接口: 创建或更新 To Do 任务
# ============================================================

# Graph 响应格式、授权配置和 MSAL 调用异常只影响提醒，不改变已经提交的样品结果。
TODO_ERRORS = (http_requests.exceptions.RequestException, MsalError, OSError, ValueError,
               KeyError, TypeError, AttributeError, RuntimeError)


def create_or_update_todo(sample_id, sintering_end, db_module, target_product=""):
    """根据烧制结束时间创建或更新 Microsoft To Do 任务

    Args:
        sample_id: 样品编号
        sintering_end: 烧制结束时间字符串
        db_module: models 模块引用（用于读写 todo_tasks 表）
        target_product: 目标材料名称

    Returns:
        (success: bool, message: str)
    """
    try:
        if not is_connected():
            return False, "未连接 Microsoft To Do"
        token = get_access_token()
        if not token:
            return False, "Microsoft token 已过期，请重新授权"
        list_id = _get_default_task_list_id(token)
        if not list_id:
            return False, "未找到 To Do 任务列表"

        existing = db_module.get_todo_task(sample_id)

        if existing:
            try:
                update_todo_task(token, list_id, existing["task_id"], sample_id, sintering_end, target_product)
            except http_requests.exceptions.HTTPError as e:
                if e.response is not None and e.response.status_code == 404:
                    task_id = create_todo_task(token, list_id, sample_id, sintering_end, target_product)
                    if task_id:
                        db_module.upsert_todo_task(sample_id, task_id, sintering_end)
                else:
                    raise
            else:
                db_module.upsert_todo_task(sample_id, existing["task_id"], sintering_end)
        else:
            task_id = create_todo_task(token, list_id, sample_id, sintering_end, target_product)
            if task_id:
                db_module.upsert_todo_task(sample_id, task_id, sintering_end)

        return True, "已同步到 Microsoft To Do"

    except TODO_ERRORS:
        logger.exception("样品 %s 的 To Do 同步失败", sample_id)
        return False, "样品已保存，但 To Do 同步失败，请检查提醒"


def remove_sample_todo(sample_id, db_module):
    """撤销新建或新增烧制时间时，取消已同步的提醒。"""
    existing = db_module.get_todo_task(sample_id)
    if existing is None:
        return True, ''
    try:
        if not is_connected():
            return False, '样品已撤销，但未连接 Microsoft To Do，请手动取消该样品的提醒'
        token = get_access_token()
        if not token:
            return False, '样品已撤销，但 Microsoft token 已过期，请手动取消该样品的提醒'
        list_id = _get_default_task_list_id(token)
        if not list_id:
            return False, '样品已撤销，但未找到 To Do 任务列表，请手动取消该样品的提醒'
        delete_todo_task(token, list_id, existing['task_id'])
    except TODO_ERRORS:
        logger.exception("撤销样品 %s 后取消 To Do 提醒失败", sample_id)
        return False, '样品已撤销，但取消 To Do 提醒失败，请手动检查提醒'
    db_module.delete_todo_task(sample_id, existing['task_id'])
    return True, '已取消 Microsoft To Do 提醒'


def sync_growing_tasks(db_module):
    """同步生长中样品的 To Do 任务状态，如果任务在 To Do 中已完成，则更新样品状态为 生长完成(4)"""
    newly_completed = []
    if not is_connected(): return newly_completed
    token = get_access_token()
    if not token: return newly_completed
    list_id = _get_default_task_list_id(token)
    if not list_id: return newly_completed

    with closing(db_module.get_db()) as conn:
        tasks = conn.execute(
            """SELECT s.id, t.task_id, s.is_successful, s.sintering_start, s.sintering_duration
               FROM samples s JOIN todo_tasks t ON t.sample_id=s.id
               WHERE s.is_successful IN (2,3)""").fetchall()

    headers = {"Authorization": f"Bearer {token}"}
    for sample_id, task_id, status, start, duration in tasks:
        phase = db_module.sintering_status(start, duration, config.get_local_now())
        if (status if phase is None else phase) != 3:
            continue
        try:
            resp = http_requests.get(
                f"{GRAPH_BASE}/me/todo/lists/{list_id}/tasks/{task_id}", headers=headers, timeout=10)
            if resp.status_code != 200 or resp.json().get("status") != "completed":
                continue
        except (http_requests.exceptions.RequestException, ValueError, AttributeError):
            logger.exception("查询样品 %s 的 To Do 状态失败", sample_id)
            continue

        # 网络请求期间不持有数据库写锁，写回前再次确认任务仍属于这个样品。
        with db_module.transaction() as conn:
            updated = conn.execute(
                """UPDATE samples SET is_successful=4 WHERE id=? AND is_successful=?
                   AND sintering_start IS ? AND sintering_duration IS ?
                   AND EXISTS (SELECT 1 FROM todo_tasks WHERE sample_id=? AND task_id=?)""",
                (sample_id, status, start, duration, sample_id, task_id))
            if updated.rowcount:
                newly_completed.append(sample_id)
    return newly_completed

# ============================================================
# 工具函数
# ============================================================

def _parse_sintering_end(sintering_end_str):
    """解析烧制结束时间字符串为 datetime 对象

    支持格式:
    - "2026-04-18 14:30  周六"
    - "2026-04-18T14:30"
    - "2026-04-18 14:30"
    """
    if not sintering_end_str:
        return None

    s = sintering_end_str.strip()
    # 移除末尾可能的星期信息（如 "  周六"）
    for weekday in ["周一", "周二", "周三", "周四", "周五", "周六", "周日",
                     "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]:
        if weekday in s:
            s = s[:s.index(weekday)].strip()

    # 尝试多种格式解析
    for fmt in ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"]:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue

    return None
