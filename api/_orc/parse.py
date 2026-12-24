"""Lê o Word da regulação e devolve um dicionário com os dados brutos."""
import re, io, zipfile
from docx import Document

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
SECOES = ('SUBSTITUIÇÃO', 'DESMONTAGEM', 'REPARAÇÃO', 'PINTURA', 'CUSTOS ADICIONAIS', 'CUSTO ADICIONAL', 'RESUMO')


def txt(el):
    return ''.join(t.text or '' for t in el.iter(W + 't'))


def cell_text(tc):
    ps = [txt(p).strip() for p in tc.findall(W + 'p')]
    return ' '.join(p for p in ps if p).strip()


def row_cells(tr):
    return tr.findall(W + 'tc')


def amarelo(tr):
    for r in tr.iter(W + 'r'):
        h = r.find(W + 'rPr/' + W + 'highlight')
        if h is not None and h.get(W + 'val') == 'yellow' and (txt(r).strip()):
            return True
    return False


def _inicio(tbl):
    """Índice da linha do título (algumas tabelas começam com uma linha vazia)."""
    trs = tbl.findall(W + 'tr')
    for i, tr in enumerate(trs[:3]):
        if ''.join(cell_text(tc) for tc in row_cells(tr)).strip():
            return i
    return 0


def secao_de(tbl):
    trs = tbl.findall(W + 'tr')
    if not trs:
        return None
    i = _inicio(tbl)
    cs = row_cells(trs[i])
    t = cell_text(cs[0]).upper() if cs else ''
    if any(tc.find('.//' + W + 'tbl') is not None for tc in cs):
        return None
    for s in SECOES:
        if t.startswith(s):
            return 'CUSTOS ADICIONAIS' if s.startswith('CUSTO') else s
    return None


def ler_tabela(tbl):
    trs = tbl.findall(W + 'tr')
    i0 = _inicio(tbl)
    head = [cell_text(tc) for tc in row_cells(trs[i0 + 1])] if len(trs) > i0 + 1 else []
    linhas = []
    for tr in trs[i0 + 2:]:
        vals = [cell_text(tc) for tc in row_cells(tr)]
        if not any(vals) or not vals[0].strip():
            continue
        linhas.append({'vals': vals, 'amarelo': amarelo(tr)})
    return head, linhas


def col(head, *nomes):
    hl = [h.lower() for h in head]
    for n in nomes:
        for i, h in enumerate(hl):
            if h.startswith(n.lower()):
                return i
    return None


def num(s):
    s = (s or '').strip().replace('R$', '').strip()
    if not s or s in ('---', '-'):
        return 0.0
    try:
        return float(s.replace('.', '').replace(',', '.'))
    except ValueError:
        return None


def campo(texto, rotulo, proximos):
    fim = '(?=' + '|'.join(re.escape(p) for p in proximos) + '|$)' if proximos else '$'
    m = re.search(re.escape(rotulo) + r'\s*(.*?)\s*' + fim, texto)
    return m.group(1).strip() if m else ''


def logo_do_cabecalho(data):
    """Maior imagem dos cabeçalhos do original (logo da associação)."""
    z = zipfile.ZipFile(io.BytesIO(data))
    best = None
    for n in z.namelist():
        if re.match(r'word/_rels/header\d+\.xml\.rels', n):
            rels = z.read(n).decode('utf8', 'ignore')
            for tgt in re.findall(r'Target="(media/[^"]+)"', rels):
                p = 'word/' + tgt
                if p in z.namelist():
                    b = z.read(p)
                    if best is None or len(b) > len(best[1]):
                        best = (p, b)
    if best:
        return best
    # sem logo no cabeçalho: imagem no corpo, antes do título (21886-3AV traz o logo da ASVIC assim)
    try:
        doc = z.read('word/document.xml').decode('utf8', 'ignore')
        rels = z.read('word/_rels/document.xml.rels').decode('utf8', 'ignore')
        mapa = dict(re.findall(r'Id="([^"]+)"[^>]*Target="(media/[^"]+)"', rels))
        mapa.update({k: v for v, k in re.findall(r'Target="(media/[^"]+)"[^>]*Id="([^"]+)"', rels)})
        corte = doc.find('ORÇAMENTO')
        for rid in re.findall(r'r:embed="([^"]+)"', doc[:corte if corte > 0 else len(doc)]):
            tgt = mapa.get(rid)
            if not tgt or not re.search(r'\.(png|jpe?g|gif|bmp)$', tgt, re.I):
                continue
            b = z.read('word/' + tgt)
            if len(b) > 1500 and (best is None or len(b) > len(best[1])):
                best = ('word/' + tgt, b)
    except KeyError:
        pass
    return best


