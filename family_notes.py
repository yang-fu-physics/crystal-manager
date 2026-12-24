"""Append-only family journals. The latest snapshot is also the current document."""
from contextlib import closing
import hashlib
import re
import uuid
from io import BytesIO

from PIL import Image, ImageOps
from difflib import unified_diff

from flask import Blueprint, Response, g, jsonify, request
from werkzeug.exceptions import BadRequest, Conflict, NotFound

import config
import models

api = Blueprint('families', __name__)
LIMIT = 100_000
IMAGE_REF = re.compile(r'/api/family-note/images/([0-9a-f]{32})(?![0-9a-f])')
UPLOAD_IMAGE_KEY = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
RAW_UPLOAD_IMAGE_REF = re.compile(r'upload://([^\s)\]>]*)')
MAX_IMAGE_BYTES = 12 * 1024 * 1024
IMAGE_MIME_EXTENSIONS = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/webp': '.webp'}
IMAGE_RESPONSE_HEADERS = {
    'Cache-Control': 'private, no-store',
    'X-Content-Type-Options': 'nosniff',
    'Content-Security-Policy': "default-src 'none'; sandbox",
}


def decode_image(file):
    raw = file.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise BadRequest('单张图片不能超过 12 MB')
    try:
        with Image.open(BytesIO(raw), formats=('PNG', 'JPEG', 'WEBP')) as image:
            if image.width * image.height > 12_000_000 or getattr(image, 'is_animated', False):
                raise BadRequest('仅支持不超过 1200 万像素的静态图片')
            fmt = image.format
            rendered = ImageOps.exif_transpose(image)
            if fmt == 'PNG':
                if 'transparency' in rendered.info:
                    rendered = rendered.convert('RGBA')
                options = dict(optimize=True)
            elif fmt == 'WEBP':
                options = dict(quality=90, method=4)
            else:
                if rendered.mode not in ('RGB', 'L'):
                    rendered = rendered.convert('RGB')
                options = dict(quality=90, optimize=True)
            rendered.info.clear()
            output = BytesIO()
            rendered.save(output, format=fmt, **options)
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError, EOFError) as exc:
        raise BadRequest('请上传有效的 PNG、JPEG 或 WebP 图片') from exc
    if output.tell() > MAX_IMAGE_BYTES:
        raise BadRequest('转换后单张图片不能超过 12 MB')
    return 'image/' + fmt.lower(), output.getvalue()


def clean_image_filename(filename, key, mime):
    raw = filename if isinstance(filename, str) else ''
    name = re.sub(r'[\x00-\x1f\x7f]', '', raw.replace('\\', '/').split('/')[-1]).strip()
    if name in ('', '.', '..'):
        return key + IMAGE_MIME_EXTENSIONS.get(mime, '')
    return name[:120]


def stage_proposal_images(files, new_text, family):
    """Validate and re-encode 1-8 external proposal images, rewriting upload://<key> refs."""
    validate(new_text)
    if not files or len(files) > 8:
        raise BadRequest('请一次附带 1 至 8 张新图片')
    raw_refs = RAW_UPLOAD_IMAGE_REF.findall(new_text)
    refs = set()
    for ref in raw_refs:
        if not UPLOAD_IMAGE_KEY.fullmatch(ref) or ref == 'payload':
            raise BadRequest('图片占位符格式无效，仅允许字母、数字、点、下划线和连字符')
        refs.add(ref)
    seen = set()
    ordered = []
    for key, file in files:
        if not UPLOAD_IMAGE_KEY.fullmatch(key) or key == 'payload' or key in seen or key not in refs:
            raise BadRequest('上传的图片字段名无效、重复或未在正文中引用')
        seen.add(key)
        ordered.append((key, file))
    if seen != refs:
        raise BadRequest('正文中的 upload:// 图片引用缺少对应的上传文件')
    staged = []
    mapping = {}
    for key, file in ordered:
        mime, data = decode_image(file)
        image_id = uuid.uuid4().hex
        mapping[key] = image_id
        staged.append({
            'id': image_id,
            'key': key,
            'family': family,
            'filename': clean_image_filename(getattr(file, 'filename', ''), key, mime),
            'mime': mime,
            'data': data,
            'size': len(data),
        })
    rewritten = RAW_UPLOAD_IMAGE_REF.sub(lambda m: f'/api/family-note/images/{mapping[m.group(1)]}', new_text)
    validate(rewritten)
    return rewritten, staged


