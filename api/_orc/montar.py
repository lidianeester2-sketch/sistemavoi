"""Montadores dos modelos da Lidi: Mobili, Associações, Movimento e Duplo.
Cada função recebe o dicionário D (ver regras.py) e devolve os bytes do .docx."""
import copy, io
from docx import Document
from docx.text.paragraph import Paragraph
from base import (W, V, txt, set_tc, tcs, fill_table, set_header, rebuild, evento_parts, set_total, modelo,
                  fix_colon, set_titulo, topo, manter_juntos, tira_bookmarks, alinhar_cabecalho, trocar_logo, salvar)

pl = lambda n: n != 1


def _peca_header(rows):
    return 'Peças' if pl(len(rows)) or (rows and ' - ' in rows[0][0]) else 'Peça'


def _remover_tabela(body, t):
    nxt = t.getnext()
    body.remove(t)
    if nxt is not None and nxt.tag == W + 'p' and not txt(nxt).strip() and not list(nxt.iter(V)):
        body.remove(nxt)


def _desm(body, rep_tbl, rows):
    """Desmontagem/Montagem: cópia da tabela de reparação (Peça, Tempo)."""
    dt = copy.deepcopy(rep_tbl)
    fill_table(dt, rows, 2)
    set_header(dt, 1, _peca_header(rows))
    set_header(dt, 0, 'DESMONTAGEM / MONTAGEM')
    blank = copy.deepcopy(rep_tbl.getnext())
    rep_tbl.addprevious(dt); rep_tbl.addprevious(blank)


def _data(tbl_or_p, data):
    for pp in tbl_or_p.iter(W + 'p'):
        rs = [r for r in pp.findall(W + 'r') if r.find(W + 't') is not None and (r.find(W + 't').text or '').strip()]
        if rs:
            rs[0].find(W + 't').text = data
            for r in rs[1:]:
                pp.remove(r)
            return


def _resumo(res, D, chaves, setor_antes='Mat. Pint.'):
    """chaves: lista (prefixo da linha no modelo, valor ou None)."""
    trs = res.findall(W + 'tr')
    lab = [txt(t).strip() for t in trs]
    find = lambda pre: [tr for tr, l in zip(trs, lab) if l.startswith(pre)]
    labour = [tr for tr, l in zip(trs[2:], lab[2:]) if not l.startswith(('Mat.', 'Adiciona', 'Peças', 'VALOR'))]
    ancora = find(setor_antes)[0]
    for v in D['labour']:
        tr = copy.deepcopy(labour[0])
        for tc, x in zip(tcs(tr), v):
            set_tc(tc, x)
        ancora.addprevious(tr)
    for tr in labour:
        res.remove(tr)
    for pre, val in chaves:
        rows = find(pre)
        if not rows:
            continue
        if val:
            set_tc(tcs(rows[0])[3], val)
            if pre.startswith('Adiciona'):
                set_tc(tcs(rows[0])[0], 'Adicionais' if pl(len(D['cust'])) else 'Adicional')
        else:
            res.remove(rows[0])
    return find('VALOR')


