import json, subprocess, csv, os
BOM = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build', 'jlc', 'BOM_JLC.csv')
for r in list(csv.reader(open(BOM)))[1:]:
    pn = r[3]
    out = subprocess.run(['curl', '-s', '-m', '20', '-X', 'POST', 'https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList', '-H', 'Content-Type: application/json', '-d', json.dumps({"keyword": pn, "currentPage": 1, "pageSize": 10})], capture_output=True, text=True).stdout
    try:
        L = json.loads(out)['data']['componentPageInfo']['list']
    except Exception:
        print(r[1], pn, 'ERR'); continue
    m = [x for x in L if x.get('componentCode') == pn]
    if not m:
        print(r[1], pn, 'no match'); continue
    x = m[0]
    t = x['componentLibraryType']
    if x.get('preferredComponentFlag'): t += '+PREF'
    print('%-22s %-9s %-10s %-9s %-26s %s' % (r[1][:22], pn, t, x['stockCount'], x.get('componentSpecificationEn', '')[:26], x['erpComponentName'][:30]))