def uploaded_images():
    content = request.form.get('content')
    validate(content)
    refs = set(IMAGE_REF.findall(content))
    files = list(request.files.items(multi=True))
    if not files or len(files) > 8:
        raise BadRequest('请一次保存 1 至 8 张新图片')
    images = {}
    for key, file in files:
        if key not in refs or key in images:
            raise BadRequest('图片引用无效或重复')
        images[key] = decode_image(file)
    return content, images


@api.get('/api/family-note/images/<image_id>')
def image(image_id):
    with closing(models.get_db()) as conn:
        row = conn.execute('SELECT family, mime, data FROM family_images WHERE id=?', (image_id,)).fetchone()
        if row is not None and g.get('read_only_token'):
            latest = conn.execute(
                'SELECT content FROM family_versions WHERE family=? ORDER BY id DESC LIMIT 1',
                (row['family'],),
            ).fetchone()
            if latest is None or image_id not in set(IMAGE_REF.findall(latest['content'])):
                row = None
    if row is None:
        raise NotFound('图片不存在')
    return Response(row['data'], mimetype=row['mime'], headers=IMAGE_RESPONSE_HEADERS)


def validate(content):
    if not isinstance(content, str) or len(content) > LIMIT:
        raise BadRequest('研究记录必须是最多 100,000 字符的文本')


def get(conn, name):
    row = conn.execute('SELECT * FROM family_versions WHERE family=? ORDER BY id DESC LIMIT 1',
                       (name,)).fetchone()
    if not row and (not name or not conn.execute('SELECT 1 FROM samples WHERE family=?', (name,)).fetchone()):
        raise NotFound('体系不存在')
    doc = dict(row) if row else dict(family=name, content='', id=None)
    doc['version'] = digest(name, doc['id'])
    return doc


def digest(name, revision):
    # Immutable, never reused snapshot IDs distinguish even a restore to identical text.
    return hashlib.sha256(f'{name}:{revision}'.encode()).hexdigest()


def validate_images(conn, name, content, allowed_ids=()):
    for key in set(IMAGE_REF.findall(content)):
        if key in allowed_ids:
            continue
        if not conn.execute('SELECT 1 FROM family_images WHERE id=? AND family=?', (key, name)).fetchone():
            raise BadRequest('图片不属于当前研究记录或已失效')


def snapshot(conn, name, content, source, summary):
    validate(content)
    validate_images(conn, name, content)
    conn.execute('INSERT INTO family_versions(family,origin,content,source,summary,created_at) '
                 'VALUES(?,?,?,?,?,?)', (name, name, content, source, summary, config.get_local_now().isoformat()))
    return get(conn, name)


def save(conn, current, content, source, summary=''):
    if content == current['content']:
        return current
    return snapshot(conn, current['family'], content, source, summary)


def version(conn, name, revision):
    if type(revision) is not int or not 0 < revision <= 2**63 - 1:
        raise BadRequest('版本号无效')
    row = conn.execute('SELECT * FROM family_versions WHERE family=? AND id=?', (name, revision)).fetchone()
    if not row:
        raise NotFound('未找到该版本')
    return dict(row)


def rename(conn, source, target, data):
    counts = dict(conn.execute('SELECT family,count(*) FROM samples WHERE family IN (?,?) GROUP BY family',
                               (source, target)))
    ids = dict(conn.execute('SELECT family,max(id) FROM family_versions WHERE family IN (?,?) GROUP BY family',
                            (source, target)))
    known = counts.keys() | ids.keys()
    if source not in known or (target in known and data.get('merge') is not True):
        raise Conflict('体系已变化，请刷新并确认是否合并')
    for key, name in [('source', source), ('target', target)]:
        if counts.get(name, 0) != data.get(key + '_count'):
            raise Conflict('样品数量已变化，请刷新后重新确认')
        expected = digest(name, ids[name]) if name in ids else None
        if data.get(key + '_version') != expected:
            raise Conflict('研究记录已变化，请重新确认')
    if source in ids:
        old = get(conn, source)['content']
        base = get(conn, target)['content'] if target in ids else ''
        conn.execute('UPDATE family_versions SET family=? WHERE family=?', (target, source))
        conn.execute('UPDATE family_images SET family=? WHERE family=?', (target, source))
        if target in known:
            combined = f'{base}\n\n---\n\n## 合并自 {source}\n\n{old}' if base and old else base or old
            snapshot(conn, target, combined, 'merge', source)
    return counts.get(source, 0)


