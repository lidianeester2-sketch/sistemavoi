import os
"""Transforma o que foi lido do original (parse.py) no dicionário D dos montadores,
aplicando as regras de edição. Junta também a lista do que conferir."""
import re, datetime
from nomes import nome, limpar_pn
from base import width, evento_parts

CLIENTES = {
    '': ('Mobili', 'mobili'), 'PB': ('Protebem', 'associacoes'), 'GR': ('GRAM', 'associacoes'),
    'PR': ('Promise', 'associacoes'), 'SY': ('Sygma', 'associacoes'),
    'AV': ('ASVIC', 'associacoes'), 'CV': ('Carvig', 'associacoes'), 'LE': ('LIKE', 'associacoes'),
    'PS': ('Proo Seguros', 'associacoes'), 'MM': ('Movimento Mais Brasil', 'movimento'),
    'MV': ('Moove Proteção Veicular', 'associacoes'),
}
# altura do logo no cabeçalho (EMU), como nas edições da Lidi
LOGO_ALTURA = {'AV': 887186, 'PB': 694394, 'GR': 500000, 'LE': 450000, 'PS': 600000, 'CV': 654685, 'MV': 600000, 'PR': 700000, 'SY': 800000}
TEMPLATE = {'PB': 'protebem', 'CV': 'carvig'}
DIAS = ['Segunda-feira', 'Terça-feira', 'Quarta-feira', 'Quinta-feira', 'Sexta-feira', 'Sábado', 'Domingo']
MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro',
         'novembro', 'dezembro']
FEMININO = {'PRETO': 'PRETA', 'BRANCO': 'BRANCA', 'VERMELHO': 'VERMELHA', 'AMARELO': 'AMARELA', 'ROXO': 'ROXA',
            'DOURADO': 'DOURADA', 'PRATEADO': 'PRATEADA', 'BRONZEADO': 'BRONZEADA'}
ANO_CHASSI = dict(zip('Y123456789ABCDEFGHJKLMNPRSTVWX',
                      list(range(2000, 2010)) + list(range(2010, 2031))))
MOTO_MARCAS = ('HONDA', 'YAMAHA', 'SUZUKI', 'SHINERAY', 'DAFRA', 'KAWASAKI', 'HARLEY', 'TRIUMPH', 'BMW', 'KTM',
               'TRAXX', 'HAOJUE', 'JTA', 'MOTTU', 'AVELLOZ', 'BAJAJ', 'ROYAL')
MOTO_MODELOS = r'\b(CG|CB|NXR|BROS|BIZ|POP|XRE|CBR|PCX|NC|XR|TITAN|FAN|FAZER|YBR|FACTOR|LANDER|CROSSER|NMAX|XTZ|' \
               r'MT-?\d+|FZ\d*|INTRUDER|YES|GSX|BURGMAN|XY\d+|JET|ELITE|ADV|SAHARA|TORNADO|TWISTER|HORNET|NEO|' \
               r'CRYPTON|DUKE|NINJA|Z\d{3})\b'
MOTO_PECAS = ('GUIDÃO', 'GUIDAO', 'MANETE', 'BENGALA', 'MANOPLA', 'RABETA', 'PEDAL APOIO', 'CAREN. TANQUE', 'MESA INF',
              'GARFO', 'RAIO', 'CAVALETE')


def br(v):
    return ('{:,.2f}'.format(v)).replace(',', 'X').replace('.', ',').replace('X', '.')


def num(s):
    s = (s or '').replace('R$', '').strip()
    if not s or s in ('---', '-'):
        return 0.0
    try:
        return float(s.replace('.', '').replace(',', '.'))
    except ValueError:
        return 0.0


def hoje(agora=None):
    d = agora or (datetime.datetime.utcnow() - datetime.timedelta(hours=3))
    return '%s, %02d de %s de %d.' % (DIAS[d.weekday()], d.day, MESES[d.month - 1], d.year)


