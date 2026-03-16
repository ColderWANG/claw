#!/usr/bin/env python3
"""
飞书多维表格 API 封装模块。

功能：
1. 获取 tenant_access_token
2. 读取表格字段信息
3. 批量创建/更新记录
4. CSV 数据同步到多维表格

环境变量：
    FEISHU_APP_ID - 飞书应用 ID（默认从 skill 根目录 `.env` 加载）
    FEISHU_APP_SECRET - 飞书应用密钥（默认从 skill 根目录 `.env` 加载）
"""

import csv
import json
import mimetypes
import os
import re
import time
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from env_loader import load_skill_env

load_skill_env()

# 飞书 API 基础地址
FEISHU_API_BASE = "https://open.feishu.cn/open-apis"

# 字段类型映射（Bitable 字段类型 ID）
FIELD_TYPE_TEXT = 1
FIELD_TYPE_NUMBER = 2
FIELD_TYPE_SINGLE_SELECT = 3
FIELD_TYPE_MULTI_SELECT = 4
FIELD_TYPE_DATETIME = 5
FIELD_TYPE_URL = 15
FIELD_TYPE_ATTACHMENT = 17  # 附件/图片字段

TMP_DIR = Path(__file__).resolve().parent / "tmp"
ATTACHMENT_TMP_DIR = TMP_DIR / "bitable_attachments"

# 飞书单选/多选选项颜色索引，循环使用即可。
OPTION_COLOR_POOL = list(range(54))


def _refresh_bitable_fields(
    app_token: str,
    table_id: str,
    token: str,
    *,
    expected_fields: Optional[list[str]] = None,
    retries: int = 3,
    delay_sec: float = 0.3,
) -> tuple[list[dict], dict[str, dict]]:
    """刷新字段列表；对刚创建字段的短暂延迟做一次轻量重试。"""
    expected = [name for name in (expected_fields or []) if name]
    fields: list[dict] = []
    field_names: dict[str, dict] = {}
    for attempt in range(max(1, retries)):
        fields = list_bitable_fields(app_token, table_id, token)
        field_names = {f["field_name"]: f for f in fields}
        if not expected or all(name in field_names for name in expected):
            return fields, field_names
        if attempt + 1 < max(1, retries):
            time.sleep(max(0.0, delay_sec))
    return fields, field_names


def _build_default_field_mapping(csv_columns: list[str], field_names: dict[str, dict]) -> dict[str, str]:
    """构建默认字段映射，优先精确匹配，再回退到有限模糊匹配。"""
    mapping: dict[str, str] = {}
    for col in csv_columns:
        if col == "笔记图片":
            field_info = field_names.get("笔记图片")
            if field_info and field_info.get("type") == FIELD_TYPE_ATTACHMENT:
                mapping[col] = "笔记图片"
            continue
        if col in field_names:
            mapping[col] = col
            continue
        for fname in field_names:
            if col in fname or fname in col:
                mapping[col] = fname
                break
    return mapping


def _parse_json_array_text(text: str) -> list[str]:
    """解析 JSON 数组文本；失败时返回空列表。"""
    raw = str(text or "").strip()
    if not raw.startswith("[") or not raw.endswith("]"):
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item).strip() for item in parsed if str(item).strip()]


def _parse_tag_values(text: str) -> list[str]:
    """解析标签单元格，统一返回去重后的纯标签名。"""
    values = _parse_json_array_text(text)
    if not values:
        values = [item.strip() for item in re.split(r"[|,，\s]+", str(text or "").strip()) if item.strip()]
    result = []
    seen = set()
    for item in values:
        normalized = str(item or "").strip().lstrip("#").strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return result


def _next_option_color(used_colors: set[int], fallback_index: int) -> int:
    for color in OPTION_COLOR_POOL:
        if color not in used_colors:
            used_colors.add(color)
            return color
    color = OPTION_COLOR_POOL[fallback_index % len(OPTION_COLOR_POOL)]
    used_colors.add(color)
    return color


