/* WhatsApp message text for a member's day (also a whole-family version). Pure functions, no page access. */
(function (root) {
  const EN = { days: ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"], months: ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"],
    sess: { morning: "🌅 Morning", afternoon: "☀️ Afternoon", evening: "🌙 Evening" },
    hi: n => `Hi ${n}! 👋`, head: (d, rel) => `Your tasks for ${rel || d}:`, optional: "optional", none: "No tasks scheduled 🎉",
    legend: "⭐ must do · • optional · ✅ done · ❌ not done", foot: "Please reply YES when each one is done ✅",
    fam: d => `👨‍👩‍👧 Family plan for ${d}`, today: "today", tomorrow: "tomorrow" };
  const HI = { days: ["रविवार","सोमवार","मंगलवार","बुधवार","गुरुवार","शुक्रवार","शनिवार"],
    months: ["जनवरी","फ़रवरी","मार्च","अप्रैल","मई","जून","जुलाई","अगस्त","सितंबर","अक्टूबर","नवंबर","दिसंबर"],
    sess: { morning: "🌅 सुबह", afternoon: "☀️ दोपहर", evening: "🌙 शाम" },
    hi: n => `नमस्ते ${n}! 🙏`, head: (d, rel) => `${rel ? rel + " (" + d + ")" : d} के आपके काम:`, optional: "वैकल्पिक", none: "आज कोई काम नहीं 🎉",
    legend: "⭐ ज़रूरी · • वैकल्पिक · ✅ हो गया · ❌ नहीं हुआ", foot: "हर काम पूरा होने पर बताएँ ✅",
    fam: d => `👨‍👩‍👧 परिवार की योजना – ${d}`, today: "आज", tomorrow: "कल" };

  const parse = s => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  function dateLabel(dayStr, lang) {
    const L = lang === "hi" ? HI : EN, d = parse(dayStr);
    return lang === "hi" ? `${L.days[d.getDay()]} ${d.getDate()} ${L.months[d.getMonth()]}` : `${L.days[d.getDay()]} ${d.getDate()} ${L.months[d.getMonth()]} ${d.getFullYear()}`;
  }
  function relWord(dayStr, todayStr, lang) {
    const L = lang === "hi" ? HI : EN, t = parse(todayStr), d = parse(dayStr);
    const diff = Math.round((d - t) / 86400000);
    return diff === 0 ? L.today : diff === 1 ? L.tomorrow : "";
  }
  const mark = x => x.status === "yes" ? "✅" : x.status === "no" ? "❌" : x.must_do ? "⭐" : "•";
  function lines(sessions, L) {
    const out = [];
    for (const s of ["morning", "afternoon", "evening"]) {
      const list = (sessions && sessions[s]) || [];
      if (!list.length) continue;
      out.push(L.sess[s]);
      for (const x of list) out.push(`${mark(x)} ${x.time ? x.time + " " : ""}${x.title}${x.must_do ? "" : ` (${L.optional})`}`);
      out.push("");
    }
    return out;
  }
  function personMessage(member, dayData, lang, todayStr) {
    const L = lang === "hi" ? HI : EN, ls = lines(dayData.sessions, L);
    const rel = relWord(dayData.day, todayStr || dayData.day, lang);
    const head = [L.hi(member.name), L.head(dateLabel(dayData.day, lang), rel), ""];
    if (!ls.length) return head.concat([L.none]).join("\n").trim();
    return head.concat(ls, [L.legend, L.foot]).join("\n").trim();
  }
  function familyMessage(entries, day, lang) {      // entries: [{member, sessions}]
    const L = lang === "hi" ? HI : EN, out = [L.fam(dateLabel(day, lang)), ""];
    for (const e of entries) {
      out.push(`👤 ${e.member.name}`);
      const ls = lines(e.sessions, L);
      out.push(...(ls.length ? ls : [L.none, ""]));
    }
    out.push(L.legend);
    return out.join("\n").trim();
  }
  function waLink(phone, text) {
    const digits = String(phone || "").replace(/\D/g, "");
    return `https://wa.me/${digits}?text=${encodeURIComponent(text)}`;
  }
  const api = { personMessage, familyMessage, waLink, dateLabel, relWord, iso };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.WaMsg = api;
})(typeof window !== "undefined" ? window : globalThis);
