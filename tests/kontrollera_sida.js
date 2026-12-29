// Kontrollerar den färdiga sidan före publicering: node tests/kontrollera_sida.js docs/index.html
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync(process.argv[2], 'utf8');
const kod = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
if (!kod.length) throw new Error('sidan saknar kod');
kod.forEach(k => new vm.Script(k));                       // kastar vid syntaxfel
const start = html.indexOf('const D = ') + 10;
const D = JSON.parse(html.slice(start, html.indexOf('\n', start)).trim().replace(/;$/, ''));
if (!D || !D.jobb.length || !D.uppdaterad) throw new Error('sidan saknar annonser');
if (D.jobb.some(j => !j.id || !j.rubrik || !j.grupp || !j.hog)) throw new Error('annonser saknar fält');
console.log(`Sidan är hel: ${D.jobb.length} annonser`);
