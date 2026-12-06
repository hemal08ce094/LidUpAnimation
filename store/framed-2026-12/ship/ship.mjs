#!/usr/bin/env node
// Lid Up 1.1.1 (Mac, ASC app 6814087818): framed screenshot release.
// Idempotent stages, run in order:
//   state    stop if any version or review submission is still open
//   version  create (or find) MAC_OS 1.1.1, keep release type, set What's New
//   build    wait for build 2026120601 to be VALID, encryption=false, attach
//   media    replace the APP_DESKTOP set in the five core locales with render/mac/<locale>/01..10.jpg
//   submit   create/reuse a MAC_OS reviewSubmission, add the version, submit
// Run: ~/.nvm/versions/node/v24.18.1/bin/node store/framed-2026-12/ship/ship.mjs <stage>
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { createPrivateKey, sign } from 'node:crypto';

const APP = '6814087818', VERSION = '1.1.1', BUILD = '2026120601';
const LOCALES = ['en-US', 'en-GB', 'en-AU', 'en-CA', 'es-MX'];
const DIR = path.dirname(fileURLToPath(import.meta.url));
const RENDER = path.join(DIR, '..', 'render', 'mac');
// One honest line: this release changes the store media, not the app.
const WHATS_NEW = {
  'en-US': 'New App Store screenshots.', 'en-GB': 'New App Store screenshots.',
  'en-AU': 'New App Store screenshots.', 'en-CA': 'New App Store screenshots.',
  'es-MX': 'Nuevas capturas de pantalla en la App Store.',
};