def sufixo(evento):
    m = re.search(r'\d+-\d([A-Z]{2})?\s*$', evento.strip())
    return (m.group(1) or '') if m else None


ROMANO = {'1': '', '2': 'II', '3': 'III', '4': 'IV', '5': 'V', 'I': '', 'II': 'II', 'III': 'III', 'IV': 'IV', 'V': 'V'}


def _titulo_comp(ordem):
    """Formato da Lidi (dez/2026): o número vem antes — "II ORÇAMENTO COMPLEMENTAR"."""
    return ((ordem + ' ') if ordem else '') + 'ORÇAMENTO COMPLEMENTAR'


def titulo(original):
    t = (original or '').upper().strip()
    if 'COMPLEMENT' in t:
        m = re.search(r'(?<![A-Z])(IV|V|I{1,3}|\d)(?![A-Z])', re.sub(r'[()]', ' ', t))
        return _titulo_comp(ROMANO.get(m.group(1), '') if m else '')
    if t.startswith('ORÇAMENTO'):
        return t
    return 'ORÇAMENTO'


def titulo_pelo_arquivo(tit, nome):
    """O "COMP" às vezes só está no nome do arquivo (ex.: A202611S21I_17908-0PB_COMP.docx)."""
    n = re.sub(r'\.DOCX$', '', (nome or '').upper()).replace('_', ' ')
    m = re.search(r'(?<![A-Z])COMP(?:L\w*)?(?![A-Z])\s*[-.]?\s*(IV|V|I{1,3}|\d)?(?![A-Z0-9])', n)
    if not m:
        return tit
    ordem = ROMANO.get(m.group(1) or '', '')
    if 'COMPLEMENT' in (tit or ''):
        return tit if (not ordem or tit.split(' ')[0] in ('II', 'III', 'IV', 'V')) else _titulo_comp(ordem)
    return _titulo_comp(ordem)


def nome_arquivo(evento, tit):
    base = evento.strip().replace(' ', '_', 1)
    var = ''
    if 'COMPLEMENTAR' in tit:
        rest = tit.replace('ORÇAMENTO COMPLEMENTAR', '').strip(' ()')
        var = ' - ORÇ COMP' if not rest else ' - COMP %d' % {'II': 2, 'III': 3, 'IV': 4}.get(rest, 2)
    elif tit != 'ORÇAMENTO':
        var = ' - ' + tit
    return '%s%s - EDITADA.docx' % (base, var)


def eh_moto(R):
    v = (R['veiculo'] or '').upper()
    marca = any(v.startswith(m) or ('/' + m) in v or v.startswith('JTA/' + m) for m in MOTO_MARCAS)
    modelo = re.search(MOTO_MODELOS, v.replace('/', ' ')) is not None
    pecas = sum(any(k in s['nome'].upper() for k in MOTO_PECAS) for s in R['sub'])
    chassi = (R['chassi'] or '')[:3] in ('9C2', '9C6', '9CD', '95V', '94J', '99H')
    return (marca and modelo) or chassi or pecas >= 2


def veiculo_candidatos(v, moto):
    v = (v or '').upper().strip()
    v = re.sub(r'^I/', '', v)
    v = re.sub(r'^JTA/', '', v)
    v = re.sub(r'^W/', 'VW/', v)
    v = re.sub(r'^(CHEVROLET|CHEV)\b/?', 'GM ', v)
    v = re.sub(r'^GM/', 'GM ', v)
    v = v.replace('/', ' ', 1)
    v = re.sub(r'\b(19|20)\d\d(\s*/\s*(19|20)\d\d)?\b', ' ', v)
    toks = []
    for t in v.split():
        if re.fullmatch(r'\d\.\d\w*', t) or re.fullmatch(r'(10|12|13|14|15|16|18|20)(M|MT|TA|TAT|AT|L|V)?', t) and not moto:
            continue
        if t in ('FLEX', 'TOTALFLEX', 'TSI', 'TURBO', 'HEV', 'EV') or t.endswith('FLEX') and len(t) > 4:
            continue
        t = re.sub(r'^(\w+?)(\d\.\d|20)FLEX$', r'\1', t)
        if moto:
            t = re.sub(r'^([A-Z]{2,4})(\d{3})$', r'\1 \2', t)
        toks.append(t)
    toks = ' '.join(toks).split()
    cands = []
    for n in range(len(toks), 1, -1):
        cands.append(' '.join(toks[:n]))
    return cands or [' '.join(toks)]


