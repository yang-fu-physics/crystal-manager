# -*- coding: utf-8 -*-
"""晶体样品管理系统 - 数据库模型"""

import sqlite3
from contextlib import closing, contextmanager, nullcontext
import json
import os
import hashlib
import re
import time
from pathlib import Path
from datetime import datetime
import config
from molmass_data import elenmentsmasstable
from werkzeug.exceptions import BadRequest


def get_db():
    """获取数据库连接"""
    conn = sqlite3.connect(config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction(conn=None):
    """样品和聊天卡片可共享同一个写事务。"""
    if conn is not None:
        yield conn
        return
    with closing(get_db()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def init_db():
    """初始化数据库表"""
    conn = get_db()
    cursor = conn.cursor()

    # Enable page reclamation on new databases without rebuilding existing installations.
    if cursor.execute('PRAGMA page_count').fetchone()[0] == 0:
        cursor.execute('PRAGMA auto_vacuum=INCREMENTAL')
    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS samples (
            id TEXT PRIMARY KEY,
            target_product TEXT DEFAULT '',
            growth_method TEXT NOT NULL DEFAULT '',
            actual_product TEXT NOT NULL DEFAULT '',
            is_successful INTEGER DEFAULT 2,
            has_electric INTEGER DEFAULT 0,
            has_magnetic INTEGER DEFAULT 0,
            has_specific_heat INTEGER DEFAULT 0,
            has_xrd INTEGER DEFAULT 0,
            has_edx INTEGER DEFAULT 0,
has_pdf INTEGER DEFAULT 0,
            growth_process TEXT DEFAULT '',
            growth_process_en TEXT DEFAULT '',
            element_ratios TEXT DEFAULT '[]',
            actual_masses TEXT DEFAULT '[]',
            notes TEXT DEFAULT '',
            results TEXT DEFAULT '',
            results_en TEXT DEFAULT '',
            sintering_start TEXT DEFAULT '',
            sintering_duration REAL DEFAULT NULL,
            sintering_end TEXT DEFAULT '',
            sort_order INTEGER DEFAULT 0,
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS family_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            family TEXT NOT NULL,
            origin TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT NOT NULL,
            summary TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS family_history ON family_versions (family, id);

        CREATE TABLE IF NOT EXISTS family_images (
            id TEXT PRIMARY KEY,
            family TEXT NOT NULL,
            mime TEXT NOT NULL,
            data BLOB NOT NULL
        );
        CREATE INDEX IF NOT EXISTS journal_images_by_family ON family_images (family);

        CREATE TABLE IF NOT EXISTS photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sample_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            filepath TEXT NOT NULL,
            uploaded_at TEXT,
            FOREIGN KEY (sample_id) REFERENCES samples(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS edx_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sample_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            filepath TEXT NOT NULL,
            recognized_data TEXT DEFAULT '[]',
            sort_order INTEGER DEFAULT 0,
            uploaded_at TEXT,
            FOREIGN KEY (sample_id) REFERENCES samples(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS xrd_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sample_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            filepath TEXT NOT NULL,
            uploaded_at TEXT,
            FOREIGN KEY (sample_id) REFERENCES samples(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS data_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sample_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            filepath TEXT NOT NULL,
            uploaded_at TEXT,
            FOREIGN KEY (sample_id) REFERENCES samples(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS chat_conversations (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL DEFAULT '',
            revision INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chat_messages (
            id TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL REFERENCES chat_conversations(id) ON DELETE CASCADE,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            proposal TEXT,
            proposal_token TEXT UNIQUE,
            proposal_expires REAL,
            state TEXT NOT NULL DEFAULT 'complete',
            undo_token TEXT UNIQUE,
            undo_expires REAL,
            outcome TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS chat_messages_conversation ON chat_messages(conversation_id);
        CREATE INDEX IF NOT EXISTS chat_batch_headers ON chat_messages(conversation_id) WHERE role='user';
        CREATE INDEX IF NOT EXISTS chat_pending_expiry ON chat_messages(conversation_id, proposal_expires)
            WHERE state='pending';

        CREATE TABLE IF NOT EXISTS chat_images (
            id TEXT PRIMARY KEY,
            message_id TEXT NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
            filename TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS chat_images_message ON chat_images(message_id);

        CREATE TABLE IF NOT EXISTS proposal_images (
            id TEXT PRIMARY KEY,
            message_id TEXT NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
            family TEXT NOT NULL,
            filename TEXT NOT NULL,
            mime TEXT NOT NULL,
            data BLOB NOT NULL
        );
        CREATE INDEX IF NOT EXISTS proposal_images_message ON proposal_images(message_id);

        CREATE TABLE IF NOT EXISTS proposal_attachments (
            id TEXT PRIMARY KEY,
            message_id TEXT NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
            sample_id TEXT NOT NULL,
            collection TEXT NOT NULL,
            filename TEXT NOT NULL,
            mime TEXT NOT NULL,
            size INTEGER NOT NULL,
            is_image INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS proposal_attachments_message ON proposal_attachments(message_id);

        CREATE TABLE IF NOT EXISTS pending_file_deletions (
            relpath TEXT PRIMARY KEY,
            created_at TEXT NOT NULL
        );

    """)

    # Dynamic migration for other_files (backwards compatibility)
    try:
        cursor.execute("SELECT 1 FROM other_files LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("""
            CREATE TABLE other_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sample_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                filepath TEXT NOT NULL,
                uploaded_at TEXT,
                FOREIGN KEY (sample_id) REFERENCES samples(id) ON DELETE CASCADE
            )
        """)

    # Growth method and observed product are independent of existing text fields.
    sample_columns = {row['name'] for row in cursor.execute('PRAGMA table_info(samples)')}
    for field in ('growth_method', 'actual_product', 'family', 'parent_compound'):
        if field not in sample_columns:
            cursor.execute(f"ALTER TABLE samples ADD COLUMN {field} TEXT NOT NULL DEFAULT ''")

    if 'dopants' not in sample_columns:
        cursor.execute("ALTER TABLE samples ADD COLUMN dopants TEXT")
    if 'tags' not in sample_columns:
        cursor.execute("ALTER TABLE samples ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'")

    # Dynamic migration for bilingual growth process
    try:
        cursor.execute("SELECT growth_process_en FROM samples LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE samples ADD COLUMN growth_process_en TEXT DEFAULT ''")

    # Dynamic migration for bilingual sample results
    try:
        cursor.execute("SELECT results_en FROM samples LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE samples ADD COLUMN results_en TEXT DEFAULT ''")

    # Dynamic migration for has_electric and has_magnetic
    try:
        cursor.execute("SELECT has_electric FROM samples LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE samples ADD COLUMN has_electric INTEGER DEFAULT 0")
        cursor.execute("ALTER TABLE samples ADD COLUMN has_magnetic INTEGER DEFAULT 0")

    if 'has_specific_heat' not in {row['name'] for row in cursor.execute('PRAGMA table_info(samples)')}:
        cursor.execute('ALTER TABLE samples ADD COLUMN has_specific_heat INTEGER DEFAULT 0')

    # Dynamic migration for has_xrd and has_edx
    try:
        cursor.execute("SELECT has_xrd FROM samples LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE samples ADD COLUMN has_xrd INTEGER DEFAULT 0")
        cursor.execute("ALTER TABLE samples ADD COLUMN has_edx INTEGER DEFAULT 0")
    
    try:
        cursor.execute("SELECT has_pdf FROM samples LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE samples ADD COLUMN has_pdf INTEGER DEFAULT 0")

    # Dynamic migration for sintering time fields
    try:
        cursor.execute("SELECT sintering_start FROM samples LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE samples ADD COLUMN sintering_start TEXT DEFAULT ''")
        cursor.execute("ALTER TABLE samples ADD COLUMN sintering_duration REAL DEFAULT NULL")
        cursor.execute("ALTER TABLE samples ADD COLUMN sintering_end TEXT DEFAULT ''")

    # Dynamic migration for sort_order
    try:
        cursor.execute("SELECT sort_order FROM samples LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE samples ADD COLUMN sort_order INTEGER DEFAULT 0")

    # Dynamic migration for edx_images sort_order
    try:
        cursor.execute("SELECT sort_order FROM edx_images LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE edx_images ADD COLUMN sort_order INTEGER DEFAULT 0")

    # todo_tasks 表: 记录 sample_id ↔ Microsoft To Do task_id 映射
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS todo_tasks (
            sample_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            sintering_end TEXT,
            updated_at TEXT
        )
    """)

    # 旧版异常退出或恢复旧备份后，不能推断当时的修改是否成功，禁止自动重放。
    cursor.execute("""UPDATE chat_conversations SET revision = revision + 1
                      WHERE id IN (SELECT conversation_id FROM chat_messages
                                   WHERE state IN ('confirming','undoing'))""")
    cursor.execute("""UPDATE chat_messages SET state='failed', outcome=?
                      WHERE state IN ('confirming','undoing')""",
                   ('上次操作被中断，请核对样品现状后再继续。',))
    if cursor.execute('SELECT 1 FROM proposal_images LIMIT 1').fetchone() is not None:
        deleted = cursor.execute(
            """DELETE FROM proposal_images WHERE EXISTS (
                   SELECT 1 FROM chat_messages m
                   WHERE m.id = proposal_images.message_id
                     AND (m.state <> 'pending' OR m.proposal_expires IS NULL OR m.proposal_expires <= ?))""",
            (time.time(),),
        ).rowcount
        if deleted and cursor.execute('PRAGMA auto_vacuum').fetchone()[0] == 2:
            cursor.execute('PRAGMA incremental_vacuum').fetchall()
    if cursor.execute('SELECT 1 FROM proposal_attachments LIMIT 1').fetchone() is not None:
        cursor.execute(
            """DELETE FROM proposal_attachments WHERE EXISTS (
                   SELECT 1 FROM chat_messages m
                   WHERE m.id = proposal_attachments.message_id
                     AND (m.state <> 'pending' OR m.proposal_expires IS NULL OR m.proposal_expires <= ?))""",
            (time.time(),),
        )
    live_staged_ids = {row[0] for row in cursor.execute('SELECT id FROM proposal_attachments').fetchall()}
    pending_deletions = [row[0] for row in cursor.execute('SELECT relpath FROM pending_file_deletions').fetchall()]
    referenced_relpaths = set()
    upload_root = Path(config.UPLOAD_FOLDER).resolve()
    if pending_deletions:
        for tbl in ('photos', 'edx_images', 'xrd_images', 'data_files', 'other_files'):
            for (fp,) in cursor.execute(f'SELECT filepath FROM {tbl}').fetchall():
                try:
                    resolved = Path(fp).resolve()
                    if resolved.is_relative_to(upload_root):
                        referenced_relpaths.add(resolved.relative_to(upload_root).as_posix())
                        referenced_relpaths.add(
                            resolved.with_name('thumb_' + resolved.name).relative_to(upload_root).as_posix()
                        )
                except (OSError, ValueError):
                    pass
    conn.commit()
    conn.close()
    staging_dir = upload_root / '_proposal_attachments'
    if staging_dir.is_dir():
        for entry in staging_dir.iterdir():
            if entry.is_file() and not entry.is_symlink() and (entry.suffix != '.bin' or entry.stem not in live_staged_ids):
                try:
                    entry.unlink(missing_ok=True)
                except OSError:
                    pass
    if pending_deletions:
        removed_relpaths = []
        for rel in pending_deletions:
            if rel in referenced_relpaths:
                removed_relpaths.append(rel)
                continue
            try:
                target = (upload_root / rel).resolve()
                if target != upload_root and target.is_relative_to(upload_root) and not target.is_symlink():
                    target.unlink(missing_ok=True)
                removed_relpaths.append(rel)
            except OSError:
                pass
        if removed_relpaths:
            with transaction() as clean_conn:
                clean_conn.executemany('DELETE FROM pending_file_deletions WHERE relpath = ?',
                                       [(r,) for r in removed_relpaths])


def get_sample_subfolder(sample_id: str, subtype: str) -> str:
    # 常用编号可读，其余编号使用独立目录，避免替换特殊字符和大小写折叠造成冲突。
    safe_id = sample_id
    if (not re.fullmatch(r"[A-Z0-9-]+", sample_id)
            or re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[1-9]", sample_id)):
        safe_id = '~' + hashlib.sha256(sample_id.encode()).hexdigest()
    folder = os.path.join(config.UPLOAD_FOLDER, safe_id, subtype)
    os.makedirs(os.path.dirname(folder), mode=0o700, exist_ok=True)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    return folder


# ============================================================
# Sample CRUD
# ============================================================

def sintering_status(start, duration, now):
    """Return the phase of a complete local schedule, or None for manual tracking."""
    if not start or type(duration) not in (int, float) or not 0 <= duration < float('inf'):
        return None
    try:
        began = datetime.fromisoformat(start)
    except (TypeError, ValueError):
        return None  # Legacy records may contain free-form dates.
    if began.tzinfo is not None:
        return None
    if now < began:
        return 2
    return 3 if (now - began).total_seconds() < duration * 3600 else 4


def sample_to_dict(row):
    """将数据库行转为字典"""
    if row is None:
        return None
    d = dict(row)
    if d['is_successful'] in (2, 3):
        phase = sintering_status(d['sintering_start'], d['sintering_duration'], config.get_local_now())
        if phase is not None:
            d['status_auto'] = True
            d['is_successful'] = phase
    d['tags'] = json.loads(d['tags'])
    if d['dopants'] is not None:
        d['dopants'] = json.loads(d['dopants'])
    # 解析 JSON 字段
    for key in ['element_ratios', 'actual_masses']:
        if d.get(key):
            try:
                d[key] = json.loads(d[key])
            except (json.JSONDecodeError, TypeError):
                d[key] = []
        else:
            d[key] = []
    return d


MAX_FAMILY_LENGTH = 120
MAX_TAG_LENGTH = 60
MAX_TAGS = 50


def family_name(value, label='体系名'):
    if not isinstance(value, str) or value.strip() == 'unclassified':
        raise BadRequest(f'{label}必须是文本，unclassified 为保留值')
    value = value.strip()
    if len(value) > MAX_FAMILY_LENGTH:
        raise BadRequest(f'{label}最多 {MAX_FAMILY_LENGTH} 个字符')
    return value


def normalize_classification(data):
    if 'family' in data:
        data['family'] = family_name(data['family'])
    if 'parent_compound' in data:
        data['parent_compound'] = family_name(data['parent_compound'], '母体化合物')
    for key in ('tags', 'dopants'):
        if key not in data or (key == 'dopants' and data[key] is None):
            continue
        values = data[key]
        if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
            raise BadRequest(f'{key} 必须是非空字符串组成的数组')
        values = [v.strip() for v in values]
        if key == 'dopants':
            symbols = {v.capitalize() for v in values}
            if not symbols.issubset(elenmentsmasstable):
                raise BadRequest('请填写有效的掺杂元素符号')
            data[key] = sorted(symbols)
        else:
            if len(values) > MAX_TAGS or any(len(v) > MAX_TAG_LENGTH for v in values):
                raise BadRequest(f'最多 {MAX_TAGS} 个标签，每个标签最多 {MAX_TAG_LENGTH} 个字符')
            data[key] = list(dict.fromkeys(values))


def get_all_samples(query=None, sort_mode='date', *, family='', parent_compound='', dopant='', tag=''):
    """获取所有样品，支持搜索和排序
    sort_mode: 'date' - 按时间排序, 'manual' - 按手动排序
    """
    # 有烧制时间用烧制时间，没有则用创建时间，统一降序排列
    DATE_ORDER = "ORDER BY COALESCE(NULLIF(s.sintering_start, ''), s.created_at) DESC, s.created_at DESC"
    MANUAL_ORDER = "ORDER BY s.sort_order ASC, s.created_at DESC"
    ORDER_CLAUSE = MANUAL_ORDER if sort_mode == 'manual' else DATE_ORDER
    conditions = []
    params = []
    if query:
        fields = ('id', 'target_product', 'notes', 'results', 'results_en', 'growth_process',
                  'growth_process_en', 'growth_method', 'actual_product', 'family', 'parent_compound', 'dopants', 'tags')
        conditions.append('(' + ' OR '.join(f's.{key} LIKE ?' for key in fields) + ')')
        params.extend([f'%{query}%'] * len(fields))
    if family:
        conditions.append('s.family = ?')
        params.append('' if family == 'unclassified' else family)
    if parent_compound:
        conditions.append('s.parent_compound = ?')
        params.append('' if parent_compound == 'unclassified' else parent_compound)
    if dopant == 'unclassified':
        conditions.append('s.dopants IS NULL')
    elif dopant == 'undoped':
        conditions.append('json_array_length(s.dopants) = 0')
    elif dopant == 'multi':
        conditions.append('json_array_length(s.dopants) >= 2')
    elif dopant:
        conditions.append('EXISTS (SELECT 1 FROM json_each(s.dopants) WHERE value = ?)')
        params.append(dopant.capitalize())
    if tag:
        conditions.append('EXISTS (SELECT 1 FROM json_each(s.tags) WHERE value = ?)')
        params.append(tag)
    where = 'WHERE ' + ' AND '.join(conditions) if conditions else ''
    with closing(get_db()) as conn:
        rows = conn.execute(f"""SELECT s.*,
                EXISTS(SELECT 1 FROM xrd_images x WHERE x.sample_id = s.id) as has_xrd_images,
                EXISTS(SELECT 1 FROM edx_images e WHERE e.sample_id = s.id) as has_edx_images
                FROM samples s {where} {ORDER_CLAUSE}""", params).fetchall()

    samples = []
    for r in rows:
        d = sample_to_dict(r)
        d['has_xrd'] = 1 if (d.get('has_xrd') or d.get('has_xrd_images')) else 0
        d['has_edx'] = 1 if (d.get('has_edx') or d.get('has_edx_images')) else 0
        samples.append(d)
    return samples


def get_sample(sample_id, *, conn=None):
    """获取单个样品详情（含附件列表）"""
    with closing(get_db()) if conn is None else nullcontext(conn) as conn:
        row = conn.execute("SELECT * FROM samples WHERE id = ?", (sample_id,)).fetchone()
        if row is None:
            return None

        sample = sample_to_dict(row)

        # 附件列表
        sample['photos'] = [dict(r) for r in
                            conn.execute("SELECT * FROM photos WHERE sample_id = ? ORDER BY id", (sample_id,)).fetchall()]
        sample['edx_images'] = [dict(r) for r in
                                conn.execute("SELECT * FROM edx_images WHERE sample_id = ? ORDER BY sort_order ASC, id ASC",
                                             (sample_id,)).fetchall()]
        sample['xrd_images'] = [dict(r) for r in
                                conn.execute("SELECT * FROM xrd_images WHERE sample_id = ? ORDER BY id",
                                             (sample_id,)).fetchall()]
        for edx in sample['edx_images']:
            if edx.get('recognized_data'):
                try:
                    edx['recognized_data'] = json.loads(edx['recognized_data'])
                except (json.JSONDecodeError, TypeError):
                    edx['recognized_data'] = None
            else:
                edx['recognized_data'] = None

        sample['data_files'] = [dict(r) for r in
                                conn.execute("SELECT * FROM data_files WHERE sample_id = ? ORDER BY id",
                                             (sample_id,)).fetchall()]
        sample['other_files'] = [dict(r) for r in
                                 conn.execute("SELECT * FROM other_files WHERE sample_id = ? ORDER BY id",
                                              (sample_id,)).fetchall()]
    return sample


def create_sample(data, *, conn=None):
    """新建样品"""
    now = config.get_local_now().isoformat()
    with transaction(conn) as conn:
        # 旧版删除或旧提醒取消失败留下的任务不能由复用编号的新样品继承。
        conn.execute("DELETE FROM todo_tasks WHERE sample_id=?", (data['id'],))
        conn.execute(
            """INSERT INTO samples (id, target_product, is_successful, has_electric, has_magnetic, has_specific_heat, has_xrd, has_edx, has_pdf, growth_process, growth_process_en,
               element_ratios, actual_masses, notes, results, results_en,
               sintering_start, sintering_duration, sintering_end,
               growth_method, actual_product, family, parent_compound, dopants, tags,
               created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                data['id'],
                data.get('target_product', ''),
                data.get('status', 2),
                data.get('has_electric', 0),
                data.get('has_magnetic', 0),
                data.get('has_specific_heat', 0),
                data.get('has_xrd', 0),
                data.get('has_edx', 0),
            data.get('has_pdf', 0),
                data.get('growth_process', ''),
                data.get('growth_process_en', ''),
                json.dumps(data.get('element_ratios', []), ensure_ascii=False),
                json.dumps(data.get('actual_masses', []), ensure_ascii=False),
                data.get('notes', ''),
                data.get('results', ''),
                data.get('results_en', ''),
                data.get('sintering_start', ''),
                data.get('sintering_duration', None),
                data.get('sintering_end', ''),
                data.get('growth_method', ''),
                data.get('actual_product', ''),
                data.get('family', ''), data.get('parent_compound', ''),
                json.dumps(data['dopants']) if data.get('dopants') is not None else None,
                json.dumps(data.get('tags', []), ensure_ascii=False),
                now, now
            )
        )
        return get_sample(data['id'], conn=conn)


def _matches_snapshot(latest, expected):
    if latest.get('status_auto') != expected.get('status_auto'):
        return False
    return all(value == expected[key] for key, value in latest.items()
               if key != 'is_successful' or not latest.get('status_auto'))


class SampleChangedError(Exception):
    pass


def update_sample(sample_id, data, expected_sample=None, *, conn=None):
    """更新样品"""
    now = config.get_local_now().isoformat()
    new_id = data.get('id', sample_id)
    with transaction(conn) as conn:
        if expected_sample is not None:
            latest = sample_to_dict(conn.execute("SELECT * FROM samples WHERE id = ?", (sample_id,)).fetchone())
            if latest is None or not _matches_snapshot(latest, expected_sample):
                raise SampleChangedError('样品已发生变化，请重新生成方案')
        if new_id != sample_id:
            conn.execute("PRAGMA defer_foreign_keys = ON")
        conn.execute(
            """UPDATE samples SET id=?, target_product=?, is_successful=?, has_electric=?, has_magnetic=?, has_specific_heat=?, has_xrd=?, has_edx=?, has_pdf=?, growth_process=?, growth_process_en=?,
               element_ratios=?, actual_masses=?, notes=?, results=?, results_en=?,
               sintering_start=?, sintering_duration=?, sintering_end=?,
               growth_method=COALESCE(?, growth_method), actual_product=COALESCE(?, actual_product),
               family=COALESCE(?, family), parent_compound=COALESCE(?, parent_compound),
               dopants=CASE WHEN ? THEN ? ELSE dopants END,
               tags=COALESCE(?, tags), updated_at=?
               WHERE id=?""",
            (new_id, data.get('target_product', ''), data.get('status', 2), data.get('has_electric', 0), data.get('has_magnetic', 0), data.get('has_specific_heat', 0), data.get('has_xrd', 0), data.get('has_edx', 0),
        data.get('has_pdf', 0), data.get('growth_process', ''), data.get('growth_process_en', ''), json.dumps(data.get('element_ratios', []), ensure_ascii=False), json.dumps(data.get('actual_masses', []), ensure_ascii=False), data.get('notes', ''), data.get('results', ''), data.get('results_en', ''), data.get('sintering_start', ''), data.get('sintering_duration', None), data.get('sintering_end', ''), data.get('growth_method'), data.get('actual_product'),
             data.get('family'), data.get('parent_compound'), 'dopants' in data,
             json.dumps(data['dopants']) if data.get('dopants') is not None else None,
             json.dumps(data['tags'], ensure_ascii=False) if 'tags' in data else None, now, sample_id)
        )

        if new_id != sample_id:
            conn.execute("DELETE FROM todo_tasks WHERE sample_id=?", (new_id,))
            # 路径保持不变。旧样品可能共享目录，不能移动整个目录。
            for table in ['photos', 'edx_images', 'xrd_images', 'data_files', 'other_files', 'todo_tasks']:
                conn.execute(f"UPDATE {table} SET sample_id=? WHERE sample_id=?", (new_id, sample_id))
        return get_sample(new_id, conn=conn)


def delete_sample(sample_id, expected_sample=None, *, conn=None):
    """删除样品及其所有附件"""
    with transaction(conn) as conn:
        if expected_sample is not None:
            latest = sample_to_dict(conn.execute("SELECT * FROM samples WHERE id = ?", (sample_id,)).fetchone())
            if latest is None or not _matches_snapshot(latest, expected_sample):
                raise SampleChangedError('样品已发生变化，不能撤销新建')
        # 获取附件路径以便删除文件
        photos = conn.execute("SELECT filepath FROM photos WHERE sample_id = ?", (sample_id,)).fetchall()
        edx_imgs = conn.execute("SELECT filepath FROM edx_images WHERE sample_id = ?", (sample_id,)).fetchall()
        xrd_imgs = conn.execute("SELECT filepath FROM xrd_images WHERE sample_id = ?", (sample_id,)).fetchall()
        data_files = conn.execute("SELECT filepath FROM data_files WHERE sample_id = ?", (sample_id,)).fetchall()
        other_files = conn.execute("SELECT filepath FROM other_files WHERE sample_id = ?", (sample_id,)).fetchall()

        if expected_sample is not None and any((photos, edx_imgs, xrd_imgs, data_files, other_files)):
            raise SampleChangedError('样品已有附件，不能撤销新建；如需删除请使用样品删除功能')

        if expected_sample is None:
            conn.execute("DELETE FROM todo_tasks WHERE sample_id=?", (sample_id,))
        conn.execute("DELETE FROM samples WHERE id = ?", (sample_id,))

    if expected_sample is not None:
        return True  # AI 新建不创建附件或目录；撤销时不操作文件系统。

    # 只移除本样品登记的文件，包括旧版共享目录内的附件。
    for row in photos + edx_imgs + xrd_imgs + data_files + other_files:
        path = Path(row['filepath'])
        path.unlink(missing_ok=True)
        path.with_name('thumb_' + path.name).unlink(missing_ok=True)

    return True


# ============================================================
# 附件操作
# ============================================================

def add_photo(sample_id, filename, filepath, *, conn=None):
    now = config.get_local_now().isoformat()
    with transaction(conn) as conn:
        cursor = conn.execute(
            "INSERT INTO photos (sample_id, filename, filepath, uploaded_at) VALUES (?, ?, ?, ?)",
            (sample_id, filename, filepath, now)
        )
        return cursor.lastrowid


def delete_photo(photo_id):
    conn = get_db()
    try:
        row = conn.execute("SELECT filepath FROM photos WHERE id = ?", (photo_id,)).fetchone()
        if row and os.path.exists(row['filepath']):
            os.remove(row['filepath'])
            # Also try to remove thumbnail
            dir_name = os.path.dirname(row['filepath'])
            base_name = os.path.basename(row['filepath'])
            thumb_path = os.path.join(dir_name, f"thumb_{base_name}")
            if os.path.exists(thumb_path):
                os.remove(thumb_path)
        conn.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
        conn.commit()
    finally:
        conn.close()


def add_edx_image(sample_id, filename, filepath, *, conn=None):
    now = config.get_local_now().isoformat()
    with transaction(conn) as conn:
        cursor = conn.execute(
            "INSERT INTO edx_images (sample_id, filename, filepath, uploaded_at) VALUES (?, ?, ?, ?)",
            (sample_id, filename, filepath, now)
        )
        edx_id = cursor.lastrowid
        conn.execute("UPDATE samples SET has_edx=1 WHERE id=?", (sample_id,))
        return edx_id


def update_edx_recognized_data(edx_id, data):
    conn = get_db()
    try:
        conn.execute(
            "UPDATE edx_images SET recognized_data = ? WHERE id = ?",
            (json.dumps(data, ensure_ascii=False), edx_id)
        )
        conn.commit()
    finally:
        conn.close()


def delete_edx_image(edx_id):
    conn = get_db()
    try:
        row = conn.execute("SELECT filepath FROM edx_images WHERE id = ?", (edx_id,)).fetchone()
        if row and os.path.exists(row['filepath']):
            os.remove(row['filepath'])
            # Also try to remove thumbnail
            dir_name = os.path.dirname(row['filepath'])
            base_name = os.path.basename(row['filepath'])
            thumb_path = os.path.join(dir_name, f"thumb_{base_name}")
            if os.path.exists(thumb_path):
                os.remove(thumb_path)
        conn.execute("DELETE FROM edx_images WHERE id = ?", (edx_id,))
        conn.commit()
    finally:
        conn.close()


def add_xrd_image(sample_id, filename, filepath, *, conn=None):
    now = config.get_local_now().isoformat()
    with transaction(conn) as conn:
        cursor = conn.execute(
            "INSERT INTO xrd_images (sample_id, filename, filepath, uploaded_at) VALUES (?, ?, ?, ?)",
            (sample_id, filename, filepath, now)
        )
        xrd_id = cursor.lastrowid
        conn.execute("UPDATE samples SET has_xrd=1 WHERE id=?", (sample_id,))
        return xrd_id


def delete_xrd_image(xrd_id):
    conn = get_db()
    try:
        row = conn.execute("SELECT filepath FROM xrd_images WHERE id = ?", (xrd_id,)).fetchone()
        if row and os.path.exists(row['filepath']):
            os.remove(row['filepath'])
            # Also try to remove thumbnail
            dir_name = os.path.dirname(row['filepath'])
            base_name = os.path.basename(row['filepath'])
            thumb_path = os.path.join(dir_name, f"thumb_{base_name}")
            if os.path.exists(thumb_path):
                os.remove(thumb_path)
        conn.execute("DELETE FROM xrd_images WHERE id = ?", (xrd_id,))
        conn.commit()
    finally:
        conn.close()


def add_data_file(sample_id, filename, filepath, *, conn=None):
    now = config.get_local_now().isoformat()
    with transaction(conn) as conn:
        cursor = conn.execute(
            "INSERT INTO data_files (sample_id, filename, filepath, uploaded_at) VALUES (?, ?, ?, ?)",
            (sample_id, filename, filepath, now)
        )
        return cursor.lastrowid


def delete_data_file(file_id):
    conn = get_db()
    try:
        row = conn.execute("SELECT filepath FROM data_files WHERE id = ?", (file_id,)).fetchone()
        if row and os.path.exists(row['filepath']):
            os.remove(row['filepath'])
        conn.execute("DELETE FROM data_files WHERE id = ?", (file_id,))
        conn.commit()
    finally:
        conn.close()


def add_other_file(sample_id, filename, filepath, *, conn=None):
    now = config.get_local_now().isoformat()
    with transaction(conn) as conn:
        cursor = conn.execute(
            "INSERT INTO other_files (sample_id, filename, filepath, uploaded_at) VALUES (?, ?, ?, ?)",
            (sample_id, filename, filepath, now)
        )
        file_id = cursor.lastrowid
        if filename.lower().endswith('.pdf'):
            conn.execute("UPDATE samples SET has_pdf=1 WHERE id=?", (sample_id,))
        return file_id


def delete_other_file(file_id):
    conn = get_db()
    try:
        row = conn.execute("SELECT filepath FROM other_files WHERE id = ?", (file_id,)).fetchone()
        if row and os.path.exists(row['filepath']):
            os.remove(row['filepath'])
        conn.execute("DELETE FROM other_files WHERE id = ?", (file_id,))
        conn.commit()
    finally:
        conn.close()


# ============================================================
# To Do 任务映射 (todo_tasks 表)
# ============================================================

def get_todo_task(sample_id):
    """获取样品关联的 To Do 任务记录"""
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM todo_tasks WHERE sample_id = ?", (sample_id,)).fetchone()
        if row:
            return dict(row)
    finally:
        conn.close()
    return None


def upsert_todo_task(sample_id, task_id, sintering_end):
    """插入或更新 To Do 任务映射"""
    now = config.get_local_now().isoformat()
    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO todo_tasks (sample_id, task_id, sintering_end, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(sample_id) DO UPDATE SET
                   task_id = excluded.task_id,
                   sintering_end = excluded.sintering_end,
                   updated_at = excluded.updated_at""",
            (sample_id, task_id, sintering_end, now)
        )
        conn.commit()
    finally:
        conn.close()


def delete_todo_task(sample_id, task_id):
    """删除 To Do 任务映射"""
    conn = get_db()
    try:
        conn.execute("DELETE FROM todo_tasks WHERE sample_id = ? AND task_id = ?", (sample_id, task_id))
        conn.commit()
    finally:
        conn.close()


# ============================================================
# 手动排序
# ============================================================

def reorder_samples(ordered_ids):
    """批量更新样品排序顺序
    ordered_ids: 按照期望顺序排列的样品 ID 列表
    """
    conn = get_db()
    try:
        for idx, sample_id in enumerate(ordered_ids):
            conn.execute(
                "UPDATE samples SET sort_order = ? WHERE id = ?",
                (idx, sample_id)
            )
        conn.commit()
    finally:
        conn.close()


def reorder_edx_images(ordered_ids):
    """批量更新 EDX 图片排序顺序
    ordered_ids: 按照期望顺序排列的 edx_images ID 列表
    """
    conn = get_db()
    try:
        for idx, edx_id in enumerate(ordered_ids):
            conn.execute(
                "UPDATE edx_images SET sort_order = ? WHERE id = ?",
                (idx, edx_id)
            )
        conn.commit()
    finally:
        conn.close()

