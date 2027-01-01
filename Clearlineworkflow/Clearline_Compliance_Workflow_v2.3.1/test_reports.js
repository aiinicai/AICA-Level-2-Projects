// Zero-dependency tests of the actual report logic, using fictional workspace data.
"use strict";
const vm = require("node:vm");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const source = fs.readFileSync(__dirname + "/app.js", "utf8");
const declarations = source.slice(0, source.indexOf('document.querySelectorAll("[data-view]").forEach((button) => button.addEventListener'));
const ctx = vm.createContext({ console, document: { getElementById: () => null } });
vm.runInContext(declarations + `
workspace = {
  today: "2026-12-22",
  clients: [{id:1,name:"Client A",type:"SEZ",location:"Chennai"},{id:2,name:"Client B",type:"FTWZ",location:"Chennai"}],
  people: [{id:1,name:"Staff A"},{id:2,name:"Staff B"}],
  actions: [
    {id:1,task_id:"ACT-001",title:"Pending A",category:"MPR",program:"SEZ",client:1,owner:1,due:"2026-12-21",priority:"High",status:"In Progress",history:[]},
    {id:2,task_id:"ACT-002",title:"Pending B",category:"QPR",program:"FTWZ",client:2,owner:2,due:"2026-12-23",priority:"Low",status:"In Progress",history:[]},
    {id:3,task_id:"ACT-003",title:"Closed C",category:"APR",program:"SEZ",client:1,owner:1,due:"2026-12-20",priority:"High",status:"Closed",history:[]},
    {id:4,task_id:"ACT-004",title:"Pending D",category:"APR",program:"SEZ",client:1,owner:2,due:"2026-12-23",priority:"High",status:"In Progress",history:[]}
  ]
};`, ctx);
function run(expr) { return JSON.parse(JSON.stringify(vm.runInContext(expr,ctx))); }
for (const [group, names] of Object.entries({
  client:["Client A","Client B"],staff:["Staff A","Staff B"],priority:["High","Low"],status:["In Progress"]
})) {
  const groups = run(`appliedReportFilters={group:"${group}",query:""}; report=reportRows(appliedReportFilters); groupedReport()`);
  assert.deepEqual(groups.map(x=>x[0]), names);
  assert.equal(groups.flatMap(x=>x[1]).length,3);
  assert.equal(groups.flatMap(x=>x[1]).some(x=>x.values.includes("Closed")), false);
}
assert.equal(run('reportRows({group:"client",query:"",deadline:"overdue"})').length,1);
assert.equal(run('reportRows({group:"staff",query:"",owner:"1"})').length,1);
assert.equal(run('reportRows({group:"priority",query:"ACT-004"})')[0].actionId,4);
assert.equal(run('csvCell("=1+1")'),'"\'=1+1"');
assert.equal(run("csvCell(" + JSON.stringify('"quoted"') + ")"), '"""quoted"""');
console.log("PASS: all four open-item groupings, closed exclusion, overdue/owner/search filters, CSV escaping");

const timeline=run('timelineMarkup([{operation:"update",actor:"staff@example.test",actor_name:"Staff <A>",created_at:"2026-12-22T11:22:33+00:00",changes:[{field:"Status",from:"In Progress",to:"Closed"}]}])');
assert.ok(timeline.includes("Staff &lt;A&gt;") && timeline.includes("In Progress") && timeline.includes("Closed"));
assert.ok(timeline.includes('datetime="2026-12-22T11:22:33+00:00"'));
console.log("PASS: escaped task timeline with before/after status and timestamp");

for (const [role, person, expected] of [
  ["employee",1,[true,false,false,false]],
  ["manager",2,[true,true,true,true]],
  ["administrator",1,[true,true,true,true]]
]) {
  assert.deepEqual(run(`workspace.user={role:"${role}",person:${person}}; workspace.actions.map(canEditTask)`),expected);
}
assert.equal(run('roleLabel("manager")'),"Power user");
assert.equal(run('roleLabel("administrator")'),"Administrator");
assert.equal(run('roleLabel("employee")'),"User");
assert.ok(run('workspace.user={role:"employee",person:1}; workspace.statuses=["In Progress","Closed"]; boardMarkup(workspace.actions)').includes("Closed C"));
console.log("PASS: all-role task permissions and staff closed-task visibility on the board");

assert.equal(run('reportTypes.find(([id])=>id==="staff")[1]'),"User-wise");
assert.deepEqual(JSON.parse(run('auditDetails(JSON.stringify({role:"manager",name:"Example"}))')),{role:"Power user",name:"Example"});
console.log("PASS: updated role names, report label and audit display");