def escolher_veiculo(cands, D, label):
    """Primeiro nome em que a linha do Evento fica com pelo menos ~12 espaços (regra da Lidi)."""
    an = [('Ano/Modelo:', True), (' %s     ' % D['ano'], False), ('Chassi:', True), (' %s     ' % D['chassi'], False),
          ('Cor:', True), (' %s     ' % D['cor'], False), ('Oficina:', True), (' ' + D['oficina'], False)]
    alvo = width(an)
    for c in cands:
        if label == 'Natureza:':
            fixo = [('Evento:', True), (' ', False)] + evento_parts(D['evento']) + [('Natureza:', True),
                    (' ' + D['natureza'], False), ('Veículo:', True), (' ' + c, False)]
        else:
            fixo = [('Evento:', True), (' ', False)] + evento_parts(D['evento']) + [('Veículo:', True),
                    (' ' + c, False), ('Placa:', True), (' ' + D['placa'], False)]
        sobra = alvo - width(fixo)
        gap = sobra / 2 / width([(' ', False)])
        if gap >= 12:
            return c
    return cands[-1]


def checar_chassi(chassi, ano, avisos, destaques, veiculo=''):
    c = re.sub(r'\s', '', (chassi or '').upper())
    if 'O' in c or 'Q' in c or 'I' in c:
        novo = c.replace('O', '0').replace('Q', '0').replace('I', '1')
        avisos.append('Chassi tinha letra O/I/Q (não existe em chassi): corrigido de %s para %s. Conferir.' % (c, novo))
        c = novo
    if c.startswith('9BM') and veiculo.startswith(('VW', 'W/')):
        avisos.append('Chassi de VW começando com 9BM: corrigido para 9BW. Conferir.')
        c = '9BW' + c[3:]
    if len(c) != 17:
        avisos.append('Chassi com %d caracteres (deveria ter 17): %s. Conferir.' % (len(c), c))
        destaques.append(c)
    anos = re.findall(r'(19|20)(\d\d)', ano or '')
    anos = [int(a + b) for a, b in anos]
    a = re.sub(r'\s', '', ano or '')
    if len(c) == 17:
        cod = ANO_CHASSI.get(c[9])
        possiveis = {cod, cod - 30 if cod else None} if cod else set()
        if len(anos) == 1:
            # O chassi só mostra o ano modelo; a fabricação pode ser o ano anterior (17908-0PB: 2012/2013).
            # Por isso não completa mais: marca para a edição completar.
            if anos[0] in possiveis:
                avisos.append('Ano/Modelo com um ano só (%s). O chassi indica ano modelo %d; a fabricação pode ser %d ou %d. '
                              'Completar no Word ou em "Corrigir algo".' % (ano, anos[0], anos[0] - 1, anos[0]))
            else:
                avisos.append('Ano/Modelo com um ano só (%s) e o chassi não confirma. Conferir.' % ano)
            destaques.append(a)
        elif len(anos) == 2 and possiveis and anos[1] not in possiveis:
            avisos.append('O 10º caractere do chassi (%s) não bate com o ano modelo %d. Conferir.' % (c[9], anos[1]))
            destaques.append(c)
    elif len(anos) == 1:
        avisos.append('Ano/Modelo com um ano só (%s). Conferir.' % ano)
        destaques.append(a)
    return c, a


