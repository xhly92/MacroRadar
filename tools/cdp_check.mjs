/* 轻量 CDP 自检脚本：node tools/cdp_check.mjs */
import fs from 'node:fs';
import path from 'node:path';

const URL = process.env.CHECK_URL || 'http://127.0.0.1:8765/index.html';
const CDP = process.env.CDP_PORT || '9333';
const OUT = path.resolve('D:/Project/MacroRadar/.preview');
fs.mkdirSync(OUT, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const targets = await (await fetch(`http://127.0.0.1:${CDP}/json`)).json();
const page = targets.find((t) => t.type === 'page');
if (!page) { console.error('no page target', targets); process.exit(1); }

const ws = new WebSocket(page.webSocketDebuggerUrl);
let seq = 0;
const pending = new Map();
const exceptions = [];
const consoleErrors = [];

await new Promise((resolve, reject) => {
  ws.onopen = resolve;
  ws.onerror = reject;
});
ws.onmessage = (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    if (msg.error) reject(new Error(JSON.stringify(msg.error)));
    else resolve(msg.result);
  } else if (msg.method === 'Runtime.exceptionThrown') {
    exceptions.push(msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text);
  } else if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
    consoleErrors.push(msg.params.args.map((a) => a.value || a.description).join(' '));
  }
};
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = ++seq;
  pending.set(id, { resolve, reject });
  ws.send(JSON.stringify({ id, method, params }));
});
const evaluate = async (expression, awaitPromise = false) => {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
};
const shot = async (name) => {
  const { data } = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(path.join(OUT, name), Buffer.from(data, 'base64'));
  console.log('screenshot:', name);
};

await send('Page.enable');
await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: URL });
await sleep(2500);

const result = {};
result.title = await evaluate('document.title');
result.mode = await evaluate('document.getElementById("mode-badge").textContent');
result.cardCount = await evaluate('document.querySelectorAll("#macro-sections-container article").length');
result.pillarCount = await evaluate('document.querySelectorAll("#decision-pillars [data-pillar-jump]").length');
result.regimeText = await evaluate('document.getElementById("decision-card").innerText.slice(0, 80)');
result.triggerCount = await evaluate('document.querySelectorAll("#decision-triggers .rounded-xl").length');
result.historyText = await evaluate('document.getElementById("decision-history").innerText.slice(0, 80)');
result.narrativeHas3 = await evaluate('(function(){var t=document.getElementById("decision-card").innerText;return t.indexOf("利空")>=0 && t.indexOf("利多")>=0 && t.indexOf("结论")>=0 && t.indexOf("估值规则")>=0;})()');
result.adviceShortCards = await evaluate('document.querySelectorAll("#decision-advice [data-advice-idx]").length');
result.followChannels = await evaluate('document.querySelectorAll("#follow-zone a[href]").length');
result.watermark = await evaluate('document.getElementById("watermark-input").value');
result.banner = await evaluate('document.getElementById("mode-banner-text").textContent.trim().slice(0, 40)');
result.overflowX = await evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth + 2');
await shot('01-light.png');

// dark mode
await evaluate('document.getElementById("theme-toggle").click()');
await sleep(400);
result.darkApplied = await evaluate('document.documentElement.classList.contains("dark")');
await shot('02-dark.png');
await evaluate('document.getElementById("theme-toggle").click()');
await sleep(250);

// detail modal
await evaluate('document.querySelector(\'[data-item-id="pce"]\').click()');
await sleep(350);
result.modalTitle = await evaluate('document.getElementById("modal-title").textContent');
result.modalVisible = await evaluate('!document.getElementById("detail-modal").classList.contains("hidden")');
result.modalBriefLines = await evaluate('document.getElementById("modal-brief-text").textContent.split("\\n").length');
await shot('03-detail-modal.png');
await evaluate('document.querySelector(\'[data-close-modal="detail"]\').click()');
await sleep(200);

// advice modal (compact cards → modal)
await evaluate('document.querySelector(\'#decision-advice [data-advice-idx="0"]\').click()');
await sleep(300);
result.adviceModalVisible = await evaluate('!document.getElementById("advice-modal").classList.contains("hidden")');
result.adviceModalTitle = await evaluate('document.getElementById("advice-modal-title").textContent');
result.adviceModalPoints = await evaluate('document.querySelectorAll("#advice-modal-points li").length');
await shot('03b-advice-modal.png');
await evaluate('document.querySelector(\'[data-close-modal="advice"]\').click()');
await sleep(150);

// export modal
await evaluate('document.getElementById("open-export-btn").click()');
await sleep(350);
result.exportTiles = await evaluate('document.querySelectorAll("#export-metrics-grid > div").length');
await shot('04-export-16x9.png');
await evaluate('document.querySelector(\'[data-ratio="3:4"]\').click()');
await sleep(300);
await shot('05-export-3x4.png');
result.hasExportLib = await evaluate('!!(window.modernScreenshot && window.modernScreenshot.domToPng)');
result.pngTest = await evaluate(`(async () => {
  try {
    const dataUrl = await window.modernScreenshot.domToPng(document.getElementById('export-card-canvas'), { scale: 1 });
    return { ok: dataUrl.startsWith('data:image/png'), length: dataUrl.length };
  } catch (e) { return { ok: false, error: String(e) }; }
})()`, true);
await evaluate('document.querySelector(\'[data-close-modal="export"]\').click()');
await sleep(200);

// 13F tab
await evaluate('document.querySelector(\'[data-tab="13f"]\').click()');
await sleep(350);
result.instButtons = await evaluate('document.querySelectorAll("#inst-tabs [data-inst]").length');
result.instCards = await evaluate('document.querySelectorAll("#inst-content-container .rounded-2xl").length');
await shot('06-13f.png');

// AI chain tab
await evaluate('document.querySelector(\'[data-tab="ai"]\').click()');
await sleep(350);
result.aiNodes = await evaluate('document.querySelectorAll("#ai-nodes-container [data-ai-node]").length');
await shot('07-ai.png');

// Method / backtest tab
await evaluate('document.querySelector(\'[data-tab="method"]\').click()');
await sleep(400);
result.methodTables = await evaluate('document.querySelectorAll("#method-content table").length');
result.methodCurve = await evaluate('!!document.querySelector("#method-content svg polyline")');
result.methodSellingPoint = await evaluate('document.getElementById("method-content").innerText.indexOf("用一点收益换大幅降低回撤") >= 0');
await shot('09-method.png');

// About tab
await evaluate('document.querySelector(\'[data-tab="about"]\').click()');
await sleep(350);
result.aboutHasWho = await evaluate('document.getElementById("about-content").innerText.indexOf("我是谁") >= 0');
result.aboutChannels = await evaluate('document.querySelectorAll("#about-content a[href]").length');
await shot('10-about.png');

// 移动端
await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await evaluate('window.scrollTo(0,0); document.querySelector(\'[data-tab="macro"]\').click();');
await sleep(500);
result.mobileOverflowX = await evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth + 2');
await shot('08-mobile.png');

result.exceptions = exceptions;
result.consoleErrors = consoleErrors;
console.log(JSON.stringify(result, null, 2));
ws.close();
