# Aba Material Rico: um bloco por material cadastrado em materiais.json (nome; "pagina" = todas as palavras na URL, ou "contem" =
# alguma palavra na URL ou no utm_content; "forms" = forms do HubSpot, padrão PERPETUO RGV; etiqueta das
# campanhas e data de início). Para cada material:
#   tráfego  = campanhas com a etiqueta no nome (contas MV e Perpétuo RGV): mídia do Meta por anúncio e por dia;
#   leads    = envios do form PERPÉTUO RGV na página do material (1 por e-mail por dia, sem teste/@grupor1.com);
#              lead da campanha do material = tráfego; sem mídia paga = orgânico (canal pela UTM); outra campanha paga = fora;
#   MQL      = faixa de faturamento +100k/mês no formulário; SQL = negócio da pessoa que chegou em Em Agendamento
#              (ou depois) a partir do dia em que baixou o material.
# Se o Meta ou o HubSpot falharem (limite de chamadas), fica o material.json anterior. Grava material.json.
import unicodedata, sys, comum
from comum import *

_req = comum.req   # no limite de chamadas do Meta, desiste mais cedo (3 tentativas) para não segurar o painel
comum.req = req = lambda m, u, tries=4, **kw: _req(m, u, tries=tries, **kw)
CONTAS = ['act_171474008015977', 'act_696363384474339']   # MV e Perpétuo RGV
FORM = '920761b7-fa8b-4782-8c33-859fae7b1a8e'            # [FORM][TI<>MKT][RGV] - PERPETUO RGV
N = lambda s: unicodedata.normalize('NFD', s or '').encode('ascii', 'ignore').decode().upper().strip()


def mais(fx):
    fx = (fx or '').strip()
    if not fx: return False
    if fx.replace('.', '').isdigit(): return float(fx) >= 100000
    return not (fx.startswith('Menor que 100') or fx.startswith('<'))


def pago(v):
    src = (v.get('utm_source') or '').lower(); med = (v.get('utm_medium') or '').lower(); camp = (v.get('utm_campaign') or '').lower()
    if med in ('cpc', 'paid', 'paid_social') or src.startswith('meta_') or (src in ('facebook', 'fb') and med != 'organico'): return True
    return '[yt]' in camp or '[search]' in camp or 'c2g' in camp or ('google' in src and med not in ('organico', 'organic'))


def canal(v, pg=''):
    src = (v.get('utm_source') or '').strip().lower(); med = (v.get('utm_medium') or '').strip().lower(); tm = (v.get('utm_term') or '').lower()
    if not src and not med: return 'Sem UTM'
    if src == 'iscas': return 'Instagram · Stories' if 'stories' in pg else 'Iscas (link do material)'
    if 'manychat' in src + med + tm: return 'Comentários ManyChat'
    if src == 'live' or 'live' in med: return 'Live'
    if 'instagram' in src or src in ('ig', 'bio', 'stories', 'direct', 'reels'):
        for k, n in (('stor', 'Stories'), ('bio', 'Bio'), ('direct', 'Direct'), ('transmiss', 'Canal de transmissão')):
            if k in med or k in src: return 'Instagram · ' + n
        return 'Instagram · Feed / Reels'
    if 'youtube' in src or src == 'yt': return 'YouTube'
    if 'whats' in src + med: return 'WhatsApp · bases'
    if 'email' in src + med or 'e-mail' in src + med or 'hubspot' in src or 'crm' in src: return 'E-mail · bases'
    return 'Outras origens'


