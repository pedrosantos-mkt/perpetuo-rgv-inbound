# Vendas (cadeiras) do Perpétuo RGV.
# Ciclo atual: HubSpot. Vale o negócio de produto "Método RGV" que entrou, dentro do ciclo, em Dinheiro Em Casa ou depois
# (pipe Vendas Principal) ou em Contrato Assinado ou depois (pipe Boleto); cadeiras = campo "Quantidade"; data = primeira
# entrada numa dessas etapas. Ficam fora os cancelados/perdidos e as origens de ORIGENS_FORA_VENDA (eventos, live, indicações, Clube R1).
# Ciclos fechados: ficam como estão no vendas_rgv.json (última leitura da Planilha Comercial). Nunca alterar a planilha.
import json, os, datetime as dt
from comum import AQUI, HS_HEAD, req, CICLO, FECHADO, TZ

PRINCIPAL, BOLETO = '749390743', '746355509'
ETAPAS_VENDA = {PRINCIPAL: ['1121488310', '1089132034', '1089131937'],                               # Dinheiro Em Casa, Finalizando, Ganho
                BOLETO: ['1086973556', '1100570524', '1086562153', '1086562154', '1086562155']}      # Contrato Assinado → Ganho
# perdido, cancelamento solicitado/aprovado, cancelado, negado
FORA_ETAPA = {'1089131938', '1141153638', '1108132472', '1108132473', '1086702654', '1113913861', '1100513687', '1173888280', '1086973557'}
ORIGENS_FORA_VENDA = {'Convocação Nacional', 'Resgate Convocação', 'CNE On-line', 'Live', 'Indicação - Aluno RGV', 'Indicação - Clube R1',
                      'Indicação - Lead', 'Indicação - Ricardo Nunes', 'Indicação - Grupo R1', 'Membro Clube R1', 'Funcionários - Clube R1'}

if FECHADO:
    print('ciclo fechado: vendas do vendas_rgv.json (Planilha Comercial)'); raise SystemExit(0)

H = {**HS_HEAD(), 'Content-Type': 'application/json'}
ini = int(dt.datetime.combine(CICLO['ini'], dt.time(), TZ).timestamp() * 1000)
props = ['dealname', 'pipeline', 'dealstage', 'amount', 'quantidade', 'produto', 'origem_dos_negocios'] + \
        [f'hs_v2_date_entered_{s}' for l in ETAPAS_VENDA.values() for s in l]
deals = {}
for pipe, sts in ETAPAS_VENDA.items():
    for s in sts:
        after = None
        while True:
            j = req('POST', 'https://api.hubapi.com/crm/v3/objects/deals/search', headers=H, json={
                'filterGroups': [{'filters': [{'propertyName': f'hs_v2_date_entered_{s}', 'operator': 'GTE', 'value': str(ini)},
                                              {'propertyName': 'pipeline', 'operator': 'EQ', 'value': pipe}]}],
                'properties': props, 'limit': 200, **({'after': after} if after else {})})
            for d in j.get('results', []): deals[d['id']] = d
            after = (j.get('paging') or {}).get('next', {}).get('after')
            if not after: break

vendas, fora = [], {}
for d in deals.values():
    p = d['properties']
    if not (p.get('produto') or '').startswith('Método RGV'): continue
    ts = [p.get(f'hs_v2_date_entered_{s}') for s in ETAPAS_VENDA[p['pipeline']]]
    dia = min(dt.datetime.fromisoformat(t.replace('Z', '+00:00')) for t in ts if t).astimezone(TZ).date()
    if not (CICLO['ini'] <= dia <= CICLO['fim']): continue
    orig = p.get('origem_dos_negocios') or 'Sem origem'
    q = (p.get('quantidade') or '1').strip(); n = int(q[0]) if q[:1].isdigit() else 1
    motivo = 'cancelado ou perdido' if p['dealstage'] in FORA_ETAPA else orig if orig in ORIGENS_FORA_VENDA else None
    if motivo: fora[motivo] = fora.get(motivo, 0) + n; continue
    vendas.append({'id': d['id'], 'vendas': n, 'valor': float(p.get('amount') or 0), 'ciclo': CICLO['nome'], 'data': dia.isoformat(), 'origem': orig})
vendas.sort(key=lambda v: (v['data'], v['id']))

p = os.path.join(AQUI, 'vendas_rgv.json')
j = json.load(open(p)) if os.path.exists(p) else {'vendas': []}
agora = dt.datetime.now(TZ).strftime('%d/%m/%Y %H:%M')
j['vendas'] = [v for v in j['vendas'] if v['ciclo'] != CICLO['nome']] + vendas
j['fonte_ciclo'] = {**j.get('fonte_ciclo', {}), CICLO['nome']: 'HubSpot'}
j['fonte'] = f"{CICLO['nome']}: HubSpot (Dinheiro Em Casa ou depois no pipe principal, Contrato Assinado ou depois no Boleto), lido em {agora}; ciclos anteriores: Planilha Comercial"
json.dump(j, open(p, 'w'), ensure_ascii=False, indent=1)
por = {}
for v in vendas: por[v['origem']] = por.get(v['origem'], 0) + v['vendas']
print(len(vendas), 'negócios vendidos ·', sum(v['vendas'] for v in vendas), 'cadeiras ·', ' · '.join(f'{o} {n}' for o, n in sorted(por.items(), key=lambda x: -x[1])))
print('fora (cadeiras):', ' · '.join(f'{o} {n}' for o, n in sorted(fora.items(), key=lambda x: -x[1])))
