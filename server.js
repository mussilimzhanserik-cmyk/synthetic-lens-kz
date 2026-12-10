const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { DatabaseSync } = require('node:sqlite');

const PORT = Number(process.env.PORT || 3000);
const PUBLIC = path.join(__dirname, 'public');
const DB_DIR = path.join(__dirname, 'data');
fs.mkdirSync(DB_DIR, { recursive: true });
const postgresUrl = process.env.DATABASE_URL;
let sqlite;
let pool;
if (postgresUrl) {
  const { Pool } = require('pg');
  pool = new Pool({ connectionString: postgresUrl, ssl: { rejectUnauthorized: false } });
} else {
  sqlite = new DatabaseSync(path.join(DB_DIR, 'detector.sqlite'));
}
const schema = `
  CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY ${postgresUrl ? 'GENERATED ALWAYS AS IDENTITY' : 'AUTOINCREMENT'},
    filename TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK(verdict IN ('ai', 'real', 'uncertain')),
    ai_probability INTEGER NOT NULL CHECK(ai_probability BETWEEN 0 AND 100),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    file_size INTEGER NOT NULL,
    signals TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT 'heuristic',
    created_at TEXT NOT NULL DEFAULT ${postgresUrl ? "to_char(now(), 'YYYY-MM-DD HH24:MI:SS')" : "(datetime('now', 'localtime'))"}
  );
  CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY ${postgresUrl ? 'GENERATED ALWAYS AS IDENTITY' : 'AUTOINCREMENT'},
    action TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '{}',
    ip_address TEXT,
    user_agent TEXT,
    created_at TEXT NOT NULL DEFAULT ${postgresUrl ? "to_char(now(), 'YYYY-MM-DD HH24:MI:SS')" : "(datetime('now', 'localtime'))"}
  );
`;
const ready = (async () => {
  if (postgresUrl) {
    await pool.query(schema);
    await pool.query("ALTER TABLE analyses ADD COLUMN IF NOT EXISTS method TEXT NOT NULL DEFAULT 'heuristic'");
  } else {
    sqlite.exec(schema);
    const columns = sqlite.prepare('PRAGMA table_info(analyses)').all();
    if (!columns.some(column => column.name === 'method')) sqlite.exec("ALTER TABLE analyses ADD COLUMN method TEXT NOT NULL DEFAULT 'heuristic'");
  }
})();
const all = async (sql, params=[]) => postgresUrl ? (await pool.query(sql,params)).rows : sqlite.prepare(sql).all(...params);
const one = async (sql, params=[]) => postgresUrl ? (await pool.query(sql,params)).rows[0] : sqlite.prepare(sql).get(...params);
const run = async (sql, params=[]) => postgresUrl ? (await pool.query(sql,params)).rows[0] : sqlite.prepare(sql).run(...params);
const marks = n => postgresUrl ? Array.from({length:n},(_,i)=>'$'+(i+1)).join(',') : Array(n).fill('?').join(',');
const logAction = async (req, action, details={}) => run(`INSERT INTO activity_logs(action,details,ip_address,user_agent) VALUES(${marks(4)})${postgresUrl?' RETURNING id':''}`,[action,JSON.stringify(details),req.headers['x-forwarded-for']||req.socket.remoteAddress||'',req.headers['user-agent']||'']);

const types = { '.html':'text/html; charset=utf-8', '.css':'text/css; charset=utf-8', '.js':'text/javascript; charset=utf-8', '.svg':'image/svg+xml', '.png':'image/png', '.jpg':'image/jpeg', '.jpeg':'image/jpeg' };
const json = (res, status, value) => { res.writeHead(status, {'Content-Type':'application/json; charset=utf-8'}); res.end(JSON.stringify(value)); };

