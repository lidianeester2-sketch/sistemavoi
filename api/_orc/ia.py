"""Revisão opcional pelo Gemini: nomes de peças, nome do veículo e observações.
Só vão para a IA nomes de peças, o modelo do veículo e o texto das observações, sem placa,
chassi, evento, nome de associado ou de oficina. Se a IA falhar ou responder fora do formato,
o orçamento sai com as regras automáticas."""
import json, os, re, urllib.request, urllib.error

MODELO_PADRAO = 'gemini-2.5-flash'

REGRAS = """Você revisa orçamentos de reparo de veículos (proteção veicular) no padrão da editora Lidi.
Responda SOMENTE com JSON no formato pedido. Não invente peças, valores nem informações.

NOMES DAS PEÇAS (maiúsculas, curtos, sem "DO/DA/DE" salvo "TRINCO DO CAPÔ", "MÃO DE OBRA", "TESTE DE ESTANQUEIDADE"):
- Tirar marcas e especificações (PHILIPS, SHOWA, HERBS, 12V 35/35W, cores como PRETO), "(M)", "COMPLETO", "PARCIAL",
  "(CORTE AA)", "COLADO", "SEM PINTURA", "COM ALOJAMENTO", "- CAPA". Se sobrar alma e capa iguais, manter "(ALMA)".
- Abreviações: DIANT., TRAS., DIR., ESQ., INF., SUP., LAT., EXT., INT., ESP. RETR., MAÇ., AMORT., LAV., RESERV., JG.,
  EMBL., LANT., CONJ. ÓPT., MOLD., DOBR., CAREN., MANG., ELETROVENT., CONVERG., ACAB., REC., ALOJ., CX. RODA, SUSP.,
  P; CHOQUE, P; LAMA, P; BRISA, P; BARRO (com ponto e vírgula). Lado sempre no fim (… DIR.), dois lados "DIR. /ESQ.".
- Por extenso quando cabe: GRADE DIANTEIRA, TAMPA TRASEIRA, SAIA LATERAL, VIGIA TRASEIRO, LATERAL TRAS. ESQ.
- Corrigir acentos e erros de digitação óbvios (GUIDAO→GUIDÃO, TABQUE→TANQUE). Máximo ~34 caracteres.
- A coluna "sugestao" já aplica as regras automáticas: só mude quando houver algo das regras acima ainda sem aplicar.

VEÍCULO: marca + modelo + versão curta, sem motorização (1.0, 1.6, 10MT, FLEX), sem ano, CHEVROLET→GM, sem barra.
Em moto manter a cilindrada (HONDA CG 160 FAN). Corrigir erro óbvio de digitação do modelo.

OBSERVAÇÕES (nomes por extenso, minúsculas, concordância correta, lado curto: "caixa de ar direita"):
- "As peças: X, Y e Z serão apreciadas após a desmontagem e a devida identificação de danos." (uma peça: "A peça: X será apreciada …")
- "As peças: X e Y não guardam nexo de causalidade com o evento danoso de colisão." (avarias pré-existentes também)
- "A peça: X não será contemplada, trata-se de acessório não original de fábrica."
- Junte no mesmo grupo as peças com o mesmo destino. Texto fora desses casos: reescreva só a gramática, sem mudar o sentido,
  e coloque em "conferir". Recados internos (ex.: "enviar orçamento para oficina…") não entram: liste em "conferir".
- Nunca escreva placa, chassi, nomes de pessoas ou de oficinas.
"""

FORMATO = """Formato da resposta:
{"nomes": ["…" (um por peça, mesma ordem)], "veiculo": "…",
 "observacoes": [{"rotulo": "A peça:" ou "As peças:" ou "", "texto": "… (sem o rótulo)"}],
 "conferir": ["frase curta sobre algo estranho que a editora deve conferir"]}"""


def _limpar(texto, R):
    t = texto
    for v in (R.get('placa'), R.get('chassi'), R.get('oficina'), R.get('evento')):
        if v and len(v) > 3:
            t = t.replace(v, '[…]')
    t = re.sub(r'\b[A-Z]{3}-?\d[A-Z0-9]\d{2}\b', '[placa]', t)
    t = re.sub(r'\b[A-HJ-NPR-Z0-9]{17}\b', '[chassi]', t)
    t = re.sub(r'\b\(?\d{2}\)?\s?9?\d{4}-?\d{4}\b', '[telefone]', t)
    t = re.sub(r'\S+@\S+', '[email]', t)
    t = re.sub(r'\b(SR|SRA|SENHOR|SENHORA|ASSOCIAD[OA])\.?\s+[A-ZÀ-Ú][\wÀ-ú]+(\s+[A-ZÀ-Ú][\wÀ-ú]+)*', r'\1 […]', t, flags=re.I)
    return t


BASE = 'https://generativelanguage.googleapis.com/v1beta'
_modelo_descoberto = None


def _versao(nome):
    m = re.search(r'(\d+(?:\.\d+)?)', nome)
    return float(m.group(1)) if m else 0.0


def modelos_disponiveis(chave, timeout=10):
    """Modelos Gemini que esta chave pode usar, do melhor para o pior (Flash estável e mais novo primeiro)."""
    req = urllib.request.Request(BASE + '/models?pageSize=200', headers={'x-goog-api-key': chave})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        lista = json.loads(r.read().decode('utf8')).get('models', [])
    ok = [m['name'].split('/', 1)[-1] for m in lista
          if 'generateContent' in (m.get('supportedGenerationMethods') or [])]
    def nota(n):
        return ('flash' in n, not re.search(r'preview|exp|tts|image|live|audio|thinking', n), 'lite' not in n,
                _versao(n), '-latest' in n)
    candidatos = sorted([n for n in ok if 'gemini' in n and not re.search(r'tts|image|live|audio|embed', n)],
                        key=nota, reverse=True)
    if not candidatos:
        raise RuntimeError('nenhum modelo Gemini disponível para esta chave')
    return candidatos