def meta(tag, desde, ate_):
    filtro = json.dumps([{'field': 'campaign.name', 'operator': 'CONTAIN', 'value': tag}])
    rows, ads, status = [], set(), {}
    contas = []   # só as contas que têm campanha com a etiqueta: poupa chamadas (o Meta limita por conta)
    for act in CONTAS:
        cs = meta_all(f'{act}/campaigns', {'fields': 'name,effective_status', 'filtering': filtro, 'limit': 200})
        if cs: contas.append(act)
        for c in cs: status[c['name']] = c['effective_status']
    for act in contas:
        for r in meta_all(f'{act}/insights', {'level': 'ad', 'time_increment': 1, 'filtering': filtro, 'limit': 500,
                                               'time_range': json.dumps({'since': desde, 'until': ate_}),
                                               'fields': 'campaign_name,adset_name,ad_name,ad_id,spend,impressions,inline_link_clicks,actions'}):
            a = {x['action_type']: float(x['value']) for x in r.get('actions', [])}
            rows.append([r['date_start'], r['campaign_name'], r['adset_name'], r['ad_name'], round(float(r.get('spend', 0)), 2),
                         int(r.get('impressions', 0)), int(r.get('inline_link_clicks', 0)), int(a.get('landing_page_view', 0)),
                         int(a.get('offsite_conversion.fb_pixel_lead', a.get('lead', 0)))])
            ads.add(r['ad_id'])
    # imagem do criativo em resolução cheia (a do feed, pelo hash em /adimages) e link do post no Instagram
    thumbs, links, paginas = {}, {}, {}
    for act in contas:
        try:
            lista = meta_all(f'{act}/ads', {'fields': 'id,name,creative{image_url,thumbnail_url,instagram_permalink_url,asset_feed_spec{images,videos,link_urls},object_story_spec{link_data{link},video_data{call_to_action{value{link}}}}}',
                                            'filtering': filtro, 'limit': 100})
            lista = [x for x in lista if x['id'] in ads]
            hashes = {}
            for x in lista:
                c = x.get('creative') or {}
                ims = ((c.get('asset_feed_spec') or {}).get('images') or [])
                feed = [i for i in ims if not any('stor' in (l.get('name') or '').lower() for l in i.get('adlabels', []))] or ims
                if feed and feed[0].get('hash'): hashes[x['name']] = feed[0]['hash']
                elif c.get('image_url'): thumbs.setdefault(x['name'], c['image_url'])
                else:   # vídeo: a capa em resolução cheia vem no asset_feed_spec (a do feed); a thumbnail_url do criativo tem 64 px
                    vs = (c.get('asset_feed_spec') or {}).get('videos') or []
                    vf = [v for v in vs if not any('stor' in (l.get('name') or '').lower() for l in v.get('adlabels', []))] or vs
                    if vf and vf[0].get('thumbnail_url'): thumbs.setdefault(x['name'], vf[0]['thumbnail_url'])
                if c.get('instagram_permalink_url'): links.setdefault(x['name'], c['instagram_permalink_url'])
                oss = c.get('object_story_spec') or {}
                dest = ((c.get('asset_feed_spec') or {}).get('link_urls') or [{}])[0].get('website_url') or (oss.get('link_data') or {}).get('link') \
                    or (((oss.get('video_data') or {}).get('call_to_action') or {}).get('value') or {}).get('link')
                if dest: paginas.setdefault(x['name'], norm_page(dest))
                if c.get('thumbnail_url'): thumbs.setdefault('~' + x['name'], c['thumbnail_url'])
            hs = sorted(set(hashes.values()))
            url = {}
            for i in range(0, len(hs), 50):
                for im in meta_all(f'{act}/adimages', {'hashes': json.dumps(hs[i:i + 50]), 'fields': 'hash,url,permalink_url'}):
                    url[im['hash']] = im.get('url') or im.get('permalink_url')
            for nm, h in hashes.items():
                if url.get(h): thumbs.setdefault(nm, url[h])
        except Exception as e: print('imagens dos criativos:', str(e)[:120])
    for k in [k for k in thumbs if k.startswith('~')]:   # sem imagem cheia, fica a miniatura
        v = thumbs.pop(k); thumbs.setdefault(k[1:], v)
    return rows, status, thumbs, links, paginas


def envios(t0, fid=FORM):
    H = HS_HEAD(); u = f'https://api.hubapi.com/form-integrations/v1/submissions/forms/{fid}'; p = {'limit': 50}; subs = []
    while True:
        j = req('GET', u, headers=H, params=p); res = j.get('results', [])
        subs += [s for s in res if s['submittedAt'] >= t0]
        a = j.get('paging', {}).get('next', {}).get('after')
        if not a or (res and res[-1]['submittedAt'] < t0): break
        p = {'limit': 50, 'after': a}
    return subs


