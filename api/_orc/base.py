"""Funções comuns aos montadores (vêm dos scripts usados nas edições)."""
import copy, os, io
from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph
from PIL import ImageFont

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
XS = '{http://www.w3.org/XML/1998/namespace}space'
REG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts', 'LiberationSans-Regular.ttf')
FR = ImageFont.truetype(REG, 800)
FB = ImageFont.truetype(REG.replace('Regular', 'Bold'), 800)


def txt(el):
    return ''.join(t.text or '' for t in el.iter(W + 't'))


def set_tc(tc, text):
    p = tc.find(W + 'p')
    runs = [r for r in p.findall(W + 'r') if r.find(W + 't') is not None]
    for r in p.findall(W + 'r'):
        if r is not runs[0]:
            p.remove(r)
    first = runs[0]
    for t in first.findall(W + 't')[1:]:
        first.remove(t)
    first.find(W + 't').text = text
    first.find(W + 't').set(XS, 'preserve')


def tcs(tr):
    return tr.findall(W + 'tc')


def fill_table(tbl, rows, header_rows=2):
    trs = tbl.findall(W + 'tr')
    data = trs[header_rows:]
    proto, proto_last = data[0], data[-1]
    for i, vals in enumerate(rows):
        tr = copy.deepcopy(proto_last if i == len(rows) - 1 else proto)
        cells = tcs(tr)
        assert len(cells) == len(vals), (len(cells), vals)
        for tc, v in zip(cells, vals):
            set_tc(tc, v)
        data[-1].addprevious(tr)
    for tr in data:
        tbl.remove(tr)


def set_header(tbl, row_idx, text):
    set_tc(tcs(tbl.findall(W + 'tr')[row_idx])[0], text)


def rebuild(p, parts, highlight=()):
    runs = [r for r in p.findall(W + 'r') if r.find(W + 't') is not None]
    base = copy.deepcopy(runs[0])
    # keep runs without text (e.g. drawn divider lines); new text goes where the old text started
    anchor = runs[0].getprevious()
    for r in runs:
        p.remove(r)
    new_runs = []
    for text, bold in parts:
        r = copy.deepcopy(base)
        rpr = r.find(W + 'rPr')
        if rpr is None:
            rpr = r.makeelement(W + 'rPr', {}); r.insert(0, rpr)
        for tag in ('bCs', 'b'):
            el = rpr.find(W + tag)
            if bold and el is None:
                rpr.insert(0, rpr.makeelement(W + tag, {}))
            if not bold and el is not None:
                rpr.remove(el)
        hl = rpr.find(W + 'highlight')
        if hl is not None:
            rpr.remove(hl)
        if text in highlight:
            h = rpr.makeelement(W + 'highlight', {W + 'val': 'yellow'})
            rpr.append(h)
        for t in r.findall(W + 't')[1:]:
            r.remove(t)
        r.find(W + 't').text = text
        r.find(W + 't').set(XS, 'preserve')
        new_runs.append(r)
    for r in new_runs:
        if anchor is None:
            ppr = p.find(W + 'pPr')
            if ppr is not None:
                ppr.addnext(r)
            else:
                p.insert(0, r)
        else:
            anchor.addnext(r)
        anchor = r


def evento_parts(code):
    main, rest = code.split(' ', 1)
    parts = []
    for ch in main:
        if ch.isalpha():
            parts.append((ch, True))
        elif parts and not parts[-1][1]:
            parts[-1] = (parts[-1][0] + ch, False)
        else:
            parts.append((ch, False))
    parts.append((' ' + rest, False))
    return parts


def set_total(tr, value):
    for tc in tcs(tr):
        p = tc.find(W + 'p')
        runs = p.findall(W + 'r')
        idx = next(i for i, r in enumerate(runs) if 'R$' in txt(r))
        t0 = runs[idx].find(W + 't')
        t0.text = t0.text.split('R$')[0] + 'R$' + value
        for r in runs[idx + 1:]:
            p.remove(r)


def width(parts):
    return sum((FB if b else FR).getlength(t) for t, b in parts) / 100




V = '{urn:schemas-microsoft-com:vml}rect'
AQUI = os.path.dirname(os.path.abspath(__file__))


def modelo(nome):
    return Document(os.path.join(AQUI, 'modelos', nome))


def fix_colon(d):
    """OBSERVAÇÕES sublinhado, dois-pontos sem sublinhado."""
    for r in list(d.element.body.iter(W + 'r')):
        t = r.find(W + 't')
        if t is not None and (t.text or '').strip() in ('OBSERVAÇÕES:', 'OBSERVAÇÃO:'):
            t.text = t.text.replace(':', '')
            c = copy.deepcopy(r)
            u = c.find(W + 'rPr/' + W + 'u')
            if u is not None:
                u.getparent().remove(u)
            c.find(W + 't').text = ':'
            r.addnext(c)


def set_titulo(d, titulo):
    if not titulo:
        return
    for p in d.paragraphs:
        if 'ORÇAMENTO' in p.text and not p.text.startswith('Evento'):
            rs = [r for r in p.runs if r.text.strip()]
            rs[0].text = titulo
            for r in rs[1:]:
                r.text = ''
            return


def topo(d, n_blank):
    ps = d.paragraphs
    k = next(i for i, p in enumerate(ps) if 'ORÇAMENTO' in p.text)
    bl = [p._p for p in ps[:k] if not p.text.strip() and not list(p._p.iter(V))
          and not p._p.findall('.//' + W + 'drawing')]
    t0 = ps[k]._p
    if not bl:
        return
    while len(bl) > n_blank:
        b = bl.pop(); b.getparent().remove(b)
    while len(bl) < n_blank:
        nb = copy.deepcopy(bl[-1]); t0.addprevious(nb); bl.append(nb)