def _build_select_options(existing_field: Optional[dict], values: list[str]) -> list[dict]:
    """合并已有选项与新值，保留已有颜色和 option id。"""
    existing_options = (((existing_field or {}).get("property") or {}).get("options") or [])
    option_by_name = {}
    used_colors: set[int] = set()
    for option in existing_options:
        name = str(option.get("name") or "").strip()
        if not name:
            continue
        option_by_name[name] = dict(option)
        color = option.get("color")
        if isinstance(color, int):
            used_colors.add(color)

    normalized_values = []
    seen = set()
    for value in values:
        text = str(value or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        normalized_values.append(text)

    for idx, value in enumerate(normalized_values):
        if value in option_by_name:
            continue
        option_by_name[value] = {
            "name": value,
            "color": _next_option_color(used_colors, idx),
        }

    ordered = []
    for option in existing_options:
        name = str(option.get("name") or "").strip()
        if name and name in option_by_name:
            ordered.append(option_by_name.pop(name))
    ordered.extend(option_by_name.values())
    return ordered


def _collect_field_values_from_csv(csv_rows: list[dict]) -> dict[str, list[str]]:
    """从 CSV 中收集需要写入单选/多选字段的值。"""
    authors = []
    tags = []
    for row in csv_rows:
        author = str((row or {}).get("账号名称") or "").strip()
        if author:
            authors.append(author)
        tags.extend(_parse_tag_values((row or {}).get("笔记标签") or ""))
    return {
        "账号名称": authors,
        "笔记标签": tags,
    }


def _build_runtime_field_definitions(csv_rows: list[dict], existing_fields: Optional[dict[str, dict]] = None) -> dict[str, dict]:
    """基于 CSV 内容生成本次同步所需的字段定义。"""
    existing = existing_fields or {}
    dynamic_values = _collect_field_values_from_csv(csv_rows)
    definitions = {}
    for field_name, definition in XHS_FIELD_DEFINITIONS.items():
        payload = dict(definition)
        if field_name in {"账号名称", "笔记标签"}:
            payload["property"] = {
                "options": _build_select_options(existing.get(field_name), dynamic_values.get(field_name, []))
            }
        definitions[field_name] = payload
    return definitions


def _download_image_to_temp(image_url: str, note_index: int, image_index: int) -> Optional[Path]:
    """下载单张笔记图片到临时目录。"""
    url = str(image_url or "").strip()
    if not url:
        return None
    ATTACHMENT_TMP_DIR.mkdir(parents=True, exist_ok=True)
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"}, method="GET")
    with urlopen(req, timeout=30) as resp:
        data = resp.read()
        content_type = resp.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if not data:
        return None
    suffix = mimetypes.guess_extension(content_type or "") or Path(url.split("?", 1)[0]).suffix or ".jpg"
    file_path = ATTACHMENT_TMP_DIR / f"note_{note_index:04d}_img_{image_index:02d}{suffix}"
    file_path.write_bytes(data)
    return file_path


def _upload_bitable_image(token: str, app_token: str, image_path: Path, max_retries: int = 3) -> str:
    """上传图片到飞书素材中心，返回 file_token。自带 502 等临时错误重试。"""
    last_err = None
    for attempt in range(max_retries):
        boundary = "----FeishuFormBoundary" + os.urandom(8).hex()
        body = b"".join(
            [
                f"--{boundary}\r\n".encode(),
                b'Content-Disposition: form-data; name="file_name"\r\n\r\n',
                image_path.name.encode("utf-8"),
                b"\r\n",
                f"--{boundary}\r\n".encode(),
                b'Content-Disposition: form-data; name="parent_type"\r\n\r\n',
                b"bitable_image\r\n",
                f"--{boundary}\r\n".encode(),
                b'Content-Disposition: form-data; name="parent_node"\r\n\r\n',
                str(app_token).encode("utf-8"),
                b"\r\n",
                f"--{boundary}\r\n".encode(),
                b'Content-Disposition: form-data; name="size"\r\n\r\n',
                str(image_path.stat().st_size).encode("utf-8"),
                b"\r\n",
                f"--{boundary}\r\n".encode(),
                f'Content-Disposition: form-data; name="file"; filename="{image_path.name}"\r\n'.encode("utf-8"),
                f"Content-Type: {mimetypes.guess_type(str(image_path))[0] or 'application/octet-stream'}\r\n\r\n".encode("utf-8"),
                image_path.read_bytes(),
                b"\r\n",
                f"--{boundary}--\r\n".encode(),
            ]
        )
        req = Request(
            f"{FEISHU_API_BASE}/drive/v1/medias/upload_all",
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            method="POST",
        )
        
        try:
            with urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
                
            if payload.get("code") == 0:
                data = payload.get("data") or {}
                file_token = str(data.get("file_token") or data.get("token") or "").strip()
                if file_token:
                    return file_token
                raise RuntimeError("upload image failed: success returned but missing file_token")
            else:
                last_err = RuntimeError(f"upload image failed: code={payload.get('code')} msg={payload.get('msg')}")
                
        except HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            last_err = RuntimeError(f"HTTPError {exc.code} during image upload: {err_body[:200]}")
            # 只重试 500, 502, 503, 504 错误
            if exc.code not in (500, 502, 503, 504):
                break
        except Exception as exc:
            last_err = exc
            
        print(f"Warning: upload image '{image_path.name}' failed on attempt {attempt+1}/{max_retries}. Retrying... Error: {last_err}")
        if attempt < max_retries - 1:
            time.sleep(2 ** attempt)  # 1s, 2s 延迟
            
    if last_err:
        raise last_err
    raise RuntimeError("upload image failed: unknown error")


def _build_attachment_cell(token: str, app_token: str, image_urls: list[str], note_index: int) -> list[dict]:
    """下载并上传当前笔记的所有图片，返回附件字段值。"""
    attachments = []
    for image_index, image_url in enumerate(image_urls, 1):
        image_path = _download_image_to_temp(image_url, note_index, image_index)
        if not image_path:
            continue
        file_token = _upload_bitable_image(token, app_token, image_path)
        attachments.append({"file_token": file_token})
    return attachments


def _http_request(
    url: str,
    method: str = "GET",
    headers: Optional[dict] = None,
    data: Optional[dict] = None,
    timeout: int = 30
) -> dict:
    """发送 HTTP 请求并返回 JSON 响应。"""
    req_headers = headers or {}
    
    if data is not None:
        req_data = json.dumps(data, ensure_ascii=False).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    else:
        req_data = None
    
    req = Request(
        url,
        data=req_data,
        headers=req_headers,
        method=method,
    )
    
    try:
        with urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", errors="ignore")
            return json.loads(text)
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"HTTP {exc.code}: {body[:500]}") from exc

