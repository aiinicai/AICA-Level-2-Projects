// node tests/voice_run.js  -> runs tests/voice_cases.json against app/static/voice.js
const fs = require("fs"), path = require("path");
const VP = require(path.join(__dirname, "../app/static/voice.js"));
const cases = JSON.parse(fs.readFileSync(path.join(__dirname, "voice_cases.json"), "utf8"));
const members = [{id:1,name:"Dad",role:"Father"},{id:2,name:"Mom",role:"Mother"},{id:3,name:"Rahul",role:"Son"},{id:4,name:"Priya",role:"Daughter"}];
const today = new Date(2026, 10, 20); // Fri 20 Nov 2026
let bad = 0;
for (const c of cases) {
  const r = VP.parse(c.say, members, c.cur ?? null, today);
  const diffs = Object.entries(c.e).filter(([k, v]) => r[k] !== v).map(([k, v]) => `${k}: want ${JSON.stringify(v)} got ${JSON.stringify(r[k])}`);
  if (diffs.length) { bad++; console.log("FAIL", JSON.stringify(c.say), "\n   ", diffs.join("\n    "), "\n    full:", JSON.stringify(r)); }
}
console.log(`${cases.length - bad}/${cases.length} passed`);
process.exit(bad ? 1 : 0);
