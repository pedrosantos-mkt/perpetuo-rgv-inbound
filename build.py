# Junta Meta (raw/meta.json) + HubSpot (raw/hs.json) + base das metas em data.json
import collections, re, unicodedata
from comum import *

M, HS = le('meta.json'), le('hs.json')
CRM = le('crm.json') if os.path.exists(os.path.join(RAW, 'crm.json')) else {'deals': []}
B = json.load(open(os.path.join(RAW_ATUAL, 'base.json')))   # metas da mídia: sempre as do ciclo atual
NATIVO = 'Formulário nativo (Lead Ads)'

# meta diária de leads +100k do Instagram/Facebook: rampa "Operação 3.000 leads" a partir de 15/10;
# antes disso, o primeiro degrau da rampa (51/dia)
RAMPA_INI = dt.date(2026, 10, 15)
RAMPA = [51, 52, 51, 52, 51, 52, 51, 58, 58, 58, 57, 58, 58, 58, 64, 63, 64, 63, 64, 63, 64, 69, 70, 69, 69, 69, 70, 69, 73, 74, 73]


RAMPA_CICLO = 'RGV 45'   # a rampa "Operação 3.000 leads" é do ciclo 45; ciclo sem rampa fica sem meta de volume


def meta_do_dia(d):
    if FECHADO or CICLO['nome'] != RAMPA_CICLO: return None
    i = (d - RAMPA_INI).days
    return RAMPA[0] if i < 0 else RAMPA[min(i, len(RAMPA) - 1)]


def A(row, t):
    return sum(float(a['value']) for a in row.get('actions') or [] if a['action_type'] == t)


def f(x, k, d=1):
    v = (x or {}).get(k)
    return round(float(v) / d, 6) if v not in (None, '') else None


def bm(x):
    return {'cpm': f(x, 'cpm'), 'ctr_link': f(x, 'inline_link_click_ctr', 100), 'ctr_all': f(x, 'ctr', 100),
            'cpc': f(x, 'cost_per_inline_link_click')}


def midia(x):
    return collections.Counter({'spend': float(x.get('spend', 0)), 'imp': int(x.get('impressions', 0)),
                                'clk': int(x.get('inline_link_clicks', 0)), 'lpv': A(x, 'landing_page_view'),
                                'pix': A(x, 'lead')})


# criativo ativo = algum anúncio com esse nome está ACTIVE agora (já conta campanha e conjunto ligados); sem o campo (ciclo fechado) não sinaliza
TEM_ST = any('effective_status' in a for a in M['ads'])
ATIVOS_AD = {a['name'] for a in M['ads'] if a.get('effective_status') == 'ACTIVE'}

# ---------- anúncios: URL de destino, post do Instagram, miniatura ----------
camp_nome = {c['campaign_id']: c['campaign_name'] for c in M['camps']}
info_ad = {}
for a in M['ads']:
    cr = a.get('creative') or {}
    urls = [u.get('website_url') for u in (cr.get('asset_feed_spec') or {}).get('link_urls', []) if u.get('website_url')]
    oss = cr.get('object_story_spec') or {}
    ld = oss.get('link_data') or {}; vd = oss.get('video_data') or {}
    urls += [ld.get('link'), ((vd.get('call_to_action') or {}).get('value') or {}).get('link')]
    urls = [u for u in urls if u and 'fb.me' not in u and 'facebook.com' not in u]
    nativo = 'FORMS_NATIVO' in camp_nome.get(a['campaign_id'], '') or any(
        ((x.get('call_to_action') or {}).get('value') or {}).get('lead_gen_form_id') for x in (ld, vd))
    info_ad[a['id']] = {'page': NATIVO if nativo else (norm_page(urls[0]) if urls else '(sem URL)'),
                        'prev': cr.get('instagram_permalink_url') or a.get('preview_shareable_link'),
                        'thumb': cr.get('thumbnail_url')}

# mesma página com dois endereços (metodorgv.com.br/x e ricardonunes.metodorgv.com.br/x, ou v34 e rgv-v34) vira uma só:
# o endereço que fica é o do metodorgv.com.br quando existir; os outros aparecem como "também" no cartão
def _chave(p):
    host, _, path = p.partition('/')
    return re.sub(r'^rgv-(v\d+)', r'\1', path) if host.endswith('metodorgv.com.br') and path else p
_todas = {i['page'] for i in info_ad.values()} | {norm_page(l['page']) for l in HS.get('envios', HS['leads']) if l.get('page')}
_grupo = collections.defaultdict(set)
for _p in _todas: _grupo[_chave(_p)].add(_p)
CANON, TAMBEM = {}, collections.defaultdict(list)
for _k, _ps in _grupo.items():
    _c = sorted(_ps, key=lambda x: (not x.startswith('metodorgv.com.br/'), len(x), x))[0]
    for _p in _ps:
        CANON[_p] = _c
        if _p != _c: TAMBEM[_c].append(_p)