def descobrir_modelo(chave, timeout=10):
    return modelos_disponiveis(chave, timeout)[0]


def _chamar(prompt, chave, modelo, timeout):
    url = BASE + '/models/%s:generateContent' % modelo
    corpo = {'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
             'generationConfig': {'temperature': 0.2, 'responseMimeType': 'application/json'}}
    req = urllib.request.Request(url, data=json.dumps(corpo).encode('utf8'),
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': chave})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.loads(r.read().decode('utf8'))
    return resp


def pedir(prompt, chave, modelo, timeout=20):
    """Chama o Gemini. Se o modelo não existir (404), descobre outro; se estiver sobrecarregado (503/429/500),
    espera um pouco e tenta de novo, depois tenta o próximo modelo da lista."""
    global _modelo_descoberto
    import time
    fila = [_modelo_descoberto or modelo]
    lista = None
    ultimo = None
    inicio = time.time()
    while fila and time.time() - inicio < 40:
        m = fila.pop(0)
        for tentativa in range(2):
            try:
                resp = _chamar(prompt, chave, m, timeout)
                if ultimo is None or ultimo.code == 404:   # só fixa o modelo novo quando o antigo não existe
                    _modelo_descoberto = m
                break
            except urllib.error.HTTPError as e:
                ultimo = e
                if e.code in (429, 500, 503) and tentativa == 0:
                    time.sleep(2)
                    continue
                if e.code not in (404, 429, 500, 503):
                    raise
                resp = None
                break
        else:
            resp = None
        if resp is not None:
            break
        if lista is None:
            try:
                lista = modelos_disponiveis(chave)
            except Exception:
                lista = []
            fila += [x for x in lista if x != m][:3]
    else:
        raise ultimo or RuntimeError('Gemini sem resposta')
    if resp is None:
        raise ultimo or RuntimeError('Gemini sem resposta')
    txt = resp['candidates'][0]['content']['parts'][0]['text']
    txt = re.sub(r'^```(json)?|```$', '', txt.strip()).strip()
    return json.loads(txt)


def revisar_com_gemini(D, R, chave=None, modelo=None, chamar=pedir):
    chave = chave or os.environ.get('GEMINI_API_KEY')
    if not chave:
        return
    modelo = modelo or os.environ.get('GEMINI_MODEL') or MODELO_PADRAO
    pecas = [{'original': _limpar(s['original'], R), 'sugestao': s['nome']} for s in D['sub']]
    obs_orig = [_limpar(o, R) for o in R['obs'] if not re.match(r'\s*(FO|OF)\s*[–-]', o)]
    obs_auto = [''.join(t for t, _ in n) for n in D['obs']]
    dados = {'moto': D['moto'], 'veiculo_original': _limpar(R['veiculo'] or '', R), 'veiculo_sugestao': D['veiculo'],
             'pecas': pecas, 'observacoes_originais': obs_orig, 'observacoes_sugestao': obs_auto}
    prompt = REGRAS + '\n' + FORMATO + '\n\nDADOS:\n' + json.dumps(dados, ensure_ascii=False)
    J = chamar(prompt, chave, modelo)
    modelo = _modelo_descoberto or modelo
    mudou = []
    # nomes: só aceita se vier a lista inteira, curta e em maiúsculas
    nomes = J.get('nomes') or []
    if len(nomes) == len(D['sub']):
        for s, n in zip(D['sub'], nomes):
            n = re.sub(r'\s+', ' ', str(n)).strip().upper()
            if n and n != s['nome'] and len(n) <= 45 and not re.search(r'\d{6,}', n):
                mudou.append((s['nome'], n))
                s['nome'] = n
    # veículo
    v = re.sub(r'\s+', ' ', str(J.get('veiculo') or '')).strip().upper()
    if v and len(v) <= 40 and '/' not in v and v != D['veiculo'] and not re.search(r'\d\.\d', v):
        from regras import escolher_veiculo
        ws = v.split()
        cands = [' '.join(ws[:n]) for n in range(len(ws), 1, -1)] or [v]
        v2 = escolher_veiculo(cands, D, 'Natureza:' if D['modelo'] == 'mobili' else 'Placa:')
        if v2 != D['veiculo']:
            D['avisos'].append('Veículo ajustado pela IA: "%s" (regras: "%s"). Conferir.' % (v2, D['veiculo']))
            D['veiculo'] = v2
    # observações
    obs = J.get('observacoes')
    if isinstance(obs, list) and (obs or not D['obs']):
        novas = []
        for o in obs:
            rot = str(o.get('rotulo', '')).strip()
            tx = str(o.get('texto', '')).strip()
            if not tx or re.search(r'\[(placa|chassi|telefone|email)\]', tx):
                continue
            if rot in ('A peça:', 'As peças:', 'O serviço:', 'Os serviços:'):
                novas.append([(rot, True), (' ' + tx, False)])
            elif not rot:
                novas.append([(tx, False)])
        if novas or not obs_orig:
            D['obs'] = novas
    for c in (J.get('conferir') or [])[:8]:
        D['avisos'].append('IA: ' + str(c)[:200])
    if mudou:
        D['avisos'].append('Nomes ajustados pela IA: ' + '; '.join('%s → %s' % m for m in mudou[:15]) + '.')
    D['ia_usada'] = modelo