# ─── observações ─────────────────────────────────────────────
INTERNAS = ('ENVIAR ORÇAMENTO', 'PARA NEGOCIAÇÃO', 'PARA NEGOCIACAO', 'AGUARDANDO', 'FAVOR ', 'LIGAR ')
EXTENSO = [
    (r'\bDIANT(?:EIR[OA])?\b\.?', 'dianteiro'), (r'\bTRAS(?:EIR[OA])?\b\.?', 'traseiro'),
    (r'\bDIR(?:EIT[OA])?\b\.?', 'direito'), (r'\bESQ(?:UERD[OA])?\b\.?', 'esquerdo'), (r'\bLD\b', 'direito'),
    (r'\bLE\b', 'esquerdo'), (r'\bINF(?:ERIOR)?\b\.?', 'inferior'), (r'\bSUP(?:ERIOR)?\b\.?', 'superior'),
    (r'\bP[ÁA]RA[\s\-]?CHOQUE\b|\bP;\s*CHOQUE\b', 'para-choque'), (r'\bP[ÁA]RA[\s\-]?LAMA\b|\bP;\s*LAMA\b', 'para-lama'),
    (r'\bP[ÁA]RA[\s\-]?BARRO\b|\bP;\s*BARRO\b', 'para-barro'), (r'\bP[ÁA]RA[\s\-]?BRISA\b|\bP;\s*BRISA\b', 'para-brisa'),
    (r'\b(DO\s+)?LADO\s+', ''), (r'\bSEMI[\s\-]EIXO\b', 'semieixo'), (r'\bCAPO\b', 'capô'), (r'\bSCANER\b', 'scanner'), (r'\bDIAGNOSTICO\b', 'diagnóstico'),
]
SER = r'ser(?:[áa]|ão|ao)'
CORTES = (r'\b(n[ãa]o\s+' + SER + r'|' + SER + r'\s+apreciad|' + SER + r'\s+avaliad|' + SER + r'\s+tratad|'
          r'n[ãa]o\s+guarda|n[ãa]o\s+t[êe]m|n[ãa]o\s+fa[zs]|n[ãa]o\s+possu|n[ãa]o\s+[ée]\s|possu[ei]m?\s|'
          r'apresenta|visto\s+que|trata-se|j[áa]\s+(foi|foram)|est[áa]o?\s+|oficina\s+informa|'
          r'n[ãa]o\s+foi|n[ãa]o\s+foram)')
FEM_EXC = {'pisca', 'guia', 'para-lama', 'para-choque', 'para-barro', 'para-brisa', 'sistema', 'problema', 'guidão', 'capô'}
ADJ = {'lateral', 'central', 'inferior', 'superior', 'externo', 'externa', 'interno', 'interna', 'dianteiro',
       'traseiro', 'direito', 'esquerdo'}


def _concordar(parte):
    ws = parte.split(' ')
    out = []
    for i, w in enumerate(ws):
        if w in ('dianteiro', 'traseiro', 'direito', 'esquerdo'):
            j = i - 1
            while j >= 0 and ws[j] in ADJ:
                j -= 1
            noun = ws[j] if j >= 0 else ''
            plural = noun.endswith('s') and len(noun) > 3
            base = noun[:-1] if plural else noun
            fem = (base.endswith(('a', 'ção', 'gem', 'dade')) and base not in FEM_EXC)
            w2 = w[:-1] + 'a' if fem else w
            if plural:
                w2 += 's'
            out.append(w2)
        else:
            out.append(w)
    return ' '.join(out)


def _lista_pecas(trecho):
    t = trecho.strip(' .:;')
    t = re.sub(r'^[\s–-]*(como|tais como)?\s*:?[\s–-]*', '', t, flags=re.I)
    for a, b in EXTENSO:
        t = re.sub(a, b, t, flags=re.I)
    t = re.sub(r'\s+[–-]\s+', ', ', t)
    t = re.sub(r'\s+e\s+', ', ', t, flags=re.I)
    t = re.sub(r'\s*,\s*', ', ', t).lower()
    t = re.sub(r'\s+', ' ', t)
    return [_concordar(p.strip(' .–-')) for p in t.split(',') if p.strip(' .–-')]


