"""Função do Vercel: recebe o Word da regulação e devolve o Word editado.

POST /api/editar-orcamento?ia=1   corpo = bytes do .docx
Cabeçalho Authorization: Bearer <token da sessão do VOI>
Resposta JSON: {arquivo, cliente, modelo, avisos, nomes, totais, ia, docx (base64)}.

Variáveis de ambiente no Vercel:
  GEMINI_API_KEY  (opcional) chave do Google AI Studio. Sem ela, só as regras automáticas.
  GEMINI_MODEL    (opcional) padrão gemini-2.5-flash
  SUPABASE_URL / SUPABASE_ANON_KEY (opcionais) padrão: os do VOI
"""
import base64, json, os, sys, urllib.request, urllib.parse
from http.server import BaseHTTPRequestHandler

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '_orc'))
ERRO_IMPORT = None
try:
    from editar import editar          # noqa: E402
    from ia import revisar_com_gemini  # noqa: E402
except Exception as e:  # mostra o motivo em vez de um erro 500 sem explicação
    import traceback
    ERRO_IMPORT = traceback.format_exc()[-1500:]

SUPABASE_URL = os.environ.get('SUPABASE_URL', 'https://snzfaojebffvtbcdwgzw.supabase.co')
SUPABASE_ANON_KEY = os.environ.get('SUPABASE_ANON_KEY', 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InNuemZhb2plYmZmdnRiY2R3Z3p3Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTI0MzQyOTcsImV4cCI6MjEwODAxMDI5N30.8OH2y02xz7hQtjpokw0MPul6uqzip_2zdjDLYR_P8L8')  # chave pública (anon), a mesma do index.html
MAX_BYTES = 4 * 1024 * 1024   # limite do Vercel para o corpo é ~4,5 MB
PAPEIS = ('e_editor', 'e_gestor', 'e_supervisor', 'e_auditor')


def _get(url, token):
    req = urllib.request.Request(url, headers={'apikey': SUPABASE_ANON_KEY or token, 'Authorization': 'Bearer ' + token})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode('utf8'))


def usuario_autorizado(token):
    """Confere no Supabase se o token é de um usuário ativo da edição/gestão."""
    if not token:
        return False, 'Faça login no VOI.'
    try:
        u = _get(SUPABASE_URL + '/auth/v1/user', token)
        uid = u.get('id')
        if not uid:
            return False, 'Sessão inválida. Entre de novo no VOI.'
        q = urllib.parse.urlencode({'id': 'eq.' + uid, 'select': '*'})
        perfis = _get(SUPABASE_URL + '/rest/v1/perfis?' + q, token)
    except Exception:
        return False, 'Não consegui confirmar o login. Entre de novo no VOI.'
    p = perfis[0] if perfis else {}
    if p.get('ativo') is False:
        return False, 'Usuário inativo.'
    if not any(p.get(k) for k in PAPEIS):
        return False, 'Só a edição, a revisão e a gestão podem usar o editor automático.'
    return True, p.get('nome') or ''


class handler(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode('utf8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        if ERRO_IMPORT:
            return self._json(500, {'erro': 'O editor não carregou no servidor. Mande este texto para a Lidi: '
                                    + ERRO_IMPORT.strip().splitlines()[-1]})
        token = (self.headers.get('Authorization') or '').replace('Bearer ', '').strip()
        ok, msg = usuario_autorizado(token)
        if not ok:
            return self._json(401, {'erro': msg})
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > MAX_BYTES:
            return self._json(400, {'erro': 'Mande o arquivo Word (.docx) da regulação, até 3 MB.'})
        data = self.rfile.read(n)
        ajustes, dicionario, nome, placa_voi = None, None, None, None
        if (self.headers.get('Content-Type') or '').startswith('application/json'):
            # nova edição com correções: {docx (base64), ajustes, dicionario}
            try:
                J = json.loads(data.decode('utf8'))
                data = base64.b64decode(J.get('docx') or '')
                ajustes = J.get('ajustes')
                dicionario = J.get('dicionario')
                nome = str(J.get('nome_arquivo') or '')[:200]
                placa_voi = str(J.get('placa_voi') or '')[:12]
            except Exception:
                return self._json(400, {'erro': 'Pedido inválido.'})
        if data[:2] != b'PK':
            return self._json(400, {'erro': 'O arquivo não parece um Word .docx. Se for .doc antigo, salve como .docx.'})
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        usar_ia = qs.get('ia', ['1'])[0] == '1' and bool(os.environ.get('GEMINI_API_KEY'))
        modelo = qs.get('modelo', [None])[0]
        if modelo not in (None, 'associacoes', 'duplo', 'duplo_of', 'mobili', 'movimento'):
            modelo = None
        try:
            out, info = editar(data, ia=revisar_com_gemini if usar_ia else None, forcar_modelo=modelo,
                               ajustes=ajustes, dicionario=dicionario, nome_arquivo=nome, placa_voi=placa_voi)
        except ValueError as e:
            return self._json(422, {'erro': str(e)})
        except Exception as e:
            return self._json(500, {'erro': 'Não consegui ler este orçamento (%s). Edite manualmente e avise a Lidi.'
                                    % type(e).__name__})
        info['ia'] = usar_ia
        info['docx'] = base64.b64encode(out).decode('ascii')
        return self._json(200, info)

    def do_GET(self):
        info = {'ok': ERRO_IMPORT is None, 'ia_configurada': bool(os.environ.get('GEMINI_API_KEY'))}
        if not ERRO_IMPORT and info['ia_configurada'] and 'teste' in (self.path or ''):
            try:
                import ia
                info['modelo_gemini'] = ia.descobrir_modelo(os.environ['GEMINI_API_KEY'])
            except Exception as e:
                info['erro_gemini'] = str(e)[:200]
        if ERRO_IMPORT:
            info['erro'] = ERRO_IMPORT
            info['arquivos_orc'] = sorted(os.listdir(os.path.join(AQUI, '_orc'))) if os.path.isdir(os.path.join(AQUI, '_orc')) else 'pasta _orc não encontrada'
        self._json(200, info)