def get_tenant_access_token(app_id: Optional[str] = None, app_secret: Optional[str] = None) -> str:
    """获取飞书 tenant_access_token。
    
    Args:
        app_id: 飞书应用 ID，默认从环境变量 FEISHU_APP_ID 读取
        app_secret: 飞书应用密钥，默认从环境变量 FEISHU_APP_SECRET 读取
    
    Returns:
        tenant_access_token
    
    Raises:
        RuntimeError: 获取失败
    """
    app_id = app_id or os.environ.get("FEISHU_APP_ID")
    app_secret = app_secret or os.environ.get("FEISHU_APP_SECRET")

    if not app_id or not app_secret:
        raise RuntimeError("Missing FEISHU_APP_ID or FEISHU_APP_SECRET in environment or skill .env")
    
    url = f"{FEISHU_API_BASE}/auth/v3/tenant_access_token/internal"
    data = {"app_id": app_id, "app_secret": app_secret}
    
    response = _http_request(url, method="POST", data=data)
    
    if response.get("code") != 0:
        raise RuntimeError(f"Failed to get token: {response.get('msg')}")
    
    return response["tenant_access_token"]


def list_bitable_fields(app_token: str, table_id: str, token: Optional[str] = None) -> list[dict]:
    """获取多维表格的所有字段信息。
    
    Args:
        app_token: 多维表格 app_token
        table_id: 表格 ID
        token: tenant_access_token，为 None 时自动获取
    
    Returns:
        字段列表，每个字段包含 field_id, field_name, type 等信息
    """
    if token is None:
        token = get_tenant_access_token()
    
    url = f"{FEISHU_API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/fields"
    headers = {"Authorization": f"Bearer {token}"}
    
    fields = []
    page_token = ""
    
    while True:
        params: dict[str, Any] = {"page_size": 100}
        if page_token:
            params["page_token"] = page_token
        
        query_url = f"{url}?{urlencode(params)}"
        response = _http_request(query_url, headers=headers)
        
        if response.get("code") != 0:
            raise RuntimeError(f"Failed to list fields: {response.get('msg')}")
        
        data = response.get("data", {})
        fields.extend(data.get("items", []))
        
        page_token = data.get("page_token", "")
        if not page_token or not data.get("has_more", False):
            break
    
    return fields