def _juntar(partes):
    return partes[0] if len(partes) == 1 else ', '.join(partes[:-1]) + ' e ' + partes[-1]


def observacoes(obs_orig, avisos):
    """Separa as observações do original nos grupos do padrão. Devolve lista de notas (lista de (texto, negrito))."""
    grupos = {'apreciar': [], 'nexo': [], 'acessorio': [], 'reembolso': [], 'inicial': []}
    outras = []
    texto = ' '.join(o for o in obs_orig if not re.match(r'\s*(FO|OF)\s*[–-]', o))
    for m in re.findall(r'ENVIAR OR[ÇC]AMENTO.*?NEGOCIA[ÇC][ÃA]O', texto, flags=re.I):
        avisos.append('Observação interna retirada: "%s".' % m[:120])
        texto = texto.replace(m, ' ')
    # quebra em frases que começam com "A PEÇA"/"AS PEÇAS"/"O SERVIÇO"
    frases = re.split(r'(?=\b(?:A|AS)\s+PE[ÇC]AS?\b|\b(?:O|OS)\s+SERVI[ÇC]OS?\b)', texto, flags=re.I)
    for f in frases:
        f = f.strip()
        if not f:
            continue
        up = f.upper()
        if any(k in up for k in INTERNAS) and not re.search(r'PE[ÇC]AS?\s*:', up):
            avisos.append('Observação interna retirada: "%s".' % f[:120])
            continue
        if re.match(r'(FO|OF)\s*[–-]\s*S[ÃA]O PE[ÇC]AS', f, re.I):
            continue
        m = re.match(r'(?:(?:A|AS)\s+)?PE[ÇC]AS?(?:\s+E\s+SERVI[ÇC]OS?)?\s*(?:COMO)?\s*:?\s*(.*)', f, re.I | re.S)
        if not m:
            if re.search(CORTES, f, re.I) and re.search(r'desmontagem|nexo|apreciad|avaliad|original de f', f, re.I):
                m = re.match(r'(.*)', f, re.S)
            else:
                outras.append(f); continue
        resto = m.group(1)
        corte = re.split(CORTES, resto, maxsplit=1, flags=re.I)
        pecas = _lista_pecas(corte[0])
        if not pecas:
            outras.append(f); continue
        up = resto.upper()
        if 'ORÇAMENTO INICIAL' in up or 'ORCAMENTO INICIAL' in up or 'JÁ FOI AUTORIZ' in up or 'JÁ FORAM' in up:
            grupos['inicial'] += pecas
        elif 'NEXO' in up or 'RELAÇÃO COM' in up or 'PRÉ EXISTENTE' in up or 'FAZ PARTE' in up or 'FAZEM PARTE' in up or 'PRÉ-EXISTENTE' in up or 'PRE-EXISTENTE' in up or 'PREEXISTENTE' in up:
            grupos['nexo'] += pecas
        elif 'DESMONTAGEM' in up or 'APRECIAD' in up or 'AVALIAD' in up:
            grupos['apreciar'] += pecas
        elif 'ACESSÓRIO' in up or 'ACESSORIO' in up or 'ORIGINAL DE F' in up:
            grupos['acessorio'] += pecas
        elif 'REEMBOLSO' in up:
            grupos['reembolso'] += pecas
        else:
            outras.append(f)
            avisos.append('Observação fora do padrão mantida como veio: "%s". Conferir.' % f[:120])
    notas = []

    def nota(lista, um, varios):
        if not lista:
            return
        so_um = len(lista) == 1 and not re.match(r'^\w+s\b', lista[0])
        rot = 'A peça:' if so_um else 'As peças:'
        notas.append([(rot, True), (' %s %s' % (_juntar(lista), um if so_um else varios), False)])
    nota(grupos['apreciar'], 'será apreciada após a desmontagem e a devida identificação de danos.',
         'serão apreciadas após a desmontagem e a devida identificação de danos.')
    nota(grupos['nexo'], 'não guarda nexo de causalidade com o evento danoso de colisão.',
         'não guardam nexo de causalidade com o evento danoso de colisão.')
    nota(grupos['acessorio'], 'não será contemplada, trata-se de acessório não original de fábrica.',
         'não serão contempladas, trata-se de acessórios não originais de fábrica.')
    nota(grupos['reembolso'], 'será tratada como reembolso.', 'serão tratadas como reembolso.')
    nota(grupos['inicial'], 'já foi autorizada no orçamento inicial.', 'já foram autorizadas no orçamento inicial.')
    for o in outras:
        notas.append([(o, False)])
    return notas, grupos, outras