canon = lambda p: CANON.get(p, p)
for _i in info_ad.values(): _i['page'] = canon(_i['page'])

adset_tag = {a['adset_id']: janela(a['adset_name']) for a in M['adsets']}
# nomes comparados só por letras e números (UTMs chegam com traço, espaço ou colchete diferente)
N = lambda s: re.sub(r'[^0-9A-Z]', '', unicodedata.normalize('NFD', s or '').upper())
nome_ad = {N(n): n for n in [a['name'] for a in M['ads']] + [a['ad_name'] for a in M['ads_ins']]}
nome_adset = {N(a['adset_name']): a['adset_name'] for a in M['adsets']}
nome_camp = {N(c['campaign_name']): c['campaign_name'] for c in M['camps']}
# (campanha, anúncio) → peso de cada público, para a UTM que não traz o conjunto (Lead Ads):
# leads do formulário nativo que o Meta contou em cada conjunto; sem lead no Meta, o gasto
pesos = collections.defaultdict(collections.Counter)
for a in M['ads_ins']:
    pesos[(camp_nome.get(a['campaign_id']), a['ad_name'])][adset_tag.get(a['adset_id'], 'Outros')] += A(a, 'lead') or float(a['spend']) / 1e6

# ---------- página real de cada anúncio em cada dia ----------
# O Meta só devolve a URL que o anúncio tem hoje; quando a URL é trocada no meio do ciclo, o gasto dos dias anteriores iria
# todo para a página nova. Por isso a página de cada anúncio (conjunto + criativo) em cada dia sai de onde os leads dele
# estavam caindo: a do último lead de página até aquele dia (antes do primeiro lead, a do primeiro); sem lead, a URL atual.
_vistos = collections.defaultdict(dict)
for _l in sorted(HS.get('envios', HS['leads']), key=lambda x: x['ts']):
    if _l['canal'] != 'meta' or 'LEAD ADS' in _l['form'] or not _l.get('page'): continue
    _pg = canon(norm_page(_l['page']))
    for _k in ((N(_l['term']), N(_l['content'])), ('', N(_l['content']))):
        _vistos[_k][_l['dia']] = _pg
_ad_nome = {a['ad_id']: (N(a.get('adset_name')), N(a['ad_name'])) for a in M['ads_ins']}
def pagina_do_dia(ad_id, dia):
    atual = info_ad.get(ad_id, {}).get('page', '(sem URL)')
    if atual == NATIVO: return atual
    k = _ad_nome.get(ad_id, ('', ''))
    h = _vistos.get(k) or _vistos.get(('', k[1])) or {}
    if not h: return atual
    ant = [v for d, v in sorted(h.items()) if d <= dia]
    return ant[-1] if ant else sorted(h.items())[0][1]
# fatia do gasto de cada anúncio que foi para cada página (pelos dias), para repartir as métricas do ciclo inteiro
_fatia = collections.defaultdict(collections.Counter)
for _r in M.get('ad_dia', []):
    _fatia[_r['ad_id']][pagina_do_dia(_r['ad_id'], _r['date_start'])] += float(_r.get('spend', 0))

# ---------- mídia por público, página, criativo e campanha ----------
pub, pag, cre, cmp, onde = (collections.defaultdict(collections.Counter) for _ in range(5))
prev = {}
for a in M['ads_ins']:
    m = midia(a); i = info_ad.get(a['ad_id'], {})
    m['clkp'] = m['clk'] if i.get('page') != NATIVO else 0   # cliques que levam à página (base do connect)
    pub[adset_tag.get(a['adset_id'], 'Outros')] += m
    _f = _fatia.get(a['ad_id']); _tf = sum(_f.values()) if _f else 0
    if _tf > 0:
        for _pg, _v in _f.items(): pag[_pg] += collections.Counter({k: v * _v / _tf for k, v in m.items()})
    else:
        pag[i.get('page', '(sem URL)')] += m
    cre[a['ad_name']] += m
    # retenção do vídeo (3 s e 25/50/75/95/100%) e onde o criativo rodou (campanha · conjunto), para o detalhe do criativo
    cre[a['ad_name']]['v3s'] += A(a, 'video_view')
    for q in (25, 50, 75, 95, 100):
        cre[a['ad_name']][f'p{q}'] += sum(float(x['value']) for x in a.get(f'video_p{q}_watched_actions') or [])
    onde[a['ad_name']][f"{camp_nome.get(a['campaign_id'], '')} · {a.get('adset_name', '')}"] += float(a['spend'])
    if a['ad_name'] not in prev and i.get('prev'): prev[a['ad_name']] = {'prev': i['prev'], 'thumb': i.get('thumb')}