@api.get('/api/families')
def index():
    with closing(models.get_db()) as conn:
        rows = conn.execute("""
            WITH counts AS (SELECT family, count(*) AS n FROM samples WHERE family<>'' GROUP BY family),
                 notes AS (SELECT family, max(id) AS revision FROM family_versions GROUP BY family)
            SELECT family, n, revision FROM counts LEFT JOIN notes USING(family)
            UNION ALL SELECT family, 0, revision FROM notes WHERE family NOT IN (SELECT family FROM counts)
            ORDER BY n DESC, family
        """)
        result = jsonify([dict(name=name, count=n, version=digest(name, rev) if rev else None)
                          for name, n, rev in rows])
        result.cache_control.no_store = True
        return result


def response(doc):
    result = jsonify(doc)
    result.set_etag(doc['version'])
    result.cache_control.no_store = True
    return result


@api.get('/api/families/<path:name>')
def detail(name):
    with closing(models.get_db()) as conn:
        return response(get(conn, models.family_name(name)))


@api.get('/api/family-note')
def read():
    return detail(request.args.get('name'))


def changes(before, after):
    return list(unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                             fromfile='before', tofile='after', n=2, lineterm=''))[2:]


@api.get('/api/family-note/history')
def history():
    name = models.family_name(request.args.get('name'))
    with closing(models.get_db()) as conn:
        if 'id' in request.args:
            past = version(conn, name, request.args.get('id', type=int))
            current = get(conn, name)
            if request.if_match.star_tag or not request.if_match.contains_weak(current['version']):
                raise Conflict('研究记录已变化，请重新加载')
            result = jsonify(**past, diff=changes(past['content'], current['content']))
        else:
            result = jsonify([dict(r) for r in conn.execute(
                'SELECT id,origin,source,summary,created_at FROM family_versions WHERE family=? ORDER BY id DESC',
                (name,))])
        result.cache_control.no_store = True
        return result


@api.route('/api/family-note', methods=['PUT', 'DELETE'])
def write():
    name = models.family_name(request.args.get('name'))
    # Decode before taking SQLite's write lock. The revision check and both inserts are atomic.
    upload = request.method == 'PUT' and request.mimetype == 'multipart/form-data'
    if not request.if_match or request.if_match.star_tag:
        raise Conflict('研究记录已变化，请重新加载')
    if upload:
        content, images = uploaded_images()
    with models.transaction() as conn:
        current = get(conn, name)
        if not request.if_match.contains_weak(current['version']):
            raise Conflict('研究记录已变化，请重新加载')
        if request.method == 'DELETE':
            if conn.execute('SELECT 1 FROM samples WHERE family=?', (name,)).fetchone():
                raise Conflict('仅可删除没有样品的体系记录')
            conn.execute('DELETE FROM family_images WHERE family=?', (name,))
            conn.execute('DELETE FROM family_versions WHERE family=?', (name,))
            if conn.execute('PRAGMA auto_vacuum').fetchone()[0] == 2:
                conn.execute('PRAGMA incremental_vacuum').fetchall()
            return '', 204
        if upload:
            if content == current['content']:
                raise Conflict('正文未变化，请重新打开记录')
            for key, (mime, data) in images.items():
                if conn.execute('SELECT 1 FROM family_images WHERE id=?', (key,)).fetchone():
                    raise Conflict('图片已存在，请重新打开记录')
                conn.execute('INSERT INTO family_images(id,family,mime,data) VALUES(?,?,?,?)',
                             (key, name, mime, data))
            return response(save(conn, current, content, 'manual'))
        data = request.get_json()
        if not isinstance(data, dict):
            raise BadRequest('无效的研究记录')
        if 'restore' in data:
            previous = version(conn, name, data['restore'])
            return response(save(conn, current, previous['content'], 'restore', previous['created_at']))
        return response(save(conn, current, data.get('content'), 'manual'))
