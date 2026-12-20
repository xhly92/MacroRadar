/* 轻量 CDP 自检脚本：node tools/cdp_check.mjs */
import fs from 'node:fs';
import path from 'node:path';

const URL = process.env.CHECK_URL || 'http://127.0.0.1:8765/index.html';
const CDP = process.env.CDP_PORT || '9333';
const OUT = path.resolve('.preview');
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

await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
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
await send('Network.enable');
await send('Network.setCacheDisabled', { cacheDisabled: true });
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 980, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: URL + '?t=' + Date.now() });
await sleep(1200);
for (let i = 0; i < 20; i++) {
  const ready = await evaluate('document.querySelectorAll(".panel-card").length > 0 && !!document.querySelector("#view-switch .panel-view-btn")');
  if (ready) break;
  await sleep(500);
}
await sleep(700);

const result = {};
result.title = await evaluate('document.title');
result.cards = await evaluate('document.querySelectorAll(".panel-card").length');
result.groups = await evaluate('document.querySelectorAll(".panel-group").length');
result.pills = await evaluate('document.querySelectorAll("#filter-pills .panel-pill").length');
result.viewSwitchBtns = await evaluate('Array.from(document.querySelectorAll("#view-switch .panel-view-btn")).map(x => x.innerText.replace(/\\s+/g, " ").trim()).join(" | ")');
result.featuredActiveByDefault = await evaluate('document.querySelector(\'#view-switch [data-view="featured"]\').classList.contains("is-active")');
result.defaultCardIds = await evaluate('Array.from(document.querySelectorAll(".panel-card")).map(x => x.dataset.cardId).join(",")');
result.groupLabels = await evaluate('Array.from(document.querySelectorAll(".panel-group-title")).map(x => x.innerText).join(" | ")');
result.sampleCardText = await evaluate('(function(){var c=document.querySelector(\'[data-card-id="erp"]\');return {q:c.querySelector(".panel-card-name").innerText.replace(/\\n/g," / "),chg:c.querySelector(".panel-card-chg").innerText,pill:c.querySelector(".panel-card-pill").innerText,take:c.querySelector(".panel-card-take").innerText};})()');
result.overview = await evaluate('document.getElementById("overview-items").innerText.replace(/\\n/g, " | ")');
result.detailHiddenByDefault = await evaluate('getComputedStyle(document.getElementById("detail-panel")).display === "none"');
result.activeByDefault = await evaluate('document.querySelectorAll(".panel-card.is-active").length');
result.cardGridFullWidth = await evaluate('Math.round(document.getElementById("panel-groups").getBoundingClientRect().width)');
result.followChannels = await evaluate('document.querySelectorAll("#follow-zone a[href]").length');
result.watermark = await evaluate('document.getElementById("watermark-input").value');
result.overflowX = await evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth + 2');
await shot('01-light.png');

// 深色（若当前不是深色则点击切换）
if (!(await evaluate('document.documentElement.classList.contains("dark")'))) {
  await evaluate('document.getElementById("theme-toggle").click()');
  await sleep(300);
}
result.darkApplied = await evaluate('document.documentElement.classList.contains("dark")');
await shot('02-dark.png');

// 点击卡片 → 就地弹出详情浮层 + 区间切换
await evaluate('document.querySelector(\'[data-card-id="dgs10"]\').click()');
await sleep(350);
result.popoverOpen = await evaluate('document.getElementById("detail-panel").classList.contains("is-open")');
result.modalCentered = await evaluate('(function(){var h=document.getElementById("detail-panel"),r=h.getBoundingClientRect(),vw=document.documentElement.clientWidth,vh=window.innerHeight;return h.parentElement===document.body && Math.abs((r.left+r.right)/2-vw/2)<=2 && Math.abs((r.top+r.bottom)/2-vh/2)<=2 && r.left>=0 && r.right<=vw;})()');
result.cardClickTitle = await evaluate('document.getElementById("detail-title").innerText');
result.cardClickValue = await evaluate('document.querySelector(".detail-value").innerText');
result.activeCard = await evaluate('document.querySelector(".panel-card.is-active").getAttribute("data-card-id")');
result.popoverInsideViewport = await evaluate('(function(){var r=document.getElementById("detail-panel").getBoundingClientRect();return r.left>=0&&r.right<=document.documentElement.clientWidth;})()');
await evaluate('document.querySelector(\'[data-range="1y"]\').click()');
await sleep(200);
result.rangeTitle = await evaluate('document.querySelector(".detail-chart-title").innerText');
await shot('03-detail-dgs10.png');

// 再次点击同一张卡片 → 收起
await evaluate('document.querySelector(\'[data-card-id="dgs10"]\').click()');
await sleep(250);
result.toggleCloseBySameCard = await evaluate('getComputedStyle(document.getElementById("detail-panel")).display === "none"');
result.activeAfterClose = await evaluate('document.querySelectorAll(".panel-card.is-active").length');

// 切换「全部 20 项」：卡片 8 → 20，分组 4 个
await evaluate('document.querySelector(\'#view-switch [data-view="all"]\').click()');
await sleep(250);
result.cardsAfterAll = await evaluate('document.querySelectorAll(".panel-card").length');
result.allViewActive = await evaluate('document.querySelector(\'#view-switch [data-view="all"]\').classList.contains("is-active")');
result.pillsAfterAll = await evaluate('document.querySelectorAll("#filter-pills .panel-pill").length');
await shot('02b-all-dark.png');