for c in M['camps']:
    m = midia(c); m['clkp'] = 0 if 'FORMS_NATIVO' in c['campaign_name'] else m['clk']
    cmp[c['campaign_name']] += m


# ---------- leads do HubSpot ligados a público, página, criativo e campanha ----------
def atribui(l):
    t, c = l['term'].strip(), l['content'].strip()
    ad = next((nome_ad[N(x)] for x in (t, c) if N(x) in nome_ad), None) or next((x for x in (t, c) if x.startswith('[RGV]')), None)
    st = next((nome_adset[N(x)] for x in (t, c) if N(x) in nome_adset), None)
    camp = nome_camp.get(N(l['camp']), l['camp'].strip())
    if st: tags = {janela(st): 1.0}
    else:
        w = pesos.get((camp, ad)) or {}
        tot = sum(w.values())
        tags = {g: v / tot for g, v in w.items()} if tot else {'Sem conjunto na UTM': 1.0}
    page = NATIVO if 'LEAD ADS' in l['form'] else canon(norm_page(l['page']))
    return {'tags': tags, 'page': page, 'ad': ad, 'camp': camp}


# Leads e MQL só do HubSpot, de todas as origens:
#   lead = pessoa única que preencheu formulário PERPÉTUO no ciclo (hs.py)
#   MQL  = negócio do relatório "[CICLO] MQL - PERPÉTUO" criado no ciclo; SQL = MQL que chegou em Em Agendamento ou depois (crm.py)
# Cada lead e cada MQL vai para público/página/criativo/campanha pela UTM do formulário; o que não veio de anúncio fica em "sem anúncio".
SEM = 'Sem anúncio (orgânico e outras origens)'
faixas = collections.Counter()
dia_leads = collections.defaultdict(collections.Counter)
# Google Ads (Search e YouTube): gasto lido à mão no google.json; leads e MQL pela UTM do HubSpot
G_CAMP = {}
_gj = json.load(open(os.path.join(AQUI, 'google.json'))) if os.path.exists(os.path.join(AQUI, 'google.json')) else {}
_gc = _gj.get('ciclos', {}).get(CICLO['nome'])
sem_rgv = lambda n: N((n or '').replace('[RGV]', ''))   # a UTM do Google vem sem o [RGV] do nome da campanha
if _gc:
    for c in _gc['campanhas']: G_CAMP[sem_rgv(c['nome'])] = collections.Counter({'spend': c['spend'], 'imp': c['imp'], 'clk': c['clk']})
G, G_NOME = collections.Counter(), {}
ORIG = collections.defaultdict(collections.Counter)   # origem → leads, MQL e SQL


def origem_de(l):
    if l is None: return 'Sem formulário PERPÉTUO'
    if l['canal'] == 'meta': return 'Meta · Lead Ads' if 'LEAD ADS' in l['form'] else 'Meta · página'
    if l['canal'] == 'google': return 'Google Ads'
    return l.get('origem') or 'Outras origens'


PROGRAMAS_YT = [('podcast', 'Podcast'), ('donocomdono', 'Dono com Dono'), ('reality', 'Reality'), ('jornalr1', 'Jornal R1'),
                ('case', 'Cases'), ('china', 'China')]


def frente(l):
    """Frente e canal (aba MQL diários frentes) de quem não veio de mídia paga, pela UTM do formulário; None = fora das frentes."""
    if l is None or l['canal'] != 'organico' or 'src' not in l: return None
    s, m, c, k, tm = (l.get(x, '').strip().lower() for x in ('src', 'med', 'content', 'camp', 'term'))
    tem = lambda *ws: any(w in x for w in ws for x in (s, m, c))
    if not s and not m: return None
    if 'manychat' in tm or 'manychat' in s or 'manychat' in m: return 'Instagram orgânico|Comentários ManyChat'   # link da DM do ManyChat: utm_term manychat_comentarios
    # programas do YouTube pelo utm_source (ex.: utm_source=dono-com-dono); utm_source youtube sem programa = Outros do YouTube
    sn = re.sub(r'[^a-z0-9]', '', s)
    for chave, nome in PROGRAMAS_YT:
        if chave in sn: return 'YouTube orgânico|' + nome
    if 'youtube' in s or s == 'yt': return 'YouTube orgânico|Outros do YouTube'
    if tem('whats', 'wpp', 'zap'):
        return 'Bases|' + ('Grupos de WhatsApp' if tem('grupo', 'group', 'comunidade') else 'WhatsApp 1x1')
    if tem('email', 'e-mail', 'hs_automation', 'hubspot', 'newsletter', 'rdstation'): return 'Bases|E-mail'
    if tem('crm', 'disparo', 'sms', 'base'): return 'Bases|Outras bases'
    if tem('manychat'): return 'Instagram orgânico|Comentários ManyChat'
    if s == 'live' or tem('live'): return 'Instagram orgânico|Live'
    if 'lancamento' in k or 'lançamento' in k or tem('lancamento', 'lançamento'): return 'Instagram orgânico|Lançamento'
    if tem('canal', 'transmiss'): return 'Instagram orgânico|Canal de transmissão'
    if tem('grupo_r1', 'grupor1', 'grupo r1'): return 'Instagram orgânico|Grupo R1'
    if s == 'direct' or tem('direct'): return 'Instagram orgânico|Direct'
    if s == 'stories' or tem('stories', 'story'): return 'Instagram orgânico|Stories'
    if s == 'bio' or tem('bio', 'link_in_bio'): return 'Instagram orgânico|Bio'
    if s in ('instagram', 'ig', 'reels', 'feed') or tem('feed', 'reels', 'ricardo', 'instagram'): return 'Instagram orgânico|Feed / Reels'
    return None


