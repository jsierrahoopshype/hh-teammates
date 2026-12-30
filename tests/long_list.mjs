// The leaderboard on a phone, in a real browser: every player is in the page, 50 show at first,
// search reaches the hidden ones, and Back returns to the same rows.
// Run: node tests/long_list.mjs   (needs Playwright; says SKIPPED without it)
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import { createRequire } from 'node:module'; import { fileURLToPath } from 'node:url';
const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
let chromium; try { ({ chromium } = createRequire(import.meta.url)('playwright')); } catch { console.log('SKIPPED  Playwright is not installed'); process.exit(0); }
const srv = http.createServer((q, r) => { const p = decodeURIComponent(q.url.split('?')[0]); const f = path.join(root, p === '/' ? 'index.html' : p);
  if (!f.startsWith(root) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { 'content-type': f.endsWith('.html') ? 'text/html' : 'application/json' }); r.end(fs.readFileSync(f)); });
await new Promise((ok) => srv.listen(0, ok));
let bad = 0; const ok = (n, c, d) => { console.log((c ? 'PASS  ' : 'FAIL  ') + n + (c ? '' : '  ' + d)); if (!c) bad++; };
const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 390, height: 844 } });
await p.route(/^https:/, (r) => r.abort());
await p.goto(`http://localhost:${srv.address().port}/`); await p.waitForSelector('.card');
const shown = () => p.evaluate(() => [...document.querySelectorAll('.card')].filter((c) => c.offsetParent).length);
const all = JSON.parse(fs.readFileSync(path.join(root, 'data/teammates.json'), 'utf8')).players.filter((x) => x.score > 0);
const inPage = await p.evaluate(() => ({ cards: new Set([...document.querySelectorAll('a.card')].map((a) => a.search)).size, rows: new Set([...document.querySelectorAll('#body tr a')].map((a) => a.search)).size }));
ok('every player is in the page, as a link', inPage.cards === all.length && inPage.rows === all.length, JSON.stringify(inPage));
ok('50 show, and the button says how many there are', await shown() === 50 && (await p.textContent('#moreRows')) === `Show 50 more of ${all.length.toLocaleString('en-US')}`, await p.textContent('#moreRows'));
const last = [...all].sort((a, c) => a.score - c.score)[0].name;
await p.fill('#q', last); await p.waitForSelector('#ac.open .ac-item');
ok('search finds a player whose row is hidden', (await p.textContent('#ac')).includes(last), last); await p.fill('#q', '');
await p.click('#moreRows'); ok('one tap opens 50 more', await shown() === 100, await shown());
await p.locator('.card').nth(80).scrollIntoViewIfNeeded(); const y = await p.evaluate(() => scrollY);
await p.locator('.card').nth(80).click(); await p.waitForSelector('.phead'); await p.goBack(); await p.waitForSelector('.card'); await p.waitForTimeout(200);
ok('Back: same rows open, same place', await shown() === 100 && Math.abs(await p.evaluate(() => scrollY) - y) < 3, `${await shown()} ${y}`);
ok('no sideways scrolling', await p.evaluate(() => document.documentElement.scrollWidth) === 390);
// the share card opens inside the page, never over it
const card = () => p.evaluate(() => { const c = document.getElementById('cardPanel'); if (!c) return null; const r = c.getBoundingClientRect();
  return { inPage: !!c.closest('#view') && getComputedStyle(c).position === 'static', wide: document.documentElement.scrollWidth, h: Math.round(r.height), sc: Math.round(document.getElementById('shareCard').getBoundingClientRect().width) }; });
for (const [q, what] of [['?p=lebron-james', 'player'], ['?vs=lebron-james,stephen-curry', 'two players']]) {
  await p.goto(`http://localhost:${srv.address().port}/${q}`); await p.waitForSelector('#cardBtn');
  await p.click('#cardBtn'); const c = await card();
  ok(`${what}: the card opens in the page`, c && c.inPage && c.wide === 390 && c.h > 200 && c.sc > 300, JSON.stringify(c));
  await p.goBack(); await p.waitForTimeout(100);
  ok(`${what}: Back closes it and stays on the page`, !(await card()) && p.url().endsWith(q) && await p.getAttribute('#cardBtn', 'aria-expanded') === 'false', p.url());
  await p.goForward(); await p.waitForTimeout(100); ok(`${what}: Forward opens it again`, !!(await card()));
  await p.click('.cardbar .btn:not(.primary)'); await p.waitForTimeout(100); ok(`${what}: Close shuts it`, !(await card()));
}
await b.close(); srv.close(); console.log(bad ? `${bad} FAILED` : 'all tests passed'); process.exit(bad ? 1 : 0);
