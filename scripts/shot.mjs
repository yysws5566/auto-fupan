#!/usr/bin/env node
/**
 * 报告 HTML -> 整页长图 PNG（零第三方依赖，纯本地，不上传任何数据）
 *
 * 用法：
 *   node scripts/shot.mjs --html reports/报告.html [--out out.png] [--width 1080] [--scale 1] [--port 18821]
 *
 * 为什么这样做：
 *   - HTML 发群里要下载才能开，长图可以直接看；
 *   - 不引 puppeteer/playwright（300MB+，还要 npm install），
 *     直接用本机 Chrome 的 CDP（Node 20+ 自带 WebSocket/fetch）；
 *   - 自己开 headless + 独立临时 profile + 独立端口，用完即关、profile 立即删除。
 *
 * 隐私：本脚本只在本地读写文件，不发起任何上传/联网请求。图片是否外发由你自己决定。
 * 输出：最后一行 JSON  {ok,png:[...],width,height,scale}；人看的日志走 stderr。
 * 退出码：0 成功 / 2 参数或 Chrome 缺失 / 3 截图失败
 */
import { spawn } from 'node:child_process';
import { mkdir, writeFile, rm, readFile, stat } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const DEVICE_PIXEL_CAP = 16000;   // Chrome 单张截图设备像素上限，超了要分段

function parseArgs(argv) {
  const o = { width: 1080, scale: 1, port: 18821, timeout: 60000 };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    const next = () => argv[++i];
    if (a === '--html' || a === '-i') o.html = next();
    else if (a === '--out' || a === '-o') o.out = next();
    else if (a === '--width' || a === '-w') o.width = Number(next());
    else if (a === '--scale') o.scale = Number(next());
    else if (a === '--port') o.port = Number(next());
    else if (a === '--timeout') o.timeout = Number(next());
    else if (a === '--help' || a === '-h') { console.error('用法: node scripts/shot.mjs --html <报告.html> [--out out.png] [--width 1080] [--scale 1] [--port 18821]'); process.exit(0); }
    else { console.error(`未知参数: ${a}`); process.exit(2); }
  }
  if (!o.html) { console.error('缺少 --html'); process.exit(2); }
  return o;
}

function findChrome() {
  const cands = [
    process.env.CHROME_PATH,
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    path.join(process.env.LOCALAPPDATA || '', 'Google', 'Chrome', 'Application', 'chrome.exe'),
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ].filter(Boolean);
  return cands.find((p) => existsSync(p));
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** 极简 CDP 客户端：Node 自带 WebSocket，不需要 ws 包 */
class CDP {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    this.waiters = new Map();
    ws.addEventListener('message', (ev) => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      if (msg.id && this.pending.has(msg.id)) {
        const { res, rej } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        msg.error ? rej(new Error(`${msg.error.message} (${JSON.stringify(msg.error)})`)) : res(msg.result);
      } else if (msg.method) {
        const list = this.waiters.get(msg.method);
        if (list && list.length) list.shift()(msg.params);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((res, rej) => {
      this.pending.set(id, { res, rej });
      this.ws.send(JSON.stringify({ id, method, params }));
      setTimeout(() => {
        if (this.pending.delete(id)) rej(new Error(`CDP 超时: ${method}`));
      }, 60000);
    });
  }
  once(method, timeout = 60000) {
    return new Promise((res, rej) => {
      const list = this.waiters.get(method) || [];
      list.push(res);
      this.waiters.set(method, list);
      setTimeout(() => {
        const l = this.waiters.get(method) || [];
        const i = l.indexOf(res);
        if (i >= 0) { l.splice(i, 1); rej(new Error(`等事件超时: ${method}`)); }
      }, timeout);
    });
  }
}

async function fetchJson(url, timeout = 3000) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeout);
  try {
    const r = await fetch(url, { signal: ctl.signal });
    return await r.json();
  } finally { clearTimeout(t); }
}

async function startChrome(chrome, port, profileDir) {
  const args = [
    '--headless=new', '--disable-gpu', '--hide-scrollbars', '--mute-audio',
    '--no-first-run', '--no-default-browser-check', '--disable-extensions',
    '--force-device-scale-factor=1',
    `--user-data-dir=${profileDir}`,
    `--remote-debugging-port=${port}`,
    'about:blank',
  ];
  const child = spawn(chrome, args, { stdio: 'ignore', windowsHide: true, detached: false });
  const deadline = Date.now() + 25000;
  while (Date.now() < deadline) {
    try {
      const v = await fetchJson(`http://127.0.0.1:${port}/json/version`, 1500);
      if (v && v.webSocketDebuggerUrl) {
        // ⚠️ /json/version 给的是「浏览器级」WS，上面没有 Page 域（会报 'Page.enable' wasn't found）。
        //    必须再拿「页面级」target 的 webSocketDebuggerUrl。
        const list = await fetchJson(`http://127.0.0.1:${port}/json/list`, 1500);
        const page = (list || []).find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
        if (page) return { child, wsUrl: page.webSocketDebuggerUrl };
      }
    } catch { /* 还没起来 */ }
    await sleep(300);
  }
  throw new Error('Chrome 调试口没起来（端口可能被占用，换 --port）');
}