def parse(data):
    d = Document(io.BytesIO(data))
    body = d.element.body
    secoes = {}
    sec_tbls = []
    for tbl in body.iter(W + 'tbl'):
        s = secao_de(tbl)
        if s and s not in secoes:
            secoes[s] = ler_tabela(tbl)
            sec_tbls.append(tbl)
    dentro = set()
    for t in sec_tbls:
        for p in t.iter(W + 'p'):
            dentro.add(p)
    paras = [p for p in body.iter(W + 'p') if p not in dentro]
    textos = [txt(p).strip() for p in paras]
    textos = [t for t in textos if t]

    R = {'titulo_original': '', 'evento': '', 'veiculo': '', 'placa': '', 'natureza': '', 'ano': '', 'chassi': '',
         'cor': '', 'oficina': '', 'obs': [], 'data_original': '', 'avisos': []}
    for t in textos:
        if not R['titulo_original'] and not t.startswith('Evento'):
            R['titulo_original'] = t
        if t.startswith('Evento'):
            R['evento'] = campo(t, 'Evento:', ['Veículo:', 'Placa:', 'Natureza:'])
            R['veiculo'] = campo(t, 'Veículo:', ['Placa:', 'Natureza:'])
            R['placa'] = campo(t, 'Placa:', ['Natureza:', 'Veículo:'])
            R['natureza'] = campo(t, 'Natureza:', ['Veículo:', 'Placa:'])
            break
    for t in textos:
        if t.startswith('Ano/'):
            R['ano'] = campo(t, 'Ano/Modelo:', ['Chassi:', 'Cor:', 'Oficina:'])
            R['chassi'] = campo(t, 'Chassi:', ['Cor:', 'Oficina:'])
            R['cor'] = campo(t, 'Cor:', ['Oficina:'])
            R['oficina'] = campo(t, 'Oficina:', [])
            break
    # observações: parágrafos depois do título OBSERVAÇÃO
    obs_on = False
    for p in paras:
        t = txt(p).strip()
        if not t:
            continue
        if re.match(r'OBSERVA[ÇC]', t.upper()) and len(t) < 20:
            obs_on = True
            continue
        if obs_on:
            if re.match(r'^(Segunda|Terça|Quarta|Quinta|Sexta|Sábado|Domingo)', t):
                R['data_original'] = t
                break
            R['obs'].append(t)

    def linhas(nome):
        return secoes.get(nome, ([], []))

    h, L = linhas('SUBSTITUIÇÃO')
    ip, ifo, ipn, it, iq, ipr = (col(h, 'Peça'), col(h, 'Fornec'), col(h, 'Part'), col(h, 'Tempo'),
                                 col(h, 'Qtd'), None)
    # preço = última coluna "Preço" (não o bruto)
    for i, x in enumerate(h):
        if x.lower().startswith('preço') and 'bruto' not in x.lower():
            ipr = i
    g = lambda v, i: v[i] if i is not None and i < len(v) else ''
    R['sub'] = [{'nome': g(l['vals'], ip), 'forn': g(l['vals'], ifo), 'pn': g(l['vals'], ipn),
                 'tempo': g(l['vals'], it), 'qtd': g(l['vals'], iq), 'preco': g(l['vals'], ipr),
                 'amarelo': l['amarelo']} for l in L]
    h, L = linhas('DESMONTAGEM')
    R['desm'] = [{'nome': g(l['vals'], col(h, 'Peça')), 'pn': g(l['vals'], col(h, 'Part')),
                  'tempo': g(l['vals'], col(h, 'Tempo'))} for l in L]
    h, L = linhas('REPARAÇÃO')
    R['rep'] = [{'nome': g(l['vals'], col(h, 'Peça')), 'dano': g(l['vals'], col(h, 'Dano')),
                 'tempo': g(l['vals'], col(h, 'Tempo'))} for l in L]
    h, L = linhas('PINTURA')
    R['pint'] = [{'nome': g(l['vals'], col(h, 'Peça')), 'nivel': g(l['vals'], col(h, 'Nível')),
                  'sup': l['vals'][-1]} for l in L]
    h, L = linhas('CUSTOS ADICIONAIS')
    R['cust'] = [{'nome': l['vals'][0], 'tempo': g(l['vals'], col(h, 'Tempo')), 'preco': l['vals'][-1]} for l in L]

    # resumo
    h, L = linhas('RESUMO')
    res = {'setores': [], 'linhas': {}}
    setores = ('Mecânica', 'Funilaria', 'Tapeçaria', 'Vidraçaria', 'Elétrica', 'Reparação', 'Pintura')
    for l in L:
        v = l['vals']
        nome = v[0]
        if nome in setores and len(v) >= 4:
            res['setores'].append({'setor': nome, 'tempo': v[1], 'valor': v[2], 'custo': v[3]})
        elif nome.startswith('VALOR TOTAL') or 'MÃO DE OBRA R$' in nome:
            m = re.findall(r'R\$\s*([\d.,]+)', ' '.join(v))
            res['linhas']['_totais'] = m
        else:
            res['linhas'].setdefault(nome, v[-1] if len(v) > 1 else '')
    R['resumo'] = res
    R['logo'] = logo_do_cabecalho(data)
    return R


if __name__ == '__main__':
    import sys, json
    r = parse(open(sys.argv[1], 'rb').read())
    r['logo'] = r['logo'][0] if r['logo'] else None
    print(json.dumps(r, ensure_ascii=False, indent=1))