def create_bitable_records(
    app_token: str,
    table_id: str,
    records: list[dict],
    token: Optional[str] = None
) -> dict:
    """批量创建多维表格记录。
    
    Args:
        app_token: 多维表格 app_token
        table_id: 表格 ID
        records: 记录列表，每条记录是 {field_name: value} 的字典
        token: tenant_access_token
    
    Returns:
        API 响应结果
    """
    if token is None:
        token = get_tenant_access_token()
    
    url = f"{FEISHU_API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_create"
    headers = {"Authorization": f"Bearer {token}"}
    
    # 转换记录格式
    formatted_records = []
    for record in records:
        # 如果记录已经包含 "fields" 键，直接使用
        if "fields" in record:
            formatted_records.append(record)
        else:
            # 否则包装为 {"fields": {...}} 格式
            fields = {}
            for key, value in record.items():
                if value is None:
                    value = ""
                fields[key] = value
            formatted_records.append({"fields": fields})
    
    # 分批创建（每批最多 500 条）
    batch_size = 500
    all_results = []
    
    for i in range(0, len(formatted_records), batch_size):
        batch = formatted_records[i:i + batch_size]
        data = {"records": batch}
        
        response = _http_request(url, method="POST", headers=headers, data=data)
        
        if response.get("code") != 0:
            raise RuntimeError(
                f"Failed to create records: code={response.get('code')} msg={response.get('msg')}"
            )
        
        all_results.extend(response.get("data", {}).get("records", []))
        
        # 避免请求过快
        if i + batch_size < len(formatted_records):
            time.sleep(0.1)
    
    return {
        "success": True,
        "created_count": len(all_results),
        "records": all_results,
    }


def delete_bitable_records(
    app_token: str,
    table_id: str,
    record_ids: list[str],
    token: Optional[str] = None
) -> dict:
    """批量删除多维表格记录。
    
    Args:
        app_token: 多维表格 app_token
        table_id: 表格 ID
        record_ids: 记录 ID 列表
        token: tenant_access_token
    
    Returns:
        API 响应结果
    """
    if token is None:
        token = get_tenant_access_token()
    
    url = f"{FEISHU_API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_delete"
    headers = {"Authorization": f"Bearer {token}"}
    
    # 分批删除（每批最多 500 条）
    batch_size = 500
    deleted_count = 0
    
    for i in range(0, len(record_ids), batch_size):
        batch = record_ids[i:i + batch_size]
        data = {"records": batch}
        
        response = _http_request(url, method="POST", headers=headers, data=data)
        
        if response.get("code") != 0:
            raise RuntimeError(f"Failed to delete records: {response.get('msg')}")
        
        deleted_count += len(batch)
        
        if i + batch_size < len(record_ids):
            time.sleep(0.1)
    
    return {
        "success": True,
        "deleted_count": deleted_count,
    }