function connect(wsUrl) {
  return new Promise((res, rej) => {
    const ws = new WebSocket(wsUrl);
    ws.addEventListener('open', () => res(new CDP(ws)));
    ws.addEventListener('error', () => rej(new Error('CDP WebSocket 连接失败')));
  });
}

async function shoot(cdp, fileUrl, opts) {
  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width: opts.width, height: 900, deviceScaleFactor: opts.scale, mobile: false,
  });
  const loaded = cdp.once('Page.loadEventFired', opts.timeout);
  await cdp.send('Page.navigate', { url: fileUrl });
  await loaded.catch(() => { /* file:// 有时不触发，下面用 readyState 兜底 */ });

  // 等字体、图片、图表（报告里的 SVG/Canvas 是同步渲染，图片和字体要等）
  await cdp.send('Runtime.evaluate', {
    expression: `(async () => {
      const t0 = Date.now();
      if (document.readyState !== 'complete') {
        await new Promise(r => window.addEventListener('load', r, { once: true }));
      }
      if (document.fonts && document.fonts.ready) await document.fonts.ready.catch(() => {});
      const imgs = [...document.images];
      await Promise.all(imgs.map(i => i.complete ? null : new Promise(r => { i.onload = i.onerror = r; setTimeout(r, 4000); })));
      // 给图表/动画留一点时间，但不超过 6 秒
      const wait = Math.max(600, Math.min(6000, 2000));
      while (Date.now() - t0 < wait) await new Promise(r => setTimeout(r, 100));
      return { ready: document.readyState, imgs: imgs.length, h: document.documentElement.scrollHeight };
    })()`,
    awaitPromise: true, returnByValue: true,
  });

  const m = await cdp.send('Page.getLayoutMetrics');
  const size = m.cssContentSize || m.contentSize;
  const cssW = Math.ceil(size.width);
  const cssH = Math.ceil(size.height);
  const segH = Math.floor(DEVICE_PIXEL_CAP / opts.scale);
  const parts = Math.max(1, Math.ceil(cssH / segH));

  const shots = [];
  for (let i = 0; i < parts; i++) {
    const y = i * segH;
    const h = Math.min(segH, cssH - y);
    const r = await cdp.send('Page.captureScreenshot', {
      format: 'png',
      fromSurface: true,
      captureBeyondViewport: true,
      clip: { x: 0, y, width: cssW, height: h, scale: 1 },
    });
    shots.push(Buffer.from(r.data, 'base64'));
  }
  return { cssW, cssH, parts, shots };
}

(async () => {
  const opts = parseArgs(process.argv);
  const chrome = findChrome();
  if (!chrome) { console.error('找不到 Chrome，可用 CHROME_PATH 指定'); process.exit(2); }

  const htmlPath = path.resolve(opts.html);
  if (!existsSync(htmlPath)) { console.error(`报告不存在: ${htmlPath}`); process.exit(2); }
  const outBase = path.resolve(opts.out || htmlPath.replace(/\.html?$/i, '') + '.png');
  await mkdir(path.dirname(outBase), { recursive: true });

  const profileDir = path.join(tmpdir(), `chrome_shot_${Math.random().toString(36).slice(2, 10)}`);
  let child, cdp;
  let result;
  try {
    const started = await startChrome(chrome, opts.port, profileDir);
    child = started.child;
    cdp = await connect(started.wsUrl);
    const fileUrl = pathToFileURL(htmlPath).href;
    console.error(`[1/3] 截图中：${path.basename(htmlPath)}（宽 ${opts.width} / 倍率 ${opts.scale}）`);
    result = await shoot(cdp, fileUrl, opts);
  } catch (e) {
    console.error(`截图失败: ${e.message}`);
    try { cdp && cdp.ws.close(); } catch {}
    try { child && child.kill(); } catch {}
    await rm(profileDir, { recursive: true, force: true }).catch(() => {});
    console.log(JSON.stringify({ ok: false, stage: 'shot', error: e.message }));
    process.exit(3);
  }
  try { cdp.ws.close(); } catch {}
  try { child.kill(); } catch {}
  await sleep(300);
  await rm(profileDir, { recursive: true, force: true }).catch(() => {});

  const pngs = [];
  for (let i = 0; i < result.parts; i++) {
    const p = result.parts === 1 ? outBase : outBase.replace(/\.png$/i, `_p${i + 1}.png`);
    await writeFile(p, result.shots[i]);
    pngs.push(p);
  }
  const sz = (await stat(pngs[0])).size;
  console.error(`[2/3] 出图：${pngs.length} 张，${result.cssW}×${result.cssH} css，首张 ${(sz / 1024 / 1024).toFixed(2)}MB`);

  console.log(JSON.stringify({ ok: true, png: pngs, width: result.cssW, height: result.cssH, scale: opts.scale }));
})();
