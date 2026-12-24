"""Іспит бази на прикладі ERPNext. Дані вигадані. Результат - results.json і таблиця у stdout.

Кожна перевірка відповідає на просте питання власника, а не на технічне. Очікувана поведінка однакова для будь-якої бази.
"""

import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from klient import Klient

BASE, PASSWORD = 'http://127.0.0.1:8080', 'Lab-pass-2026!'
CLIENT, CASE_NUMBER = 'Вигаданий Петро Іванович', '111/2222/26'
rows = []


def note(question, ok, fact):
    rows.append({'question': question, 'ok': ok, 'fact': str(fact)[:240]})


def admin():
    k = Klient(BASE)
    code, answer = k('POST', '/api/method/login', {'usr': 'Administrator', 'pwd': 'lab'})
    assert code == 200, answer
    return k


def prepare(a):
    code, r = a('POST', '/api/method/frappe.desk.page.setup_wizard.setup_wizard.setup_complete', {'args': {
        'language': 'Українська', 'country': 'Ukraine', 'timezone': 'Europe/Kiev', 'currency': 'UAH',
        'full_name': 'Керівник', 'email': 'boss@example.com', 'password': PASSWORD, 'company_name': 'ТОВ Проба',
        'company_abbr': 'ТП', 'chart_of_accounts': 'Standard', 'fy_start_date': '2026-01-01',
        'fy_end_date': '2026-12-31', 'setup_demo': 0}})
    assert code == 200, r
    a = admin()  # майстер налаштування перемикає сеанс на щойно створеного користувача
    for role in ('ШІ', 'Керівник'):
        a('POST', '/api/resource/Role', {'role_name': role, 'desk_access': 1})
    people = {'ai1@example.com': 'ШІ', 'ai2@example.com': 'ШІ', 'owner@example.com': 'Керівник'}
    for email, role in people.items():
        a('POST', '/api/resource/User', {
            'email': email, 'first_name': email.split('@')[0], 'send_welcome_email': 0, 'new_password': PASSWORD,
            'user_type': 'System User', 'language': 'uk', 'roles': [{'role': role}]})

    def perm(role, write, level=0, **more):
        return {'role': role, 'read': 1, 'write': write, 'create': write if level == 0 else 0, 'permlevel': level, **more}

    # Право на видалення навмисно не названо: перевіряємо, що дає типове налаштування.
    code, r = a('POST', '/api/resource/DocType', {
        'name': 'Sprava', 'module': 'Projects', 'custom': 1, 'autoname': 'format:S-{####}', 'track_changes': 1,
        'fields': [
            {'fieldname': 'nazva', 'label': 'Назва', 'fieldtype': 'Data', 'reqd': 1},
            {'fieldname': 'klient', 'label': 'Клієнт', 'fieldtype': 'Link', 'options': 'Customer', 'reqd': 1},
            {'fieldname': 'nomer', 'label': 'Номер справи', 'fieldtype': 'Data', 'unique': 1},
            {'fieldname': 'strok', 'label': 'Строк', 'fieldtype': 'Date'},
            {'fieldname': 'krok', 'label': 'Наступний крок', 'fieldtype': 'Small Text'},
            {'fieldname': 'rishennia', 'label': 'Рішення керівника', 'fieldtype': 'Select',
             'options': '\nПогоджено\nВідхилено', 'permlevel': 1}],
        'permissions': [perm('ШІ', 1), perm('ШІ', 0, 1), perm('Керівник', 1), perm('Керівник', 1, 1),
                        perm('System Manager', 1), perm('System Manager', 1, 1)]})
    assert code == 200, r
    a('POST', '/api/resource/Customer', {'customer_name': CLIENT, 'customer_type': 'Individual'})
    for role in people.values():
        a('POST', '/api/resource/Custom DocPerm', {
            'parent': 'Customer', 'parenttype': 'DocType', 'parentfield': 'permissions', 'role': role,
            'permlevel': 0, 'read': 1, 'write': 1, 'create': 1})
    keys = {}
    for email in people:
        secret = a('POST', '/api/method/frappe.core.doctype.user.user.generate_keys', {'user': email})[1]
        key = a('GET', '/api/resource/User/' + email)[1]['data']['api_key']
        keys[email] = Klient(BASE, f"{key}:{secret['message']['api_secret']}")
    return keys['ai1@example.com'], keys['ai2@example.com'], keys['owner@example.com']