function body(req) {
  return new Promise((resolve, reject) => {
    let raw = '';
    req.on('data', c => { raw += c; if (raw.length > 1_000_000) reject(new Error('too_large')); });
    req.on('end', () => { try { resolve(JSON.parse(raw || '{}')); } catch { reject(new Error('bad_json')); } });
    req.on('error', reject);
  });
}

const server = http.createServer(async (req, res) => {
  await ready;
  const url = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  if (url.pathname === '/api/analyses' && req.method === 'GET') {
    const rows = (await all('SELECT * FROM analyses ORDER BY id DESC LIMIT 20')).map(r => ({...r, signals: JSON.parse(r.signals)}));
    return json(res, 200, rows);
  }
  if (url.pathname === '/api/stats' && req.method === 'GET') {
    const s = await one(postgresUrl ? `SELECT COUNT(*) total, COUNT(*) FILTER(WHERE verdict='ai') ai, COUNT(*) FILTER(WHERE verdict='real') real, COUNT(*) FILTER(WHERE verdict='uncertain') uncertain FROM analyses` : `SELECT COUNT(*) total, SUM(verdict='ai') ai, SUM(verdict='real') real, SUM(verdict='uncertain') uncertain FROM analyses`);
    return json(res, 200, { total:Number(s.total||0), ai:Number(s.ai||0), real:Number(s.real||0), uncertain:Number(s.uncertain||0) });
  }
  if (url.pathname === '/api/analyses' && req.method === 'POST') {
    try {
      const x = await body(req);
      const validVerdict = ['ai','real','uncertain'].includes(x.verdict);
      if (!x.filename || !validVerdict || !Number.isInteger(x.aiProbability) || x.aiProbability < 0 || x.aiProbability > 100) return json(res, 400, {error:'Қате дерек жіберілді'});
      const method=['neural','heuristic'].includes(x.method)?x.method:'heuristic';
      const values=[String(x.filename).slice(0,200),x.verdict,x.aiProbability,Math.max(0,Math.min(100,Number(x.confidence)||0)),Number(x.width)||0,Number(x.height)||0,Number(x.fileSize)||0,JSON.stringify(Array.isArray(x.signals)?x.signals:[]),method];
      const result=await run(`INSERT INTO analyses(filename,verdict,ai_probability,confidence,width,height,file_size,signals,method) VALUES(${marks(9)})${postgresUrl?' RETURNING id':''}`,values);
      const id=Number(postgresUrl?result.id:result.lastInsertRowid);await logAction(req,'image_analyzed',{analysis_id:id,filename:values[0],verdict:x.verdict,ai_probability:x.aiProbability});
      return json(res, 201, {id});
    } catch { return json(res, 400, {error:'Сұраныс өңделмеді'}); }
  }
  if (url.pathname === '/api/system' && req.method === 'GET') {
    const hostname=postgresUrl?new URL(postgresUrl).hostname:'local-file';
    return json(res,200,{database:postgresUrl?'Neon PostgreSQL':'SQLite',host:hostname,region:process.env.DATABASE_REGION||'Render/Neon панелінен көрсетіледі',storage:postgresUrl?'Бұлттағы ортақ деректер қоры':path.join(DB_DIR,'detector.sqlite')});
  }
  if (url.pathname === '/api/visit' && req.method === 'POST') { await logAction(req,'site_visited',{}); return json(res,201,{ok:true}); }
  if (url.pathname.startsWith('/api/')) return json(res, 404, {error:'Табылмады'});
  const requested = url.pathname === '/' ? 'index.html' : decodeURIComponent(url.pathname.slice(1));
  const file = path.resolve(PUBLIC, requested);
  if (!file.startsWith(PUBLIC) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); return res.end('404'); }
  res.writeHead(200, {'Content-Type': types[path.extname(file).toLowerCase()] || 'application/octet-stream'});
  fs.createReadStream(file).pipe(res);
});

server.listen(PORT, '0.0.0.0', () => console.log(`Synthetic Lens іске қосылды: http://0.0.0.0:${PORT}`));

