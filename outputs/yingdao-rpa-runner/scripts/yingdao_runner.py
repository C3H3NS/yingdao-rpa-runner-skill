#!/usr/bin/env python3
"""CLI helper for Yingdao RPA OpenAPI workflows."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from typing import Any


DEFAULT_BASE_URL = "https://api.yingdao.com"


class YingdaoError(RuntimeError):
    pass


class YingdaoAPIError(YingdaoError):
    def __init__(self, message: str, *, code: Any = None, request_id: str | None = None, payload: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.request_id = request_id
        self.payload = payload or {}


@dataclass
class Config:
    base_url: str
    access_key_id: str
    access_key_secret: str


def load_config() -> Config:
    access_key_id = os.environ.get("YINGDAO_ACCESS_KEY_ID", "").strip()
    access_key_secret = os.environ.get("YINGDAO_ACCESS_KEY_SECRET", "").strip()
    base_url = os.environ.get("YINGDAO_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
    missing = []
    if not access_key_id:
        missing.append("YINGDAO_ACCESS_KEY_ID")
    if not access_key_secret:
        missing.append("YINGDAO_ACCESS_KEY_SECRET")
    if missing:
        raise YingdaoError("Missing environment variables: " + ", ".join(missing))
    return Config(base_url=base_url, access_key_id=access_key_id, access_key_secret=access_key_secret)


def request_json(
    method: str,
    url: str,
    *,
    body: dict[str, Any] | None = None,
    token: str | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        raise YingdaoError(f"HTTP {exc.code} calling {url}: {raw}") from exc
    except urllib.error.URLError as exc:
        raise YingdaoError(f"Network error calling {url}: {exc}") from exc

    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError as exc:
        raise YingdaoError(f"Non-JSON response from {url}: {raw[:500]}") from exc

    if isinstance(payload, dict):
        success = payload.get("success")
        code = payload.get("code")
        if success is False or (code is not None and code != 200):
            request_id = payload.get("requestId")
            msg = payload.get("msg") or payload.get("message") or payload
            suffix = f" requestId={request_id}" if request_id else ""
            raise YingdaoAPIError(f"Yingdao API error: code={code} msg={msg}{suffix}", code=code, request_id=request_id, payload=payload)
    return payload


def create_token(config: Config) -> tuple[str, int, dict[str, Any]]:
    query = urllib.parse.urlencode(
        {
            "accessKeyId": config.access_key_id,
            "accessKeySecret": config.access_key_secret,
        }
    )
    payload = request_json("GET", f"{config.base_url}/oapi/token/v2/token/create?{query}")
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or not data.get("accessToken"):
        raise YingdaoError("Token response did not contain data.accessToken")
    return str(data["accessToken"]), int(data.get("expiresIn", 0)), payload


def post_oapi(config: Config, path: str, body: dict[str, Any], *, token: str | None = None) -> dict[str, Any]:
    if token is None:
        token, _, _ = create_token(config)
    return request_json("POST", f"{config.base_url}{path}", body=body, token=token)


def first_present(row: dict[str, Any], names: list[str]) -> Any:
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            return value
    return ""


def extract_items(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], int | None]:
    data = payload.get("data")
    total = None
    page = payload.get("page")
    if isinstance(page, dict):
        for total_key in ("total", "totalCount", "count"):
            if isinstance(page.get(total_key), int):
                total = page[total_key]
                break
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)], total
    if isinstance(data, dict):
        if total is None:
            for total_key in ("total", "totalCount", "count"):
                if isinstance(data.get(total_key), int):
                    total = data[total_key]
                    break
        for key in ("list", "records", "items", "data", "rows"):
            value = data.get(key)
            if isinstance(value, list):
                return [x for x in value if isinstance(x, dict)], total
    return [], total


def normalize_app(row: dict[str, Any]) -> dict[str, Any]:
    app_uuid = first_present(row, ["appId", "appUuid", "robotUuid", "uuid", "id"])
    return {
        "app_uuid": app_uuid,
        "app_id": app_uuid,
        "name": first_present(row, ["appName", "name", "title"]),
        "version": first_present(row, ["version", "appVersion", "versionName"]),
        "owner": first_present(row, ["ownerAccount", "ownerName", "creatorName", "createUserName"]),
        "support_param": first_present(row, ["supportParam", "supportParams", "hasParam"]),
        "raw": row,
    }


def normalize_robot(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "account_name": first_present(row, ["accountName", "account", "userAccount", "robotAccount"]),
        "robot_name": first_present(row, ["robotName", "name", "clientName", "robotClientName"]),
        "robot_client_uuid": first_present(row, ["robotClientUuid", "clientUuid", "uuid", "id"]),
        "status": first_present(row, ["status", "state", "onlineStatus", "clientStatus"]),
        "status_name": first_present(row, ["statusName", "stateName", "onlineStatusName", "clientStatusName"]),
        "raw": row,
    }


def normalize_robot_group(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "group_uuid": first_present(row, ["robotClientGroupUuid", "groupUuid", "uuid", "id"]),
        "group_name": first_present(row, ["robotClientGroupName", "groupName", "name"]),
        "raw": row,
    }


def list_apps_page(
    config: Config,
    *,
    keyword: str | None,
    page_no: int,
    page_size: int,
    token: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    body: dict[str, Any] = {"page": page_no, "size": page_size}
    if keyword:
        body["appName"] = keyword
    payload = post_oapi(config, "/oapi/app/open/query/list", body, token=token)
    items, total = extract_items(payload)
    normalized = [normalize_app(row) for row in items]
    meta = {"total": total, "pageNo": page_no, "pageSize": page_size, "raw": payload}
    return normalized, meta


def list_apps(
    config: Config,
    *,
    keyword: str | None,
    page_no: int | None,
    page_size: int,
    max_pages: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if page_no is not None:
        return list_apps_page(config, keyword=keyword, page_no=page_no, page_size=page_size)

    token, _, _ = create_token(config)
    all_apps: list[dict[str, Any]] = []
    total: int | None = None
    pages_read = 0
    seen_ids: set[str] = set()

    for current_page in range(1, max_pages + 1):
        apps, meta = list_apps_page(
            config,
            keyword=keyword,
            page_no=current_page,
            page_size=page_size,
            token=token,
        )
        pages_read = current_page
        if meta.get("total") is not None:
            total = int(meta["total"])

        for app in apps:
            key = str(app.get("app_uuid") or json.dumps(app.get("raw", {}), sort_keys=True, ensure_ascii=False))
            if key not in seen_ids:
                seen_ids.add(key)
                all_apps.append(app)

        if not apps:
            break
        if total is not None and len(all_apps) >= total:
            break
        if len(apps) < page_size and total is None:
            break

    meta = {
        "total": total,
        "pageNo": None,
        "pageSize": page_size,
        "pagesRead": pages_read,
        "maxPages": max_pages,
    }
    return all_apps, meta


def list_paginated_endpoint(
    config: Config,
    *,
    path: str,
    page_no: int | None,
    page_size: int,
    max_pages: int,
    extra_body: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    token, _, _ = create_token(config)

    def fetch_page(current_page: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        body: dict[str, Any] = {"page": current_page, "size": page_size}
        if extra_body:
            body.update(extra_body)
        payload = post_oapi(config, path, body, token=token)
        items, total = extract_items(payload)
        return items, {"total": total, "pageNo": current_page, "pageSize": page_size, "raw": payload}

    if page_no is not None:
        items, meta = fetch_page(page_no)
        return items, meta

    all_items: list[dict[str, Any]] = []
    total: int | None = None
    pages_read = 0
    seen: set[str] = set()
    for current_page in range(1, max_pages + 1):
        items, meta = fetch_page(current_page)
        pages_read = current_page
        if meta.get("total") is not None:
            total = int(meta["total"])
        for item in items:
            key = json.dumps(item, sort_keys=True, ensure_ascii=False)
            if key not in seen:
                seen.add(key)
                all_items.append(item)
        if not items:
            break
        if total is not None and len(all_items) >= total:
            break
        if len(items) < page_size and total is None:
            break

    return all_items, {
        "total": total,
        "pageNo": None,
        "pageSize": page_size,
        "pagesRead": pages_read,
        "maxPages": max_pages,
    }


def list_robots(config: Config, *, page_no: int | None, page_size: int, max_pages: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows, meta = list_paginated_endpoint(
        config,
        path="/oapi/dispatch/v2/client/list",
        page_no=page_no,
        page_size=page_size,
        max_pages=max_pages,
    )
    return [normalize_robot(row) for row in rows], meta


def list_robot_groups(config: Config, *, page_no: int | None, page_size: int, max_pages: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows, meta = list_paginated_endpoint(
        config,
        path="/oapi/dispatch/v2/client/group/list",
        page_no=page_no,
        page_size=page_size,
        max_pages=max_pages,
    )
    return [normalize_robot_group(row) for row in rows], meta


def pick_robot(config: Config, *, preferred_account: str | None = None) -> dict[str, Any]:
    robots, _ = list_robots(config, page_no=None, page_size=30, max_pages=50)
    if preferred_account:
        for robot in robots:
            if robot.get("account_name") == preferred_account:
                status = str(robot.get("status") or "").lower()
                if status == "idle":
                    return robot
                raise YingdaoError(f"Preferred robot {preferred_account} is not idle; status={robot.get('status')}")
        raise YingdaoError(f"Preferred robot not found: {preferred_account}")

    idle_robots = [robot for robot in robots if str(robot.get("status") or "").lower() == "idle"]
    if not idle_robots:
        summary = ", ".join(
            f"{robot.get('account_name') or robot.get('robot_name')}={robot.get('status')}"
            for robot in robots
        )
        raise YingdaoError(f"No idle robot found. Current robots: {summary}")
    return idle_robots[0]


def load_params_file(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def find_app(config: Config, app_name: str) -> dict[str, Any]:
    apps, _ = list_apps(config, keyword=app_name, page_no=None, page_size=30, max_pages=50)
    exact = [app for app in apps if app.get("name") == app_name]
    candidates = exact or apps
    if not candidates:
        raise YingdaoError(f"No app matched name: {app_name}")
    if len(candidates) > 1:
        lines = [f"Multiple apps matched {app_name!r}; use --app-uuid instead:"]
        for app in candidates[:20]:
            lines.append(f"- {app.get('name')} | app_uuid={app.get('app_uuid')} | owner={app.get('owner')}")
        if len(candidates) > 20:
            lines.append(f"...and {len(candidates) - 20} more")
        raise YingdaoError("\n".join(lines))
    return candidates[0]


def run_app(
    config: Config,
    *,
    app_uuid: str,
    account_name: str | None,
    robot_client_group_uuid: str | None,
    params: Any,
    idempotent_uuid: str,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "robotUuid": app_uuid,
        "idempotentUuid": idempotent_uuid,
    }
    if account_name:
        body["accountName"] = account_name
    if robot_client_group_uuid:
        body["robotClientGroupUuid"] = robot_client_group_uuid
    if params is not None:
        body["params"] = params
    payload = post_oapi(config, "/oapi/dispatch/v2/job/start", body)
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise YingdaoError("Start app response did not contain data object")
    return payload


def choose_account_name(
    config: Config,
    *,
    account_name: str | None,
    auto_pick_robot: bool,
    preferred_robot: str | None,
) -> tuple[str | None, dict[str, Any] | None]:
    if account_name and auto_pick_robot:
        raise YingdaoError("Use only one of --account-name or --auto-pick-robot")
    if account_name:
        return account_name, None
    if auto_pick_robot:
        robot = pick_robot(config, preferred_account=preferred_robot)
        picked_account = robot.get("account_name") or robot.get("robot_name")
        if not picked_account:
            raise YingdaoError("Picked robot did not contain an account name")
        return str(picked_account), robot
    return None, None


def inspect_job(config: Config, *, job_uuid: str) -> dict[str, Any]:
    return post_oapi(config, "/oapi/dispatch/v2/job/query", {"jobUuid": job_uuid})


def query_job_logs(
    config: Config,
    *,
    job_uuid: str,
    page_no: int,
    page_size: int,
    search_key: str | None,
    sort: str,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "jobUuid": job_uuid,
        "page": page_no,
        "size": page_size,
        "sort": sort,
    }
    if search_key:
        body["searchKey"] = search_key
    return post_oapi(config, "/oapi/dispatch/v2/job/log/search", body)


def extract_logs(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], int | None]:
    data = payload.get("data")
    total = None
    if isinstance(data, dict):
        page = data.get("page")
        if isinstance(page, dict):
            for total_key in ("total", "totalCount", "count"):
                if isinstance(page.get(total_key), int):
                    total = page[total_key]
                    break
        for key in ("logs", "list", "records", "items", "rows"):
            value = data.get(key)
            if isinstance(value, list):
                return [x for x in value if isinstance(x, dict)], total
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)], total
    return [], total


def normalize_log(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "time": first_present(row, ["time", "logTime", "createTime", "createdAt", "timestamp"]),
        "level": first_present(row, ["level", "logLevel", "type"]),
        "message": first_present(row, ["message", "msg", "content", "logContent", "text"]),
        "raw": row,
    }


def safe_fetch_logs(config: Config, *, job_uuid: str, page_size: int = 20) -> dict[str, Any]:
    try:
        payload = query_job_logs(
            config,
            job_uuid=job_uuid,
            page_no=1,
            page_size=page_size,
            search_key=None,
            sort="desc",
        )
        rows, total = extract_logs(payload)
        return {
            "available": True,
            "logs": [normalize_log(row) for row in rows],
            "total": total,
            "error": None,
        }
    except YingdaoAPIError as exc:
        return {
            "available": False,
            "logs": [],
            "total": None,
            "error": {
                "code": exc.code,
                "message": str(exc),
                "requestId": exc.request_id,
            },
        }


def normalize_job_status(data: dict[str, Any]) -> dict[str, Any]:
    raw_status = first_present(data, ["status", "runStatus", "jobStatus", "state"])
    status_name = first_present(data, ["statusName", "runStatusName", "jobStatusName", "stateName"])
    status_text = f"{raw_status} {status_name}".lower()

    normalized = "unknown"
    if any(token in status_text for token in ["success", "succeed", "finish", "finished", "complete", "completed", "成功", "完成"]):
        normalized = "success"
    elif any(token in status_text for token in ["fail", "failed", "error", "exception", "失败", "异常"]):
        normalized = "failed"
    elif any(token in status_text for token in ["cancel", "stop", "取消", "停止", "终止"]):
        normalized = "cancelled"
    elif any(token in status_text for token in ["running", "run", "wait", "queue", "process", "执行", "运行", "等待", "调度中"]):
        normalized = "running"

    robot_account = first_present(data, ["accountName", "robotAccount", "robotClientAccount", "clientAccount", "userAccount"])
    robot_display_name = first_present(data, ["robotClientName", "clientName", "robotName"])
    return {
        "normalized": normalized,
        "raw_status": raw_status,
        "status_name": status_name,
        "remark": first_present(data, ["remark", "msg", "message", "errorMsg"]),
        "robot_account": robot_account,
        "robot_display_name": robot_display_name,
        "robot_name": robot_account or robot_display_name,
        "app_name": first_present(data, ["appName", "robotAppName", "robotName"]),
        "start_time": first_present(data, ["startTime", "beginTime", "startDate"]),
        "end_time": first_present(data, ["endTime", "finishTime", "endDate"]),
    }


def print_apps(apps: list[dict[str, Any]], meta: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps({"apps": apps, "meta": meta}, ensure_ascii=False, indent=2))
        return
    total = meta.get("total")
    total_text = f" / total {total}" if total is not None else ""
    print(f"Found {len(apps)} app(s){total_text}.")
    if not apps:
        return
    print()
    for index, app in enumerate(apps, 1):
        print(f"{index}. {app.get('name') or '(unnamed app)'}")
        print(f"   app_uuid: {app.get('app_uuid')}")
        if app.get("version") not in ("", None):
            print(f"   version: {app.get('version')}")
        if app.get("owner") not in ("", None):
            print(f"   owner: {app.get('owner')}")
        if app.get("support_param") not in ("", None):
            print(f"   support_param: {app.get('support_param')}")


def print_robots(robots: list[dict[str, Any]], meta: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps({"robots": robots, "meta": meta}, ensure_ascii=False, indent=2))
        return
    total = meta.get("total")
    total_text = f" / total {total}" if total is not None else ""
    print(f"Found {len(robots)} robot(s){total_text}.")
    for index, robot in enumerate(robots, 1):
        title = robot.get("account_name") or robot.get("robot_name") or "(unnamed robot)"
        print(f"{index}. {title}")
        if robot.get("account_name") not in ("", None):
            print(f"   account_name: {robot.get('account_name')}")
        if robot.get("robot_name") not in ("", None):
            print(f"   robot_name: {robot.get('robot_name')}")
        if robot.get("robot_client_uuid") not in ("", None):
            print(f"   robot_client_uuid: {robot.get('robot_client_uuid')}")
        if robot.get("status") not in ("", None):
            print(f"   status: {robot.get('status')}")
        if robot.get("status_name") not in ("", None):
            print(f"   status_name: {robot.get('status_name')}")


def print_robot_groups(groups: list[dict[str, Any]], meta: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps({"robot_groups": groups, "meta": meta}, ensure_ascii=False, indent=2))
        return
    total = meta.get("total")
    total_text = f" / total {total}" if total is not None else ""
    print(f"Found {len(groups)} robot group(s){total_text}.")
    for index, group in enumerate(groups, 1):
        print(f"{index}. {group.get('group_name') or '(unnamed group)'}")
        if group.get("group_uuid") not in ("", None):
            print(f"   group_uuid: {group.get('group_uuid')}")


def cmd_token(args: argparse.Namespace) -> int:
    config = load_config()
    token, expires_in, payload = create_token(config)
    if args.json:
        print(json.dumps({"success": True, "expiresIn": expires_in, "tokenPreview": token[:8] + "***", "raw": payload}, ensure_ascii=False, indent=2))
    else:
        print("Token OK")
        print(f"expires_in: {expires_in} seconds")
        print(f"token_preview: {token[:8]}***")
    return 0


def cmd_list_apps(args: argparse.Namespace) -> int:
    config = load_config()
    apps, meta = list_apps(
        config,
        keyword=getattr(args, "keyword", None),
        page_no=args.page_no,
        page_size=args.page_size,
        max_pages=args.max_pages,
    )
    print_apps(apps, meta, args.json)
    return 0


def cmd_list_robots(args: argparse.Namespace) -> int:
    config = load_config()
    robots, meta = list_robots(
        config,
        page_no=args.page_no,
        page_size=args.page_size,
        max_pages=args.max_pages,
    )
    print_robots(robots, meta, args.json)
    return 0


def cmd_list_robot_groups(args: argparse.Namespace) -> int:
    config = load_config()
    groups, meta = list_robot_groups(
        config,
        page_no=args.page_no,
        page_size=args.page_size,
        max_pages=args.max_pages,
    )
    print_robot_groups(groups, meta, args.json)
    return 0


def cmd_pick_robot(args: argparse.Namespace) -> int:
    config = load_config()
    robot = pick_robot(config, preferred_account=args.preferred_account)
    if args.json:
        print(json.dumps({"robot": robot}, ensure_ascii=False, indent=2))
    else:
        print("Picked robot")
        print(f"account_name: {robot.get('account_name')}")
        if robot.get("robot_name") not in ("", None):
            print(f"robot_name: {robot.get('robot_name')}")
        if robot.get("robot_client_uuid") not in ("", None):
            print(f"robot_client_uuid: {robot.get('robot_client_uuid')}")
        print(f"status: {robot.get('status')}")
    return 0


def cmd_run_app(args: argparse.Namespace) -> int:
    config = load_config()
    if args.robot_client_group_uuid and args.auto_pick_robot:
        raise YingdaoError("Use only one of --robot-client-group-uuid or --auto-pick-robot")
    app_uuid, resolved_app = resolve_app_uuid(
        config,
        app_uuid=args.app_uuid,
        app_id=args.app_id,
        app_name=args.app,
    )

    account_name, picked_robot = choose_account_name(
        config,
        account_name=args.account_name,
        auto_pick_robot=args.auto_pick_robot,
        preferred_robot=args.preferred_robot,
    )
    params = load_params_file(args.params) if args.params else None
    idempotent_uuid = args.idempotent_uuid or str(uuid.uuid4())
    payload = run_app(
        config,
        app_uuid=app_uuid,
        account_name=account_name,
        robot_client_group_uuid=args.robot_client_group_uuid,
        params=params,
        idempotent_uuid=idempotent_uuid,
    )
    data = payload.get("data") if isinstance(payload, dict) else {}
    job_uuid = data.get("jobUuid") if isinstance(data, dict) else None

    if args.json:
        print(
            json.dumps(
                {
                    "success": True,
                    "app": resolved_app,
                    "app_uuid": app_uuid,
                    "robotUuid": app_uuid,
                    "jobUuid": job_uuid,
                    "idempotentUuid": idempotent_uuid,
                    "pickedRobot": picked_robot,
                    "raw": payload,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print("Start app OK")
        if resolved_app:
            print(f"app: {resolved_app.get('name')}")
        print(f"app_uuid: {app_uuid}")
        print(f"robot_uuid: {app_uuid}")
        if picked_robot:
            print(f"picked_robot: {picked_robot.get('account_name')} ({picked_robot.get('status')})")
        print(f"job_uuid: {job_uuid}")
        print(f"idempotent_uuid: {idempotent_uuid}")
    return 0


def resolve_app_uuid(config: Config, *, app_uuid: str | None, app_id: str | None, app_name: str | None) -> tuple[str, dict[str, Any] | None]:
    if app_id and app_uuid:
        raise YingdaoError("Use only one of --app-uuid or deprecated --app-id")
    if app_id and app_name:
        raise YingdaoError("Use only one of --app or deprecated --app-id")
    resolved_uuid = app_uuid or app_id
    resolved_app = None
    if app_name:
        resolved_app = find_app(config, app_name)
        resolved_uuid = str(resolved_app["app_uuid"])
    if not resolved_uuid:
        raise YingdaoError("Could not resolve app uuid")
    return resolved_uuid, resolved_app


def wait_for_job(
    config: Config,
    *,
    job_uuid: str,
    poll_interval: int,
    timeout_seconds: int,
) -> tuple[dict[str, Any], dict[str, Any], bool]:
    deadline = time.time() + timeout_seconds
    last_payload: dict[str, Any] = {}
    last_status: dict[str, Any] = {"normalized": "unknown"}
    timed_out = False

    while True:
        last_payload = inspect_job(config, job_uuid=job_uuid)
        data = last_payload.get("data") if isinstance(last_payload, dict) else {}
        if not isinstance(data, dict):
            raise YingdaoError("Inspect job response did not contain data object")
        last_status = normalize_job_status(data)
        if last_status["normalized"] in {"success", "failed", "cancelled"}:
            break
        if time.time() >= deadline:
            timed_out = True
            break
        time.sleep(poll_interval)

    return last_payload, last_status, timed_out


def cmd_run_app_and_wait(args: argparse.Namespace) -> int:
    config = load_config()
    if args.robot_client_group_uuid and args.auto_pick_robot:
        raise YingdaoError("Use only one of --robot-client-group-uuid or --auto-pick-robot")
    app_uuid, resolved_app = resolve_app_uuid(
        config,
        app_uuid=args.app_uuid,
        app_id=args.app_id,
        app_name=args.app,
    )
    account_name, picked_robot = choose_account_name(
        config,
        account_name=args.account_name,
        auto_pick_robot=args.auto_pick_robot,
        preferred_robot=args.preferred_robot,
    )
    params = load_params_file(args.params) if args.params else None
    idempotent_uuid = args.idempotent_uuid or str(uuid.uuid4())
    start_payload = run_app(
        config,
        app_uuid=app_uuid,
        account_name=account_name,
        robot_client_group_uuid=args.robot_client_group_uuid,
        params=params,
        idempotent_uuid=idempotent_uuid,
    )
    start_data = start_payload.get("data") if isinstance(start_payload, dict) else {}
    job_uuid = start_data.get("jobUuid") if isinstance(start_data, dict) else None
    if not job_uuid:
        raise YingdaoError("Start app response did not contain data.jobUuid")

    inspect_payload, status, timed_out = wait_for_job(
        config,
        job_uuid=str(job_uuid),
        poll_interval=args.poll_interval,
        timeout_seconds=args.timeout,
    )
    if timed_out:
        status = {**status, "normalized": "timeout"}

    logs_result = None
    if args.fetch_logs or status["normalized"] in {"failed", "cancelled", "timeout"}:
        logs_result = safe_fetch_logs(config, job_uuid=str(job_uuid), page_size=args.log_size)

    result = {
        "success": status["normalized"] == "success",
        "app": resolved_app,
        "app_uuid": app_uuid,
        "jobUuid": job_uuid,
        "idempotentUuid": idempotent_uuid,
        "pickedRobot": picked_robot,
        "status": status,
        "timedOut": timed_out,
        "logs": logs_result,
        "raw": {
            "start": start_payload,
            "inspect": inspect_payload,
        },
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("Run app finished")
        if resolved_app:
            print(f"app: {resolved_app.get('name')}")
        print(f"app_uuid: {app_uuid}")
        if picked_robot:
            print(f"picked_robot: {picked_robot.get('account_name')} ({picked_robot.get('status')})")
        print(f"job_uuid: {job_uuid}")
        print(f"normalized_status: {status['normalized']}")
        if status.get("status_name") not in ("", None):
            print(f"status_name: {status['status_name']}")
        if status.get("remark") not in ("", None):
            print(f"remark: {status['remark']}")
        if logs_result:
            if logs_result["available"]:
                print(f"logs: {len(logs_result['logs'])} shown / total {logs_result.get('total')}")
                for index, item in enumerate(logs_result["logs"], 1):
                    message = item.get("message") or json.dumps(item.get("raw", {}), ensure_ascii=False)
                    print(f"  {index}. {message}")
            else:
                error = logs_result.get("error") or {}
                print(f"logs: unavailable ({error.get('code')}) {error.get('message')}")
    return 0


def print_watch_result(
    *,
    job_uuid: str,
    status: dict[str, Any],
    logs_result: dict[str, Any] | None,
    timed_out: bool,
) -> None:
    print("Watch job finished")
    print(f"job_uuid: {job_uuid}")
    print(f"normalized_status: {status['normalized']}")
    if status.get("status_name") not in ("", None):
        print(f"status_name: {status['status_name']}")
    if status.get("robot_account") not in ("", None):
        print(f"robot_account: {status['robot_account']}")
    if status.get("robot_display_name") not in ("", None):
        print(f"robot_display_name: {status['robot_display_name']}")
    if status.get("app_name") not in ("", None):
        print(f"app_name: {status['app_name']}")
    if status.get("start_time") not in ("", None):
        print(f"start_time: {status['start_time']}")
    if status.get("end_time") not in ("", None):
        print(f"end_time: {status['end_time']}")
    if status.get("remark") not in ("", None):
        print(f"remark: {status['remark']}")
    if timed_out:
        print("watch_result: timeout reached before a terminal Yingdao status")
    if logs_result:
        if logs_result["available"]:
            print(f"logs: {len(logs_result['logs'])} shown / total {logs_result.get('total')}")
            for index, item in enumerate(logs_result["logs"], 1):
                message = item.get("message") or json.dumps(item.get("raw", {}), ensure_ascii=False)
                print(f"  {index}. {message}")
        else:
            error = logs_result.get("error") or {}
            print(f"logs: unavailable ({error.get('code')}) {error.get('message')}")


def cmd_watch_job(args: argparse.Namespace) -> int:
    config = load_config()
    inspect_payload, status, timed_out = wait_for_job(
        config,
        job_uuid=args.job_uuid,
        poll_interval=args.poll_interval,
        timeout_seconds=args.timeout,
    )
    if timed_out:
        status = {**status, "normalized": "timeout"}

    logs_result = None
    if args.fetch_logs or status["normalized"] in {"failed", "cancelled", "timeout"}:
        logs_result = safe_fetch_logs(config, job_uuid=args.job_uuid, page_size=args.log_size)

    result = {
        "success": status["normalized"] == "success",
        "jobUuid": args.job_uuid,
        "status": status,
        "timedOut": timed_out,
        "logs": logs_result,
        "raw": {
            "inspect": inspect_payload,
        },
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_watch_result(
            job_uuid=args.job_uuid,
            status=status,
            logs_result=logs_result,
            timed_out=timed_out,
        )
    return 0


def cmd_inspect_job(args: argparse.Namespace) -> int:
    config = load_config()
    payload = inspect_job(config, job_uuid=args.job_uuid)
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise YingdaoError("Inspect job response did not contain data object")
    status = normalize_job_status(data)

    if args.json:
        print(
            json.dumps(
                {
                    "jobUuid": args.job_uuid,
                    "status": status,
                    "raw": payload,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print("Job status")
        print(f"job_uuid: {args.job_uuid}")
        print(f"normalized_status: {status['normalized']}")
        if status.get("raw_status") not in ("", None):
            print(f"raw_status: {status['raw_status']}")
        if status.get("status_name") not in ("", None):
            print(f"status_name: {status['status_name']}")
        if status.get("robot_account") not in ("", None):
            print(f"robot_account: {status['robot_account']}")
        if status.get("robot_display_name") not in ("", None):
            print(f"robot_display_name: {status['robot_display_name']}")
        if status.get("app_name") not in ("", None):
            print(f"app_name: {status['app_name']}")
        if status.get("start_time") not in ("", None):
            print(f"start_time: {status['start_time']}")
        if status.get("end_time") not in ("", None):
            print(f"end_time: {status['end_time']}")
        if status.get("remark") not in ("", None):
            print(f"remark: {status['remark']}")
    return 0


def cmd_logs(args: argparse.Namespace) -> int:
    config = load_config()
    payload = query_job_logs(
        config,
        job_uuid=args.job_uuid,
        page_no=args.page_no,
        page_size=args.page_size,
        search_key=args.search_key,
        sort=args.sort,
    )
    rows, total = extract_logs(payload)
    logs = [normalize_log(row) for row in rows]

    if args.json:
        print(
            json.dumps(
                {
                    "jobUuid": args.job_uuid,
                    "logs": logs,
                    "meta": {
                        "total": total,
                        "pageNo": args.page_no,
                        "pageSize": args.page_size,
                        "sort": args.sort,
                    },
                    "raw": payload,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        total_text = f" / total {total}" if total is not None else ""
        print(f"Found {len(logs)} log(s){total_text}.")
        for index, item in enumerate(logs, 1):
            prefix_parts = [str(index)]
            if item.get("time") not in ("", None):
                prefix_parts.append(str(item["time"]))
            if item.get("level") not in ("", None):
                prefix_parts.append(str(item["level"]))
            prefix = " | ".join(prefix_parts)
            message = item.get("message") or json.dumps(item.get("raw", {}), ensure_ascii=False)
            print(f"{prefix}: {message}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Yingdao RPA OpenAPI runner")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    subparsers = parser.add_subparsers(dest="command", required=True)

    token_parser = subparsers.add_parser("token", help="Validate OpenAPI credentials")
    token_parser.set_defaults(func=cmd_token)

    list_parser = subparsers.add_parser("list-apps", help="List Yingdao RPA applications")
    list_parser.add_argument("--page-no", type=int, default=None, help="Query one page only; default queries all pages")
    list_parser.add_argument("--page-size", type=int, default=30)
    list_parser.add_argument("--max-pages", type=int, default=50)
    list_parser.set_defaults(func=cmd_list_apps)

    search_parser = subparsers.add_parser("search-apps", help="Search Yingdao RPA applications by appName")
    search_parser.add_argument("--keyword", required=True)
    search_parser.add_argument("--page-no", type=int, default=None, help="Query one page only; default queries all pages")
    search_parser.add_argument("--page-size", type=int, default=30)
    search_parser.add_argument("--max-pages", type=int, default=50)
    search_parser.set_defaults(func=cmd_list_apps)

    robots_parser = subparsers.add_parser("list-robots", help="List Yingdao robot accounts")
    robots_parser.add_argument("--page-no", type=int, default=None, help="Query one page only; default queries all pages")
    robots_parser.add_argument("--page-size", type=int, default=30)
    robots_parser.add_argument("--max-pages", type=int, default=50)
    robots_parser.set_defaults(func=cmd_list_robots)

    groups_parser = subparsers.add_parser("list-robot-groups", help="List Yingdao robot groups")
    groups_parser.add_argument("--page-no", type=int, default=None, help="Query one page only; default queries all pages")
    groups_parser.add_argument("--page-size", type=int, default=30)
    groups_parser.add_argument("--max-pages", type=int, default=50)
    groups_parser.set_defaults(func=cmd_list_robot_groups)

    pick_parser = subparsers.add_parser("pick-robot", help="Pick an idle Yingdao robot account")
    pick_parser.add_argument("--preferred-account", help="Require this robot account and verify it is idle")
    pick_parser.set_defaults(func=cmd_pick_robot)

    run_parser = subparsers.add_parser("run-app", help="Start a Yingdao RPA application and print jobUuid")
    app_group = run_parser.add_mutually_exclusive_group(required=True)
    app_group.add_argument("--app-uuid", help="Yingdao app UUID; maps to robotUuid in the start API")
    app_group.add_argument("--app", help="Exact app name; fails if multiple apps match")
    run_parser.add_argument("--app-id", help="Deprecated alias for --app-uuid")
    target_group = run_parser.add_mutually_exclusive_group()
    target_group.add_argument("--account-name", help="Robot account name to run the app")
    target_group.add_argument("--robot-client-group-uuid", help="Robot client group UUID to run the app")
    target_group.add_argument("--auto-pick-robot", action="store_true", help="Automatically select an idle robot account")
    run_parser.add_argument("--preferred-robot", help="Preferred robot account when using --auto-pick-robot")
    run_parser.add_argument("--params", help="Path to JSON file containing Yingdao params array/object")
    run_parser.add_argument("--idempotent-uuid", help="Optional idempotent UUID; generated when omitted")
    run_parser.set_defaults(func=cmd_run_app)

    run_wait_parser = subparsers.add_parser("run-app-and-wait", help="Start an app, poll status, and optionally fetch logs")
    wait_app_group = run_wait_parser.add_mutually_exclusive_group(required=True)
    wait_app_group.add_argument("--app-uuid", help="Yingdao app UUID; maps to robotUuid in the start API")
    wait_app_group.add_argument("--app", help="Exact app name; fails if multiple apps match")
    run_wait_parser.add_argument("--app-id", help="Deprecated alias for --app-uuid")
    wait_target_group = run_wait_parser.add_mutually_exclusive_group()
    wait_target_group.add_argument("--account-name", help="Robot account name to run the app")
    wait_target_group.add_argument("--robot-client-group-uuid", help="Robot client group UUID to run the app")
    wait_target_group.add_argument("--auto-pick-robot", action="store_true", help="Automatically select an idle robot account")
    run_wait_parser.add_argument("--preferred-robot", help="Preferred robot account when using --auto-pick-robot")
    run_wait_parser.add_argument("--params", help="Path to JSON file containing Yingdao params array/object")
    run_wait_parser.add_argument("--idempotent-uuid", help="Optional idempotent UUID; generated when omitted")
    run_wait_parser.add_argument("--poll-interval", type=int, default=10, help="Seconds between status checks")
    run_wait_parser.add_argument("--timeout", type=int, default=1800, help="Maximum seconds to wait")
    run_wait_parser.add_argument("--fetch-logs", action="store_true", help="Fetch logs even when the run succeeds")
    run_wait_parser.add_argument("--log-size", type=int, default=20, help="Number of logs to fetch when needed")
    run_wait_parser.set_defaults(func=cmd_run_app_and_wait)

    watch_parser = subparsers.add_parser("watch-job", help="Poll an existing Yingdao job until it reaches a terminal state")
    watch_parser.add_argument("--job-uuid", required=True)
    watch_parser.add_argument("--poll-interval", type=int, default=60, help="Seconds between status checks")
    watch_parser.add_argument("--timeout", type=int, default=7200, help="Maximum seconds to watch")
    watch_parser.add_argument("--fetch-logs", action="store_true", help="Fetch logs even when the run succeeds")
    watch_parser.add_argument("--log-size", type=int, default=20, help="Number of logs to fetch when needed")
    watch_parser.set_defaults(func=cmd_watch_job)

    inspect_parser = subparsers.add_parser("inspect-job", help="Inspect a Yingdao app run by jobUuid")
    inspect_parser.add_argument("--job-uuid", required=True)
    inspect_parser.set_defaults(func=cmd_inspect_job)

    logs_parser = subparsers.add_parser("logs", help="Query Yingdao app run logs by jobUuid")
    logs_parser.add_argument("--job-uuid", required=True)
    logs_parser.add_argument("--page-no", type=int, default=1)
    logs_parser.add_argument("--page-size", type=int, default=20)
    logs_parser.add_argument("--search-key", help="Optional log keyword")
    logs_parser.add_argument("--sort", choices=["asc", "desc"], default="desc")
    logs_parser.set_defaults(func=cmd_logs)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    started = time.time()
    try:
        return int(args.func(args))
    except YingdaoError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    finally:
        if os.environ.get("YINGDAO_DEBUG_TIMING") == "1":
            print(f"elapsed_seconds={time.time() - started:.2f}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
