// node tests/msg_run.js -> checks the WhatsApp text builder
const path = require("path"), assert = require("assert");
const W = require(path.join(__dirname, "../app/static/msg.js"));
const sessions = { morning: [{ time: "07:00", title: "Brush teeth", must_do: true, status: "yes" }, { time: "", title: "Read book", must_do: false, status: null }],
  afternoon: [], evening: [{ time: "19:30", title: "Homework", must_do: true, status: null }, { time: "21:00", title: "Skipped one", must_do: true, status: "no" }] };
const en = W.personMessage({ name: "Rahul" }, { day: "2026-11-20", sessions }, "en", "2026-11-20");
assert(en.startsWith("Hi Rahul! 👋\nYour tasks for today:"), en);
assert(en.includes("🌅 Morning\n✅ 07:00 Brush teeth\n• Read book (optional)"), en);
assert(!en.includes("Afternoon"), "empty sessions are left out");
assert(en.includes("🌙 Evening\n⭐ 19:30 Homework\n❌ 21:00 Skipped one"), en);
assert(en.endsWith("Please reply YES when each one is done ✅"), en);
const tom = W.personMessage({ name: "Rahul" }, { day: "2026-11-21", sessions }, "en", "2026-11-20");
assert(tom.includes("Your tasks for tomorrow:"), tom);
const later = W.personMessage({ name: "Rahul" }, { day: "2026-11-25", sessions }, "en", "2026-11-20");
assert(later.includes("Your tasks for Wed 25 Nov 2026:"), later);
const hi = W.personMessage({ name: "राहुल" }, { day: "2026-11-20", sessions }, "hi", "2026-11-20");
assert(hi.startsWith("नमस्ते राहुल! 🙏\nआज (शुक्रवार 20 नवंबर) के आपके काम:"), hi);
assert(hi.includes("🌅 सुबह") && hi.includes("(वैकल्पिक)") && hi.includes("🌙 शाम"), hi);
const none = W.personMessage({ name: "Priya" }, { day: "2026-11-20", sessions: { morning: [], afternoon: [], evening: [] } }, "en", "2026-11-20");
assert(none.endsWith("No tasks scheduled 🎉") && !none.includes("reply YES"), none);
const fam = W.familyMessage([{ member: { name: "Dad" }, sessions }, { member: { name: "Priya" }, sessions: {} }], "2026-11-20", "en");
assert(fam.startsWith("👨‍👩‍👧 Family plan for Fri 20 Nov 2026\n\n👤 Dad\n🌅 Morning") && fam.includes("👤 Priya\nNo tasks scheduled 🎉"), fam);
const link = W.waLink("919876543210", "Hi & bye\n#1");
assert.strictEqual(link, "https://wa.me/919876543210?text=Hi%20%26%20bye%0A%231");
assert.strictEqual(W.waLink("", "x"), "https://wa.me/?text=x");
assert.strictEqual(W.waLink("+91 98765-43210", "x"), "https://wa.me/919876543210?text=x");
console.log("msg tests passed");