def _obs_paragrafos(d, D, primeiro_forn):
    """Remove observações de exemplo do modelo e insere as do orçamento depois do texto do fornecimento."""
    modelo_nota = None
    for p in list(d.paragraphs):
        if p.text.startswith(('As peças', 'A peça', 'O serviço', 'Os serviços')):
            if modelo_nota is None:
                modelo_nota = copy.deepcopy(p._p)
            prev = p._p.getprevious()
            p._p.getparent().remove(p._p)
            if prev is not None and prev.tag == W + 'p' and not txt(prev).strip() and not list(prev.iter(V)):
                prev.getparent().remove(prev)
    ps = d.paragraphs
    forn = [p for p in ps if p.text.startswith(('FO', 'OF'))]
    if forn:
        proto, anchor = forn[-1]._p, forn[-1]._p
    else:
        # sem peça o texto do fornecimento sai; as observações vão logo depois do título OBSERVAÇÃO
        # (antes elas se perdiam — 21886-3AV)
        tit = next((p for p in ps if p.text.startswith('OBSERVA')), None)
        if tit is None or (modelo_nota is None and not D['obs']):
            return
        if modelo_nota is not None:
            proto = modelo_nota
        else:   # o modelo não tem nota de exemplo: copia o título sem o sublinhado
            proto = copy.deepcopy(tit._p)
            for u in list(proto.iter(W + 'u')):
                u.getparent().remove(u)
        anchor = tit._p
    blank = proto.getprevious() if forn else None
    for note in D['obs']:
        b = copy.deepcopy(blank) if blank is not None and not txt(blank).strip() and not list(blank.iter(V)) else d.element.makeelement(W + 'p', {})
        np_ = copy.deepcopy(proto)
        rebuild(np_, note)
        anchor.addnext(b); b.addnext(np_); anchor = np_


def _titulo_obs(d, n_paragrafos):
    for p in d.paragraphs:
        if p.text.startswith('OBSERVA'):
            if n_paragrafos == 0:   # sem peça e sem observação: tira o título (a Lidi tirou no 17908-0PB)
                p._p.getparent().remove(p._p)
                return
            rs = [r for r in p.runs if r.text.strip(':') ]
            rs[0].text = 'OBSERVAÇÕES:' if n_paragrafos > 1 else 'OBSERVAÇÃO:'
            for r in rs[1:]:
                r.text = ''
            for r in p.runs:
                if r.text == ':':
                    r.text = ''
            return


def _sem_forn(d, prefixo):
    """Tira o parágrafo do texto de fornecimento (FO ou OF) e o branco antes dele."""
    for p in list(d.paragraphs):
        if p.text.startswith(prefixo):
            prev = p._p.getprevious()
            p._p.getparent().remove(p._p)
            if prev is not None and prev.tag == W + 'p' and not txt(prev).strip() and not list(prev.iter(V)):
                prev.getparent().remove(prev)


def _texto_associacao(d):
    for p in d.paragraphs:
        if p.text.startswith('FO') and 'fornecidas pela' in p.text:
            for r in p.runs:
                if 'fornecidas pela' in r.text:
                    import re
                    r.text = re.sub(r'fornecidas pela\s+\S+?(\.?)$', r'fornecidas pela associação\1', r.text)


def _cab_padrao(d, D):
    ps = d.paragraphs
    ev = next(p for p in ps if p.text.startswith('Evento'))
    an = next(p for p in d.element.body.iter(W + 'p') if txt(p).startswith('Ano/'))
    hl = D.get('destaque_cab', ())
    an_parts = [('Ano/Modelo:', True), (' ', False), (D['ano'], False), ('     ', False), ('Chassi:', True),
                (' ', False), (D['chassi'], False), ('     ', False), ('Cor:', True), (' %s     ' % D['cor'], False),
                ('Oficina:', True), (' ' + D['oficina'], False)]
    if D.get('modelo') == 'mobili':
        fixo = lambda g: ([('Evento:', True), (' ', False)] + evento_parts(D['evento']) +
                          [(g, False), ('Natureza:', True), (' ' + D['natureza'], False), (g, False),
                           ('Veículo:', True), (' ' + D['veiculo'], False)])
    else:
        fixo = lambda g: ([('Evento:', True), (' ', False)] + evento_parts(D['evento']) +
                          [(g, False), ('Veículo:', True), (' ' + D['veiculo'], False), (g, False),
                           ('Placa:', True), (' ' + D['placa'], False)])
    return alinhar_cabecalho(ev._p, an, fixo, None, an_parts, highlight=hl)