def sql_por_email(emails):
    """Dia em que cada e-mail teve negócio chegando em Em Agendamento (ou depois), pelo histórico de fase do HubSpot."""
    import crm
    H = {**HS_HEAD(), 'Content-Type': 'application/json'}; em = sorted(emails); cont = {}
    for i in range(0, len(em), 100):
        j = req('POST', 'https://api.hubapi.com/crm/v3/objects/contacts/search', headers=H, json={
            'filterGroups': [{'filters': [{'propertyName': 'email', 'operator': 'IN', 'values': em[i:i + 100]}]}], 'properties': ['email'], 'limit': 100})
        cont.update({c['id']: (c['properties'].get('email') or '').lower() for c in j.get('results', [])})
    deal_em, ids = {}, list(cont)
    for i in range(0, len(ids), 100):
        j = req('POST', 'https://api.hubapi.com/crm/v4/associations/contacts/deals/batch/read', headers=H, json={'inputs': [{'id': x} for x in ids[i:i + 100]]})
        for r in j.get('results', []):
            for t in r['to']: deal_em[str(t['toObjectId'])] = cont[str(r['from']['id'])]
    out, ds = {}, list(deal_em)
    for i in range(0, len(ds), 100):
        j = req('POST', 'https://api.hubapi.com/crm/v3/objects/deals/batch/read', headers=H, json={'inputs': [{'id': x} for x in ds[i:i + 100]], 'properties': crm.PROPS})
        for d in j.get('results', []):
            p = d['properties']
            if p.get('pipeline') not in (crm.PRINCIPAL, crm.PADRAO, crm.BOLETO): continue
            s = crm.datas(p).get('sql')
            if s: e = deal_em[d['id']]; out[e] = min(out.get(e, s), s)
    return out


def guru(m, q_em, ini, fim):
    """Compras aprovadas na Guru do produto do material (nome contém m['guru']): [dia, utm_campaign, utm_term, utm_content, 100k+].
    O faturamento vem do formulário da página (mesmo e-mail); comprador 100k+ = MQL do low ticket."""
    import requests
    tk = os.environ.get('GURU_TOKEN') or (open(os.path.expanduser('~/.config/guru/token')).read().strip() if os.path.exists(os.path.expanduser('~/.config/guru/token')) else '')
    if not tk: print('sem GURU_TOKEN: compras fora'); return None
    H = {'Authorization': 'Bearer ' + tk.strip(), 'Accept': 'application/json',
         'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'}
    out, cur = [], None
    while True:
        p = {'ordered_at_ini': ini, 'ordered_at_end': fim, **({'cursor': cur} if cur else {})}
        j = requests.get('https://digitalmanager.guru/api/v2/transactions', headers=H, params=p, timeout=60).json()
        for x in j.get('data', []):
            if m['guru'].lower() not in (x.get('product') or {}).get('name', '').lower() or x.get('status') != 'approved': continue
            tr = x.get('trackings') or {}; em = ((x.get('contact') or {}).get('email') or '').lower()
            if 'teste' in em or em.endswith('@grupor1.com'): continue
            d = dt.datetime.fromtimestamp((x.get('dates') or {}).get('ordered_at') or 0, TZ).date().isoformat()
            out.append([d, tr.get('utm_campaign') or '', tr.get('utm_term') or '', tr.get('utm_content') or '', int(bool(q_em.get(em)))])
        cur = j.get('next_cursor')
        if not j.get('has_more_pages'): break
    print('  Guru:', len(out), 'compras ·', sum(c[4] for c in out), 'compradores 100k+')
    return out


_TODOS = None
def todos_envios():
    """Envios de todos os formulários [TI<>MKT][RGV] desde o início do material mais antigo (uma leitura por rodada).
    As páginas dos materiais trocam e somam formulários (ex.: PERPETUO RGV + Tributario Raiox na mesma página);
    ler um form só por material deixava leads de fora."""
    global _TODOS
    if _TODOS is None:
        from concurrent.futures import ThreadPoolExecutor
        H = HS_HEAD(); fs, p = [], {'limit': 100}
        while True:
            j = req('GET', 'https://api.hubapi.com/marketing/v3/forms', headers=H, params=p); fs += j['results']
            a = j.get('paging', {}).get('next', {}).get('after')
            if not a: break
            p = {'limit': 100, 'after': a}
        fs = [f for f in fs if '[TI<>MKT][RGV]' in f['name'] and 'LEAD ADS' not in f['name'].upper()]
        ini = min(x['inicio'] for x in MATS)
        t0 = int(dt.datetime.fromisoformat(ini).replace(tzinfo=TZ).timestamp() * 1000)
        with ThreadPoolExecutor(2) as ex: _TODOS = [s for l in ex.map(lambda f: envios(t0, f['id']), fs) for s in l]
        print(len(fs), 'formulários [TI<>MKT][RGV] ·', len(_TODOS), 'envios desde', ini)
    return _TODOS