def atrib(l):
    """Para onde vai 1 lead ou 1 MQL: origem, públicos (com peso), página, criativo, campanha e campanha do Google."""
    o = origem_de(l)
    if l is None or l['canal'] == 'organico':
        return {'o': o, 't': {SEM: 1.0}, 'p': '(orgânico e outras origens)', 'c': None, 'm': '·' + SEM, 'g': None, **({'f': frente(l)} if frente(l) else {})}
    if l['canal'] == 'google':
        k = sem_rgv(l['camp']) or 'SEMCAMPANHA'
        G_NOME.setdefault(k, l['camp'].strip())
        return {'o': o, 't': {'Google Ads (Search e YouTube)': 1.0}, 'p': 'Google Ads (Search e YouTube)', 'c': None, 'm': None, 'g': k, 'f': 'Tráfego pago|Google Ads'}
    a = atribui(l)
    return {'o': o, 't': {g: round(w, 6) for g, w in a['tags'].items()}, 'p': a['page'], 'c': a['ad'] or '(sem anúncio na UTM)',
            'm': a['camp'] if a['camp'] in cmp else ('·' + a['camp'] if a['camp'] else '·'), 'g': None, 'f': 'Tráfego pago|' + o}


ATTR, ATTR_IX = [], {}   # atribuições únicas: o filtro de datas no navegador refaz os quadros a partir delas
def ix(a):
    k = json.dumps(a, sort_keys=True, ensure_ascii=False)
    if k not in ATTR_IX: ATTR_IX[k] = len(ATTR); ATTR.append(a)
    return ATTR_IX[k]


def soma(a, chave, v=1):
    """Põe 1 lead ou 1 MQL (chave) em todos os quadros, pela atribuição a."""
    ORIG[a['o']][chave] += v
    for g, w in a['t'].items(): pub[g][chave] += v * w
    pag[a['p']][chave] += v
    if a['c']: cre[a['c']][chave] += v
    if a['m']: cmp[a['m']][chave] += v
    if a['g']: G[chave] += v; G_CAMP.setdefault(a['g'], collections.Counter())[chave] += v


# visões do funil comercial (crm.py grava o dia de entrada em cada etapa):
#   ciclo = MQL criados no ciclo cuja etapa também aconteceu dentro do ciclo; safra = toda etapa que aconteceu no ciclo,
#   de negócio criado no ciclo ou antes (lead de outro ciclo tratado agora). Venda nas duas = Planilha Comercial do ciclo.
_ETP = ('contato', 'sql', 'marcado', 'realizado')
_ini, _fim = CICLO['ini'].isoformat(), min(ate(), CICLO['fim']).isoformat()
_den = lambda v: _ini <= (v or '') <= _fim
VISOES = {} if not any('dt' in d for d in CRM.get('deals', [])) else {
    'ciclo': {e: sum(1 for d in CRM['deals'] if _den(d.get('dt', {}).get(e))) for e in _ETP},
    'safra': {**{e: sum(1 for d in CRM.get('safra', []) if _den(d['dt'].get(e))) for e in _ETP},
              'antes': sum(1 for d in CRM.get('safra', []) if d['cria'] < _ini)}}