// 最右侧卡片（右对齐列）不溢出视口
await evaluate('document.querySelector(\'[data-card-id="pe"]\').click()');
await sleep(300);
result.modalAgainCentered = await evaluate('(function(){var r=document.getElementById("detail-panel").getBoundingClientRect();return {ok:r.left>=0&&r.right<=document.documentElement.clientWidth+1,left:Math.round(r.left),right:Math.round(r.right),cx:Math.round((r.left+r.right)/2)};})()');
await shot('03b-detail-rightcol.png');
// 点击空白处收起
await evaluate('document.querySelector(".panel-overview").click()');
await sleep(200);
result.outsideClickCloses = await evaluate('getComputedStyle(document.getElementById("detail-panel")).display === "none"');

// 分类筛选 + 搜索
await evaluate('document.querySelector(\'[data-group="sentiment"]\').click()');
await sleep(250);
result.sentimentCards = await evaluate('Array.from(document.querySelectorAll(".panel-card")).map(x => x.dataset.cardId).join(",")');
await shot('04-sentiment.png');
await evaluate('document.querySelector(\'[data-group="economy"]\').click()');
await sleep(250);
result.economyCards = await evaluate('Array.from(document.querySelectorAll(".panel-card")).map(x => x.dataset.cardId).join(",")');
result.sahmBadge = await evaluate('document.querySelector(\'[data-card-id="sahm"] .panel-card-pill\').innerText');
await evaluate('document.querySelector(\'[data-group="all"]\').click()');
await evaluate('(function(){var i=document.getElementById("panel-search");i.value="cape";i.dispatchEvent(new Event("input",{bubbles:true}));})()');
await sleep(200);
result.searchCape = await evaluate('document.querySelectorAll(".panel-card").length');
await evaluate('(function(){var i=document.getElementById("panel-search");i.value="";i.dispatchEvent(new Event("input",{bubbles:true}));})()');
await sleep(150);

// 导出图卡
await evaluate('document.querySelector(\'[data-card-id="cape"]\').click()');
await sleep(250);
await evaluate('document.getElementById("open-export-btn").click()');
await sleep(450);
result.exportName = await evaluate('document.getElementById("export-name").innerText');
result.exportValue = await evaluate('document.getElementById("export-value").innerText');
result.exportChart = await evaluate('!!document.querySelector("#export-chart svg")');
result.hasExportLib = await evaluate('!!(window.modernScreenshot && window.modernScreenshot.domToPng)');
await shot('05-export-16x9.png');
await evaluate('document.querySelector(\'[data-ratio="3:4"]\').click()');
await sleep(300);
await shot('06-export-3x4.png');
result.pngTest = await evaluate(`(async () => {
  try {
    const dataUrl = await window.modernScreenshot.domToPng(document.getElementById('export-card-canvas'), { scale: 1 });
    return { ok: dataUrl.startsWith('data:image/png'), length: dataUrl.length };
  } catch (e) { return { ok: false, error: String(e) }; }
})()`, true);
await evaluate('document.querySelector(\'[data-close-modal="export"]\').click()');
await sleep(200);

// 数据说明 / 关于 / 13F / AI
await evaluate('document.getElementById("tab-btn-method").click()');
await sleep(450);
result.notesRows = await evaluate('document.querySelectorAll("#method-content table tbody tr").length');
result.notesSources = await evaluate('document.querySelectorAll("#method-content .panel-source-item").length');
await shot('07-notes.png');

await evaluate('document.getElementById("tab-btn-about").click()');
await sleep(350);
result.aboutHasWho = await evaluate('document.getElementById("about-content").innerText.indexOf("为什么做这个站") >= 0');
result.aboutChannels = await evaluate('document.querySelectorAll("#about-content a[href]").length');
await shot('08-about.png');

await evaluate('document.getElementById("tab-btn-13f").click()');
await sleep(450);
result.instButtons = await evaluate('document.querySelectorAll("#inst-tabs [data-inst]").length');
await shot('09-13f.png');

await evaluate('document.getElementById("tab-btn-ai").click()');
await sleep(350);
result.aiNodes = await evaluate('document.querySelectorAll("#ai-nodes-container [data-ai-node]").length');
await shot('10-ai.png');

// 切回「精选 8 项」后再看移动端首屏
await evaluate('document.querySelector(\'#view-switch [data-view="featured"]\').click()');
await sleep(250);
await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await evaluate('document.getElementById("tab-btn-macro").click(); window.scrollTo(0,0);');
await sleep(450);
result.mobileCards = await evaluate('document.querySelectorAll(".panel-card").length');
result.mobileOverflowX = await evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth + 2');
await shot('11-mobile.png');
await evaluate('document.querySelector(\'[data-card-id="fng"]\').click()');
await sleep(350);
result.mobileModalCentered = await evaluate('(function(){var h=document.getElementById("detail-panel"),r=h.getBoundingClientRect(),vw=document.documentElement.clientWidth,vh=window.innerHeight;return h.classList.contains("is-open") && Math.abs((r.left+r.right)/2-vw/2)<=2 && Math.abs((r.top+r.bottom)/2-vh/2)<=2;})()');
result.mobileBackdrop = await evaluate('document.getElementById("detail-backdrop").classList.contains("is-open")');
await shot('12-mobile-detail.png');
await evaluate('document.getElementById("detail-backdrop").click()');
await sleep(250);
result.mobileModalClosed = await evaluate('getComputedStyle(document.getElementById("detail-panel")).display === "none" && !document.body.classList.contains("detail-modal-open")');

// 回到桌面，检查移动端关闭后无残留
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 980, deviceScaleFactor: 1, mobile: false });
await sleep(200);
result.scrollUnlocked = await evaluate('!document.body.classList.contains("detail-modal-open")');

result.exceptions = exceptions;
result.consoleErrors = consoleErrors;
console.log(JSON.stringify(result, null, 2));
ws.close();
