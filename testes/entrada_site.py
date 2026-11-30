# Entrar pelo site publicado, sem o link do convite: o app já abre ligado ao servidor oficial
# e o login é só e-mail + PIN. Simula o endereço do GitHub Pages e o servidor do Google com o
# servidor de mentira (mockserver.js recém-iniciado), para nunca tocar na base real.
# Uso (na pasta testes/, com o app em :8765 e o mockserver recém-iniciado):  python3 entrada_site.py
import asyncio, json, os, re, urllib.request
from playwright.async_api import async_playwright

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SITE = 'https://renatagois-crypto.github.io/linhagem/'
MOCK = 'http://localhost:8790/'
SRV = re.search(r"'(https://script\.google\.com/macros/s/[^']+/exec)'", open(os.path.join(RAIZ, 'index.html'), encoding='utf-8').read()).group(1)
res = []
def ok(c, m): res.append((bool(c), m)); print(('  OK   ' if c else '  FALHA') + ' [SITE] ' + m)
def post(body):
    r = urllib.request.Request(MOCK, data=json.dumps(body).encode(), method='POST')
    return json.loads(urllib.request.urlopen(r).read().decode())

async def rotas(ctx):
    async def site(route):
        caminho = route.request.url.split('/linhagem/', 1)[1].split('?')[0] or 'index.html'
        arq = os.path.join(RAIZ, caminho)
        if not os.path.isfile(arq): return await route.fulfill(status=404, body='')
        tipo = {'html': 'text/html', 'js': 'application/javascript', 'svg': 'image/svg+xml', 'json': 'application/json', 'png': 'image/png'}.get(caminho.rsplit('.', 1)[-1], 'application/octet-stream')
        await route.fulfill(status=200, body=open(arq, 'rb').read(), headers={'content-type': tipo + ('; charset=utf-8' if 'text' in tipo or 'javascript' in tipo else '')})
    async def servidor(route):
        q = route.request.url.split('?', 1)[1] if '?' in route.request.url else ''
        r = urllib.request.Request(MOCK + ('?' + q if q else ''), data=route.request.post_data_buffer, method=route.request.method)
        corpo = urllib.request.urlopen(r).read()
        await route.fulfill(status=200, body=corpo, headers={'content-type': 'application/json', 'access-control-allow-origin': '*'})
    await ctx.route(SITE + '**', site)
    await ctx.route(SRV + '*', servidor)