def coleta(m):
    tag, ini0, ate_ = m.get('tag'), m['inicio'], hoje().isoformat()
    rows, status, thumbs, links, pag_ad = meta(tag, ini0, ate_) if tag else ([], {}, {}, {}, {})
    t0 = int(dt.datetime.fromisoformat(ini0).replace(tzinfo=TZ).timestamp() * 1000)
    vistos, leads, fora, prim, sem = set(), [], 0, {}, [0, 0]
    subs = [s for s in todos_envios() if s['submittedAt'] >= t0]   # todos os forms [TI<>MKT][RGV]: a página pode ter mais de um
    for s in sorted(subs, key=lambda s: s['submittedAt']):
        pg = (s.get('pageUrl') or '').lower()
        v = {x['name']: x['value'] for x in s['values']}
        if 'pagina' in m and not all(k in pg for k in m['pagina']): continue
        if 'contem' in m and not any(k in pg or k in (v.get('utm_content') or '').lower() for k in m['contem']): continue
        em = (v.get('email') or '').lower()
        if not em or 'teste' in em or em.endswith('@grupor1.com') or 'teste' in (v.get('utm_source') or '').lower(): continue
        d = dt.datetime.fromtimestamp(s['submittedAt'] / 1000, TZ).date().isoformat()
        if (em, d) in vistos: continue
        vistos.add((em, d))
        if tag and N(tag) in N(v.get('utm_campaign')): o, c = 't', ''
        elif pago(v): fora += 1; continue
        elif not (v.get('utm_source') or '').strip() and not (v.get('utm_medium') or '').strip():
            sem[0] += 1; sem[1] += int(mais(v.get('annualrevenue'))); continue   # sem UTM não dá para dizer a origem: fica fora de tráfego e de orgânico
        else: o, c = 'o', canal(v, pg)
        prim.setdefault(em, d)
        leads.append([d, v.get('utm_campaign', ''), v.get('utm_term', ''), v.get('utm_content', ''), int(mais(v.get('annualrevenue'))), o, c, em, norm_page(pg)])
    q_em = {}
    for l in leads: q_em[l[7]] = max(q_em.get(l[7], 0), l[4])
    compras = guru(m, q_em, ini0, ate_) if m.get('guru') else None
    sq = sql_por_email({l[7] for l in leads})
    for l in leads:   # SQL: o negócio chegou em Em Agendamento no dia do download ou depois; o e-mail não vai para a página
        pgv = l.pop(); e = l.pop(); l.append(int(bool(sq.get(e)) and sq[e] >= prim[e] and l[0] == prim[e])); l.append(pgv)   # [.., canal, sql, página]
    print(m['nome'], '· tráfego R$', round(sum(r[4] for r in rows)), '·', sum(l[5] == 't' for l in leads), 'leads de tráfego ·',
          sum(l[5] == 'o' for l in leads), 'orgânicos ·', sum(l[4] for l in leads), 'MQL ·', sum(l[7] for l in leads), 'SQL ·', fora, 'de outras campanhas pagas')
    return {**{k: m[k] for k in ('id', 'nome', 'inicio')}, 'tag': tag, 'ate': ate_, 'hora': dt.datetime.now(TZ).strftime('%H:%M'),
            'status': status, 'rows': rows, 'leads': leads, 'fora': fora, 'sem_utm': sem, 'thumbs': thumbs, 'pag_ad': pag_ad,
            **({'compras': compras} if compras is not None else {}), **({'plano': m['plano']} if m.get('plano') else {}), 'links': links}


arq = os.path.join(AQUI, 'material.json')
antes = json.load(open(arq)) if os.path.exists(arq) else {}
antes = {x['id']: x for x in antes.get('materiais', [])}
out = []
MATS = json.load(open(os.path.join(AQUI, 'materiais.json')))['materiais']
for m in MATS:
    if out: time.sleep(20)   # respiro entre materiais: várias consultas seguidas na mesma conta batem no limite do Meta
    try: out.append(coleta(m))
    except Exception as e:
        print(m['nome'], ': coleta falhou (', str(e)[:120], ') · mantém o dado anterior')
        if m['id'] in antes: out.append(antes[m['id']])
json.dump({'materiais': out}, open(arq, 'w'), ensure_ascii=False, separators=(',', ':'))
