const { chromium } = require('playwright');

const TARGET_URL = 'http://localhost:3000/main_window/index.html';

(async () => {
  const browser = await chromium.launch({ headless: false, slowMo: 200 });
  const context = await browser.newContext();

  // Inject window.snh mock before the page loads — simulates Electron preload
  await context.addInitScript(() => {
    const handlers = {};
    window.snh = {
      version: '0.1.0-mock',
      invoke: (type, payload) => {
        console.log('[mock snh] invoke:', type);
        // Return empty successful responses matching expected shapes
        const responses = {
          'session:list':    { sessions: [] },
          'template:list':   { templates: [] },
          'scheduler:list':  { jobs: [] },
          'config:get':      { tokenRates: { inputPerMillion: 3, outputPerMillion: 15, currency: 'USD' } },
          'daemon:ping':     { ok: true, version: '0.1.0', sessionCount: 0 },
        };
        return Promise.resolve(responses[type] ?? {});
      },
      on: (type, handler) => {
        if (!handlers[type]) handlers[type] = [];
        handlers[type].push(handler);
        return () => {
          handlers[type] = handlers[type].filter(h => h !== handler);
        };
      },
      off: (type, handler) => {
        if (handlers[type]) {
          handlers[type] = handlers[type].filter(h => h !== handler);
        }
      },
    };
    console.log('[mock snh] window.snh injected');
  });

  const page = await context.newPage();

  const errors = [];
  page.on('pageerror', err => errors.push(err.message));
  page.on('console', msg => {
    if (msg.type() === 'error') console.log('[CONSOLE ERROR]', msg.text().split('\n')[0]);
  });

  await page.goto(TARGET_URL, { waitUntil: 'domcontentloaded', timeout: 15000 });
  await page.waitForTimeout(3000);

  const domState = await page.evaluate(() => ({
    rootChildCount: document.getElementById('root')?.childElementCount ?? -1,
    rootHTML: document.getElementById('root')?.innerHTML.substring(0, 200) ?? 'N/A',
    bodyBg: getComputedStyle(document.body).backgroundColor,
  }));

  console.log('DOM state:', JSON.stringify(domState, null, 2));
  if (errors.length) console.log('Page errors:', errors);

  await page.screenshot({ path: '/tmp/sn-harness-with-mock.png', fullPage: true });
  console.log('📸 Screenshot saved to /tmp/sn-harness-with-mock.png');

  // Keep browser open briefly to see it
  await page.waitForTimeout(2000);
  await browser.close();
})();
