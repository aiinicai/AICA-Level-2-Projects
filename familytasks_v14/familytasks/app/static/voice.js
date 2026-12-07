/* Voice sentence -> task fields.  Works for English, Hindi (Devanagari or typed in English letters),
   Marathi, Gujarati, Tamil, Telugu, Bengali, Kannada, Punjabi key words.  Pure function, no page access. */
(function (root) {
  const N = s => s.normalize("NFC");
  const LET = "\\p{L}\\p{M}\\p{N}";
  const re = (alts, flags = "giu") => new RegExp(`(?<![${LET}])(?:${N(alts)})(?![${LET}])`, flags);

  // ---- digits in other scripts -> 0-9 ----
  const ZEROS = [0x966, 0x9E6, 0xA66, 0xAE6, 0xBE6, 0xC66, 0xCE6];
  const dig = s => [...s].map(ch => { const c = ch.codePointAt(0); for (const z of ZEROS) if (c >= z && c < z + 10) return String(c - z); return ch; }).join("");

  // ---- number words (time only) ----
  const NUMW = { one:1, two:2, three:3, four:4, five:5, six:6, seven:7, eight:8, nine:9, ten:10, eleven:11, twelve:12,
    "एक":1, "दो":2, "तीन":3, "चार":4, "पांच":5, "पाँच":5, "पाच":5, "छह":6, "छः":6, "छ":6, "सात":7, "आठ":8, "नौ":9, "नऊ":9, "दस":10, "दहा":10,
    "ग्यारह":11, "अकरा":11, "बारह":12, "बारा":12, "दोन":2, "सहा":6,
    ek:1, do:2, teen:3, char:4, paanch:5, panch:5, chhe:6, chhah:6, saat:7, aath:8, nau:9, das:10, gyarah:11, barah:12 };
  const numAlt = Object.keys(NUMW).sort((a, b) => b.length - a.length).map(w => N(w)).join("|");
  const numOf = s => { s = N(s.toLowerCase()); return /^\d+$/.test(s) ? +s : NUMW[s]; };
  const BAJE = "बजे|baje|bajey|o'?clock|वाजता|વાગ્યે|વાગે|மணிக்கு|மணி|గంటలకు|గంటకు|টায়|টার|ಗಂಟೆಗೆ|ಗಂಟೆ|ਵਜੇ";

  // ---- key words ----
  const SESS = {
    morning: "morning|subah|subha|सुबह|सवेरे|सकाळी|सकाळ|સવાર|સવારે|காலை|ఉదయం|সকাল|ಬೆಳಗ್ಗೆ|ਸਵੇਰ|ਸਵੇਰੇ",
    afternoon: "afternoon|dopahar|दोपहर|दुपारी|दुपार|બપોર|બપોરે|மதியம்|మధ్యాహ్నం|দুপুর|ಮಧ್ಯಾಹ್ನ|ਦੁਪਹਿਰ",
    evening: "evening|night|shaam|sham|raat|शाम|रात|रात्री|संध्याकाळी|संध्याकाळ|संध्या|સાંજ|સાંજે|રાત|રાત્રે|மாலை|இரவு|సాయంత్రం|రాత్రి|সন্ধ্যা|বিকাল|রাত|ಸಂಜೆ|ರಾತ್ರಿ|ਸ਼ਾਮ|ਰਾਤ",
  };
  const FREQ = [
    ["alternate", "alternate days?|alternate|every other day|har dusre din|हर दूसरे दिन|एक दिन छोड़कर|एक दिन छोड़ के|दर दोन दिवसांनी|एकांतर|એકાંતરે"],
    ["every15", "fortnightly|every fortnight|पखवाड़ा|पंद्रह दिन|पन्द्रह दिन|पंधरा दिवस|pandrah din"],
    ["quarterly", "quarterly|every three months|three months|तिमाही|त्रैमासिक|हर तीन महीने|दर तीन महिन्यांनी|teen mahine"],
    ["monthly", "monthly|every month|once a month|each month|हर महीने|हर माह|मासिक|महीने में एक बार|दर महिन्याला|दरमहा|દર મહિને|ஒவ்வொரு மாதமும்|மாதம்தோறும்|ప్రతి నెల|প্রতি মাসে|ಪ್ರತಿ ತಿಂಗಳು|ਹਰ ਮਹੀਨੇ|har mahine|prati mahine"],
    ["weekly", "weekly|every week|once a week|each week|हर हफ्ते|हर हफ़्ते|हर सप्ताह|साप्ताहिक|हफ्ते में एक बार|दर आठवड्याला|દર અઠવાડિયે|ஒவ்வொரு வாரமும்|ప్రతి వారం|প্রতি সপ্তাহে|ಪ್ರತಿ ವಾರ|ਹਰ ਹਫ਼ਤੇ|har hafte"],
    ["daily", "daily|every ?day|everyday|each day|all days|roz|roj|rozana|रोज़|रोज|रोजाना|रोज़ाना|हर दिन|हर रोज़|हर रोज|प्रतिदिन|दैनिक|दररोज|रोजच|દરરોજ|રોજ|தினமும்|தினசரி|ప్రతిరోజు|ప్రతి రోజు|প্রতিদিন|রোজ|ಪ್ರತಿದಿನ|ಪ್ರತಿ ದಿನ|ਰੋਜ਼|ਹਰ ਰੋਜ਼|ਰੋਜ਼ਾਨਾ|har din"],
  ];
  const UNIT_DAY = "days?|din|दिन|दिवस|दिवसांनी|દિવસ|நாள்|రోజులు|দিন|ದಿನ|ਦਿਨ";
  const UNIT_WEEK = "weeks?|hafte|हफ्ते|हफ़्ते|सप्ताह|आठवडे|आठवड्यांनी|અઠવાડિયા|வாரம்|వారాలు|সপ্তাহ|ವಾರ|ਹਫ਼ਤੇ";
  const UNIT_MONTH = "months?|mahine|महीने|महिने|माह|महिन्यांनी|મહિના|மாதம்|నెలలు|মাস|ತಿಂಗಳು|ਮਹੀਨੇ";
  const EVERY = "every|each|हर|दर|har|प्रत्येक|ਹਰ|દર|ప్రతి|প্রতি|ಪ್ರತಿ";
  const WEEKDAYS = [
    "monday|somvar|somwar|सोमवार|सोम|ਸੋਮਵਾਰ|સોમવાર", "tuesday|mangalvar|mangalwar|मंगलवार|मंगळवार|ਮੰਗਲਵਾਰ|મંગળવાર",
    "wednesday|budhvar|budhwar|बुधवार|ਬੁੱਧਵਾਰ|બુધવાર", "thursday|guruvar|guruwar|veervar|गुरुवार|बृहस्पतिवार|वीरवार|ਵੀਰਵਾਰ|ગુરુવાર",
    "friday|shukravar|shukrawar|शुक्रवार|ਸ਼ੁੱਕਰਵਾਰ|શુક્રવાર", "saturday|shanivar|shaniwar|शनिवार|ਸ਼ਨੀਵਾਰ|શનિવાર",
    "sunday|ravivar|raviwar|itwar|रविवार|इतवार|ਐਤਵਾਰ|રવિવાર",
  ];
  const MUST = "must do|must|compulsory|compulsary|mandatory|important|necessary|zaroor|zaroori|jaroori|jarur|जरूरी|ज़रूरी|ज़रूर|जरूर|अनिवार्य|आवश्यक|महत्वपूर्ण|જરૂરી|கட்டாயம்|తప్పనిసరి|ಕಡ್ಡಾಯ|বাধ্যতামূলক|ਜ਼ਰੂਰੀ";
  const OPT = "optional|if time permits|if possible|if you want|vaikalpik|वैकल्पिक|ऐच्छिक|चाहें तो|चाहे तो|पर्यायी|વૈકલ્પિક|விருப்ப|ఐచ్ఛిక|ಐಚ್ಛಿಕ|ঐচ্ছিক|ਵਿਕਲਪਿਕ|ਚੋਣਵਾਂ";
  const D0 = "today|aaj|आज|आजच|આજે|இன்று|ఈ రోజు|আজ|ಇಂದು|ਅੱਜ";
  const D1 = "tomorrow|kal|कल|उद्या|આવતીકાલે|நாளை|రేపు|কাল|ನಾಳೆ|ਕੱਲ੍ਹ|ਕੱਲ";
  const D2 = "day after tomorrow|parso|परसों|परसो|परवा";
  const MIN_W = "min(?:ute)?s?|मिनट|मिनिट|મિનિટ|நிமிடம்|నిమిషాలు|মিনিট|ನಿಮಿಷ|ਮਿੰਟ";
  const HR_W = "hours?|hrs?|घंटा|घंटे|तास|કલાક|மணி நேரம்|గంట|ঘণ্টা|ಗಂಟೆ|ਘੰਟੇ";
  const BEFORE = "before|early|पहले|आधी|आधीच|પહેલા|முன்|ముందు|আগে|ಮೊದಲು|ਪਹਿਲਾਂ|pehle|pahle";
  const FILLER = "add|create|new task|task|please|kindly|kripya|कृपया|टास्क|जोड़ो|जोड़ें|जोड़|जोडा|ऐड|add kar(?:o|na)?|jodo|remind me to|remind me|reminder|remind|set|every|each|हर|दर|नया|नई|करवाओ|करो";
  const EDGE = new Set(("for to at on in the a an by and of with " +
    "के लिए की का को से में पर और एक तथा साठी ला ची चा आणि मध्ये માટે ને અને ke liye lie liye ko ka ki se par mein me aur").split(" "));

  // ---- Devanagari -> rough Latin, used to match spoken Hindi names with names typed in English ----
  const C = { "क":"k","ख":"kh","ग":"g","घ":"gh","ङ":"n","च":"ch","छ":"chh","ज":"j","झ":"jh","ञ":"n","ट":"t","ठ":"th","ड":"d","ढ":"dh","ण":"n","त":"t","थ":"th","द":"d","ध":"dh","न":"n","प":"p","फ":"ph","ब":"b","भ":"bh","म":"m","य":"y","र":"r","ल":"l","व":"v","श":"sh","ष":"sh","स":"s","ह":"h","ळ":"l" };
  const V = { "अ":"a","आ":"aa","इ":"i","ई":"ii","उ":"u","ऊ":"uu","ऋ":"ri","ए":"e","ऐ":"ai","ओ":"o","औ":"au" };
  const M = { "ा":"aa","ि":"i","ी":"ii","ु":"u","ू":"uu","े":"e","ै":"ai","ो":"o","ौ":"au","ृ":"ri","ॉ":"o","ं":"n","ँ":"n","ः":"h" };
  function deva2lat(w) {
    const cs = [...N(w)]; let out = "";
    for (let i = 0; i < cs.length; i++) {
      const ch = cs[i];
      if (C[ch]) {
        let c = C[ch];
        if (cs[i + 1] === "़") { c = { "ड": "r", "ढ": "rh", "ज": "z", "फ": "f", "क": "q" }[ch] || c; i++; }
        const nx = cs[i + 1];
        if (nx === "्") { out += c; i++; }
        else if (nx && M[nx]) { out += c; }
        else out += c + (i === cs.length - 1 ? "" : "a");
      } else if (V[ch]) out += V[ch];
      else if (M[ch]) out += M[ch];
    }
    return out;
  }
  const key = s => s.toLowerCase().replace(/aa|ee|ii/g, m => (m === "ee" || m === "ii" ? "i" : "a")).replace(/oo|uu/g, "u").replace(/w/g, "v").replace(/[^a-z]/g, "");
  const tokKey = tok => /[ऀ-ॿ]/.test(tok) ? key(deva2lat(tok)) : key(tok);

  const ROLES = [
    ["father", "dad|daddy|papa|father|पापा|पिताजी|पिता|बाबा|वडील|બાપુ|પપ્પા"],
    ["mother", "mom|mummy|mommy|mother|mama|मम्मी|मां|माँ|माता|आई|मॉम|मम्मा|अम्मा|મમ્મી|મા"],
    ["son", "son|beta|बेटा|मुलगा"],
    ["daughter", "daughter|beti|बेटी|मुलगी"],
  ];

  const pad = n => String(n).padStart(2, "0");
  const isoD = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const addDays = (d, n) => { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate() + n); return x; };
  const snapRemind = m => [0, 5, 10, 15, 30, 60, 120].reduce((a, b) => Math.abs(b - m) < Math.abs(a - m) ? b : a);

  function parse(raw, members, curId, today) {
    today = today || new Date();
    let t = " " + dig(N(String(raw || "")))
      .replace(/\b([ap])\.\s?m\.?/g, "$1m").replace(/[,;!?।"“”]+/g, " ").replace(/\.(?=\s|$)/g, " ").replace(/'s\b/g, " ") + " ";
    const out = { member_id: null, title: "", session: null, time: "", must_do: null, freq_type: null, freq_interval: 1, freq_unit: "days",
      freq_days: "", start_date: null, remind_before: null, assumed: [] };
    const take = (rx) => { const m = rx.exec(t); rx.lastIndex = 0; if (!m) return null; t = t.slice(0, m.index) + " " + t.slice(m.index + m[0].length); return m; };
    const hint = k => re(SESS[k]).test(t);

    // reminder: "10 minutes before", "1 hour before"
    let m = take(new RegExp(`(?<![${LET}])(\\d{1,3})\\s*(${N(MIN_W)})\\s*(?:${N(BEFORE)})(?![${LET}])`, "iu"));
    if (m) out.remind_before = snapRemind(+m[1]);
    else if ((m = take(new RegExp(`(?<![${LET}])(\\d{1,2})\\s*(?:${N(HR_W)})\\s*(?:${N(BEFORE)})(?![${LET}])`, "iu")))) out.remind_before = snapRemind(+m[1] * 60);

    // repeat: every N days/weeks/months
    m = take(new RegExp(`(?<![${LET}])(?:${N(EVERY)})\\s*(\\d{1,3})\\s*(${N(UNIT_DAY)}|${N(UNIT_WEEK)}|${N(UNIT_MONTH)})(?![${LET}])`, "iu"));
    if (m) {
      const n = +m[1], u = m[2];
      const unit = re(UNIT_WEEK).test(u) ? "weeks" : re(UNIT_MONTH).test(u) ? "months" : "days";
      if (unit === "days" && n === 1) out.freq_type = "daily";
      else if (unit === "days" && n === 2) out.freq_type = "alternate";
      else if (unit === "days" && n === 15) out.freq_type = "every15";
      else if (unit === "months" && n === 1) out.freq_type = "monthly";
      else if (unit === "months" && n === 3) out.freq_type = "quarterly";
      else if (unit === "weeks" && n === 1) out.freq_type = "weekly";
      else { out.freq_type = "custom"; out.freq_interval = Math.max(1, n); out.freq_unit = unit; }
    }
    if (!out.freq_type) {
      m = take(new RegExp(`(?<![${LET}])(\\d{1,2})\\s*(?:${N(UNIT_DAY)})(?![${LET}])`, "iu")); // "15 days" alone
      if (m && +m[1] === 15) out.freq_type = "every15"; else if (m) { t += ` ${m[0]} `; }
    }
    if (!out.freq_type) for (const [k, alts] of FREQ) { if (take(re(alts))) { out.freq_type = k; break; } }

    // weekdays
    const days = [];
    if (take(re("weekdays|सोम से शुक्र"))) days.push(0, 1, 2, 3, 4);
    if (take(re("weekends?|वीकेंड"))) days.push(5, 6);
    WEEKDAYS.forEach((alts, i) => { while (take(re(alts))) { if (!days.includes(i)) days.push(i); } });
    if (days.length) { out.freq_days = days.sort().join(","); if (!out.freq_type || out.freq_type === "daily") out.freq_type = "weekly"; }

    // date words
    if (take(re(D2))) out.start_date = isoD(addDays(today, 2));
    else if (take(re(D1))) out.start_date = isoD(addDays(today, 1));
    else if (take(re(D0))) out.start_date = isoD(today);

    // time
    const sessHint = hint("morning") ? "morning" : hint("afternoon") ? "afternoon" : hint("evening") ? "evening" : null;
    let h = null, mi = 0, mer = null;
    if ((m = take(new RegExp(`(?<![${LET}])(डेढ़|डेढ|dedh)(?![${LET}])\\s*(?:${BAJE})?`, "iu")))) { h = 1; mi = 30; }
    else if ((m = take(new RegExp(`(?<![${LET}])(ढाई|dhai|adhai)(?![${LET}])\\s*(?:${BAJE})?`, "iu")))) { h = 2; mi = 30; }
    else if ((m = take(new RegExp(`(?<![${LET}])(सवा|sawa|savva|पौने|पौन|paune|साढ़े|साढे|साडे|sadhe|sade|half past|quarter past|quarter to)\\s+(\\d{1,2}|${numAlt})(?![${LET}])\\s*(?:${BAJE})?`, "iu")))) {
      const w = N(m[1].toLowerCase()), n = numOf(m[2]);
      if (/^(सवा|sawa|savva|quarter past)$/.test(w)) { h = n; mi = 15; }
      else if (/^(पौने|पौन|paune|quarter to)$/.test(w)) { h = n - 1 || 12; mi = 45; }
      else { h = n; mi = 30; }
    } else if ((m = take(new RegExp(`(?<![${LET}])(\\d{1,2})\\s*[:.]\\s*(\\d{2})\\s*(am|pm)?(?![${LET}])`, "iu")))) {
      h = +m[1]; mi = +m[2]; mer = m[3] ? m[3].toLowerCase() : null;
    } else if ((m = take(new RegExp(`(?<![${LET}])(\\d{1,2}|${numAlt})\\s*(am|pm|${N(BAJE)})(?![${LET}])`, "iu")))) {
      h = numOf(m[1]); const tok = m[2].toLowerCase(); mer = tok === "am" || tok === "pm" ? tok : null;
    } else if ((m = take(new RegExp(`(?<![${LET}])at\\s+(\\d{1,2})(?![\\d:${LET}])`, "iu")))) { h = +m[1]; }
    if (h != null && h <= 24 && mi < 60) {
      if (mer === "pm") h = h < 12 ? h + 12 : h;
      else if (mer === "am") h = h === 12 ? 0 : h;
      else if (h >= 1 && h <= 12) {
        if (sessHint === "morning") h = h;
        else if (sessHint === "afternoon") h = h <= 6 ? h + 12 : h;
        else if (sessHint === "evening") h = h < 12 ? h + 12 : h;
        else h = (h <= 4 || h === 12) ? (h === 12 ? 12 : h + 12) : h;
      }
      if (h === 24) h = 0;
      out.time = `${pad(h)}:${pad(mi)}`;
    }

    // session
    for (const k of ["morning", "afternoon", "evening"]) if (take(re(SESS[k]))) { if (!out.session) out.session = k; while (take(re(SESS[k]))); }
    if (!out.session) {
      if (out.time) { const hh = +out.time.slice(0, 2); out.session = hh < 12 ? "morning" : hh < 17 ? "afternoon" : "evening"; }
      else { out.session = "morning"; out.assumed.push("session"); }
    }

    // importance
    if (take(re(OPT))) out.must_do = false;
    else if (take(re(MUST))) out.must_do = true;
    else { out.must_do = true; out.assumed.push("importance"); }

    // repeat default
    if (!out.freq_type) {
      if (out.start_date) out.freq_type = "once"; else { out.freq_type = "daily"; }
      out.assumed.push("repeat");
    }
    if (out.freq_type === "weekly" && !out.freq_days) {
      const d0 = out.start_date ? new Date(out.start_date + "T00:00:00") : today;
      out.freq_days = String((d0.getDay() + 6) % 7);
    }
    if (!out.start_date) out.start_date = isoD(today);

    // member: names, then roles (Hindi names are matched by sound)
    const toks = t.split(/\s+/).filter(Boolean);
    let hit = -1;
    for (const mem of members || []) {
      const k = key(mem.name || "");
      if (!k) continue;
      const i = toks.findIndex(x => tokKey(x) === k);
      if (i >= 0) { out.member_id = mem.id; hit = i; break; }
    }
    if (out.member_id == null) {
      for (const [role, alts] of ROLES) {
        const rx = re(alts);
        const mm = (members || []).find(x => (x.role || "").toLowerCase().includes(role) || re(alts).test((x.name || "").toLowerCase()));
        const i = toks.findIndex(x => { rx.lastIndex = 0; return rx.test(x) && !/^(a|ma)$/.test(x); });
        if (mm && i >= 0) { out.member_id = mm.id; hit = i; break; }
      }
    }
    if (hit >= 0) toks.splice(hit, 1);
    if (out.member_id == null) { out.member_id = curId ?? null; out.assumed.push("member"); }

    // title: what is left
    t = " " + toks.join(" ") + " ";
    t = t.replace(re(FILLER), " ");
    let words = t.split(/\s+/).filter(Boolean);
    const isEdge = w => EDGE.has(N(w.toLowerCase()));
    while (words.length && isEdge(words[0])) words.shift();
    while (words.length && isEdge(words[words.length - 1])) words.pop();
    let title = words.join(" ").replace(/\s+/g, " ").trim();
    if (/^[a-z]/.test(title)) title = title[0].toUpperCase() + title.slice(1);
    out.title = title.slice(0, 120);
    return out;
  }

  const api = { parse, deva2lat, key };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.VoiceParser = api;
})(typeof window !== "undefined" ? window : globalThis);