def _final(d, D, n_blank):
    set_titulo(d, D.get('titulo'))
    topo(d, n_blank)
    manter_juntos(d)
    tira_bookmarks(d.element.body)
    fix_colon(d)
    # último parágrafo vazio não gera página em branco
    from docx.shared import Pt
    from docx.enum.text import WD_LINE_SPACING
    last = d.paragraphs[-1]
    if not last.text.strip() and not list(last._p.iter(V)):
        pf = last.paragraph_format
        pf.space_before = Pt(0); pf.space_after = Pt(0)
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY; pf.line_spacing = Pt(1)


def _moto_tempo(tbl, col_idx, header_rows):
    trs = tbl.findall(W + 'tr')
    for i, tr in enumerate(trs[1:], start=1):
        cs = tcs(tr)
        if len(cs) > col_idx:
            set_tc(cs[col_idx], '') if cs[col_idx].find(W + 'p/' + W + 'r/' + W + 't') is not None else None


# ───────────────────────── Associações (FO) ─────────────────────────
def associacoes(D, n_blank=6):
    nome = {'protebem': 'protebem.docx', 'carvig': 'carvig.docx'}.get(D.get('tpl'), 'associacoes.docx')
    d = modelo(nome)
    body = d.element.body
    sub, rep, pint, cust, res, datet = body.findall(W + 'tbl')
    rows_sub = [[s['nome'], s['pn'], s['tempo'], s['qtd'], 'FO'] for s in D['sub']]
    if rows_sub:
        fill_table(sub, rows_sub)
        set_header(sub, 1, _peca_header(rows_sub))
        if D.get('moto'):
            _moto_tempo(sub, 2, 2)
    else:
        _remover_tabela(body, sub)
    if D.get('desm'):
        _desm(body, rep, D['desm'])
    for t, k in ((rep, 'rep'), (pint, 'pint')):
        if D[k]:
            fill_table(t, D[k]); set_header(t, 1, _peca_header(D[k]))
        else:
            _remover_tabela(body, t)
    if D['cust']:
        fill_table(cust, D['cust'])
        set_header(cust, 0, 'CUSTOS ADICIONAIS' if pl(len(D['cust'])) else 'CUSTO ADICIONAL')
    else:
        _remover_tabela(body, cust)
    tots = _resumo(res, D, [('Mat. Pint.', D.get('mat')), ('Adiciona', D.get('adic')),
                            ('Peças', D.get('pecas') if D['sub'] else None)])
    set_total(tots[0], D['tot_mo'])
    if D['sub'] and len(tots) > 1:
        set_total(tots[1], D['tot_all'])
    else:
        for tr in tots[1:]:
            res.remove(tr)
    _data(datet, D['date'])
    _cab_padrao(d, D)
    _texto_associacao(d)
    if not D['sub']:
        _sem_forn(d, 'FO')
    _obs_paragrafos(d, D, 'FO')
    _titulo_obs(d, len(D['obs']) + (1 if D['sub'] else 0))
    _final(d, D, n_blank)
    data = salvar(d)
    if D.get('logo'):
        data = trocar_logo(data, D['logo'], D.get('logo_altura'))
    return data


