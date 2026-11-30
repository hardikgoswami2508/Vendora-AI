// Checks the CSV cell helper used by every CSV export in client/index.html (run by policy_test.py with node).
const fs = require('fs');
const path = require('path');
const html = fs.readFileSync(path.join(__dirname, '..', 'client', 'index.html'), 'utf8');
const start = html.indexOf('// CSV cells.');
const end = html.indexOf('function scoreRing(');
if (start < 0 || end < 0) { console.log('helper not found'); process.exit(1); }
const { csvCell, csvJoin } = new Function(html.slice(start, end) + '; return { csvCell, csvJoin };')();
const cases = [
  ['plain', 'plain'], ['a,b', '"a,b"'], ['say "hi"', '"say ""hi"""'], ['line\nbreak', '"line\nbreak"'],
  ['=1+1', "'=1+1"], ['+1+1', "'+1+1"], ['-2+3', "'-2+3"], ['@SUM(A1)', "'@SUM(A1)"], ['\tcmd', "'\tcmd"],
  [-5, '-5'], [12.5, '12.5'], [null, ''], [undefined, ''], [true, 'true'],
];
let bad = 0;
for (const [input, expected] of cases) {
  const got = csvCell(input);
  if (got !== expected) { bad++; console.log('MISMATCH', JSON.stringify(input), 'got', JSON.stringify(got), 'want', JSON.stringify(expected)); }
}
if (csvJoin([['h'], ['=x']]) !== "h\n'=x") { bad++; console.log('MISMATCH csvJoin'); }
console.log('cases', cases.length + 1, 'mismatches', bad);
process.exit(bad ? 1 : 0);