# ─── principal ─────────────────────────────────────────────
def montar_D(R, agora=None, forcar_modelo=None):
    avisos, destaques, comentarios = [], [], []
    ev = re.sub(r'\s+', ' ', R['evento'].strip())
    ev = re.sub(r'^([A-Z]\d+[A-Z]\d+[A-Z])(\d)', r'\1 \2', ev)   # "A202612S05I22930-3AV" → com espaço
    suf = sufixo(ev)
    if suf is None or suf not in CLIENTES:
        raise ValueError('Não reconheci o cliente pelo final do evento (%s). Sufixos aceitos: %s.'
                         % (ev, ', '.join(k or '(sem sufixo = Mobili)' for k in CLIENTES)))
    cliente, mod = CLIENTES[suf]
    moto = eh_moto(R)
    tit = titulo(R['titulo_original'])

    # substituição
    amarelas = [s for s in R['sub'] if s['amarelo']]
    if mod == 'associacoes' and amarelas:
        mod = 'duplo'
    todas_of = forcar_modelo == 'duplo_of'
    if todas_of:
        forcar_modelo = 'duplo'
    if forcar_modelo:
        mod = forcar_modelo
    sub = []
    for s in R['sub']:
        forn = 'OF' if (mod == 'movimento' or (mod == 'duplo' and (s['amarelo'] or todas_of))) else 'FO'
        t = s['tempo'] if num(s['tempo']) > 0 else '0,00'   # substituição: tempo zerado = 0,00 (Lidi, 30/12/2026); resto ---
        sub.append({'nome': nome(s['nome'], 'sub', moto), 'original': s['nome'], 'pn': limpar_pn(s['pn']),
                    'tempo': '' if moto else t, 'qtd': s['qtd'] or '1,00', 'preco': s['preco'], 'forn': forn,
                    'amarelo': s['amarelo'] and mod == 'mobili'})
    # alma/capa repetidas
    vistos = {}
    for s in sub:
        vistos.setdefault(s['nome'], []).append(s)
    for n, lst in vistos.items():
        if len(lst) > 1:
            for s in lst:
                if 'ALMA' in s['original'].upper() and '(ALMA)' not in s['nome']:
                    s['nome'] += ' (ALMA)'
    desm = [[nome(x['nome'], 'desm', moto), x['tempo'] if num(x['tempo']) > 0 else '---'] for x in R.get('desm', [])]
    rep = [[nome(x['nome'], 'rep', moto), x['tempo']] for x in R['rep']]
    pint = []
    for x in R['pint']:
        n = nome(x['nome'], 'pint', moto)
        if 'DIFUMIN' in (x['nivel'] or '').upper():
            n += ' (DIFUMIN.)'
        pint.append([n, x['sup']])
    # resumo
    res = R['resumo']
    setores = res['setores']
    if setores and all(num(s['tempo']) == 0 for s in setores) and sum(num(s['custo']) for s in setores) == 0:
        labour = []
        if sub or R['cust']:
            avisos.append('Setores de mão de obra zerados no resumo: não criei linhas de setor nem distribuí o "Total Mão Obra".')
    else:
        labour = []
        for s in setores:
            if num(s['tempo']) == 0 and num(s['custo']) == 0:
                continue
            calc = round(num(s['tempo']) * num(s['valor']), 2)
            if abs(calc - num(s['custo'])) > 0.011:
                avisos.append('Resumo: %s %s × %s = %s, mas o original diz %s. Usei o cálculo.'
                              % (s['setor'], s['tempo'], s['valor'], br(calc), s['custo']))
                destaques.append(br(calc))
                comentarios.append((br(calc), 'O original trazia %s para %s. %s h × R$ %s = R$ %s.'
                                    % (s['custo'], s['setor'], s['tempo'], s['valor'], br(calc))))
                s = dict(s, custo=br(calc))
            labour.append([s['setor'], s['tempo'], s['valor'], s['custo']])
    taxa = None
    if setores:
        vs = [num(s['valor']) for s in setores if num(s['valor']) > 0]
        taxa = max(set(vs), key=vs.count) if vs else None
    cust, adic_calc = [], 0.0
    for c in R['cust']:
        t, p = num(c['tempo']), num(c['preco'])
        adic_calc += p if p else (t * taxa if taxa else 0)
        cust.append([nome(c['nome'], 'cust', moto), c['tempo'] if t > 0 else '---', c['preco'] if p > 0 else '---'])
    L = res['linhas']
    mat = num(L.get('Material Pintura', ''))
    adic_orig = num(L.get('Adicionais', '')) if 'Adicionais' in L else None
    so_tempo = any(num(c['tempo']) > 0 and num(c['preco']) == 0 for c in R['cust'])
    if so_tempo and adic_orig is not None:
        adic_calc = adic_orig   # itens cobrados por hora: o valor/hora varia, fica o do original
    adic = adic_calc if R['cust'] else (adic_orig or 0.0)
    if R['cust'] and adic_orig is not None and abs(adic_orig - adic_calc) > 0.011:
        # os itens podem ter tempo com outra taxa: confia no original se a diferença for só isso
        avisos.append('Custos adicionais somam R$ %s, mas o resumo do original diz R$ %s. Usei a soma.'
                      % (br(adic_calc), br(adic_orig)))
        destaques.append(br(adic))
        comentarios.append((br(adic), 'Os custos adicionais somam R$ %s e o original dizia R$ %s (diferença de R$ %s). '
                            'Conferir se algum item tem tempo cobrado com outro valor/hora.'
                            % (br(adic_calc), br(adic_orig), br(abs(adic_orig - adic_calc)))))
    pecas = sum(num(s['preco']) for s in sub)
    pecas_orig = sum(num(v) for k, v in L.items() if k.startswith('Peças (Original'))
    if sub and pecas_orig and abs(pecas - pecas_orig) > 0.011:
        avisos.append('Peças somam R$ %s, mas o resumo do original diz R$ %s. Usei a soma.' % (br(pecas), br(pecas_orig)))
        destaques.append(br(pecas))
        comentarios.append((br(pecas), 'As peças somam R$ %s e o original dizia R$ %s (diferença de R$ %s).'
                            % (br(pecas), br(pecas_orig), br(abs(pecas - pecas_orig)))))
    mo = sum(num(x[3]) for x in labour) + mat + adic
    tot_orig = L.get('_totais') or []
    if len(tot_orig) >= 2 and labour:
        mo_orig = num(tot_orig[1])
        if abs(mo_orig - mo) > 0.011:
            avisos.append('Total de M.O: os itens somam R$ %s e o original dizia R$ %s. Usei a soma.' % (br(mo), br(mo_orig)))
            comentarios.append((br(mo), 'A mão de obra soma R$ %s e o original dizia R$ %s (diferença de R$ %s).'
                                % (br(mo), br(mo_orig), br(abs(mo_orig - mo)))))
    sin = num(L.get('Total do Sinistro', ''))
    if sin and abs(sin - (mo + pecas)) > 0.011:
        avisos.append('Total do sinistro do original (R$ %s) não bate com M.O + peças (R$ %s). Usei a soma.'
                      % (br(sin), br(mo + pecas)))

    # cabeçalho
    chassi, ano = checar_chassi(R['chassi'], R['ano'], avisos, destaques, (R['veiculo'] or '').upper())
    cor = FEMININO.get((R['cor'] or '').upper().strip(), (R['cor'] or '').upper().strip())
    D = {'modelo': mod, 'cliente': cliente, 'evento': ev, 'placa': (R['placa'] or '').strip(),
         'natureza': (R['natureza'] or 'COLISÃO').upper().strip(), 'ano': ano, 'chassi': chassi, 'cor': cor,
         'oficina': 'REFERENCIADA', 'titulo': tit, 'moto': moto, 'sub': sub, 'desm': desm, 'rep': rep, 'pint': pint,
         'cust': cust, 'labour': labour, 'mat': br(mat) if mat else None, 'adic': br(adic) if adic else None,
         'pecas': br(pecas), 'tot_mo': br(mo), 'tot_all': br(mo + pecas), 'date': hoje(agora), 'logo': R.get('logo'),
         'logo_altura': LOGO_ALTURA.get(suf), 'tpl': TEMPLATE.get(suf)}
    if mod == 'duplo':
        of = sum(num(s['preco']) for s in sub if s['forn'] == 'OF')
        fo = sum(num(s['preco']) for s in sub if s['forn'] == 'FO')
        D.update(pecas_of=br(of), pecas_fo=br(fo), tot_of=br(mo + of), tot_all=br(mo + of + fo))
        n_of = sum(1 for s in sub if s['forn'] == 'OF')
        avisos.append('Duplo: %d peça(s) OF (pela oficina) e %d FO (pela associação).' % (n_of, len(sub) - n_of))
    if mod == 'mobili' and amarelas:
        avisos.append('Mobili: %d linha(s) em amarelo no original continuam amarelas (não é Duplo).' % len(amarelas))
    if moto:
        avisos.append('Moto: coluna Tempo da Substituição em branco. A cilindrada fica no nome do veículo.')
    if not R['natureza'] and mod == 'mobili':
        avisos.append('Original sem Natureza: usei "Natureza: COLISÃO".')
    if not R.get('logo') and mod in ('associacoes', 'duplo'):
        # Nunca deixar o logo de outra associação (o modelo de associações vem com o da GRAM — 21886-3AV saiu assim).
        # Sem logo no original: usa o logo salvo da associação; sem logo salvo: cabeçalho sem logo, e avisa.
        arq = os.path.join(os.path.dirname(__file__), 'modelos', 'logos', '%s.png' % suf)
        ja_no_modelo = suf == 'GR' or (mod == 'associacoes' and suf in TEMPLATE) or (mod == 'duplo' and suf == 'PB')
        if os.path.exists(arq):   # logos oficiais que a Lidi mandou (24/12/2026)
            D['logo'] = (arq, open(arq, 'rb').read())
            avisos.append('O original não tem logo: usei o logo oficial da %s salvo no VOI.' % cliente)
        elif ja_no_modelo:
            pass
        else:
            vazio = os.path.join(os.path.dirname(__file__), 'modelos', 'logos', '_vazio.png')
            D['logo'] = (vazio, open(vazio, 'rb').read())
            avisos.append('O original não tem logo e não tenho o da %s: o cabeçalho saiu sem logo. Colocar o logo no Word.' % cliente)
    label = 'Natureza:' if mod == 'mobili' else 'Placa:'
    D['veiculo'] = escolher_veiculo(veiculo_candidatos(R['veiculo'], moto), D, label)
    if D['veiculo'] != veiculo_candidatos(R['veiculo'], moto)[0]:
        avisos.append('Veículo encurtado para caber na linha: "%s" (original "%s").' % (D['veiculo'], R['veiculo']))
    notas, grupos, outras = observacoes(R['obs'], avisos)
    D['obs'] = notas
    D['_grupos_obs'] = grupos
    D['destaques'] = destaques
    D['comentarios'] = comentarios
    D['avisos'] = avisos
    D['arquivo'] = nome_arquivo(ev, tit)
    return D