# ───────────────────────── Mobili ─────────────────────────
def mobili(D, n_blank=4):
    d = modelo('mobili.docx')
    body = d.element.body
    anotbl, _, sub, pint, cust, res, datet = body.findall(W + 'tbl')
    rows_sub = [[s['nome'], s['pn'], s['tempo'], s['qtd'], 'FO'] for s in D['sub']]
    if rows_sub:
        fill_table(sub, rows_sub, 2)
        set_header(sub, 1, _peca_header(rows_sub))
        if D.get('moto'):
            _moto_tempo(sub, 2, 2)
        # linhas amarelas do original (marcas da Lidi) continuam amarelas
        trs = sub.findall(W + 'tr')[2:]
        for tr, s in zip(trs, D['sub']):
            if s.get('amarelo'):
                for r in tr.iter(W + 'r'):
                    rpr = r.find(W + 'rPr')
                    if rpr is None:
                        rpr = r.makeelement(W + 'rPr', {}); r.insert(0, rpr)
                    if rpr.find(W + 'highlight') is None:
                        rpr.append(rpr.makeelement(W + 'highlight', {W + 'val': 'yellow'}))
    else:
        _remover_tabela(body, sub)
    reps = []
    if D.get('desm'):
        reps.append(('DESMONTAGEM / MONTAGEM', D['desm']))
    if D.get('rep'):
        reps.append(('REPARAÇÃO', D['rep']))
    if reps:
        src = modelo('reparacao_src.docx')
        proto = [t for t in src.element.body.findall(W + 'tbl') if txt(t).startswith('REPARAÇÃO')][0]
        for titulo, rows in reps:
            rt = copy.deepcopy(proto)
            fill_table(rt, rows, 2)
            set_header(rt, 1, _peca_header(rows))
            set_header(rt, 0, titulo)
            blank = copy.deepcopy(pint.getprevious())
            pint.addprevious(rt); pint.addprevious(blank)
    if D['pint']:
        fill_table(pint, D['pint'], 2); set_header(pint, 1, _peca_header(D['pint']))
    else:
        _remover_tabela(body, pint)
    if D['cust']:
        fill_table(cust, D['cust'], 2)
        set_header(cust, 0, 'CUSTOS ADICIONAIS' if pl(len(D['cust'])) else 'CUSTO ADICIONAL')
    else:
        _remover_tabela(body, cust)
    tots = _resumo(res, D, [('Mat. Pint.', D.get('mat')), ('Adiciona', D.get('adic'))])
    if not D['sub']:
        for tr in res.findall(W + 'tr'):
            if txt(tr).strip().startswith('Peças'):
                res.remove(tr)
    set_total(tots[0], D['tot_mo'])
    _data(datet, D['date'])
    _cab_padrao(d, D)
    if not D['sub']:
        _sem_forn(d, 'FO')
    _obs_paragrafos(d, D, 'FO')
    _titulo_obs(d, len(D['obs']) + (1 if D['sub'] else 0))
    _final(d, D, n_blank)
    return salvar(d)


# ───────────────────────── Movimento (OF) ─────────────────────────
def movimento(D, n_blank=3):
    d = modelo('movimento.docx')
    body = d.element.body
    _, sub, rep, pint, cust, res, obs = body.findall(W + 'tbl')
    rows_sub = [[s['nome'], 'OF', s['pn'], s['tempo'], s['qtd'], s['preco']] for s in D['sub']]
    if rows_sub:
        fill_table(sub, rows_sub, 3)
        set_header(sub, 2, _peca_header(rows_sub))
        if D.get('moto'):
            _moto_tempo(sub, 3, 3)
    else:
        _remover_tabela(body, sub)
    if D.get('desm'):
        _desm(body, rep, D['desm'])
    for t, k in ((rep, 'rep'), (pint, 'pint')):
        if D[k]:
            fill_table(t, D[k], 2); set_header(t, 1, _peca_header(D[k]))
        else:
            _remover_tabela(body, t)
    if D['cust']:
        fill_table(cust, D['cust'], 2)
        set_header(cust, 0, 'CUSTOS ADICIONAIS' if pl(len(D['cust'])) else 'CUSTO ADICIONAL')
    else:
        _remover_tabela(body, cust)
    tots = _resumo(res, D, [('Mat. Pint.', D.get('mat')), ('Adiciona', D.get('adic')),
                            ('Peças', D.get('pecas') if D['sub'] else None)])
    set_total(tots[0], D['tot_mo'])
    if D['sub'] and len(tots) > 1:
        set_total(tots[1], D['tot_all'])
    else:
        for tr in tots[1:]:
            res.remove(tr)
    cell = obs.find(W + 'tr').find(W + 'tc')
    ps = cell.findall(W + 'p')
    title, blank_p, fo, note_proto, date_p = ps[0], ps[1], ps[2], ps[4], ps[-1]
    n_obs = len(D['obs']) + (1 if D['sub'] else 0)
    if n_obs:
        rebuild(title, [('OBSERVAÇÕES:' if n_obs > 1 else 'OBSERVAÇÃO:', True)])
    else:
        cell.remove(title)
    for p in ps[3:-1]:
        cell.remove(p)
    anchor = fo
    if not D['sub']:
        anchor = blank_p
        cell.remove(fo)
    for note in D['obs']:
        b = copy.deepcopy(blank_p); np_ = copy.deepcopy(note_proto)
        rebuild(np_, note)
        anchor.addnext(b); b.addnext(np_); anchor = np_
    b = copy.deepcopy(blank_p); anchor.addnext(b)
    rebuild(date_p, [(D['date'], True)])
    _cab_padrao(d, D)
    set_titulo(d, D.get('titulo'))
    topo(d, n_blank)
    manter_juntos(d, tudo=True)
    fix_colon(d)
    return salvar(d)


