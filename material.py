import unicodedata
from comum import *
import sys, comum
# no limite de chamadas do Meta, desiste mais cedo (3 tentativas) para não segurar a atualização do painel
_req = comum.req
comum.req = req = lambda m, u, tries=3, **kw: _req(m, u, tries=tries, **kw)


def coleta():

    CONTAS = ['act_171474008015977', 'act_696363384474339']   # MV e Perpétuo RGV
    TAG = 'RAIOXTRIB'
    DESDE = '2026-11-01'
    FORM = '920761b7-fa8b-4782-8c33-859fae7b1a8e'            # [FORM][TI<>MKT][RGV] - PERPETUO RGV
    N = lambda s: unicodedata.normalize('NFD', s or '').encode('ascii', 'ignore').decode().upper().strip()
    ate_ = hoje().isoformat()
    filtro = json.dumps([{'field': 'campaign.name', 'operator': 'CONTAIN', 'value': TAG}])

    rows, camps, ads = [], {}, []
    for act in CONTAS:
        for r in meta_all(f'{act}/insights', {'level': 'ad', 'time_increment': 1, 'filtering': filtro, 'limit': 500,
                                               'time_range': json.dumps({'since': DESDE, 'until': ate_}),
                                               'fields': 'campaign_id,campaign_name,adset_name,ad_name,ad_id,spend,impressions,inline_link_clicks,actions'}):
            a = {x['action_type']: float(x['value']) for x in r.get('actions', [])}
            rows.append([r['date_start'], r['campaign_name'], r['adset_name'], r['ad_name'], round(float(r.get('spend', 0)), 2),
                         int(r.get('impressions', 0)), int(r.get('inline_link_clicks', 0)), int(a.get('landing_page_view', 0)),
                         int(a.get('offsite_conversion.fb_pixel_lead', a.get('lead', 0)))])
            camps.setdefault(r['campaign_id'], r['campaign_name'])
            ads.append(r['ad_id'])
        for c in meta_all(f'{act}/campaigns', {'fields': 'id,name,effective_status', 'filtering': filtro, 'limit': 200}):
            if c['id'] in camps: camps[c['id']] = c['name'] + '\t' + c['effective_status']
    status = {v.split('\t')[0]: (v.split('\t')[1] if '\t' in v else '') for v in camps.values()}

    # miniatura de cada anúncio (pelo nome; o mesmo criativo roda em vários conjuntos), 720 px pelo batch
    thumbs, ids = {}, sorted(set(ads))
    for i in range(0, len(ids), 50):
        b = [{'method': 'GET', 'relative_url': f'{x}?fields=name,creative{{thumbnail_url.width(720).height(720)}}'} for x in ids[i:i + 50]]
        try:
            for r in req('POST', 'https://graph.facebook.com/v21.0/', data={'batch': json.dumps(b), 'access_token': META_TOKEN()}):
                if r and r.get('code') == 200:
                    j = json.loads(r['body']); u = (j.get('creative') or {}).get('thumbnail_url')
                    if u: thumbs.setdefault(j['name'], u)
        except Exception as e: print('miniaturas:', e)

    ini = min((r[0] for r in rows if r[4] > 0), default=DESDE)
    t0 = int(dt.datetime.fromisoformat(ini).replace(tzinfo=TZ).timestamp() * 1000)

    def mais(fx):
        fx = (fx or '').strip()
        if not fx: return False
        if fx.replace('.', '').isdigit(): return float(fx) >= 100000
        return not (fx.startswith('Menor que 100') or fx.startswith('<'))

    H = HS_HEAD(); u = f'https://api.hubapi.com/form-integrations/v1/submissions/forms/{FORM}'; p = {'limit': 50}; subs = []
    while True:
        j = req('GET', u, headers=H, params=p); res = j.get('results', [])
        subs += [s for s in res if s['submittedAt'] >= t0]
        a = j.get('paging', {}).get('next', {}).get('after')
        if not a or (res and res[-1]['submittedAt'] < t0): break
        p = {'limit': 50, 'after': a}
    vistos, leads, outros = set(), [], 0
    for s in sorted(subs, key=lambda s: s['submittedAt']):
        pg = (s.get('pageUrl') or '').lower()
        if 'raiox' not in pg or 'tribut' not in pg: continue
        v = {x['name']: x['value'] for x in s['values']}
        em = (v.get('email') or '').lower()
        if not em or 'teste' in em or em.endswith('@grupor1.com') or 'teste' in (v.get('utm_source') or '').lower(): continue
        d = dt.datetime.fromtimestamp(s['submittedAt'] / 1000, TZ).date().isoformat()
        if (em, d) in vistos: continue
        vistos.add((em, d))
        if TAG not in N(v.get('utm_campaign')): outros += 1; continue
        leads.append([d, v.get('utm_campaign', ''), v.get('utm_term', ''), v.get('utm_content', ''), int(mais(v.get('annualrevenue')))])

    out = {'ini': ini, 'ate': ate_, 'hora': dt.datetime.now(TZ).strftime('%H:%M'), 'status': status, 'rows': rows, 'leads': leads,
           'outros': outros, 'thumbs': thumbs}
    json.dump(out, open(os.path.join(AQUI, 'material.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    sp = sum(r[4] for r in rows)
    print(len(status), 'campanhas', TAG, '· R$', round(sp), '·', len(leads), 'leads ·', sum(l[4] for l in leads), 'MQL ·',
          outros, 'leads da página fora das campanhas ·', len(thumbs), 'miniaturas')


try:
    coleta()
except Exception as e:
    print('Material Rico: coleta falhou (', str(e)[:120], ') · mantém o material.json anterior')
    sys.exit(0)
