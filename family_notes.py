"""Append-only family journals. The latest snapshot is also the current document."""
from contextlib import closing
import hashlib
from difflib import unified_diff

from flask import Blueprint, jsonify, request
from werkzeug.exceptions import BadRequest, Conflict, NotFound

import config
import models

api = Blueprint('families', __name__)
LIMIT = 100_000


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


def snapshot(conn, name, content, source, summary):
    validate(content)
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
    with models.transaction() as conn:
        current = get(conn, name)
        if request.if_match.star_tag or not request.if_match.contains_weak(current['version']):
            raise Conflict('研究记录已变化，请重新加载')
        if request.method == 'DELETE':
            if conn.execute('SELECT 1 FROM samples WHERE family=?', (name,)).fetchone():
                raise Conflict('仅可删除没有样品的体系记录')
            conn.execute('DELETE FROM family_versions WHERE family=?', (name,))
            return '', 204
        data = request.get_json()
        if not isinstance(data, dict):
            raise BadRequest('无效的研究记录')
        if 'restore' in data:
            previous = version(conn, name, data['restore'])
            return response(save(conn, current, previous['content'], 'restore', previous['created_at']))
        return response(save(conn, current, data.get('content'), 'manual'))
