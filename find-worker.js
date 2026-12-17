function glob(value) {
    let source = '';
    let escaped = false;
    for (const char of value) {
        if (!escaped && char === '\\') {
            escaped = true;
            continue;
        }
        if (!escaped && char === '*') source += '.*';
        else if (!escaped && char === '?') source += '.';
        else source += char.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        escaped = false;
    }
    return escaped ? source + '\\\\' : source;
}

async function body(flow, side) {
    const message = flow[side];
    if ('body' in message) return message.body || '';
    if (!message.contentLength) return '';
    const response = await fetch('/flows/' + encodeURIComponent(flow.id) + '/' + side + '/content.data',
        {cache: 'no-store'});
    if (!response.ok) throw Error('HTTP ' + response.status);
    const type = message.headers.find(([key]) => key.toLowerCase() === 'content-type')?.[1];
    const charset = type?.match(/charset\s*=\s*["']?([\w.-]+)/i)?.[1];
    const bytes = await response.arrayBuffer();
    let decoder;
    try {
        decoder = new TextDecoder(charset);
    } catch {
        decoder = new TextDecoder();
    }
    return decoder.decode(bytes);
}

self.onmessage = async ({data}) => {
    const {flows, query, regex, sensitive, words, path, fields} = data;
    let pattern, scope;
    try {
        let source = regex ? query : glob(query);
        if (words) source = '(?<![\\p{L}\\p{N}_])(?:' + source + ')(?![\\p{L}\\p{N}_])';
        pattern = new RegExp(source, 'gu' + (sensitive ? '' : 'i') + (regex ? '' : 's'));
        if (path) scope = new RegExp('^' + glob(path) + '$', 'u');
    } catch (error) {
        postMessage({error: error.message});
        return;
    }

    let skipped = 0;
    const results = [];
    const limit = 1000;
    for (let index = 0; index < flows.length && results.length < limit; index++) {
        const flow = flows[index];
        if (scope && !scope.test(flow.request.path.split('?')[0])) continue;
        for (const field of fields) {
            if (results.length >= limit) break;
            const [side, part] = field.split('.');
            if (!flow[side]) continue;
            let value;
            if (part === 'url') value = flow.url;
            if (part === 'headers') value = flow[side].headers.map(pair => pair.join(': ')).join('\n');
            if (part === 'body') {
                try {
                    value = await body(flow, side);
                } catch {
                    skipped++;
                    continue;
                }
            }
            if (!value) continue;
            for (const match of value.matchAll(pattern)) {
                if (!match[0]) continue;
                const start = match.index;
                const end = start + match[0].length;
                results.push({
                    index, field,
                    before: value.slice(Math.max(0, start - 48), start),
                    hit: match[0].slice(0, 140) + (match[0].length > 140 ? '…' : ''),
                    after: value.slice(end, end + 64),
                });
                if (results.length >= limit) break;
            }
        }
        if (index % 20 === 0) postMessage({progress: index + 1});
    }
    postMessage({results, skipped, capped: results.length === limit});
};