def list_bitable_records(
    app_token: str,
    table_id: str,
    filter_formula: Optional[str] = None,
    token: Optional[str] = None,
    max_records: int = 5000
) -> list[dict]:
    """查询多维表格记录。
    
    Args:
        app_token: 多维表格 app_token
        table_id: 表格 ID
        filter_formula: 筛选公式，可选
        token: tenant_access_token
        max_records: 最大返回记录数
    
    Returns:
        记录列表
    """
    if token is None:
        token = get_tenant_access_token()
    
    url = f"{FEISHU_API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/records"
    headers = {"Authorization": f"Bearer {token}"}
    
    records = []
    page_token = ""
    
    while len(records) < max_records:
        params: dict[str, Any] = {"page_size": min(500, max_records - len(records))}
        if page_token:
            params["page_token"] = page_token
        if filter_formula:
            params["filter"] = filter_formula
        
        query_url = f"{url}?{urlencode(params)}"
        response = _http_request(query_url, headers=headers)
        
        if response.get("code") != 0:
            raise RuntimeError(f"Failed to list records: {response.get('msg')}")
        
        data = response.get("data", {})
        items = data.get("items", [])
        records.extend(items)
        
        page_token = data.get("page_token", "")
        if not page_token or not data.get("has_more", False):
            break
        
        time.sleep(0.05)
    
    return records


def sync_csv_to_bitable(
    csv_path: str,
    app_token: str,
    table_id: str,
    field_mapping: Optional[dict] = None,
    clear_existing: bool = False,
    token: Optional[str] = None,
    batch_size: int = 10,
) -> dict:
    """将 CSV 数据同步到飞书多维表格。
    
    Args:
        csv_path: CSV 文件路径
        app_token: 多维表格 app_token
        table_id: 表格 ID
        field_mapping: 字段映射 {csv_column: bitable_field_name}，为 None 时自动映射
        clear_existing: 是否清空现有数据
        token: tenant_access_token
        batch_size: 分批同步大小（构建与插入的单批次行数）
    
    Returns:
        同步结果
    """
    if token is None:
        token = get_tenant_access_token()
    
    # 读取 CSV
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        csv_rows = list(reader)
    
    if not csv_rows:
        return {"success": True, "message": "CSV is empty", "synced_count": 0}

    csv_columns = list(csv_rows[0].keys())
    existing_fields = {f["field_name"]: f for f in list_bitable_fields(app_token, table_id, token)}
    runtime_field_definitions = _build_runtime_field_definitions(csv_rows, existing_fields)

    # 让 sync 本身具备“新表格可直接用”的能力，不再依赖外层先手动建字段。
    ensure_bitable_fields(app_token, table_id, runtime_field_definitions, token)
    fields, field_names = _refresh_bitable_fields(
        app_token,
        table_id,
        token,
        expected_fields=list(runtime_field_definitions.keys()),
    )

    if field_mapping is None:
        resolved_mapping = _build_default_field_mapping(csv_columns, field_names)
    else:
        resolved_mapping = dict(field_mapping)

    if clear_existing:
        existing = list_bitable_records(app_token, table_id, token=token)
        if existing:
            record_ids = [r["record_id"] for r in existing]
            delete_bitable_records(app_token, table_id, record_ids, token)

    def _build_records_for_chunk(active_field_names: dict[str, dict], active_mapping: dict[str, str], chunk_rows: list[dict], start_note_index: int) -> list[dict]:
        records = []
        for offset, row in enumerate(chunk_rows):
            note_index = start_note_index + offset
            record: dict[str, Any] = {}

            for csv_col, bitable_field in active_mapping.items():
                if csv_col not in row:
                    continue

                raw_value = row[csv_col]
                text_value = str(raw_value or "").strip()
                field_type = int((active_field_names.get(bitable_field) or {}).get("type") or FIELD_TYPE_TEXT)

                if csv_col == "笔记图片":
                    image_urls = _parse_json_array_text(text_value)
                    if image_urls:
                        attachments = _build_attachment_cell(token, app_token, image_urls, note_index)
                        if attachments:
                            record[bitable_field] = attachments
                    continue

                if field_type == FIELD_TYPE_NUMBER:
                    try:
                        value = int(float(text_value)) if text_value else 0
                    except (ValueError, TypeError):
                        value = 0
                elif field_type == FIELD_TYPE_URL:
                    value = {"text": text_value, "url": text_value} if text_value else raw_value
                elif field_type == FIELD_TYPE_SINGLE_SELECT:
                    value = text_value
                elif field_type == FIELD_TYPE_MULTI_SELECT:
                    value = _parse_tag_values(text_value)
                else:
                    value = raw_value
                record[bitable_field] = value

            records.append(record)
        return records

    total_created = 0
    total_rows = len(csv_rows)
    for i in range(0, total_rows, batch_size):
        chunk_rows = csv_rows[i:i + batch_size]
        print(f"Building and syncing batch {i//batch_size + 1}/{(total_rows + batch_size - 1)//batch_size} (rows {i+1} to {min(i+batch_size, total_rows)})...")
        records = _build_records_for_chunk(field_names, resolved_mapping, chunk_rows, i + 1)
        
        try:
            result = create_bitable_records(app_token, table_id, records, token)
            total_created += result["created_count"]
        except RuntimeError as exc:
            # 新表格首次创建字段后，飞书偶发会短暂返回 FieldNameNotFound；这里自动刷新后重试一次。
            if "FieldNameNotFound" not in str(exc) or i > 0:
                raise
            ensure_bitable_fields(app_token, table_id, runtime_field_definitions, token)
            fields, field_names = _refresh_bitable_fields(
                app_token,
                table_id,
                token,
                expected_fields=list(runtime_field_definitions.keys()),
                retries=5,
                delay_sec=0.5,
            )
            if field_mapping is None:
                resolved_mapping = _build_default_field_mapping(csv_columns, field_names)
            records = _build_records_for_chunk(field_names, resolved_mapping, chunk_rows, i + 1)
            result = create_bitable_records(app_token, table_id, records, token)
            total_created += result["created_count"]
            
    print(f"All batches finished. Total synced records: {total_created}/{total_rows}")
    
    return {
        "success": True,
        "message": f"成功同步 {total_created} 条记录",
        "synced_count": total_created,
        "total_count": total_rows,
        "field_mapping": resolved_mapping,
    }


