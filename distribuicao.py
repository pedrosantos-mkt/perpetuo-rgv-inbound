# Aba Distribuição de conteúdo: conteúdos de topo e meio de funil da conta Perpétuo RGV no ciclo atual.
# Etapa pelo nome da campanha (mesma regra do etapas.py): meio = [MF] ou AQUECIMENTO; topo = [TF], ATRAÇÃO ou post
# impulsionado do Instagram; ficam fora [FF] e ações de outros projetos/eventos ([C2G], [MDV], CNE, cadastro, venda, live).
# Um registro por anúncio: mídia do Gerenciador no ciclo, status, imagem e link do post no Instagram.
# Se o Meta falhar (limite de chamadas), fica o distribuicao.json anterior.
import sys, comum
from comum import *

_req = comum.req
comum.req = req = lambda m, u, tries=3, **kw: _req(m, u, tries=tries, **kw)
FORA = ('[C2G]', '[MDV]', '[CNE]', 'CNE]', '[CADASTRO]', '[VENDA]', '[LIVE]', '[ROTA', 'ROTA_')


def etapa(n):
    u = n.upper()
    if '[FF]' in u or any(x in u for x in FORA): return None
    if '[MF]' in u or 'AQUECIMENTO' in u: return 'MF'
    if '[TF]' in u or 'ATRAÇÃO' in u or 'ATRACAO' in u or re.match(r'(POST DO INSTAGRAM|PUBLICAÇÃO DO INSTAGRAM|INSTAGRAM POST)', u): return 'TF'
    return None


def coleta():
    ini, ate_ = CICLO['ini'].isoformat(), ate().isoformat()
    campos = 'campaign_name,adset_name,ad_name,ad_id,spend,impressions,reach,inline_link_clicks,actions,' \
             'video_thruplay_watched_actions,video_p25_watched_actions,video_p75_watched_actions'
    rs = [r for r in meta_all(f'{ACT}/insights', {'level': 'ad', 'fields': campos, 'limit': 500,
                                                  'time_range': json.dumps({'since': ini, 'until': ate_})}) if etapa(r['campaign_name'])]
    ids = [r['ad_id'] for r in rs]; info = {}
    for i in range(0, len(ids), 50):
        b = [{'method': 'GET', 'relative_url': f'{x}?fields=effective_status,created_time,creative{{id,thumbnail_url,image_url,instagram_permalink_url,object_type}}'}
             for x in ids[i:i + 50]]
        for x, r in zip(ids[i:i + 50], req('POST', 'https://graph.facebook.com/v21.0/', data={'batch': json.dumps(b), 'access_token': META_TOKEN()})):
            if r and r.get('code') == 200: info[x] = json.loads(r['body'])
    # a miniatura padrão vem com 64 px: pede a de 720 px pelo id do criativo (o tamanho só vale como parâmetro do pedido)
    cids = sorted({(i.get('creative') or {}).get('id') for i in info.values()} - {None}); hd = {}
    for i in range(0, len(cids), 50):
        b = [{'method': 'GET', 'relative_url': f'{x}?fields=thumbnail_url&thumbnail_width=720&thumbnail_height=720'} for x in cids[i:i + 50]]
        for x, r in zip(cids[i:i + 50], req('POST', 'https://graph.facebook.com/v21.0/', data={'batch': json.dumps(b), 'access_token': META_TOKEN()})):
            if r and r.get('code') == 200: hd[x] = json.loads(r['body']).get('thumbnail_url')
    v1 = lambda r, k: sum(float(a['value']) for a in r.get(k, []) or [])
    ads = []
    for r in rs:
        a = {x['action_type']: float(x['value']) for x in r.get('actions', [])}
        i = info.get(r['ad_id'], {}); c = i.get('creative') or {}
        ads.append({'e': etapa(r['campaign_name']), 'camp': r['campaign_name'], 'conj': r['adset_name'], 'nome': r['ad_name'],
                    'st': i.get('effective_status', ''), 'criado': (i.get('created_time') or '')[:10],
                    'sp': round(float(r.get('spend', 0)), 2), 'imp': int(r.get('impressions', 0)), 'alc': int(r.get('reach', 0)),
                    'clk': int(r.get('inline_link_clicks', 0)), 'eng': int(a.get('post_engagement', 0)), 'vv': int(a.get('video_view', 0)),
                    'thru': int(v1(r, 'video_thruplay_watched_actions')), 'p25': int(v1(r, 'video_p25_watched_actions')),
                    'p75': int(v1(r, 'video_p75_watched_actions')), 'reac': int(a.get('post_reaction', 0)), 'com': int(a.get('comment', 0)),
                    'salv': int(a.get('onsite_conversion.post_net_save', a.get('onsite_conversion.post_save', 0))), 'comp': int(a.get('post', 0)),
                    'msg': int(a.get('onsite_conversion.messaging_conversation_started_7d', 0)),
                    'img': hd.get(c.get('id')) or c.get('image_url') or c.get('thumbnail_url') or '', 'ig': c.get('instagram_permalink_url') or '',
                    'video': c.get('object_type') == 'VIDEO' or a.get('video_view', 0) > 0})
    ads.sort(key=lambda x: -x['sp'])
    json.dump({'ciclo': CICLO['nome'], 'ini': ini, 'ate': ate_, 'hora': dt.datetime.now(TZ).strftime('%H:%M'), 'ads': ads},
              open(os.path.join(AQUI, 'distribuicao.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print(len(ads), 'conteúdos de distribuição ·', sum(x['e'] == 'TF' for x in ads), 'topo ·', sum(x['e'] == 'MF' for x in ads), 'meio ·',
          sum(x['st'] == 'ACTIVE' for x in ads), 'ativos · R$', round(sum(x['sp'] for x in ads)))


try:
    coleta()
except Exception as e:
    print('Distribuição: coleta falhou (', str(e)[:120], ') · mantém o distribuicao.json anterior')
    sys.exit(0)
