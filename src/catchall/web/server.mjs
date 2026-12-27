import http from 'node:http';
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { once } from 'node:events';
import { mkdir, readFile, rename, unlink, writeFile } from 'node:fs/promises';
import { homedir } from 'node:os';
import path from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const directory = path.dirname(fileURLToPath(import.meta.url));
const { values: args } = parseArgs({options: {
    cli: {type: 'boolean'},
    allow: {type: 'string', multiple: true},
    'traffic-host': {type: 'string', multiple: true},
    'no-browser': {type: 'boolean'},
    'state-dir': {type: 'string'},
    endpoint: {type: 'string'},
}});
const stateDir = args['state-dir'] ? path.resolve(args['state-dir']) :
    path.join(homedir(), 'Library/Application Support/MacPacketLab');
const entryFile = path.join(stateDir, '关键词配置.html');
const address = '127.0.0.1:18767';
const origin = 'http://' + address;
const prefix = '/' + randomBytes(24).toString('hex') + '/';
const pageUrl = origin + prefix;
const html = await readFile(path.join(directory, 'templates/keywords.html'));
let engine;
let queue = Promise.resolve();
let replies;
let wroteEntry = false;

async function nextReply() {
    const { value, done } = await replies.next();
    if (done) throw Error('抓包引擎已停止。');
    return JSON.parse(value);
}

function engineCommand(command) {
    const request = queue.then(async () => {
        engine.stdin.write(JSON.stringify(command) + '\n');
        return nextReply();
    });
    queue = request.catch(() => {});
    return request;
}

const server = http.createServer(async (req, res) => {
    const send = (code, data, type = 'application/json') => {
        res.writeHead(code, {'Content-Type': type + '; charset=utf-8', 'Cache-Control': 'no-store',
            'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff',
            'X-Frame-Options': 'DENY'});
        res.end(type === 'application/json' ? JSON.stringify(data) : data);
    };
    if (req.headers.host !== address || !req.url.startsWith(prefix)) {
        return send(404, {error: '请从 Mac 的 iPhone 配对页进入。'});
    }
    const resource = req.url.slice(prefix.length);
    if (req.method === 'GET' && resource === '') return send(200, html, 'text/html');
    if (resource !== 'config' && resource !== 'breakpoints') return send(404, {error: '地址无效。'});
    try {
        if (req.method === 'GET') return send(200, await engineCommand({action:resource === 'config' ? 'config' : 'get'}));
        if (req.method !== 'POST') return send(405, {error: '请求方法无效。'});
        if (req.headers.origin !== origin || req.headers['content-type'] !== 'application/json') {
            return send(403, {error: '请在本机配置页提交设置。'});
        }
        let size = 0;
        const chunks = [];
        for await (const chunk of req) {
            size += chunk.length;
            if (size > (resource === 'config' ? 2048 : 48 * 1024)) return send(413, {error: '提交的配置过长。'});
            chunks.push(chunk);
        }
        const data = JSON.parse(Buffer.concat(chunks).toString('utf8'));
        if (resource === 'config' && typeof data?.keyword !== 'string') return send(400, {error: '请输入关键词。'});
        const result = await engineCommand(resource === 'config' ? data.keyword.trim() :
            {action:'set', rules:data?.rules, version:data?.version, enabled:data?.enabled});
        send(result.error ? 400 : 200, result);
    } catch (err) {
        send(err instanceof SyntaxError ? 400 : 503, {error:
            err instanceof SyntaxError ? '无效的 JSON。' : '抓包引擎连接已关闭，请重新启动。'});
    }
});

try {
    server.listen(18767, '127.0.0.1');
    await once(server, 'listening');
    const engineArgs = ['--all', '--no-browser', '--keyword-control', '--state-dir', stateDir];
    if (args.endpoint) engineArgs.push('--endpoint', args.endpoint);
    for (const permission of args.allow ?? []) engineArgs.push('--allow=' + permission);
    for (const host of args['traffic-host'] ?? []) engineArgs.push('--traffic-host=' + host);
    engine = spawn(path.join(directory, '../../../scripts/run-engine.sh'), engineArgs,
        {stdio: ['pipe', 'pipe', 'inherit']});
    engine.stdin.on('error', () => {}); // EOF on stdout reports engine exit to pending requests.
    const exited = once(engine, 'exit');
    const lines = createInterface({input: engine.stdout});
    replies = lines[Symbol.asyncIterator]();
    const stop = () => engine.stdin.end();
    for (const sig of ['SIGTERM', 'SIGINT', 'SIGHUP']) process.once(sig, stop);
    const current = await nextReply();
    if (current.error) throw Error(current.error);
    await mkdir(stateDir, {recursive: true, mode: 0o700});
    const launchPage = '<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">' +
        '<meta http-equiv="refresh" content="0;url=' + pageUrl + '"><a href="' + pageUrl + '">打开 iPhone 配对页</a>';
    await writeFile(entryFile + '.tmp', launchPage, {mode: 0o600});
    await rename(entryFile + '.tmp', entryFile);
    wroteEntry = true;
    if (args.cli) console.log(JSON.stringify({ok:true, data:{running:true, permissions:args.allow ?? []}}));
    else console.log('完整抓包台已启动。请用 iPhone 的 WireGuard 扫码配对。按 Control-C 停止。\n' + entryFile);
    if (!args['no-browser']) spawn('/usr/bin/open', [entryFile], {stdio: 'ignore'});
    const [code, signal] = await exited;
    if (code) throw Error('抓包引擎退出，状态码 ' + code);
    if (signal) throw Error('抓包引擎已终止：' + signal);
} catch (err) {
    if (args.cli) console.log(JSON.stringify({ok:false, error:{code:'START_FAILED', message:'抓包台启动或运行失败，请检查端口和配置。'}}));
    else console.error(err.code === 'EADDRINUSE' ? '本机 18767 端口已被使用。若抓包台已启动，请使用已有配对页或先停止原实例。' : err.message);
    process.exitCode = 1;
} finally {
    engine?.stdin.end();
    server.close();
    server.closeAllConnections();
    if (wroteEntry) await unlink(entryFile).catch(err => { if (err.code !== 'ENOENT') throw err; });
}
