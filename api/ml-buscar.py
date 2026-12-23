"""Função do Vercel: busca de autopeças no Mercado Livre para a planilha de cotação.

GET /api/ml-buscar?q=...&cep=...&condicao=&ordem=&frete_gratis=&vendedor=&prazo=&preco_min=&preco_max=&offset=
Cabeçalho Authorization: Bearer <token da sessão do VOI>

Variáveis de ambiente no Vercel: ML_CLIENT_ID e ML_CLIENT_SECRET (do aplicativo VOI Cotação).
Só lê anúncios públicos: não publica, não compra, não acessa dados de compradores.
"""
import json, os, re, sys, time, urllib.parse, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '_orc'))
from voi_auth import usuario_autorizado  # noqa: E402

API = 'https://api.mercadolibre.com'
_token = {'valor': None, 'ate': 0}


def _http(url, dados=None, token=None, timeout=10):
    h = {'Accept': 'application/json'}
    if token:
        h['Authorization'] = 'Bearer ' + token
    corpo = None
    if dados is not None:
        corpo = urllib.parse.urlencode(dados).encode()
        h['Content-Type'] = 'application/x-www-form-urlencoded'
    req = urllib.request.Request(url, data=corpo, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf8'))


def token_app():
    """Token do aplicativo (client_credentials), guardado enquanto vale."""
    if _token['valor'] and time.time() < _token['ate'] - 60:
        return _token['valor']
    cid, sec = os.environ.get('ML_CLIENT_ID'), os.environ.get('ML_CLIENT_SECRET')
    if not cid or not sec:
        raise RuntimeError('Faltam ML_CLIENT_ID e ML_CLIENT_SECRET no Vercel.')
    j = _http(API + '/oauth/token', {'grant_type': 'client_credentials', 'client_id': cid, 'client_secret': sec})
    _token['valor'] = j['access_token']
    _token['ate'] = time.time() + int(j.get('expires_in') or 3600)
    return _token['valor']


def condicao_de(item):
    t = (item.get('title') or '').upper()
    if re.search(r'RECUPERAD|RECUPERA[ÇC][ÃA]O', t):
        return 'recuperada'
    c = (item.get('condition') or '').lower()
    if c in ('refurbished', 'reconditioned') or 'RECONDICIONAD' in t:
        return 'recondicionada'
    return {'new': 'nova', 'used': 'usada'}.get(c, 'nao_informada')


def frete(item_id, cep, token):
    try:
        j = _http('%s/items/%s/shipping_options?%s' % (API, item_id, urllib.parse.urlencode({'zip_code': cep})),
                  token=token, timeout=6)
    except Exception:
        return None
    ops = j.get('options') or []
    if not ops:
        return None
    melhor = min(ops, key=lambda o: (o.get('cost') if o.get('cost') is not None else 1e9))
    dias = None
    est = melhor.get('estimated_delivery_time') or {}
    if est.get('shipping') is not None:
        try:
            dias = int(round((est.get('shipping') or 0) / 24.0))
        except Exception:
            dias = None
    if dias is None and melhor.get('estimated_delivery_final', {}).get('date'):
        dias = None
    return {'custo': melhor.get('cost') or 0.0, 'prazo_dias': dias, 'nome': melhor.get('name') or ''}


def buscar(params, token):
    q = (params.get('q') or '').strip()
    if len(q) < 2:
        raise ValueError('Digite o nome da peça ou o part number.')
    qs = {'q': q, 'limit': 20, 'offset': int(params.get('offset') or 0)}
    cond = params.get('condicao') or ''
    if cond in ('nova', 'usada'):
        qs['condition'] = {'nova': 'new', 'usada': 'used'}[cond]
    ordem = params.get('ordem') or ''
    if ordem == 'preco':
        qs['sort'] = 'price_asc'
    if params.get('frete_gratis') == '1':
        qs['shipping_cost'] = 'free'
    if params.get('vendedor') == 'oficial':
        qs['official_store'] = 'all'
    pmin, pmax = params.get('preco_min') or '*', params.get('preco_max') or '*'
    if pmin != '*' or pmax != '*':
        qs['price'] = '%s-%s' % (pmin, pmax)
    j = _http(API + '/sites/MLB/search?' + urllib.parse.urlencode(qs), token=token)
    itens = []
    for it in j.get('results') or []:
        vend = it.get('seller') or {}
        rep = (vend.get('seller_reputation') or {})
        itens.append({
            'id': it.get('id'), 'titulo': it.get('title'), 'preco': it.get('price'), 'moeda': it.get('currency_id'),
            'condicao': condicao_de(it), 'link': it.get('permalink'), 'foto': it.get('thumbnail'),
            'frete_gratis': bool((it.get('shipping') or {}).get('free_shipping')),
            'loja_oficial': bool(it.get('official_store_id')),
            'vendedor': vend.get('nickname') or '', 'reputacao': rep.get('level_id') or '',
            'medalha': rep.get('power_seller_status') or '',
        })
    # filtros que o Mercado Livre não faz sozinho
    if cond in ('recondicionada', 'recuperada'):
        itens = [x for x in itens if x['condicao'] == cond]
    if params.get('vendedor') == 'boa':
        itens = [x for x in itens if x['reputacao'][:1] in ('5', '4') or x['medalha'] or x['loja_oficial']]
    cep = re.sub(r'\D', '', params.get('cep') or '')
    if len(cep) == 8:
        with ThreadPoolExecutor(max_workers=8) as ex:
            fretes = list(ex.map(lambda x: frete(x['id'], cep, token), itens))
        for x, f in zip(itens, fretes):
            x['frete'] = 0.0 if x['frete_gratis'] and f is None else (f or {}).get('custo')
            x['prazo_dias'] = (f or {}).get('prazo_dias')
            x['total'] = None if x['frete'] is None else round((x['preco'] or 0) + x['frete'], 2)
    prazo = params.get('prazo')
    if prazo and prazo.isdigit():
        itens = [x for x in itens if x.get('prazo_dias') is not None and x['prazo_dias'] <= int(prazo)]
    if ordem == 'total':
        itens.sort(key=lambda x: (x.get('total') is None, x.get('total') or x['preco'] or 0))
    elif ordem == 'rapida':
        itens.sort(key=lambda x: (x.get('prazo_dias') is None, x.get('prazo_dias') or 0))
    pag = j.get('paging') or {}
    return {'itens': itens, 'total_encontrado': pag.get('total'), 'offset': qs['offset'],
            'tem_mais': (pag.get('total') or 0) > qs['offset'] + qs['limit']}


PN_ATTR = ('PART_NUMBER', 'OEM', 'MPN', 'ORIGINAL_PART_NUMBER', 'MANUFACTURER_PART_NUMBER', 'OEM_NUMBER')


def ler_anuncio(url, cep, token):
    """Link de anúncio do Mercado Livre → dados da peça (título, part number, preço, frete, condição)."""
    u = (url or '').strip()
    m = re.search(r'/p/(MLB\d+)', u, re.I)
    if m:   # página de produto do catálogo: pega o anúncio que está vendendo
        prod = _http('%s/products/%s' % (API, m.group(1).upper()), token=token)
        iid = ((prod.get('buy_box_winner') or {}).get('item_id'))
        if not iid:
            raise ValueError('Esse link é de um produto do catálogo sem anúncio ativo. Abra um anúncio e copie o link dele.')
    else:
        m = re.search(r'(MLB)-?(\d{6,})', u, re.I)
        if not m:
            raise ValueError('Não achei o código do anúncio no link (algo como MLB-1234567890).')
        iid = 'MLB' + m.group(2)
    it = _http('%s/items/%s' % (API, iid), token=token)
    attrs = it.get('attributes') or []
    def attr(*ids):
        for a in attrs:
            if (a.get('id') or '').upper() in ids and (a.get('value_name') or '').strip():
                return a['value_name'].strip()
        return ''
    pns = []
    for a in attrs:
        aid = (a.get('id') or '').upper()
        if (aid in PN_ATTR or 'PART_NUMBER' in aid) and (a.get('value_name') or '').strip():
            for v in re.split(r'[,;/]\s*', a['value_name']):
                v = v.strip()
                if v and v not in pns:
                    pns.append(v)
    d = {'id': iid, 'titulo': it.get('title'), 'preco': it.get('price'), 'condicao': condicao_de(it),
         'link': it.get('permalink') or u, 'foto': it.get('thumbnail'), 'part_numbers': pns,
         'marca': attr('BRAND'), 'modelo': attr('MODEL'), 'posicao': attr('POSITION', 'SIDE_POSITION', 'VEHICLE_SIDE'),
         'frete_gratis': bool((it.get('shipping') or {}).get('free_shipping')),
         'disponivel': (it.get('status') == 'active'), 'estoque': it.get('available_quantity')}
    c = re.sub(r'\D', '', cep or '')
    if len(c) == 8:
        f = frete(iid, c, token)
        d['frete'] = 0.0 if d['frete_gratis'] and f is None else (f or {}).get('custo')
        d['prazo_dias'] = (f or {}).get('prazo_dias')
    return d


class handler(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode('utf8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        params = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}
        if params.get('teste') == '1':
            info = {'ok': True, 'chaves': bool(os.environ.get('ML_CLIENT_ID') and os.environ.get('ML_CLIENT_SECRET'))}
            try:
                token_app(); info['token'] = 'ok'
            except urllib.error.HTTPError as e:
                info['token'] = 'erro %s: %s' % (e.code, e.read().decode('utf8', 'ignore')[:300])
            except Exception as e:
                info['token'] = 'erro: %s' % e
            return self._json(200, info)
        token_voi = (self.headers.get('Authorization') or '').replace('Bearer ', '').strip()
        ok, msg = usuario_autorizado(token_voi, papeis=('e_cotador', 'e_gestor', 'e_supervisor', 'e_regulador', 'e_auditor'))
        if not ok:
            return self._json(401, {'erro': msg})
        try:
            if params.get('item'):
                return self._json(200, ler_anuncio(params['item'], params.get('cep'), token_app()))
            return self._json(200, buscar(params, token_app()))
        except ValueError as e:
            return self._json(422, {'erro': str(e)})
        except urllib.error.HTTPError as e:
            corpo = e.read().decode('utf8', 'ignore')[:300]
            if e.code in (401, 403):
                _token['valor'] = None
                return self._json(502, {'erro': 'O Mercado Livre recusou o acesso (%s). O aplicativo pode ainda estar em revisão, '
                                        'ou a busca exige autorização de uma conta. Detalhe: %s' % (e.code, corpo)})
            return self._json(502, {'erro': 'O Mercado Livre respondeu com erro %s. %s' % (e.code, corpo)})
        except Exception as e:
            return self._json(502, {'erro': 'Não consegui falar com o Mercado Livre (%s).' % str(e)[:150]})
