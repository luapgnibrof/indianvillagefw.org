// Same standard Node crypto implementation on the device and GitHub Actions.
// The local source key never leaves the device, even inside the encrypted draft.
'use strict';
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');

const scope = 'ivca-board-inbox-v1';
const sample = {
  date: '2026-01-02', slug: 'queue-check', category: 'Board Updates',
  title: 'Queue check', summary: 'Synthetic review.', body: 'Never send or publish this example.'
};

function requireValid(ok) {
  if (!ok) throw new Error('Invalid inbox data');
}

function validate(draft) {
  requireValid(draft && Object.keys(draft).sort().join(',') === 'body,category,date,slug,summary,title');
  for (const value of Object.values(draft)) {
    requireValid(typeof value === 'string' && value.trim() &&
      !/[\x00-\x09\x0b-\x1f\x7f<>{}]|^---|facebook\.com|fb\.com|fb\.me|fb\.watch|!\[|(?:javascript|data):/im.test(value));
  }
  requireValid(['Board Updates', 'Newsletter'].includes(draft.category));
  requireValid(/^\d{4}-\d\d-\d\d$/.test(draft.date) && new Date(draft.date).toISOString().slice(0,10) === draft.date);
  requireValid(/^[a-z0-9]+(-[a-z0-9]+)*$/.test(draft.slug) && draft.slug.length <= 84);
  requireValid(!/[\n\u2028\u2029]/.test(draft.title + draft.summary) &&
    draft.title.length <= 140 && draft.summary.length <= 800 && draft.body.length <= 8000);
  for (const m of draft.body.matchAll(/\]\(([^)]*)\)/g)) {
    requireValid(/^(https:\/\/[a-z0-9.-]+\/|\/(?!\/)|mailto:board@indianvillagefw\.org$)/i.test(m[1]));
  }
  requireValid(!/^\s*\[.*\]:/m.test(draft.body));
  return Object.fromEntries(Object.keys(draft).sort().map(k => [k, draft[k]]));
}

function main(mode, input) {
  const cloud = mode === 'open';
  const secret = (cloud ? process.env.IVCA_FACEBOOK_QUEUE_KEY :
    fs.readFileSync(path.join(os.homedir(), '.local/share/ivca-review/IVCA_FACEBOOK_QUEUE_KEY.txt'), 'utf8')).trim();
  requireValid(/^[0-9a-f]{64}$/.test(secret));
  const derive = label => crypto.hkdfSync('sha256', Buffer.from(secret,'hex'), scope, label, 32);
  let id = input.id;
  if (!cloud) {
    if (mode === 'probe') id = 'check';
    else {
      requireValid(typeof input.source === 'string' && /^fb[a-zA-Z0-9_-]{2,150}$/.test(input.source));
      id = crypto.createHmac('sha256',derive('identifier')).update(input.source).digest('hex');
    }
    if (mode === 'id') return {id};
  }
  requireValid(typeof id === 'string' && /^(check|[a-f0-9]{64})$/.test(id));
  const key = derive('draft/' + id);
  const aad = Buffer.from(scope + '/' + id);
  function open(packet) {
    requireValid(typeof packet === 'string' && packet.length <= 24000);
    const bytes = Buffer.from(packet, 'base64');
    requireValid(bytes.toString('base64') === packet && bytes.length >= 29);
    const cipher = crypto.createDecipheriv('aes-256-gcm',key,bytes.subarray(0,12));
    cipher.setAAD(aad);
    cipher.setAuthTag(bytes.subarray(12,28));
    const data = JSON.parse(Buffer.concat([cipher.update(bytes.subarray(28)),cipher.final()]).toString('utf8'));
    if (id === 'check') {
      requireValid(JSON.stringify(data) === JSON.stringify(validate(sample)));
      return {verified:true};
    }
    return data === null ? null : validate(data);
  }
  if (cloud) return open(input.packet);
  requireValid(['probe','seal','withdraw'].includes(mode));
  const data = mode === 'probe' ? validate(sample) : mode === 'withdraw' ? null : validate(input.draft);
  if (input.previous && JSON.stringify(open(input.previous)) === JSON.stringify(data)) return {id, unchanged:true};
  const raw = Buffer.from(JSON.stringify(data));
  requireValid(raw.length <= 16384);
  const nonce = crypto.randomBytes(12);
  const cipher = crypto.createCipheriv('aes-256-gcm', key, nonce);
  cipher.setAAD(aad);
  const encrypted = Buffer.concat([cipher.update(raw), cipher.final()]);
  return {id, packet:Buffer.concat([nonce,cipher.getAuthTag(),encrypted]).toString('base64')};
}

try {
  const value = main(process.argv[2], JSON.parse(fs.readFileSync(0, 'utf8')));
  process.stdout.write(JSON.stringify(value));
} catch {
  console.error('Board queue operation failed. Check key, envelope and draft format.');
  process.exitCode = 1;
}