DIA_IX = {(CICLO['ini'] + dt.timedelta(i)).isoformat(): i for i in range((CICLO['fim'] - CICLO['ini']).days + 1)}
FAIXAS_IX = {}
GL, GQ = [], []   # granular: [dia, atribuição, faixa, tipo] por lead; [dia, atribuição, sql, contato, marcado, realizado, venda] por MQL
for l in HS['leads']:
    faixas[l['faixa'] or '(sem resposta)'] += 1
    dia_leads[l['dia']]['lead'] += 1
    tipo = 0
    if l['canal'] == 'meta':
        tipo = 2 if 'LEAD ADS' in l['form'] else 1
        dia_leads[l['dia']]['lead_nativo' if tipo == 2 else 'lead_pag'] += 1
    a = atrib(l); soma(a, 'lead')
    GL.append([DIA_IX.get(l['dia'], 0), ix(a), FAIXAS_IX.setdefault(l['faixa'] or '(sem resposta)', len(FAIXAS_IX)), tipo])

# MQL → formulário da pessoa: o último envio até 10 min depois de o negócio nascer (ou o primeiro do ciclo)
env_de = collections.defaultdict(list)
for e in HS.get('envios', HS['leads']): env_de[e['email']].append(e)
for d in CRM['deals']:
    ev = sorted((e for m in d.get('emails', []) for e in env_de.get(m, [])), key=lambda e: e['ts'])
    antes = [e for e in ev if e['ts'] <= d.get('ts', 0) + 600000]
    l = antes[-1] if antes else (ev[0] if ev else None)
    a = atrib(l); soma(a, 'mql')
    if d.get('sql'): soma(a, 'sql')
    dia_leads[d['dia']]['mql'] += 1; dia_leads[d['dia']]['sql'] += bool(d.get('sql'))
    GQ.append([DIA_IX.get(d['dia'], 0), ix(a)] + [int(bool(d.get(e))) for e in ('sql', 'contato', 'marcado', 'realizado', 'venda')])

# vendas (Planilha Comercial, canal Perpétuo + produto RGV): origem pelo formulário da pessoa, como o MQL; dia = data da venda
# (venda com data fora do ciclo entra no dia mais próximo, para o dia a dia fechar no total)
GV = []
ult = max(DIA_IX.values()) if DIA_IX else 0
# venda de ticket alto demora: se o comprador não preencheu formulário no ciclo, procura o formulário PERPÉTUO em todo o
# histórico baixado (raw/c_subs.json desde o RGV 29 + raw/subs_mql.json do último mês)
_hist = None
def hist_de(email):
    global _hist
    if _hist is None:
        import hs
        _hist = collections.defaultdict(list)
        for arq in ('c_subs.json', 'subs_mql.json'):
            p_ = os.path.join(RAW_ATUAL, arq)
            if not os.path.exists(p_): continue
            for s_ in json.load(open(p_)):
                em_ = (s_['v'].get('email') or '').strip().lower()
                if not em_ or hs.teste(s_, em_): continue
                d_ = dt.datetime.fromtimestamp(s_['ts'] / 1000, TZ).date()
                canal = 'meta' if hs.pago_meta(s_) else 'google' if hs.pago_google(s_) else 'organico'
                _hist[em_].append(hs.lead(s_, em_, d_, canal, None if canal != 'organico' else hs.origem_organica(s_)))
    return _hist.get(email, [])
for v in CRM.get('vendas', []):
    ev = sorted((e for m in v.get('emails', []) for e in (env_de.get(m) or hist_de(m))), key=lambda e: e['ts'])
    antes = [e for e in ev if e['ts'] <= (v.get('ts') or 9e15) + 600000]
    l = antes[-1] if antes else (ev[0] if ev else None)
    a = atrib(l); soma(a, 'venda', v['vendas']); soma(a, 'receita', v['valor'])
    di = DIA_IX.get(v['data'], 0 if v['data'] < CICLO['ini'].isoformat() else ult)
    dia_leads[next(k for k, i in DIA_IX.items() if i == di)]['venda'] += v['vendas']
    GV.append([di, ix(a), v['vendas'], v['valor']])

# Google em linha própria nos quadros de público e página, com o gasto lido no google.json
if _gc:
    gs = {'spend': sum(c['spend'] for c in _gc['campanhas']), 'imp': sum(c['imp'] for c in _gc['campanhas']), 'clk': sum(c['clk'] for c in _gc['campanhas'])}
    for q in (pub['Google Ads (Search e YouTube)'], pag['Google Ads (Search e YouTube)']): q.update(gs)

# ---------- totais e dia a dia ----------
T = M['total']; k = midia(T)
fim = dt.date.fromisoformat(M['fim'])
dias = [(CICLO['ini'] + dt.timedelta(i)) for i in range((fim - CICLO['ini']).days + 1)]
dm = {r['date_start']: r for r in M['dia']}
daily = []
for d in dias:
    r = dm.get(d.isoformat(), {}); m = midia(r); L = dia_leads.get(d.isoformat(), {})
    # [dia, investimento, impressões, cliques, visitas, leads, SQL, CPM, CTR link, CTR todos, leads, meta do dia, MQL, vendas]
    daily.append([d.isoformat(), round(m['spend'], 2), m['imp'], m['clk'], m['lpv'], L.get('lead', 0), L.get('sql', 0),
                  f(r, 'cpm'), f(r, 'inline_link_click_ctr', 100), f(r, 'ctr', 100), L.get('lead', 0), meta_do_dia(d), L.get('mql', 0), L.get('venda', 0)])