const KEY_ID = '8SH8MT4JYL', ISSUER = '911dc1d3-fd9f-459e-8b56-71c2b865f33e';
const pem = fs.readFileSync(`${process.env.HOME}/.appstore/AuthKey_${KEY_ID}.p8`, 'utf8');
const b64 = (o) => Buffer.from(JSON.stringify(o)).toString('base64url');
function jwt() {
  const now = Math.floor(Date.now() / 1000);
  const h = b64({ alg: 'ES256', kid: KEY_ID, typ: 'JWT' }), p = b64({ iss: ISSUER, iat: now, exp: now + 1100, aud: 'appstoreconnect-v1' });
  return `${h}.${p}.${sign('sha256', Buffer.from(`${h}.${p}`), { key: createPrivateKey(pem), dsaEncoding: 'ieee-p1363' }).toString('base64url')}`;
}
async function api(method, p, body) {
  const r = await fetch(p.startsWith('http') ? p : `https://api.appstoreconnect.apple.com${p}`,
    { method, headers: { Authorization: `Bearer ${jwt()}`, 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  const t = await r.text(); let j; try { j = t ? JSON.parse(t) : {}; } catch { j = { raw: t }; }
  if (!r.ok) { const e = new Error(`${method} ${p} -> ${r.status} ${t.slice(0, 500)}`); e.status = r.status; throw e; }
  return j;
}
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
async function retry(fn, n = 5) {
  for (let i = 0; ; i++) {
    try { return await fn(); } catch (e) {
      if (i >= n || !(e.status >= 500 || /ECONNRESET|fetch failed/.test(e.message))) throw e;
      await sleep(3000 * (i + 1));
    }
  }
}

async function versions() { return (await api('GET', `/v1/apps/${APP}/appStoreVersions?filter[platform]=MAC_OS&limit=20`)).data; }
async function findVersion() { return (await versions()).find(v => v.attributes.versionString === VERSION); }

async function state() {
  const open = (await versions()).filter(v => !['READY_FOR_SALE', 'REPLACED_WITH_NEW_VERSION', 'REMOVED_FROM_SALE', 'DEVELOPER_REMOVED_FROM_SALE'].includes(v.attributes.appStoreState));
  for (const v of open) console.log('open version', v.attributes.versionString, v.attributes.appStoreState, v.id);
  const subs = (await api('GET', `/v1/reviewSubmissions?filter[app]=${APP}&limit=50`)).data.filter(s => s.attributes.state !== 'COMPLETE');
  for (const s of subs) console.log('open submission', s.id, s.attributes.state);
  if (!open.length && !subs.length) console.log('state clean');
}

async function version() {
  let v = await findVersion();
  if (!v) {
    v = (await retry(() => api('POST', '/v1/appStoreVersions', { data: { type: 'appStoreVersions',
      attributes: { platform: 'MAC_OS', versionString: VERSION, releaseType: 'AFTER_APPROVAL' },
      relationships: { app: { data: { type: 'apps', id: APP } } } } }).catch(async e => { const f = await findVersion(); if (f) return { data: f }; throw e; }))).data;
    console.log('created version', v.id);
  } else console.log('version exists', v.id, v.attributes.appStoreState);
  const locs = (await api('GET', `/v1/appStoreVersions/${v.id}/appStoreVersionLocalizations?limit=50`)).data;
  const have = Object.fromEntries(locs.map(l => [l.attributes.locale, l.id]));
  const missing = LOCALES.filter(l => !have[l]);
  if (missing.length) { console.log('MISSING LOCALIZATIONS', missing.join(','), '- stop, do not invent metadata'); process.exit(3); }
  for (const loc of Object.keys(have)) {
    const text = WHATS_NEW[loc];
    if (!text) { console.log('no What\'s New text for', loc, '(left as is)'); continue; }
    await retry(() => api('PATCH', `/v1/appStoreVersionLocalizations/${have[loc]}`, { data: { type: 'appStoreVersionLocalizations', id: have[loc], attributes: { whatsNew: text } } }));
    console.log('whatsNew', loc);
  }
}

async function build() {
  const v = await findVersion();
  let b;
  for (let i = 0; i < 90; i++) {
    b = (await api('GET', `/v1/builds?filter[app]=${APP}&filter[version]=${BUILD}&limit=5`)).data[0];
    if (b && b.attributes.processingState === 'VALID') break;
    console.log('build', b ? b.attributes.processingState : 'not yet visible'); await sleep(60000);
  }
  if (!b || b.attributes.processingState !== 'VALID') throw new Error('build not VALID');
  if (b.attributes.usesNonExemptEncryption == null)
    await retry(() => api('PATCH', `/v1/builds/${b.id}`, { data: { type: 'builds', id: b.id, attributes: { usesNonExemptEncryption: false } } }));
  await retry(() => api('PATCH', `/v1/appStoreVersions/${v.id}/relationships/build`, { data: { type: 'builds', id: b.id } }));
  console.log('attached build', b.id, b.attributes.version);
}

async function uploadShot(setId, file) {
  const buf = fs.readFileSync(file);
  const res = await retry(() => api('POST', '/v1/appScreenshots', { data: { type: 'appScreenshots',
    attributes: { fileName: path.basename(file), fileSize: buf.length },
    relationships: { appScreenshotSet: { data: { type: 'appScreenshotSets', id: setId } } } } }));
  for (const op of res.data.attributes.uploadOperations) {
    const headers = Object.fromEntries(op.requestHeaders.map(h => [h.name, h.value]));
    await retry(async () => {
      const r = await fetch(op.url, { method: op.method, headers, body: buf.subarray(op.offset, op.offset + op.length) });
      if (!r.ok) { const e = new Error(`part ${r.status}`); e.status = r.status; throw e; }
    });
  }
  const md5 = crypto.createHash('md5').update(buf).digest('hex');
  await retry(() => api('PATCH', `/v1/appScreenshots/${res.data.id}`, { data: { type: 'appScreenshots', id: res.data.id, attributes: { uploaded: true, sourceFileChecksum: md5 } } }));
  for (let i = 0; i < 40; i++) {
    const s = (await api('GET', `/v1/appScreenshots/${res.data.id}`)).data.attributes.assetDeliveryState;
    if (s?.state === 'COMPLETE') return 'COMPLETE';
    if (s?.state === 'FAILED') return 'FAILED ' + JSON.stringify(s.errors);
    await sleep(3000);
  }
  return 'TIMEOUT';
}

async function media() {
  const v = await findVersion();
  const locs = (await api('GET', `/v1/appStoreVersions/${v.id}/appStoreVersionLocalizations?limit=50`)).data;
  for (const locale of LOCALES) {
    const loc = locs.find(l => l.attributes.locale === locale);
    if (!loc) throw new Error('no localization ' + locale);
    const sets = (await api('GET', `/v1/appStoreVersionLocalizations/${loc.id}/appScreenshotSets?limit=50`)).data;
    let set = sets.find(s => s.attributes.screenshotDisplayType === 'APP_DESKTOP');
    if (!set) {
      set = (await retry(() => api('POST', '/v1/appScreenshotSets', { data: { type: 'appScreenshotSets', attributes: { screenshotDisplayType: 'APP_DESKTOP' },
        relationships: { appStoreVersionLocalization: { data: { type: 'appStoreVersionLocalizations', id: loc.id } } } } }))).data;
      console.log(locale, 'created APP_DESKTOP set');
    }
    const old = (await api('GET', `/v1/appScreenshotSets/${set.id}/appScreenshots?limit=50`)).data;
    for (const s of old) await retry(() => api('DELETE', `/v1/appScreenshots/${s.id}`)).catch(e => { if (e.status !== 404) throw e; });
    if (old.length) console.log(locale, 'removed', old.length, 'old');
    const files = fs.readdirSync(path.join(RENDER, locale)).filter(f => /^\d\d\.jpg$/.test(f)).sort();
    for (const f of files) {
      let r = await uploadShot(set.id, path.join(RENDER, locale, f));
      if (r !== 'COMPLETE') { console.log(locale, f, r, '- retrying'); r = await uploadShot(set.id, path.join(RENDER, locale, f)); }
      console.log(locale, f, r);
    }
    const now = (await api('GET', `/v1/appScreenshotSets/${set.id}/appScreenshots?limit=50`)).data;
    const bad = now.filter(s => s.attributes.assetDeliveryState?.state !== 'COMPLETE');
    for (const s of bad) await retry(() => api('DELETE', `/v1/appScreenshots/${s.id}`));
    console.log(locale, 'set now', now.length - bad.length, 'COMPLETE');
  }
}

async function submit() {
  const v = await findVersion();
  const subs = (await api('GET', `/v1/reviewSubmissions?filter[app]=${APP}&filter[platform]=MAC_OS&limit=50`)).data;
  let sub = subs.find(s => s.attributes.state === 'READY_FOR_REVIEW');
  if (!sub) sub = (await retry(() => api('POST', '/v1/reviewSubmissions', { data: { type: 'reviewSubmissions', attributes: { platform: 'MAC_OS' },
    relationships: { app: { data: { type: 'apps', id: APP } } } } }))).data;
  const items = (await api('GET', `/v1/reviewSubmissions/${sub.id}/items?limit=50`)).data;
  if (!items.length) await retry(() => api('POST', '/v1/reviewSubmissionItems', { data: { type: 'reviewSubmissionItems',
    relationships: { reviewSubmission: { data: { type: 'reviewSubmissions', id: sub.id } }, appStoreVersion: { data: { type: 'appStoreVersions', id: v.id } } } } }));
  await retry(() => api('PATCH', `/v1/reviewSubmissions/${sub.id}`, { data: { type: 'reviewSubmissions', id: sub.id, attributes: { submitted: true } } }))
    .catch(async e => { const s = (await api('GET', `/v1/reviewSubmissions/${sub.id}`)).data; if (s.attributes.state === 'WAITING_FOR_REVIEW') return; throw e; });
  const s = (await api('GET', `/v1/reviewSubmissions/${sub.id}`)).data;
  console.log('submission', sub.id, s.attributes.state);
}

const stages = { state, version, build, media, submit };
const stage = process.argv[2];
if (!stages[stage]) { console.log('usage: ship.mjs ' + Object.keys(stages).join('|')); process.exit(2); }
await stages[stage]();