async def main():
    # servidor com administradora e um técnico (feito com a chave, como no sistema real)
    r = post({'chave': 'segredo', 'login': True, 'criarAdmin': {'nome': 'Renata', 'email': 'renata@exemplo.com', 'pin': '246810'}})
    tok = r['token']
    post({'chave': 'segredo', 'token': tok, 'acao': 'usuario', 'dados': {'nome': 'Tiago', 'email': 'tiago@exemplo.com', 'pin': '135790', 'perfil': 'Administrador', 'ativo': True}})
    # ---------- regras do servidor sem a chave ----------
    r = post({'login': True, 'user': 'tiago@exemplo.com', 'pin': '135790'})
    ok(r['ok'] and r['trocarPin'], 'servidor aceita entrar só com e-mail e PIN provisório (e pede para trocar o PIN)')
    r2 = post({'token': r['token'], 'eventos': []})
    ok(r2['ok'], 'com a sessão aberta, o app conversa com o servidor sem a chave')
    r = post({'user': 'tiago@exemplo.com', 'pin': '135790', 'eventos': []})
    ok(not r['ok'] and 'Chave' in r['erro'], 'sem chave, PIN só serve para entrar (não para mandar dados direto)')
    r = post({'login': True, 'criarAdmin': {'nome': 'X', 'email': 'x@x.com', 'pin': '111111'}})
    ok(not r['ok'], 'sem chave, ninguém cria administrador')
    erros = [post({'login': True, 'user': 'renata@exemplo.com', 'pin': '000000'})['erro'] for _ in range(6)]
    ok('15 minutos' in erros[-1], 'sem chave, PIN errado continua bloqueando depois de 5 tentativas: ' + erros[-1])
    async with async_playwright() as p:
        b = await p.chromium.launch()
        # ---------- celular novo abre o site direto ----------
        c = await b.new_context(**p.devices['iPhone 13'], service_workers='block'); await rotas(c)
        pg = await c.new_page(); erros = []; pg.on('pageerror', lambda e: erros.append(str(e)))
        await pg.goto(SITE); await pg.wait_for_timeout(800)
        txt = await pg.inner_text('main')
        ok('Entrar' in txt and 'modo demonstração' not in txt.lower(), 'site aberto direto já mostra a entrada do sistema, sem modo demonstração')
        ok(await pg.evaluate('cfg.url') == SRV, 'app ligado ao servidor oficial sozinho')
        await pg.fill('#lgNome', 'tiago@exemplo.com'); await pg.fill('#lgPin', '135790')
        await pg.click('button:has-text("Entrar")'); await pg.wait_for_timeout(1200)
        ok('Crie o seu PIN' in await pg.inner_text('main'), 'e-mail + PIN provisório entra e pede para criar o PIN')
        await pg.fill('#pN', '864200'); await pg.fill('#pN2', '864200'); await pg.click('button:has-text("Trocar PIN")'); await pg.wait_for_timeout(1500)
        ok(await pg.evaluate("user && !user.trocarPin && !!user.token"), 'PIN criado; entrou no sistema de verdade')
        await pg.evaluate("ir('usuarios')"); await pg.wait_for_timeout(800)
        ok('Renata' in await pg.inner_text('main'), 'vê as pessoas cadastradas na base real (não os dados de exemplo)')
        await pg.screenshot(path='pessoas.png', full_page=True)
        await pg.locator('tr:has-text("Renata") button:has-text("Trocar PIN")').click(); await pg.wait_for_timeout(500)
        ok('Novo PIN provisório para Renata' in await pg.inner_text('#uPinLbl'), 'botão Trocar PIN ao lado de cada pessoa prepara o PIN provisório novo')
        await pg.fill('#uPin', '975310'); await pg.click('button:has-text("Salvar pessoa")'); await pg.wait_for_timeout(1000)
        r = post({'login': True, 'user': 'renata@exemplo.com', 'pin': '975310'})
        ok(r.get('trocarPin') or 'Aguarde' in r.get('erro', ''), 'PIN provisório novo gravado (a pessoa troca no próximo acesso)')
        await pg.evaluate("ir('mais')"); await pg.wait_for_timeout(400)
        ok(await pg.locator('button:has-text("Trocar meu PIN")').count() == 1, 'Mais mostra "Trocar meu PIN" no topo, em Minha conta')
        await pg.screenshot(path='mais.png')
        # ---------- quem só quer conhecer ----------
        c2 = await b.new_context(**p.devices['Pixel 7'], service_workers='block'); await rotas(c2)
        p2 = await c2.new_page(); await p2.goto(SITE); await p2.wait_for_timeout(600)
        await p2.click('text=Só quero conhecer o app'); await p2.wait_for_timeout(400)
        ok(await p2.evaluate('cfg.url') == '' and 'modo demonstração' in (await p2.inner_text('main')).lower(), 'botão leva ao modo demonstração')
        await p2.reload(); await p2.wait_for_timeout(500)
        ok(await p2.evaluate('cfg.url') == '', 'demonstração continua depois de recarregar')
        # na demonstração, digitar e-mail e PIN entra no sistema de verdade
        await p2.fill('#lgNome', 'tiago@exemplo.com'); await p2.fill('#lgPin', '864200'); await p2.click('button:text-is("Entrar")'); await p2.wait_for_timeout(1800)
        ok(await p2.evaluate("cfg.url") == SRV and await p2.evaluate("!!(user && user.token)"), 'na demonstração, e-mail + PIN liga ao sistema e entra')
        ok(not erros, 'sem erros de script ' + str(erros[:2]))
        await b.close()
    f = [r for r in res if not r[0]]
    print(f'\nTOTAL: {len(res)} verificações, {len(f)} falha(s)')
asyncio.run(main())