# connect e conversão de página só nas campanhas de página (Lead Ads não passa pela página)
pg_m = sum((v for n, v in pag.items() if n != NATIVO), collections.Counter())
nat_m = pag.get(NATIVO, collections.Counter())

limpa = lambda c: {kk: round(vv, 2) for kk, vv in c.items()}
camps_out = []
st = {c['campaign_name']: c.get('status') for c in M['camps']}
for n, v in sorted(cmp.items(), key=lambda x: (-x[1].get('spend', 0), -x[1].get('lead', 0))):
    if n.startswith('·'):
        camps_out.append({'name': n[1:] or None, 'extra': True, **limpa(v)})
    else:
        camps_out.append({'name': n, 'status': st.get(n), **limpa(v)})
tot_meta_ciclo = None if meta_do_dia(CICLO['ini']) is None else sum(meta_do_dia(CICLO['ini'] + dt.timedelta(i)) for i in range((CICLO['fim'] - CICLO['ini']).days + 1))
data = {
    'gerado': dt.datetime.now(TZ).strftime('%d/%m/%Y %H:%M'),
    'ciclo': {'nome': CICLO['nome'], 'fechado': FECHADO, 'somado': bool(M.get('somado')),   # somado: mídia somada por campanha (meta.py em ciclo fechado)
              # forms PERPÉTUO só existem no HubSpot desde 15/07/2025
              'hs_desde': None if CICLO['ini'].isoformat() >= '2025-07-15' else '2025-07-15', 'ini': CICLO['ini'].isoformat(), 'fim': CICLO['fim'].isoformat(),
              'dias': (CICLO['fim'] - CICLO['ini']).days + 1, 'meta_leads': tot_meta_ciclo,
              'meta_dias': [meta_do_dia(CICLO['ini'] + dt.timedelta(i)) for i in range((CICLO['fim'] - CICLO['ini']).days + 1)]},
    'ate': M['fim'],
    # o dia de hoje entra parcial: frac = parte do dia já passada na coleta (médias por dia e meta de hoje usam essa fração)
    'parcial': (not FECHADO) and M['fim'] == hoje().isoformat(),
    'hora': dt.datetime.now(TZ).strftime('%Hh%M'),
    'frac': round((dt.datetime.now(TZ).hour * 60 + dt.datetime.now(TZ).minute) / 1440, 4),
    'k': {**limpa(k), 'venda': sum(x[2] for x in GV), 'receita': sum(x[3] for x in GV), 'lead': len(HS['leads']), 'mql': len(CRM['deals']), 'sql': sum(1 for d in CRM['deals'] if d.get('sql')), 'lead_tot': len(HS['leads']),
          'lead_pag': sum(L.get('lead_pag', 0) for L in dia_leads.values()), 'lead_tot_pag': sum(L.get('lead_pag', 0) for L in dia_leads.values()), 'lead_nativo': sum(L.get('lead_nativo', 0) for L in dia_leads.values()),
          'pg': limpa(pg_m), 'nat': limpa(nat_m), 'ativas': sum(1 for c in M['camps'] if c.get('status') == 'ACTIVE')},
    'bm': bm(T),
    'base': B,
    'daily': daily,
    'publicos': [{'nome': n, **limpa(pub[n]), 'bm': bm(M['pub_bm'].get(n))} for n in ORDEM_PUBLICO if n in pub],
    'paginas': sorted([{'nome': n, **limpa(v), **({'tambem': sorted(TAMBEM[n])} if TAMBEM.get(n) else {})} for n, v in pag.items()], key=lambda r: (-r.get('spend', 0), -r.get('lead', 0))),
    'criativos': [{'nome': n, **limpa(v), **prev.get(n, {}), **({'st': int(n in ATIVOS_AD)} if TEM_ST else {}), 'bm': bm(M['cre_bm'].get(n)) if n in M['cre_bm'] else None,
                   'onde': [x for x, _ in onde[n].most_common(3)] if n in onde else []}
                  for n, v in cre.items() if v.get('spend', 0) > 0 or v.get('lead', 0) > 0],
    'camps': camps_out,
    'faixas': faixas.most_common(),
    # origem de todos os leads dos forms PERPÉTUO (pago e orgânico); investimento só nas pagas
    'origens': [{'nome': n, 'pago': n.startswith('Meta') or n == 'Google Ads',
                 'spend': round(pg_m['spend'] if n == 'Meta · página' else nat_m['spend'] if n == 'Meta · Lead Ads'
                                else sum(c['spend'] for c in _gc['campanhas']) if n == 'Google Ads' and _gc else 0, 2), **v}
                for n, v in sorted(ORIG.items(), key=lambda x: (['Meta · página', 'Meta · Lead Ads', 'Google Ads'] + [x[0]]).index(x[0]) * 1e6 - x[1]['lead'] - x[1]['mql'])],
    # sem gasto lido no google.json (sem_gasto), os leads do Google entram mesmo assim, para o topo fechar com as origens
    'google': (_gc or G['lead'] or G['mql']) and {'fonte': _gj.get('fonte'), 'sem_gasto': not _gc,
                       'spend': round(sum(c['spend'] for c in _gc['campanhas']), 2) if _gc else 0,
                       'imp': sum(c['imp'] for c in _gc['campanhas']) if _gc else 0, 'clk': sum(c['clk'] for c in _gc['campanhas']) if _gc else 0, **G,
                       'campanhas': sorted(({'nome': next((c['nome'] for c in (_gc or {}).get('campanhas', []) if sem_rgv(c['nome']) == kk), G_NOME.get(kk, kk) if kk != 'SEMCAMPANHA' else 'Sem campanha na UTM'),
                                             'tipo': next((c['tipo'] for c in (_gc or {}).get('campanhas', []) if sem_rgv(c['nome']) == kk), ''), **v}
                                            for kk, v in G_CAMP.items() if v.get('spend') or v.get('lead') or v.get('mql')), key=lambda r: -r.get('spend', 0))} or None,
    # funil comercial (crm.py): MQL e etapas pelos negócios [FF] criados no ciclo; lead no CRM = leads pagos de todas as faixas
    # antes dos forms PERPÉTUO (até o RGV 33) o lead no CRM é o negócio [FF] de qualquer faixa
    'crm': CRM.get('gerado') and {'lead_crm': len(HS['leads']), 'lead_fonte': 'forms', 'gerado': CRM['gerado'], **VISOES,
                                  **{e: sum(1 for x in CRM['deals'] if e == 'mql' or x.get(e)) for e in ('mql', 'contato', 'sql', 'marcado', 'realizado')},
                                  'venda': sum(x[2] for x in GV) if 'vendas' in CRM else sum(1 for x in CRM['deals'] if x.get('venda'))},   # venda = Planilha Comercial
    # vendas da Planilha Comercial com tráfego × orgânico pela UTM (vendas.json, gerado à mão no debriefing-ciclo45/exporta_vendas.py)
    'vendas': (lambda v: v if v and v.get('ciclo') == CICLO['nome'] else None)(
        json.load(open(os.path.join(AQUI, 'vendas.json'))) if os.path.exists(os.path.join(AQUI, 'vendas.json')) else None),
    # ciclos fechados (ciclos.json, gerado à mão por ciclos.py) + o ciclo atual até ontem
    'historico': [] if FECHADO else (json.load(open(os.path.join(AQUI, 'ciclos.json')))['ciclos'] if os.path.exists(os.path.join(AQUI, 'ciclos.json')) else [])
                 + [{'nome': CICLO['nome'], 'ini': CICLO['ini'].isoformat(), 'fim': CICLO['fim'].isoformat(), 'atual': True, 'ate': M['fim'],
                     'spend': round(k['spend'], 2), 'imp': k['imp'], 'clk': k['clk'], 'cpm': bm(T)['cpm'], 'ctr_link': bm(T)['ctr_link'],
                     'lead_tot': len(HS['leads']), 'lead': len(HS['leads']), 'mql': len(CRM['deals']), 'sql': sum(1 for d in CRM['deals'] if d.get('sql')),
                     'hubspot': True, 'venda': sum(x[2] for x in GV), 'receita': sum(x[3] for x in GV), **({'g_spend': round(sum(c['spend'] for c in _gc['campanhas']), 2)} if _gc else {})}],
}
# Clarity por página e dia (clarity.json, lido 1x por dia por clarity.py): [dia, sessões, rolagem×sessões, tempo ativo×sessões,
# sessões com clique de raiva, com clique morto, com volta rápida]; o painel soma os dias do período
_cl = json.load(open(os.path.join(AQUI, 'clarity.json'))) if os.path.exists(os.path.join(AQUI, 'clarity.json')) else {'dias': {}}
CLAR = collections.defaultdict(list)
for _d, _pgs in sorted(_cl['dias'].items()):
    if _d not in DIA_IX: continue
    for _p, _v in _pgs.items():
        CLAR[canon(_p)].append([DIA_IX[_d]] + [round(_v.get(k, 0), 2) for k in ('sess', 'rol', 'ativo', 'raiva', 'morto', 'volta')])
