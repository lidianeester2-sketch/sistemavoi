"""Regras de nomes de peças, aprendidas com as edições revisadas pela Lidi."""
import re
import unicodedata

ACENTOS = {
    'CAPO': 'CAPÔ', 'GUIDAO': 'GUIDÃO', 'ALCA': 'ALÇA', 'OLEO': 'ÓLEO', 'LAMPADA': 'LÂMPADA',
    'DIRECAO': 'DIREÇÃO', 'CARCACA': 'CARCAÇA', 'PROTECAO': 'PROTEÇÃO', 'TRIANGULO': 'TRIÂNGULO',
    'SINALIZACAO': 'SINALIZAÇÃO', 'CONICA': 'CÔNICA', 'CABECOTE': 'CABEÇOTE', 'IGNICAO': 'IGNIÇÃO',
    'DISTRIBUICAO': 'DISTRIBUIÇÃO', 'INJECAO': 'INJEÇÃO', 'ELETRONICA': 'ELETRÔNICA', 'EXAUSTAO': 'EXAUSTÃO',
    'PINCA': 'PINÇA', 'TAMPAO': 'TAMPÃO', 'HELICE': 'HÉLICE', 'MECANICO': 'MECÂNICO', 'MECANICA': 'MECÂNICA',
    'MAO': 'MÃO', 'GAS': 'GÁS', 'RETIFICA': 'RETÍFICA', 'LÂMBDA': 'LAMBDA', 'SILÊNCIOSO': 'SILENCIOSO',
    'COMBUSTIVEL': 'COMBUSTÍVEL', 'SECUNDARIO': 'SECUNDÁRIO', 'SUSPENSAO': 'SUSPENSÃO', 'ELETRICO': 'ELÉTRICO',
    'ELETRICA': 'ELÉTRICA', 'VALVULAS': 'VÁLVULAS', 'VALVULA': 'VÁLVULA', 'OPTICO': 'ÓPTICO', 'AGUA': 'ÁGUA',
    'RESERVATORIO': 'RESERVATÓRIO', 'MODULO': 'MÓDULO', 'RELOGIO': 'RELÓGIO', 'VAO': 'VÃO', 'BOTAO': 'BOTÃO',
    'PARABRISA': 'P; BRISA', 'TABQUE': 'TANQUE', 'ACO': 'AÇO', 'CAMERA': 'CÂMARA', 'SEGURANCA': 'SEGURANÇA',
    'RECUPERACAO': 'RECUPERAÇÃO', 'ADMISSAO': 'ADMISSÃO', 'ILUMINACAO': 'ILUMINAÇÃO', 'VENTILACAO': 'VENTILAÇÃO',
    'HIGIENIZACAO': 'HIGIENIZAÇÃO', 'VALORIZACAO': 'VALORIZAÇÃO', 'REPARACAO': 'REPARAÇÃO', 'PORTAMALAS': 'PORTA-MALAS',
}

# abreviações palavra a palavra (forma usada pela Lidi)
ABREV = {
    'DIANTEIRO': 'DIANT.', 'DIANTEIRA': 'DIANT.', 'DIANT': 'DIANT.', 'DIANT.': 'DIANT.',
    'TRASEIRO': 'TRAS.', 'TRASEIRA': 'TRAS.', 'TRAS': 'TRAS.', 'TRAS.': 'TRAS.', 'TRA': 'TRAS.',
    'INFERIOR': 'INF.', 'INF': 'INF.', 'INFER.': 'INF.', 'INFER': 'INF.', 'INF.': 'INF.',
    'SUPERIOR': 'SUP.', 'SUP': 'SUP.', 'SUPE': 'SUP.', 'SUP.': 'SUP.',
    'LATERAL': 'LAT.', 'LAT': 'LAT.', 'LAT.': 'LAT.', 'EXTERNO': 'EXT.', 'EXTERNA': 'EXT.', 'EXT': 'EXT.',
    'INTERNO': 'INT.', 'INTERNA': 'INT.', 'INT': 'INT.',
    'ELÉTRICO': 'ELÉTR.', 'ELÉTRICA': 'ELÉTR.', 'MOLDURA': 'MOLD.', 'DOBRADIÇA': 'DOBR.', 'CARENAGEM': 'CAREN.',
    'LANTERNA': 'LANT.', 'EMBLEMA': 'EMBL.', 'LOGOTIPO': 'EMBL.', 'ACABAMENTO': 'ACAB.', 'AMORTECEDOR': 'AMORT.',
    'MANGUEIRA': 'MANG.', 'ELETROVENTILADOR': 'ELETROVENT.', 'CONVERGEDOR': 'CONVERG.', 'LAVADOR': 'LAV.',
    'SUSPENSÃO': 'SUSP.', 'ALOJAMENTO': 'ALOJ.', 'SECUNDÁRIO': 'SEC.', 'AUXILIAR': 'AUX.', 'VENTILAÇÃO': 'VENT.',
    'RECUPERAÇÃO': 'REC.', 'REC': 'REC.', 'DESM': 'DESM.', 'DESMONTAGEM': 'DESM.', 'MONTAGEM': 'MONT.',
    'ESTABILIZADORA': 'ESTAB.', 'ESTAB': 'ESTAB.',
}
LADO = {'DIREITO': 'DIR.', 'DIREITA': 'DIR.', 'DIR': 'DIR.', 'DIR.': 'DIR.', 'LD': 'DIR.', 'DI': 'DIR.',
        'ESQUERDO': 'ESQ.', 'ESQUERDA': 'ESQ.', 'ESQ': 'ESQ.', 'ESQ.': 'ESQ.', 'LE': 'ESQ.'}