def manter_juntos(d, tudo=False):
    for t in d.tables:
        rows = t.rows
        for i, r in enumerate(rows):
            trPr = r._tr.get_or_add_trPr()
            if trPr.find(qn('w:cantSplit')) is None:
                trPr.append(OxmlElement('w:cantSplit'))
            keep_all = tudo or len(rows) <= 8 or t.rows[0].cells[0].text.strip().startswith('RESUMO')
            if i < min(3, len(rows) - 1) or keep_all and i < len(rows) - 1:
                for c in r.cells:
                    for p in c.paragraphs:
                        p.paragraph_format.keep_with_next = True


def tira_bookmarks(body, so_internos=True):
    for tag in ('bookmarkStart', 'bookmarkEnd'):
        for el in list(body.iter(W + tag)):
            if not so_internos or el.getparent().tag != W + 'body':
                el.getparent().remove(el)


def alinhar_cabecalho(ev_p, an_p, ev_fixo, ev_fim, an_parts, highlight=()):
    """ev_fixo(gap) -> parts; escolhe o espaço que iguala as duas linhas."""
    best = None
    for n in range(1, 60):
        parts = ev_fixo(' ' * n)
        df = abs(width(parts) - width(an_parts))
        if best is None or df < best[0]:
            best = (df, n, parts)
    rebuild(ev_p, best[2], highlight=highlight)
    rebuild(an_p, an_parts, highlight=highlight)
    return best[1]


def trocar_logo(data, logo, altura=None):
    """Troca a imagem do cabeçalho do docx (bytes) pelo logo (caminho, bytes) do original."""
    import zipfile, re
    if not logo:
        return data
    zin = zipfile.ZipFile(io.BytesIO(data))
    rels_name = next((n for n in zin.namelist() if re.match(r'word/_rels/header\d+\.xml\.rels', n)
                      and 'media/' in zin.read(n).decode('utf8', 'ignore')), None)
    if not rels_name:
        return data
    rels = zin.read(rels_name).decode('utf8')
    target = re.search(r'Target="(media/[^"]+)"', rels).group(1)
    hdr_name = rels_name.replace('_rels/', '').replace('.rels', '')
    lpath, lbytes = logo
    ext = os.path.splitext(lpath)[1].lower()
    new_target = os.path.splitext(target)[0] + ext
    from PIL import Image
    try:
        iw, ih = Image.open(io.BytesIO(lbytes)).size
    except Exception:
        return data
    out = io.BytesIO()
    zout = zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED)
    for it in zin.infolist():
        if it.filename.endswith('/'):
            continue
        b = zin.read(it.filename)
        if it.filename == 'word/' + target:
            continue
        if it.filename == rels_name:
            b = b.decode('utf8').replace(target, new_target).encode('utf8')
        if it.filename == hdr_name:
            h = b.decode('utf8')
            m = re.search(r'<wp:extent cx="(\d+)" cy="(\d+)"', h)
            if m:
                cx, cy = m.groups()
                H = altura or int(cy)
                Wd = round(H * iw / ih)
                maxw = max(int(cx) * 2, 2600000)
                if Wd > maxw:
                    Wd = maxw; H = round(Wd * ih / iw)
                h = h.replace('cx="%s"' % cx, 'cx="%d"' % Wd).replace('cy="%s"' % cy, 'cy="%d"' % H)
            b = h.encode('utf8')
        if it.filename == '[Content_Types].xml' and ext.strip('.') not in b.decode('utf8').lower():
            ct = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif',
                  '.emf': 'image/x-emf', '.wmf': 'image/x-wmf'}.get(ext, 'image/png')
            b = b.decode('utf8').replace('</Types>', '<Default Extension="%s" ContentType="%s"/></Types>'
                                        % (ext.strip('.'), ct)).encode('utf8')
        zout.writestr(it, b)
    zout.writestr('word/' + new_target, lbytes)
    zout.close()
    return out.getvalue()


def salvar(d):
    b = io.BytesIO(); d.save(b); return b.getvalue()


def margem_topo(data, twips):
    from docx.shared import Twips
    d = Document(io.BytesIO(data)); d.sections[0].top_margin = Twips(twips); return salvar(d)


def destacar(data, valores, comentario=None):
    """Marca em amarelo os runs cujo texto contém um dos valores; comentário Word opcional no primeiro."""
    if not valores:
        return data
    d = Document(io.BytesIO(data))
    alvo = None
    for r in d.element.body.iter(W + 'r'):
        t = txt(r)
        if any(v and v in t for v in valores):
            cor = None
            rpr = r.find(W + 'rPr')
            if rpr is not None:
                c = rpr.find(W + 'color')
                cor = c.get(W + 'val') if c is not None else None
            if cor and cor.upper() == 'FFFFFF':
                continue
            if rpr is None:
                rpr = r.makeelement(W + 'rPr', {}); r.insert(0, rpr)
            if rpr.find(W + 'highlight') is None:
                h = rpr.makeelement(W + 'highlight', {W + 'val': 'yellow'})
                lang = rpr.find(W + 'lang')
                (lang.addprevious(h) if lang is not None else rpr.append(h))
            if alvo is None:
                alvo = r
    data = salvar(d)
    if comentario and alvo is not None:
        from comentario import comentar
        data = comentar(data, valores, comentario)
    return data
