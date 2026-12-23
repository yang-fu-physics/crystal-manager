import csv
from io import BytesIO, StringIO

from docx import Document
from pptx import Presentation
import pytest

import models


@pytest.mark.parametrize('lang, undoped', [('zh', '未掺杂'), ('en', 'Undoped')])
def test_classification_exports(client, lang, undoped):
    models.create_sample(dict(id='unknown'))
    models.create_sample(dict(id='pure', family='NiBiTe', dopants=[]))
    models.create_sample(dict(id='both', family='NiBiTe', parent_compound='NiBiTe-base', dopants=['Co', 'Fe'], tags=['单晶', '待复现']))
    response = client.get('/api/samples/export?lang=' + lang)
    rows = list(csv.reader(StringIO(response.data.decode('utf-8-sig'))))
    assert {row[0]: row[7:] for row in rows[1:]} == {
        'unknown': ['', '', '', ''], 'pure': ['NiBiTe', undoped, '', ''], 'both': ['NiBiTe', 'Co, Fe', '单晶, 待复现', 'NiBiTe-base']}
    empty = client.get('/api/samples/pure/export_word?lang=' + lang)
    labels = [row.cells[0].text for row in Document(BytesIO(empty.data)).tables[0].rows]
    assert 'Parent Compound' not in labels and '母体化合物' not in labels
    response = client.get('/api/samples/both/export_word?lang=' + lang)
    table = Document(BytesIO(response.data)).tables[0]
    assert {'NiBiTe', 'Co, Fe', '单晶, 待复现', 'NiBiTe-base'} <= {row.cells[1].text for row in table.rows}
    response = client.post('/api/samples/export_pptx?lang=' + lang, json={'sample_ids': ['both']})
    slide = Presentation(BytesIO(response.data)).slides[1]
    title, subtitle, results = list(slide.shapes)[:3]
    assert all(s in subtitle.text for s in ('NiBiTe', 'Co, Fe', '单晶, 待复现', 'NiBiTe-base'))
    assert title.top + title.height <= subtitle.top
    assert subtitle.top + subtitle.height <= results.top