def ensure_bitable_fields(
    app_token: str,
    table_id: str,
    required_fields: dict[str, dict | int],
    token: Optional[str] = None
) -> dict:
    """确保表格包含所需的字段，不存在则自动创建。
    
    Args:
        app_token: 多维表格 app_token
        table_id: 表格 ID
        required_fields: 必需字段定义
        token: tenant_access_token
    
    Returns:
        字段创建结果
    """
    if token is None:
        token = get_tenant_access_token()
    
    def _normalize_field_definition(definition) -> dict:
        if isinstance(definition, dict):
            payload = {
                "type": int(definition.get("type")),
            }
            if definition.get("property") is not None:
                payload["property"] = definition.get("property")
            return payload
        return {"type": int(definition)}

    def _update_bitable_field(field_id: str, field_name: str, definition: dict) -> bool:
        url = f"{FEISHU_API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/fields/{field_id}"
        headers = {"Authorization": f"Bearer {token}"}
        data = {"field_name": field_name, "type": definition["type"]}
        if definition.get("property") is not None:
            data["property"] = definition.get("property")
        response = _http_request(url, method="PUT", headers=headers, data=data)
        return response.get("code") == 0

    existing = list_bitable_fields(app_token, table_id, token)
    existing_names = {f["field_name"]: f for f in existing}
    
    created = []
    skipped = []
    updated = []
    
    for field_name, field_definition in required_fields.items():
        normalized_definition = _normalize_field_definition(field_definition)
        existing_field = existing_names.get(field_name)
        if existing_field:
            needs_update = False
            update_definition = dict(normalized_definition)
            if int(existing_field.get("type") or 0) != normalized_definition["type"]:
                needs_update = True
            elif normalized_definition["type"] in {FIELD_TYPE_SINGLE_SELECT, FIELD_TYPE_MULTI_SELECT}:
                desired_options = _build_select_options(
                    existing_field,
                    [opt.get("name") for opt in ((normalized_definition.get("property") or {}).get("options") or [])],
                )
                existing_options = (((existing_field.get("property") or {}).get("options")) or [])
                existing_names_set = [str(opt.get("name") or "").strip() for opt in existing_options if str(opt.get("name") or "").strip()]
                desired_names_set = [str(opt.get("name") or "").strip() for opt in desired_options if str(opt.get("name") or "").strip()]
                if desired_names_set != existing_names_set:
                    needs_update = True
                    update_definition["property"] = {"options": desired_options}
            if needs_update:
                try:
                    if _update_bitable_field(str(existing_field.get("field_id") or existing_field.get("id") or ""), field_name, update_definition):
                        updated.append(field_name)
                    else:
                        print(f"Warning: Failed to update field '{field_name}'")
                except Exception as e:
                    print(f"Warning: Failed to update field '{field_name}': {e}")
            else:
                skipped.append(field_name)
            continue
        
        # 创建字段
        url = f"{FEISHU_API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/fields"
        headers = {"Authorization": f"Bearer {token}"}
        data = {"field_name": field_name, "type": normalized_definition["type"]}
        if normalized_definition.get("property") is not None:
            data["property"] = normalized_definition.get("property")
        
        try:
            response = _http_request(url, method="POST", headers=headers, data=data)
            if response.get("code") == 0:
                created.append(field_name)
            else:
                print(f"Warning: Failed to create field '{field_name}': {response.get('msg')}")
        except Exception as e:
            print(f"Warning: Failed to create field '{field_name}': {e}")
    
    return {
        "success": True,
        "created": created,
        "updated": updated,
        "skipped": skipped,
    }