data['clarity'] = dict(CLAR) or None
# ---------- dados granulares para o filtro de datas dentro do ciclo ----------
_dx = lambda v: (dt.date.fromisoformat(v) - CICLO['ini']).days if v and v >= _ini else -1
ad_info = {}
_base = {}
for a in M['ads_ins']:
    i = info_ad.get(a['ad_id'], {})
    _base.setdefault(a['ad_id'], {'c': a['ad_name'], 't': adset_tag.get(a['adset_id'], 'Outros'), 'p': i.get('page', '(sem URL)'),
                                  'm': camp_nome.get(a['campaign_id'], ''), 'n': int(i.get('page') == NATIVO)})
_pdia = {}
for r in M.get('ad_dia', []):
    if r.get('ad_id') not in _base: continue
    pgd = pagina_do_dia(r['ad_id'], r['date_start']); _pdia[(r['ad_id'], r['date_start'])] = pgd
    ad_info.setdefault((r['ad_id'], pgd), {**_base[r['ad_id']], 'p': pgd})
for x, b in _base.items():
    if not any(k[0] == x for k in ad_info): ad_info[(x, b['p'])] = b
ADS = sorted(ad_info); AD_IX = {x: n for n, x in enumerate(ADS)}
vid = lambda r, q: sum(float(x['value']) for x in r.get(f'video_p{q}_watched_actions') or [])
MD = [[DIA_IX[r['date_start']], AD_IX[(r['ad_id'], _pdia[(r['ad_id'], r['date_start'])])], round(float(r.get('spend', 0)), 2), int(r.get('impressions', 0)), int(r.get('inline_link_clicks', 0)),
       int(r.get('clicks', 0)), int(A(r, 'landing_page_view')), int(A(r, 'video_view'))] + [int(vid(r, q)) for q in (25, 50, 75, 95, 100)]
      for r in M.get('ad_dia', []) if (r.get('ad_id'), r['date_start']) in _pdia and r['date_start'] in DIA_IX]