# ───────────────────────── Duplo (OF amarelo + FO) ─────────────────────────
def duplo(D, n_blank=4):
    d = modelo('duplo.docx')
    body = d.element.body
    sub, rep, pint, cust, res, datet = body.findall(W + 'tbl')
    rows_sub = [[s['nome'], s['forn'], s['pn'], s['tempo'], s['qtd'], s['preco'] if s['forn'] == 'OF' else '---']
                for s in D['sub']]
    fill_table(sub, rows_sub, 2)
    set_header(sub, 1, _peca_header(rows_sub))
    if D.get('moto'):
        _moto_tempo(sub, 3, 2)
    if D.get('desm'):
        _desm(body, rep, D['desm'])
    for t, k in ((rep, 'rep'), (pint, 'pint')):
        if D[k]:
            fill_table(t, D[k], 2); set_header(t, 1, _peca_header(D[k]))
        else:
            prev = t.getprevious()
            if prev is not None and prev.tag == W + 'p' and not txt(prev).strip() and not list(prev.iter(V)):
                body.remove(prev)
            body.remove(t)
    if D['cust']:
        fill_table(cust, D['cust'], 2)
        set_header(cust, 0, 'CUSTOS ADICIONAIS' if pl(len(D['cust'])) else 'CUSTO ADICIONAL')
    else:
        prev = cust.getprevious()
        if prev is not None and prev.tag == W + 'p' and not txt(prev).strip() and not list(prev.iter(V)):
            body.remove(prev)
        body.remove(cust)
    todos_of = all(s['forn'] == 'OF' for s in D['sub'])
    tots = _resumo(res, D, [('Mat. Pint.', D.get('mat')), ('Adiciona', D.get('adic')),
                            ('Peças (OF)', D.get('pecas_of')), ('Peças (FO)', None if todos_of else D.get('pecas_fo'))])
    vals = [D['tot_mo'], D['tot_of']] + ([] if todos_of else [D['tot_all']])
    for tr, v in zip(tots, vals):
        set_total(tr, v)
    for tr in tots[len(vals):]:
        res.remove(tr)
    _data(datet, D['date'])
    _cab_padrao(d, D)
    _texto_associacao(d)
    if todos_of:
        _sem_forn(d, 'FO')
    _obs_paragrafos(d, D, 'FO')
    _titulo_obs(d, 2)
    # bloco das observações junto
    els = list(body.iterchildren())
    i = next((k for k, el in enumerate(els) if el.tag == W + 'p' and txt(el).startswith('OBSERVA')), None)
    if i is not None:
        for el in els[i - 1:]:
            if el.tag == W + 'p':
                Paragraph(el, None).paragraph_format.keep_with_next = True
            if el.tag == W + 'tbl':
                break
    _final(d, D, n_blank)
    data = salvar(d)
    if D.get('logo'):
        data = trocar_logo(data, D['logo'], D.get('logo_altura'))
    return data


MONTADORES = {'associacoes': associacoes, 'mobili': mobili, 'movimento': movimento, 'duplo': duplo}