REMOVER = [r'\(M\)', r'\(CORTE\s*AA\)', r'\bPARCIAL\b', r'\bCOLADO\b', r'\bSEM PINTURA\b', r'\bCOM ALOJAMENTO\b',
           r'\bC/\s*CONECTOR\b', r'\bCOM ADESIVO\b', r'\bC/\s*DESEMBAÇADOR\b', r'\bCOMP\b', r'\|',
           r'-\s*CAPA\b', r'\bLADO\b']
LIGACOES = {'DO', 'DA', 'DE', 'DOS', 'DAS'}
MANTER_DE = ('MÃO DE OBRA', 'TESTE DE ESTANQUEIDADE')


def _sem_acento(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def limpar_pn(pn):
    p = re.sub(r'[\s/\-.]', '', (pn or '').strip())
    if not p or re.fullmatch(r'0*\d{1,2}', p) and len(p) <= 2:
        n = int(p) if p.isdigit() else 1
        return '%011d' % max(n, 1)
    return p


def nome(original, ctx='sub', moto=False):
    """ctx: sub, rep, pint, desm, cust. Devolve o nome no padrão."""
    s = ' ' + original.upper().strip() + ' '
    for r in REMOVER:
        s = re.sub(r, ' ', s)
    if ctx != 'cust':
        s = re.sub(r'\bCOMPLET[OA]\b', ' ', s)
    s = s.replace('–', '-')
    # para-choque / para-lama / para-barro / para-brisa
    s = re.sub(r'\bP[ÁA]RA[\s\-]?CHOQ(UE)?\b\.?|\bP/\s*CHOQUE\b|\bP;\s*CHOQ\.?(?=\s)', 'P; CHOQUE', s)
    s = re.sub(r'\bP[\-/]\s?CHOQUE\b', 'P; CHOQUE', s)
    s = re.sub(r'\bP[ÁA]RA[\s\-]?LAMA\b|\bP/\s*LAMA\b', 'P; LAMA', s)
    s = re.sub(r'\bP[ÁA]RA[\s\-]?BARRO\b|\bP/\s*BARRO\b', 'P; BARRO', s)
    s = re.sub(r'\bP[ÁA]RA[\s\-]?BRISA\b|\bP/\s*BRISA\b', 'P; BRISA', s)
    s = re.sub(r'\bP[ÁA]RA[\s\-]?SOL\b', 'P; SOL', s)
    s = re.sub(r'\bAIR\s+BAG\b', 'AIR-BAG', s)
    s = re.sub(r'\bSEMI-EIXO\b', 'SEMIEIXO', s)
    s = re.sub(r'\bCARGA DE G[ÁA]S REFRIGERANTE\b', 'GÁS REFRIGERANTE', s)
    s = re.sub(r'\bM\.\s*O\.?(?=\s)', 'MÃO DE OBRA', s)
    s = re.sub(r'\bESPELHO RETROVISOR\b', 'ESP. RETR.', s)
    s = re.sub(r'\bCONJUNTO [ÓO]PTICO\b', 'CONJ. ÓPT.', s)
    s = re.sub(r'\bCONJUNTO\b', 'CONJ.', s)
    s = re.sub(r'\bCAIXA (DE )?RODA\b', 'CX. RODA', s)
    s = re.sub(r'\bCAMERA DE AR\b|\bCÂMARA DE AR\b', 'CÂMARA AR', s)
    s = re.sub(r'\bFAROL DE NEBLINA\b', 'FAROL NEBLINA', s)
    s = re.sub(r'\bRESERVAT[ÓO]RIO (DE )?COMBUST[IÍ]VEL\b', 'TANQUE COMB.', s) if ctx != 'sub' else s
    s = re.sub(r'\bTANQUE (DE )?COMBUST[IÍ]VEL\b', 'TANQUE COMB.', s)
    s = re.sub(r'\bREC\s+', 'REC. ', s)
    # lados combinados
    s = re.sub(r'\b(LD|DIR)\.?\s*/\s*(LE|ESQ)\.?(?=\s)|\b(LE|ESQ)\.?\s*/\s*(LD|DIR)\.?(?=\s)', ' #AMBOS ', s)
    s = re.sub(r'\s+-\s*ALMA\b', ' (ALMA)', s)
    s = re.sub(r'\s+-\s*(?=(LD|LE)\b)', ' ', s)
    s = re.sub(r'"', ' ', s) if ctx != 'pint' else s
    toks = [t for t in re.split(r'\s+', s.strip()) if t]

    out, lado = [], None
    for i, t in enumerate(toks):
        base = t.rstrip(',')
        k = _sem_acento(base) if _sem_acento(base) in ACENTOS else base
        if k in ACENTOS:
            base = ACENTOS[k]
        if base == '#AMBOS':
            lado = 'DIR. /ESQ.'; continue
        if base in LADO and not (base == 'LE' and i == 0):
            lado = LADO[base]; continue
        out.append(base)
    s = ' '.join(out)
    # tira ligações DO/DA/DE, salvo expressões fixas
    keep = [m for m in MANTER_DE if m in s]
    ws = s.split(' ')
    ws = [w for j, w in enumerate(ws) if w not in LIGACOES or any(m in s for m in keep) and _faz_parte(ws, j, keep)]
    s = ' '.join(ws)
    # abreviações
    ws = s.split(' ')
    res = []
    for j, w in enumerate(ws):
        a = ABREV.get(w)
        if a:
            # por extenso quando é o nome principal da peça
            if w in ('LATERAL',) and j == 0:
                a = 'LATERAL'
            if w in ('TRASEIRA', 'TRASEIRO') and j > 0 and ws[j - 1] in ('TAMPA', 'VIGIA', 'PAINEL', 'ASSOALHO') \
                    and (ws[j - 1] != 'PAINEL' and ws[j - 1] != 'ASSOALHO' or ctx == 'rep'):
                a = w
            if w in ('DIANTEIRA',) and j > 0 and ws[j - 1] == 'GRADE' and j == len(ws) - 1:
                a = w
            if w == 'LATERAL' and j > 0 and ws[j - 1] == 'SAIA':
                a = w
            res.append(a)
        else:
            res.append(w)
    s = ' '.join(res)
    s = re.sub(r'\bRESERVATÓRIO ÁGUA\b', 'RESERV. ÁGUA', s)
    s = re.sub(r'\bCILINDRO MESTRE\b', 'CILIN. MESTRE', s)
    if '(ALMA)' in s:
        s = re.sub(r'\s+INT\.(?=\s)', '', s)
    if lado:
        s = s + ' ' + lado
    s = re.sub(r'\s+', ' ', s).strip(' -')
    s = s.replace('. /', '. /')
    if len(s) > 30:   # nome muito grande: abrevia mais (Lidi liberou em 30/12/2026; 38947-0MM: SUPOR. P; CHOQUE TRAS. CENTR.)
        for de, para in (('SUPORTE', 'SUPOR.'), ('CENTRAL', 'CENTR.'), ('INTERNO', 'INT.'), ('INTERNA', 'INT.'),
                         ('EXTERNO', 'EXT.'), ('EXTERNA', 'EXT.'), ('INFERIOR', 'INF.'), ('SUPERIOR', 'SUP.'),
                         ('TRAVESSA', 'TRAV.'), ('REFORÇO', 'REF.'), ('TRASEIRA', 'TRAS.'), ('TRASEIRO', 'TRAS.'),
                         ('DIANTEIRA', 'DIANT.'), ('DIANTEIRO', 'DIANT.')):
            if len(s) <= 28:
                break
            s = re.sub(r'(?<![\w.])%s(?![\w])' % de, para, s)
    return s


def _faz_parte(ws, j, keep):
    frase = ' '.join(ws)
    for m in keep:
        mw = m.split(' ')
        for k in range(len(ws) - len(mw) + 1):
            if ws[k:k + len(mw)] == mw and k <= j < k + len(mw):
                return True
    return False


NOMES_OBS = {
    'DIANT.': 'dianteiro', 'TRAS.': 'traseiro', 'DIR.': 'direito', 'ESQ.': 'esquerdo', 'INF.': 'inferior',
    'SUP.': 'superior', 'LAT.': 'lateral', 'P; CHOQUE': 'para-choque', 'P; LAMA': 'para-lama',
    'P; BRISA': 'para-brisa', 'P; BARRO': 'para-barro',
}