data['gran'] = M.get('ad_dia') and {
    'ads': [ad_info[x] for x in ADS],   # c = criativo, t = público, p = página, m = campanha, n = Lead Ads
    'md': MD,                           # [dia, anúncio, gasto, impressões, cliques no link, cliques, visitas, 3 s, 25, 50, 75, 95, 100%]
    'attr': ATTR, 'leads': GL, 'mql': GQ, 'vendas': GV, 'faixas': list(FAIXAS_IX),
    # dia (índice no ciclo) de entrada em contato, SQL, marcado e realizado: por MQL (mesma ordem de 'mql') e por negócio da safra; -1 = nunca/antes
    **({'mql_dt': [[_dx(d.get('dt', {}).get(e)) for e in _ETP] for d in CRM['deals']],
        'safra': [[_dx(d['dt'].get(e)) for e in _ETP] for d in CRM.get('safra', [])]} if VISOES else {})}

# de onde vêm as cadeiras do ciclo: HubSpot (ciclo atual) ou Planilha Comercial (ciclos fechados)
_vj = os.path.join(AQUI, 'vendas_rgv.json')
data['fonte_vendas'] = (json.load(open(_vj)).get('fonte_ciclo', {}) if os.path.exists(_vj) else {}).get(CICLO['nome'], 'Planilha Comercial')

# MQL que vieram de live, por dia: continuam no total; viram observação ao passar o mouse no Dia a dia
_ml = {}
for d in CRM['deals']:
    if d.get('live'): _ml.setdefault(d['dia'], {}); _ml[d['dia']][d['live']] = _ml[d['dia']].get(d['live'], 0) + 1
data['mql_live'] = _ml

saida = os.path.join(AQUI, 'site', 'c', slug(CICLO['nome']) + '.json') if FECHADO else os.path.join(AQUI, 'data.json')
os.makedirs(os.path.dirname(saida), exist_ok=True)
json.dump(data, open(saida, 'w'), ensure_ascii=False, separators=(',', ':'))
print('investimento', round(k['spend']), '· leads', data['k']['lead'], '· MQL', data['k']['mql'], '· SQL', data['k']['sql'],
      '· meta ciclo', tot_meta_ciclo, '· até', M['fim'])
for p in data['publicos']: print('  ', p['nome'], round(p.get('spend', 0)), p.get('lead', 0), p.get('mql', 0), p.get('sql', 0))
for p in data['paginas'][:8]: print('  ', p['nome'], round(p.get('spend', 0)), p.get('lead', 0))