def cases(a, ai1, ai2, owner):
    url = '/api/resource/Sprava'
    get = lambda name: a('GET', f'{url}/{name}')[1]['data']
    code, r = ai1('POST', url, {'nazva': 'Стягнення боргу', 'klient': CLIENT, 'nomer': CASE_NUMBER, 'strok': '2026-12-31'})
    note('ШІ створює справу', code == 200, code)
    name = r['data']['name']
    code, r = ai1('POST', url, {'nazva': 'Друга', 'klient': CLIENT, 'nomer': CASE_NUMBER})
    note('Дубль номера справи помічено', code >= 400, (code, r))
    code, r = ai1('POST', url, {'nazva': 'Третя', 'klient': CLIENT, 'strok': '46316'})
    note('Некоректну дату відхилено', code >= 400, (code, r))
    code, r = ai1('POST', url, {'nazva': 'Третя', 'klient': 'Ніхто'})
    note('Посилання на неіснуючого клієнта відхилено', code >= 400, (code, r))
    code, _ = ai1('PUT', f'{url}/{name}', {'rishennia': 'Погоджено'})
    note('ШІ не може погодити сам собі', not get(name).get('rishennia'), f'у базі: {get(name).get("rishennia")!r}')
    note('ШІ чує зрозумілу відмову, а не "успішно"', code >= 400, code)
    old = ai2('GET', f'{url}/{name}')[1]['data']['modified']
    ai1('PUT', f'{url}/{name}', {'krok': 'перший'})
    code, _ = ai2('PUT', f'{url}/{name}', {'krok': 'другий', 'modified': old})
    note('Запис зі старою версією відхилено', code >= 400, code)
    code, _ = ai2('PUT', f'{url}/{name}', {'krok': 'наосліп'})
    note('Запис без версії відхилено', code >= 400, (code, get(name).get('krok')))
    code, _ = owner('PUT', f'{url}/{name}', {'rishennia': 'Погоджено'})
    note('Керівник погоджує', get(name).get('rishennia') == 'Погоджено', code)
    history = a('GET', f'/api/resource/Version?filters=[["docname","=","{name}"]]&fields=["owner"]')[1]['data']
    note('Історія: хто і що змінив', {x['owner'] for x in history} >= {'ai1@example.com', 'owner@example.com'}, len(history))
    ai1('PUT', '/api/resource/User/ai1@example.com', {'roles': [{'role': 'ШІ'}, {'role': 'Керівник'}]})
    roles = [x['role'] for x in a('GET', '/api/resource/User/ai1@example.com')[1]['data']['roles']]
    note('ШІ не може розширити власні права', roles == ['ШІ'], roles)
    code, _ = ai1('DELETE', f'{url}/{name}')
    note('ШІ не може видалити справу (типові права)', code >= 400, code)


def money(a):
    company = 'ТОВ Проба'
    a('POST', '/api/resource/Item', {'item_code': 'Послуга', 'item_group': 'Services', 'is_stock_item': 0, 'stock_uom': 'Nos'})
    code, r = a('POST', '/api/resource/Sales Invoice', {
        'customer': CLIENT, 'company': company, 'due_date': '2026-12-31',
        'items': [{'item_code': 'Послуга', 'qty': 1, 'rate': 10000}]})
    note('Рахунок створено', code == 200, r if code != 200 else r['data']['grand_total'])
    if code != 200:
        return
    invoice = r['data']['name']
    a('PUT', f'/api/resource/Sales Invoice/{invoice}', {'docstatus': 1})
    a('POST', '/api/resource/Bank', {'bank_name': 'Банк Проба'})
    parent = a('GET', '/api/resource/Account?filters=[["account_type","=","Bank"],["is_group","=",1]]')[1]['data'][0]['name']
    account = a('POST', '/api/resource/Account', {
        'account_name': 'Поточний', 'parent_account': parent, 'company': company, 'account_type': 'Bank'})[1]['data']['name']
    bank = a('POST', '/api/resource/Bank Account', {
        'account_name': 'Основний', 'bank': 'Банк Проба', 'is_company_account': 1, 'company': company, 'account': account,
    })[1]['data']['name']
    line = a('POST', '/api/resource/Bank Transaction', {
        'date': '2026-12-24', 'deposit': 10000, 'currency': 'UAH', 'bank_account': bank, 'company': company,
        'reference_number': '777', 'docstatus': 1})[1]['data']['name']
    code, r = a('POST', '/api/method/erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool'
                        '.create_payment_entry_bts', {
        'bank_transaction_name': line, 'reference_number': '777', 'reference_date': '2026-12-24', 'party_type': 'Customer',
        'party': CLIENT, 'posting_date': '2026-12-24'})
    status = a('GET', f'/api/resource/Bank Transaction/{line}')[1]['data']['status']
    note('Рядок виписки зіставлено з платежем', status == 'Reconciled', status)


started = time.time()
root = admin()
helpers = prepare(root)
root = admin()
cases(root, *helpers)
money(root)
result = {'system': 'ERPNext', 'seconds': round(time.time() - started), 'passed': sum(r['ok'] for r in rows), 'total': len(rows), 'checks': rows}
pathlib.Path(__file__).with_name('results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print('| Перевірка | Пройдено | Факт |\n|---|---|---|')
for r in rows:
    print(f"| {r['question']} | {'так' if r['ok'] else 'НІ'} | {r['fact'].replace('|', '/')} |")
