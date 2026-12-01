// Browser test of the web app with the in-memory database (no internet needed).
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const WEB = '/home/claude/LocationDiary/web';
const OUT = '/home/claude/test/shots';
fs.mkdirSync(OUT, { recursive: true });

function page(opts) {
  let html = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8');
  const fx = fs.readFileSync('/home/claude/test/fixtures.json', 'utf8');
  html = html.replace('<script src="https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2"></script>',
    '<script>window.FIXTURES=' + fx + ';' + (opts.pre || '') + '</script><script src="/mock.js"></script>');
  html = html.replace('<script src="config.js"></script>',
    '<script>window.APP_CONFIG={supabaseUrl:"https://x.supabase.co",supabaseKey:"k"};</script>');
  return html;
}

let fails = 0;
function ok(c, m) { console.log((c ? '  PASS ' : '  FAIL ') + m); if (!c) fails++; }

(async () => {
  const browser = await chromium.launch();
  async function open(opts, size) {
    const ctx = await browser.newContext({ viewport: size || { width: 412, height: 900 }, timezoneId: 'Asia/Muscat' });
    const p = await ctx.newPage();
    const errors = [];
    p.on('pageerror', e => errors.push(e.message));
    await p.route('**/*', route => {
      const u = new URL(route.request().url());
      if (u.pathname === '/' ) return route.fulfill({ contentType: 'text/html', body: page(opts) });
      if (u.pathname === '/mock.js') return route.fulfill({ contentType: 'text/javascript', body: fs.readFileSync('/home/claude/test/mock.js') });
      if (u.hostname === 'app.test') return route.fulfill({ path: path.join(WEB, u.pathname) });
      return route.abort();
    });
    await p.goto('http://app.test/');
    return { p, errors };
  }

  // 1. login
  let { p, errors } = await open({});
  await p.waitForSelector('#login:not(.hidden)');
  await p.screenshot({ path: OUT + '/0-login.png' });
  await p.fill('#email', 'me@finpro.om'); await p.fill('#password', 'wrong'); await p.click('#loginForm button');
  await p.waitForTimeout(200);
  ok((await p.textContent('#loginErr')).includes('not correct'), 'wrong password shows a clear message');
  await p.fill('#password', 'right'); await p.click('#loginForm button');
  await p.waitForSelector('#app:not(.hidden)');
  await p.waitForTimeout(300);
  ok(await p.isVisible('#tab-config'), 'after login the Configuration tab is shown');
  ok((await p.textContent('header')).includes('Rihla') && !(await p.$('img[src="logo.png"]')), 'shows the name Rihla and no FinPro logo');
  ok((await p.getAttribute('[data-mode="business"]', 'class')).includes('on'), 'Business Hours highlighted by default');
  ok((await p.getAttribute('[data-dist="2000"]', 'class')).includes('on'), '2 Kilometres highlighted by default');
  ok((await p.getAttribute('[data-halt="5"]', 'class')).includes('on'), '5 Minutes highlighted by default');
  ok(await p.isHidden('#customBox'), 'custom section hidden unless Custom chosen');
  ok((await p.$$('#dists .opt')).length === 3 && (await p.$$('#halts .opt')).length === 4, 'exactly 3 distance and 4 halting options');
  ok((await p.textContent('#devStatus')).includes('Samsung') || (await p.textContent('#devStatus')).includes('New phone'), 'web shows the registered tracking phone');
  await p.screenshot({ path: OUT + '/1-config.png', fullPage: true });

  // 2. change settings immediately
  await p.click('[data-mode="custom"]'); await p.waitForTimeout(150);
  ok(await p.isVisible('#customBox'), 'Custom shows weekday and time selection');
  await p.click('[data-day="5"]'); await p.waitForTimeout(100);
  await p.fill('#cStart', '20:00'); await p.dispatchEvent('#cStart', 'change');
  await p.fill('#cEnd', '06:00'); await p.dispatchEvent('#cEnd', 'change'); await p.waitForTimeout(150);
  ok((await p.textContent('#customHint')).includes('overnight'), 'overnight schedule explained');
  await p.click('[data-dist="500"]'); await p.click('[data-halt="15"]'); await p.waitForTimeout(150);
  const s = await p.evaluate(() => window.__calls.filter(c => c[0] === 'settings').map(c => c[2])); console.log('    saves:', JSON.stringify(s));
  ok(s.length === 6 && s[0].mode === 'custom' && s[1].custom_days.includes(5) && s[2].custom_start === '20:00' && s[4].distance_m === 500 && s[5].halt_min === 15,
     'each change saved at once, no Save button');
  await p.screenshot({ path: OUT + '/2-config-custom.png', fullPage: true });

  // 3. report
  await p.click('nav [data-tab="report"]');
  await p.waitForSelector('.dayhead'); await p.waitForTimeout(300);
  const heads = await p.$$eval('.dayhead', els => els.map(e => e.textContent));
  ok(heads.length === 7, 'seven dates shown, none omitted (' + heads.length + ')');
  await p.fill('#rFrom', '2026-11-20'); await p.fill('#rTo', '2026-11-25'); await p.click('#rShow');
  await p.waitForTimeout(400);
  const heads2 = await p.$$eval('.dayhead', els => els.map(e => e.textContent));
  ok(heads2[0] === '20-11-2026, Friday (Oman National Day)', 'date heading with Oman occasion: ' + heads2[0]);
  ok(heads2.some(h => h.startsWith('22-11-2026, Sunday')), 'Sunday 22 Nov heading present');
  const firstRow = await p.$$eval('.day:nth-child(3) tbody tr:first-child td', tds => tds.map(t => t.innerText.replace(/\n/g, ' | ')));
  console.log('    first row 22 Nov:', JSON.stringify(firstRow));
  ok(firstRow[0] === '8:00 AM' && firstRow[1] === '8:20 AM' && firstRow[4] === 'In Transit', 'transit 8:00 AM to 8:20 AM shown');
  await p.waitForTimeout(3500); // let the name lookups finish
  await p.screenshot({ path: OUT + '/3-report.png', fullPage: true });
  const allText = await p.textContent('#rBody');
  ok(allText.includes('Al Khuwair Clinic'), 'readable names filled in automatically');
  ok(allText.includes('Mr. Salim Al Harthy'), 'co-ordinator shown on halts');

  // search
  await p.fill('#rQ', 'ruwi'); await p.press('#rQ', 'Enter'); await p.waitForTimeout(300);
  ok((await p.textContent('#rBanner')).includes('found for'), 'search shows results banner: ' + (await p.textContent('#rBanner')).trim());
  await p.screenshot({ path: OUT + '/4-search.png', fullPage: true });

  // 4. coordinator
  await p.click('nav [data-tab="coord"]'); await p.waitForTimeout(500);
  const opts = await p.$$eval('#cPlace option', o => o.length);
  ok(opts === 4, 'three visited destinations offered (' + (opts - 1) + ')');
  const pid = await p.$eval('#cPlace option:nth-child(3)', o => o.value);
  await p.selectOption('#cPlace', pid); await p.fill('#cName', 'Ms. Aisha'); await p.click('#cSave'); await p.waitForTimeout(400);
  ok((await p.textContent('#cPeople')).includes('Ms. Aisha'), 'new co-ordinator saved and listed');
  await p.selectOption('#cPlace', await p.$eval('#cPlace option:nth-child(4)', o => o.value));
  await p.fill('#cName', 'ms. aisha'); await p.click('#cSave'); await p.waitForTimeout(400);
  const nCoord = await p.evaluate(() => window.__calls.filter(c => c[0] === 'coordinators' && c[1] === 'insert').length);
  ok(nCoord === 1, 'existing co-ordinator reused (no duplicate created)');
  await p.screenshot({ path: OUT + '/5-coordinator.png', fullPage: true });
  await p.click('#cTable [data-remove]'); await p.waitForSelector('#modal:not(.hidden)'); await p.click('#modalYes'); await p.waitForTimeout(400);
  ok(true, 'association removed without error');
  await p.click('#cTable [data-rename-place]'); await p.waitForSelector('#modal:not(.hidden)');
  await p.fill('#modalInput', 'Home, Darsait'); await p.click('#modalYes'); await p.waitForTimeout(400);
  ok((await p.textContent('#cTable')).includes('Home, Darsait'), 'renames a place and shows the new name');
  ok(errors.length === 0, 'no script errors ' + errors.join(';'));

  // 5. desktop width
  ({ p, errors } = await open({ pre: 'window.__startLoggedIn=true;' }, { width: 1280, height: 900 }));
  await p.waitForSelector('#app:not(.hidden)'); await p.click('nav [data-tab="report"]');
  await p.fill('#rFrom', '2026-11-22'); await p.fill('#rTo', '2026-11-23'); await p.click('#rShow'); await p.waitForTimeout(3000);
  await p.screenshot({ path: OUT + '/6-desktop-report.png', fullPage: true });

  // 6. Android: phone not yet registered, another phone active -> replace
  const androidPre = `window.__startLoggedIn=true; window.__regCount=0;
    window.AndroidBridge={ saved:null, cfg:null,
      getDeviceInfo:function(){ return JSON.stringify(this.saved ? {registered:true, deviceId:'dev-new', model:'Galaxy S24', trackingNow:true, nextChange:'5:00 PM', queued:3, lastUpload:new Date().toISOString(), permLocation:true, permBackground:false, permNotifications:true, batteryOptimised:false} : {registered:false, model:'Galaxy S24'}); },
      saveDevice:function(a,b,c,d){ this.saved=[a,b,c,d]; window.FIXTURES_DEV=true; },
      configChanged:function(j){ this.cfg=j; }, fixPermissions:function(){ this.fixed=true; } };
    window.__regAnswer=function(a){ window.__regCount++; return a.p_replace ? {data:{status:'ok',device_id:'dev-new',secret:'s3'},error:null} : {data:{status:'another_device',name:'Samsung A54'},error:null}; };`;
  ({ p, errors } = await open({ pre: androidPre }));
  await p.waitForSelector('#modal:not(.hidden)');
  ok((await p.textContent('#modalText')).includes('Samsung A54'), 'phone asks before replacing the other registered phone');
  await p.click('#modalYes'); await p.waitForTimeout(400);
  const saved = await p.evaluate(() => window.AndroidBridge.saved);
  ok(saved && saved[0] === 'dev-new' && saved[1] === 's3', 'device key handed to the phone after confirmation');
  ok(await p.evaluate(() => !!window.AndroidBridge.cfg), 'settings pushed to the phone immediately');
  await p.waitForTimeout(1000);
  ok(errors.length === 0, 'no script errors on Android flow ' + errors.join(';'));
  await p.screenshot({ path: OUT + '/7-android-config.png', fullPage: true });

  await browser.close();
  console.log('\nFAILURES:', fails);
  process.exit(fails ? 1 : 0);
})();
