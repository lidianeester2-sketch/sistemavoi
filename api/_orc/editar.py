"""Ponto de entrada: Word da regulação (bytes) → Word editado (bytes) + lista do que conferir."""
from parse import parse
from regras import montar_D
from montar import MONTADORES
from base import destacar, margem_topo


def linhas_estimadas(D):
    """Altura aproximada do conteúdo em 'linhas de tabela' (para centralizar na folha)."""
    n = 0
    for k, extra in (('sub', 3), ('desm', 3), ('rep', 3), ('pint', 3), ('cust', 3)):
        rows = D.get(k) or []
        if rows:
            n += extra + sum(1 + (len(r['nome'] if isinstance(r, dict) else r[0]) > 34) for r in rows)
    n += 4 + len(D['labour']) + 3  # resumo
    n += 3 + sum(1 + sum(len(t) for t, _ in o) // 110 for o in D['obs'])
    return n


def agrupar_pintura(pint):
    import re
    grupos = {}
    for n, sup in pint:
        grupos.setdefault(sup, []).append(n)
    out = []
    for sup, nomes in grupos.items():
        usados, final = set(), []
        for i, a in enumerate(nomes):
            if i in usados:
                continue
            par = None
            for j in range(i + 1, len(nomes)):
                b = nomes[j]
                for x, y, z in (('DIR.', 'ESQ.', 'DIR. /ESQ.'), ('ESQ.', 'DIR.', 'DIR. /ESQ.'),
                                ('DIANT.', 'TRAS.', 'DIANT. /TRAS.'), ('TRAS.', 'DIANT.', 'DIANT. /TRAS.')):
                    if j not in usados and a.replace(x, '#') == b.replace(y, '#') and '#' in a.replace(x, '#'):
                        par = (j, a.replace(x, z)); break
                if par:
                    break
            if par:
                usados.add(par[0]); final.append(par[1])
            else:
                final.append(a)
        out.append([' - '.join(final), sup])
    return out


def escolher_brancos(D):
    n = linhas_estimadas(D)
    teto = {'movimento': 11, 'mobili': 6, 'associacoes': 9, 'duplo': 6}[D['modelo']]
    # cada ~4 linhas de conteúdo a mais tira uma linha em branco do topo
    return max(1, min(teto, teto - (n - 22) // 4)), n


def _nota_de_texto(t):
    """'A peça: x…' → [('A peça:', True), (' x…', False)] (rótulo em negrito, como no padrão)."""
    import re
    t = t.strip()
    m = re.match(r'^(A peça:|As peças:|O serviço:|Os serviços:|A peça|As peças)\s*(.*)$', t, re.S)
    if m:
        rot = m.group(1) if m.group(1).endswith(':') else m.group(1) + ':'
        return [(rot, True), (' ' + m.group(2), False)]
    return [(t, False)]


def aplicar_ajustes(D, ajustes, dicionario):
    """Correções da editora: dicionário salvo (vale sempre) e ajustes desta edição (por item)."""
    usados = 0
    if dicionario:
        dic = {str(k).strip().upper(): str(v).strip().upper() for k, v in dicionario.items() if k and v}
        for s in D['sub']:
            k = s['original'].strip().upper()
            if k in dic:
                s['nome'] = dic[k]; usados += 1
    if usados:
        D['avisos'].append('%d nome(s) vieram das correções salvas pela edição.' % usados)
    if not ajustes:
        return
    nomes = ajustes.get('nomes') or {}
    for i, s in enumerate(D['sub']):
        v = nomes.get(str(i))
        if v is not None and str(v).strip():
            s['nome'] = str(v).strip().upper()
    if isinstance(ajustes.get('pint_lista'), list):   # pintura como ficou na tela (pode estar agrupada)
        D['pint'] = [[str(n).strip().upper(), str(sup)] for n, sup in ajustes['pint_lista'] if str(n).strip()]
    for chave in ('rep', 'cust', 'desm'):
        vals = ajustes.get(chave) or {}
        for i, row in enumerate(D.get(chave) or []):
            v = vals.get(str(i))
            if v is not None and str(v).strip():
                row[0] = str(v).strip().upper()
    if ajustes.get('veiculo'):
        D['veiculo'] = str(ajustes['veiculo']).strip().upper()
    if ajustes.get('obs') is not None:
        D['obs'] = [_nota_de_texto(t) for t in ajustes['obs'] if str(t).strip()]


def editar(data, agora=None, ia=None, forcar_modelo=None, ajustes=None, dicionario=None):
    R = parse(data)
    D = montar_D(R, agora=agora, forcar_modelo=forcar_modelo)
    ia_erro = None
    if ia:
        try:
            ia(D, R)
        except Exception as e:  # a IA nunca trava a edição
            ia_erro = '%s: %s' % (type(e).__name__, str(e)[:160])
            D['avisos'].append('A revisão por IA não respondeu (%s). O orçamento saiu só com as regras automáticas.'
                               % str(e)[:80])
    aplicar_ajustes(D, ajustes, dicionario)
    nb, n = escolher_brancos(D)
    if n > 44 and len(D['pint']) > 1 and not (ajustes and ajustes.get('pint_lista') is not None):
        D['pint'] = agrupar_pintura(D['pint'])
        D['avisos'].append('Pintura agrupada por %Sup. para tentar caber em uma página.')
        nb, n = escolher_brancos(D)
    out = MONTADORES[D['modelo']](D, n_blank=nb)
    if n > 46:
        out = margem_topo(out, 1400)
        D['avisos'].append('Orçamento longo: deve passar de uma página. Conferir a quebra no Word.')
    if D['destaques'] or D['comentarios']:
        texto = '\n'.join(c for _, c in D['comentarios']) or None
        out = destacar(out, D['destaques'] + [v for v, _ in D['comentarios']], texto)
    novos = [(s['original'], s['nome']) for s in D['sub'] if s['original'].upper() != s['nome']]
    info = {
        'arquivo': D['arquivo'], 'cliente': D['cliente'], 'modelo': D['modelo'], 'titulo': D['titulo'],
        'avisos': D['avisos'], 'nomes': novos[:60],
        'totais': {'mao_de_obra': D['tot_mo'], 'pecas': D['pecas'], 'total': D['tot_all']},
        # estado final, para a tela de correções
        'itens': [{'original': s['original'], 'nome': s['nome']} for s in D['sub']],
        'secoes': {k: [r[0] for r in (D.get(k) or [])] for k in ('desm', 'rep', 'cust')},
        'pint': [list(r) for r in D['pint']],
        'veiculo': D['veiculo'],
        'obs': [''.join(t for t, _ in o) for o in D['obs']],
        'ia_modelo': D.get('ia_usada'), 'ia_erro': ia_erro,
    }
    return out, info