# 小红书数据字段定义（用于自动创建/升级表格）
XHS_FIELD_DEFINITIONS = {
    "笔记标题": {"type": FIELD_TYPE_TEXT},
    "账号名称": {"type": FIELD_TYPE_SINGLE_SELECT, "property": {"options": []}},
    "笔记内容": {"type": FIELD_TYPE_TEXT},
    "笔记标签": {"type": FIELD_TYPE_MULTI_SELECT, "property": {"options": []}},
    "点赞数": {"type": FIELD_TYPE_NUMBER},
    "收藏数": {"type": FIELD_TYPE_NUMBER},
    "评论数": {"type": FIELD_TYPE_NUMBER},
    "笔记图片": {"type": FIELD_TYPE_ATTACHMENT},
    "笔记链接": {"type": FIELD_TYPE_URL},
    "笔记发布时间": {"type": FIELD_TYPE_TEXT},
    "采集时间": {"type": FIELD_TYPE_TEXT},
}

# 图片字段名
IMAGE_FIELD_NAME = "笔记图片"


if __name__ == "__main__":
    # 测试代码
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python feishu_bitable.py <command> [args]")
        print("Commands: test, sync, fields")
        sys.exit(1)
    
    cmd = sys.argv[1]
    
    if cmd == "test":
        # 测试获取 token
        try:
            token = get_tenant_access_token()
            print(f"Token obtained: {token[:20]}...")
        except Exception as e:
            print(f"Error: {e}")
    
    elif cmd == "fields" and len(sys.argv) >= 4:
        # 列出字段
        app_token, table_id = sys.argv[2], sys.argv[3]
        fields = list_bitable_fields(app_token, table_id)
        for f in fields:
            print(f"{f['field_name']} (type={f['type']})")
    
    elif cmd == "sync" and len(sys.argv) >= 5:
        # 同步 CSV
        csv_path, app_token, table_id = sys.argv[2], sys.argv[3], sys.argv[4]
        batch_size = 10
        if "--batch-size" in sys.argv:
            idx = sys.argv.index("--batch-size")
            if idx + 1 < len(sys.argv):
                try:
                    batch_size = int(sys.argv[idx + 1])
                except ValueError:
                    pass
        result = sync_csv_to_bitable(csv_path, app_token, table_id, batch_size=batch_size)
        print(json.dumps(result, ensure_ascii=False, indent=2))
