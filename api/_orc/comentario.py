"""Comentário do Word (autor "VOI") preso ao primeiro texto que contém um dos valores."""
import io, re, zipfile, datetime
from xml.sax.saxutils import escape

NS_W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
REL_T = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments'
CT = 'application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml'


def comentar(data, valores, texto, autor='VOI'):
    z = zipfile.ZipFile(io.BytesIO(data))
    files = {n: z.read(n) for n in z.namelist() if not n.endswith('/')}
    doc = files['word/document.xml'].decode('utf8')
    # acha o run com o valor
    pos = None
    for m in re.finditer(r'<w:r\b(?:(?!<w:r\b).)*?</w:r>', doc, re.S):
        t = ''.join(re.findall(r'<w:t[^>]*>([^<]*)</w:t>', m.group(0)))
        if any(v and v in t for v in valores) and 'FFFFFF' not in m.group(0):
            pos = m; break
    if pos is None:
        return data
    existing = files.get('word/comments.xml', b'').decode('utf8')
    ids = [int(i) for i in re.findall(r'<w:comment w:id="(\d+)"', existing)]
    cid = max(ids) + 1 if ids else 0
    now = datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')
    paras = ''.join('<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % escape(l)
                    for l in texto.split('\n'))
    c = '<w:comment w:id="%d" w:author="%s" w:date="%s" w:initials="V">%s</w:comment>' % (cid, autor, now, paras)
    if existing:
        existing = existing.replace('</w:comments>', c + '</w:comments>')
    else:
        existing = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<w:comments xmlns:w="%s">%s</w:comments>' % (NS_W, c))
        rels = files['word/_rels/document.xml.rels'].decode('utf8')
        rid = 'rIdVoiC%d' % cid
        rels = rels.replace('</Relationships>', '<Relationship Id="%s" Type="%s" Target="comments.xml"/></Relationships>'
                            % (rid, REL_T))
        files['word/_rels/document.xml.rels'] = rels.encode('utf8')
        ct = files['[Content_Types].xml'].decode('utf8')
        if 'comments.xml' not in ct:
            ct = ct.replace('</Types>', '<Override PartName="/word/comments.xml" ContentType="%s"/></Types>' % CT)
        files['[Content_Types].xml'] = ct.encode('utf8')
    files['word/comments.xml'] = existing.encode('utf8')
    run = pos.group(0)
    novo = ('<w:commentRangeStart w:id="%d"/>' % cid + run + '<w:commentRangeEnd w:id="%d"/>' % cid +
            '<w:r><w:commentReference w:id="%d"/></w:r>' % cid)
    doc = doc[:pos.start()] + novo + doc[pos.end():]
    files['word/document.xml'] = doc.encode('utf8')
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zo:
        order = ['[Content_Types].xml'] + [n for n in files if n != '[Content_Types].xml']
        for n in order:
            zo.writestr(n, files[n])
    return out.getvalue()
