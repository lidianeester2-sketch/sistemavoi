"""Confere se quem chama a função é um usuário logado do VOI, com o papel certo."""
import json, os, urllib.parse, urllib.request

SUPABASE_URL = os.environ.get('SUPABASE_URL', 'https://snzfaojebffvtbcdwgzw.supabase.co')
SUPABASE_ANON_KEY = os.environ.get('SUPABASE_ANON_KEY', 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InNuemZhb2plYmZmdnRiY2R3Z3p3Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTI0MzQyOTcsImV4cCI6MjEwODAxMDI5N30.8OH2y02xz7hQtjpokw0MPul6uqzip_2zdjDLYR_P8L8')  # chave pública (anon), a mesma do index.html


def _get(url, token):
    req = urllib.request.Request(url, headers={'apikey': SUPABASE_ANON_KEY or token, 'Authorization': 'Bearer ' + token})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode('utf8'))


def usuario_autorizado(token, papeis=('e_editor', 'e_gestor', 'e_supervisor', 'e_auditor')):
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
    if not any(p.get(k) for k in papeis):
        return False, 'Seu usuário não tem permissão para esta função.'
    return True, p.get('nome') or ''
