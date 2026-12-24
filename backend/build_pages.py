#!/usr/bin/env python3
"""
Usage:  python build_pages.py [path/to/monitoring.html]

1. Backs up monitoring.html -> monitoring.backup.html
2. Rewrites monitoring.html without the Reminders card, the Set Reminder button
   and the New reminder form (the bell badge keeps working).
3. Creates medications-appointments.html next to it. Styles, sidebar, header,
   language list and every existing translation are copied from your own
   monitoring.html, so they stay identical.
"""
import re, sys, pathlib

path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "monitoring.html")
orig = path.read_text(encoding="utf-8")
LANG_END = "/* =================== END LANGUAGE =================== */"
PUSH = "// Push notifications (bell button)"

def grab(pat, label):
    m = re.search(pat, orig, re.S)
    if not m:
        sys.exit("Could not find: " + label + " - is this the original monitoring.html?")
    return m.group(0)

# ---------- pieces reused from monitoring.html ----------
rem_card = grab(r'\n  <section class="card" id="reminders".*?</section>', "Reminders card")
rem_dlg = grab(r'<dialog id="rDlg">.*?</dialog>', "New reminder dialog")
aside = grab(r'<aside class="side">.*?</aside>', "sidebar")
header = grab(r'<header class="top">.*?</header>', "top bar")
for mk in ("</style>", "const ICONS={", LANG_END, "// Reminders\nconst list=", PUSH, "loadGlucose().then"):
    if mk not in orig:
        sys.exit("Could not find marker: " + mk.strip())
head = orig[:orig.index("</style>")].replace(
    "<title>Monitoring | Diabetes AI Care</title>",
    "<title>Medication &amp; Appointments | Diabetes AI Care</title>")
lang_js = orig[orig.index("const ICONS={"):orig.index(LANG_END) + len(LANG_END)].replace(
    'const PAGE="Monitoring";', 'const PAGE="Medication & Appointments";')
rem_js = orig[orig.index("// Reminders\nconst list="):orig.index(PUSH)]
push_js = orig[orig.index(PUSH):orig.rindex("loadGlucose().then")]
aside = (aside.replace('href="/monitoring#reminders"', 'href="/medications-appointments"')
              .replace('class="nav on" href="/monitoring"', 'class="nav" href="/monitoring"')
              .replace('class="nav" href="/medications-appointments"', 'class="nav on" href="/medications-appointments"'))

# ---------- 1. cleaned monitoring.html ----------
new = orig
def cut(pat, label):
    global new
    new, n = re.subn(pat, "", new, count=1, flags=re.S)
    print(("removed   " if n else "NOT FOUND ") + label)

cut(r'[ \t]*<button id="qRem">.*?</button>\n', "Set Reminder button")
cut(r'\n  <section class="card" id="reminders".*?</section>', "Reminders card")
cut(r'<dialog id="rDlg">.*?</dialog>\n', "New reminder dialog")
cut(r'\$\("qRem"\)\.onclick=.*?\$\("reminderType"\)\.onchange=toggleMed;\n', "Set Reminder JS")
badge = '''// Bell badge: number of active reminders (the full list now lives on the Medication & Appointments page)
async function loadBadge(){
  if(!storedId)return;
  try{const r=await fetch("/api/reminders/"+storedId);if(!r.ok)return;const a=await r.json();$("badge").textContent=a.filter(x=>x.status==="active").length||""}catch{}
}

'''
a, b = new.index("// Reminders\nconst list="), new.index(PUSH)
new = new[:a] + badge + new[b:]
new = (new.replace("drawReminders();", "", 1)
          .replace("loadReminders();pushState();", "loadBadge();pushState();")
          .replace('href="/monitoring#reminders"', 'href="/medications-appointments"'))
print("rewrote   reminders JS (badge only)")
(path.parent / "monitoring.backup.html").write_text(orig, encoding="utf-8")
path.write_text(new, encoding="utf-8")

# ---------- 2. new page ----------
EXTRA_CSS = r'''
/* ---- Medication & Appointments ---- */
.stats{margin-bottom:20px}
.tabs{margin-bottom:20px}.tabs button{padding:9px 22px;font-size:14px}
.addbtn{width:auto;padding:9px 16px;white-space:nowrap}
.item{display:flex;gap:14px;align-items:flex-start;padding:14px;border:1px solid var(--line);border-radius:14px;background:#fbfdff}
.item+.item{margin-top:10px}.item.off{opacity:.6}
.item .ic{flex:none;width:44px;height:44px;border-radius:12px;background:#eaf2ff;color:var(--blue);display:grid;place-items:center}
.item .ic.med{background:#fff0e3;color:#d9730b}
.item .b{flex:1;min-width:0}.item .b b{display:block;font-size:15px;overflow-wrap:anywhere}
.item small{display:block;color:var(--mute);margin-top:3px;line-height:1.45;overflow-wrap:anywhere}
.item .a{display:flex;gap:6px;flex:none;align-items:center}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.chip{background:#eaf2ff;color:var(--blue);border-radius:99px;padding:3px 10px;font-size:12px;font-weight:600}
.dt{flex:none;width:52px;border-radius:12px;background:#eaf2ff;color:var(--blue);text-align:center;padding:7px 0;font-weight:700}
.dt small{margin:0;font-size:11px;text-transform:uppercase;color:var(--blue)}.dt span{display:block;font-size:20px;line-height:1.1}
.ibt svg,.tick svg{fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.ibt.ed:hover{background:#eaf2ff;color:var(--blue);border-color:#c9dcff}
.bar{height:8px;background:#e8eef9;border-radius:99px;overflow:hidden;margin:8px 0 6px}
.bar i{display:block;height:100%;width:0;background:var(--green);border-radius:99px;transition:width .3s}
.dose{display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--line);border-radius:12px;margin-top:8px;background:#fbfdff}
.dose.late{border-color:#f3d9a4;background:#fffaf0}.dose.done{opacity:.6}
.dose .tm{font-weight:700;min-width:64px}.dose .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tick{flex:none;width:30px;height:30px;border-radius:50%;border:2px solid #c8d6ee;background:#fff;cursor:pointer;display:grid;place-items:center;color:#fff;padding:0}
.tick.on{background:var(--green);border-color:var(--green)}.tick svg{width:16px;height:16px;stroke-width:3}
.times{display:grid;gap:8px}.tr{display:flex;gap:8px}.tr .ibt{flex:none;width:42px;height:42px}
.c2{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.chk{display:flex;align-items:center;gap:10px;margin-top:14px}.chk input{width:auto}
dialog{max-height:92vh}
@media(max-width:520px){.c2{grid-template-columns:1fr}}
'''

PAGE_HTML = r'''<div class="page">
  <h1>Medication &amp; Appointments</h1>
  <p class="sub">Manage your medicines, appointments and reminders in one place.</p>
  <div class="stats" id="stats"></div>
  <div class="seg tabs" id="tabs"><button type="button" data-t="med" class="on">Medications</button><button type="button" data-t="appt">Appointments</button></div>
  <div class="grid">
    <div class="col">
      <section class="card" id="pMed">
        <div class="hd"><h2>Medications</h2><button type="button" class="btn addbtn" id="addMed">Add medication</button></div>
        <div id="medList"></div>
      </section>
      <section class="card" id="pAppt" hidden>
        <div class="hd"><h2>Appointments</h2>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap"><div class="seg" id="apTabs"><button type="button" data-t="up" class="on">Upcoming</button><button type="button" data-t="hist">History</button></div>
          <button type="button" class="btn addbtn" id="addAppt">Add appointment</button></div></div>
        <div id="apList"></div>
      </section>
    </div>
    <div class="col">
      <section class="card" id="todayCard">
        <div class="hd"><h2>Today's schedule</h2></div>
        <div class="bar"><i id="todayBar"></i></div><small id="todayCount" style="color:var(--mute)"></small>
        <div id="todayList"></div>
      </section>
      <section class="card">
        <div class="hd"><h2>Quick Actions</h2></div>
        <div class="qa">
          <button type="button" id="qMed"><i data-i="pill"></i>Add medication</button>
          <button type="button" id="qAppt"><i data-i="cal"></i>Add appointment</button>
          <button type="button" id="qRem"><i data-i="bell"></i>Set Reminder</button>
        </div>
      </section>
    </div>
  </div>
{{REM_CARD}}
</div>'''

DIALOGS = r'''<dialog id="mDlg">
  <h2 id="mHead">Add medication</h2>
  <form id="mForm">
    <label for="mName">Name</label><input id="mName" required maxlength="80" placeholder="Name">
    <div class="c2"><div><label for="mDose">Dosage</label><input id="mDose" maxlength="60" placeholder="As prescribed"></div>
    <div><label for="mFreq">Frequency</label><select id="mFreq"></select></div></div>
    <div id="mTimesWrap"><label>Times</label><div class="times" id="mTimes"></div><button type="button" class="mini" id="mAddTime" style="margin-top:8px">Add time</button></div>
    <label for="mFood">Food</label><select id="mFood"><option value="">Any time</option><option value="Before food">Before food</option><option value="After food">After food</option><option value="With food">With food</option></select>
    <div class="c2"><div><label for="mStart">Start date</label><input id="mStart" type="date" required></div>
    <div><label for="mEnd">End date</label><input id="mEnd" type="date"></div></div>
    <label for="mNote">Note</label><textarea id="mNote" rows="2" placeholder="Optional"></textarea>
    <label class="chk"><input id="mRem" type="checkbox" checked><span>Create reminders</span></label>
    <div class="row"><button type="button" class="btn g" data-close>Cancel</button><button type="submit" class="btn">Save</button></div>
  </form>
</dialog>

<dialog id="aDlg">
  <h2 id="aHead">Add appointment</h2>
  <form id="aForm">
    <label for="aTitle">Title</label><input id="aTitle" required maxlength="100" placeholder="Doctor visit">
    <label for="aDoc">Doctor</label><input id="aDoc" maxlength="80" placeholder="Name">
    <div class="c2"><div><label for="aDate">Date</label><input id="aDate" type="date" required></div>
    <div><label for="aTime">Time</label><input id="aTime" type="time" required></div></div>
    <label for="aLoc">Location</label><input id="aLoc" maxlength="120" placeholder="Optional">
    <label for="aRemind">Remind me</label><select id="aRemind"><option value="none">No reminder</option><option value="1h">1 hour before</option><option value="1d">1 day before</option></select>
    <label for="aNote">Note</label><textarea id="aNote" rows="2" placeholder="Optional"></textarea>
    <div class="row"><button type="button" class="btn g" data-close>Cancel</button><button type="submit" class="btn">Save</button></div>
  </form>
</dialog>'''

NEW_JS = r'''
/* ===================== MEDICATION & APPOINTMENTS ===================== */
// English : [Hindi, Kannada, Tamil, Telugu, Malayalam]  (new strings only; the rest come from the shared list above)
Object.assign(T,{
"Medications":['दवाएं','ಔಷಧಿಗಳು','மருந்துகள்','మందులు','മരുന്നുകൾ'],
"Appointments":['अपॉइंटमेंट','ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳು','சந்திப்புகள்','అపాయింట్‌మెంట్లు','അപ്പോയിന്റ്മെന്റുകൾ'],
"Manage your medicines, appointments and reminders in one place.":['अपनी दवाएं, अपॉइंटमेंट और रिमाइंडर एक ही जगह संभालें।','ನಿಮ್ಮ ಔಷಧಿಗಳು, ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳು ಮತ್ತು ರಿಮೈಂಡರ್‌ಗಳನ್ನು ಒಂದೇ ಸ್ಥಳದಲ್ಲಿ ನಿರ್ವಹಿಸಿ.','உங்கள் மருந்துகள், சந்திப்புகள் மற்றும் நினைவூட்டல்களை ஒரே இடத்தில் நிர்வகியுங்கள்.','మీ మందులు, అపాయింట్‌మెంట్లు మరియు రిమైండర్లను ఒకే చోట నిర్వహించండి.','നിങ്ങളുടെ മരുന്നുകൾ, അപ്പോയിന്റ്മെന്റുകൾ, റിമൈൻഡറുകൾ എന്നിവ ഒരിടത്ത് നിയന്ത്രിക്കുക.'],
"Add medication":['दवा जोड़ें','ಔಷಧಿ ಸೇರಿಸಿ','மருந்தைச் சேர்','మందు జోడించండి','മരുന്ന് ചേർക്കുക'],
"Edit medication":['दवा संपादित करें','ಔಷಧಿ ಸಂಪಾದಿಸಿ','மருந்தைத் திருத்து','మందును సవరించండి','മരുന്ന് എഡിറ്റ് ചെയ്യുക'],
"Add appointment":['अपॉइंटमेंट जोड़ें','ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಸೇರಿಸಿ','சந்திப்பைச் சேர்','అపాయింట్‌మెంట్ జోడించండి','അപ്പോയിന്റ്മെന്റ് ചേർക്കുക'],
"Edit appointment":['अपॉइंटमेंट संपादित करें','ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಸಂಪಾದಿಸಿ','சந்திப்பைத் திருத்து','అపాయింట్‌మెంట్‌ను సవరించండి','അപ്പോയിന്റ്മെന്റ് എഡിറ്റ് ചെയ്യുക'],
"Edit":['संपादित करें','ಸಂಪಾದಿಸಿ','திருத்து','సవరించండి','എഡിറ്റ് ചെയ്യുക'],
"Delete":['हटाएं','ಅಳಿಸಿ','நீக்கு','తొలగించండి','ഇല്ലാതാക്കുക'],
"Frequency":['आवृत्ति','ಆವರ್ತನ','அடிக்கடி','ఎంత తరచుగా','ആവൃത്തി'],
"Once daily":['दिन में एक बार','ದಿನಕ್ಕೆ ಒಮ್ಮೆ','தினமும் ஒருமுறை','రోజుకు ఒకసారి','ദിവസം ഒരിക്കൽ'],
"Twice daily":['दिन में दो बार','ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ','தினமும் இரண்டு முறை','రోజుకు రెండుసార్లు','ദിവസം രണ്ടുതവണ'],
"Three times daily":['दिन में तीन बार','ದಿನಕ್ಕೆ ಮೂರು ಬಾರಿ','தினமும் மூன்று முறை','రోజుకు మూడుసార్లు','ദിവസം മൂന്നുതവണ'],
"As needed":['आवश्यकता अनुसार','ಅಗತ್ಯವಿದ್ದಾಗ','தேவைப்படும்போது','అవసరమైనప్పుడు','ആവശ്യമുള്ളപ്പോൾ'],
"Custom":['कस्टम','ಕಸ್ಟಮ್','தனிப்பயன்','కస్టమ్','ഇഷ്ടാനുസൃതം'],
"Times":['समय','ಸಮಯಗಳು','நேரங்கள்','సమయాలు','സമയങ്ങൾ'],
"Time":['समय','ಸಮಯ','நேரம்','సమయం','സമയം'],
"Add time":['समय जोड़ें','ಸಮಯ ಸೇರಿಸಿ','நேரத்தைச் சேர்','సమయం జోడించండి','സമയം ചേർക്കുക'],
"Start date":['प्रारंभ तिथि','ಪ್ರಾರಂಭ ದಿನಾಂಕ','தொடக்கத் தேதி','ప్రారంభ తేదీ','ആരംഭ തീയതി'],
"End date":['समाप्ति तिथि','ಅಂತಿಮ ದಿನಾಂಕ','முடிவுத் தேதி','ముగింపు తేదీ','അവസാന തീയതി'],
"Create reminders":['रिमाइंडर बनाएं','ರಿಮೈಂಡರ್‌ಗಳನ್ನು ರಚಿಸಿ','நினைவூட்டல்களை உருவாக்கு','రిమైండర్లను సృష్టించండి','റിമൈൻഡറുകൾ സൃഷ്ടിക്കുക'],
"Doctor":['डॉक्टर','ವೈದ್ಯರು','மருத்துவர்','డాక్టర్','ഡോക്ടർ'],
"Date":['तारीख','ದಿನಾಂಕ','தேதி','తేదీ','തീയതി'],
"Location":['स्थान','ಸ್ಥಳ','இடம்','స్థలం','സ്ഥലം'],
"Remind me":['मुझे याद दिलाएं','ನನಗೆ ನೆನಪಿಸಿ','எனக்கு நினைவூட்டு','నాకు గుర్తు చేయండి','എന്നെ ഓർമ്മിപ്പിക്കുക'],
"No reminder":['कोई रिमाइंडर नहीं','ರಿಮೈಂಡರ್ ಬೇಡ','நினைவூட்டல் வேண்டாம்','రిమైండర్ వద్దు','റിമൈൻഡർ വേണ്ട'],
"1 hour before":['1 घंटा पहले','1 ಗಂಟೆ ಮೊದಲು','1 மணி நேரம் முன்','1 గంట ముందు','1 മണിക്കൂർ മുമ്പ്'],
"1 day before":['1 दिन पहले','1 ದಿನ ಮೊದಲು','1 நாள் முன்','1 రోజు ముందు','1 ദിവസം മുമ്പ്'],
"Today's schedule":['आज का कार्यक्रम','ಇಂದಿನ ವೇಳಾಪಟ್ಟಿ','இன்றைய அட்டவணை','నేటి షెడ్యూల్','ഇന്നത്തെ ഷെഡ്യൂൾ'],
"No doses scheduled today.":['आज कोई खुराक निर्धारित नहीं।','ಇಂದು ಯಾವುದೇ ಡೋಸ್ ನಿಗದಿಯಾಗಿಲ್ಲ.','இன்று டோஸ் எதுவும் திட்டமிடப்படவில்லை.','ఈరోజు డోసులు ఏవీ షెడ్యూల్ చేయలేదు.','ഇന്ന് ഡോസുകളൊന്നും ഷെഡ്യൂൾ ചെയ്തിട്ടില്ല.'],
"Taken":['ली गई','ತೆಗೆದುಕೊಂಡಿದೆ','எடுத்தாயிற்று','తీసుకున్నారు','കഴിച്ചു'],
"Adherence":['नियमितता','ಅನುಸರಣೆ','கடைப்பிடிப்பு','క్రమం తప్పకుండా తీసుకోవడం','കൃത്യത'],
"Next appointment":['अगला अपॉइंटमेंट','ಮುಂದಿನ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್','அடுத்த சந்திப்பு','తదుపరి అపాయింట్‌మెంట్','അടുത്ത അപ്പോയിന്റ്മെന്റ്'],
"No medications added yet.":['अभी तक कोई दवा नहीं जोड़ी गई।','ಇನ್ನೂ ಯಾವುದೇ ಔಷಧಿ ಸೇರಿಸಿಲ್ಲ.','இன்னும் மருந்துகள் சேர்க்கப்படவில்லை.','ఇంకా మందులు జోడించలేదు.','ഇതുവരെ മരുന്നുകളൊന്നും ചേർത്തിട്ടില്ല.'],
"No appointments here yet.":['यहां अभी कोई अपॉइंटमेंट नहीं।','ಇಲ್ಲಿ ಇನ್ನೂ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳಿಲ್ಲ.','இங்கே இன்னும் சந்திப்புகள் இல்லை.','ఇక్కడ ఇంకా అపాయింట్‌మెంట్లు లేవు.','ഇവിടെ ഇതുവരെ അപ്പോയിന്റ്മെന്റുകളില്ല.'],
"Add to calendar":['कैलेंडर में जोड़ें','ಕ್ಯಾಲೆಂಡರ್‌ಗೆ ಸೇರಿಸಿ','நாட்காட்டியில் சேர்','క్యాలెండర్‌కు జోడించండి','കലണ്ടറിൽ ചേർക്കുക'],
"Ended":['समाप्त','ಮುಕ್ತಾಯ','முடிந்தது','ముగిసింది','അവസാനിച്ചു'],
"Delete this item and its reminders?":['इसे और इसके रिमाइंडर हटाएं?','ಇದನ್ನು ಮತ್ತು ಇದರ ರಿಮೈಂಡರ್‌ಗಳನ್ನು ಅಳಿಸುವುದೇ?','இதையும் இதன் நினைவூட்டல்களையும் நீக்கவா?','దీన్ని మరియు దీని రిమైండర్లను తొలగించాలా?','ഇതും ഇതിന്റെ റിമൈൻഡറുകളും ഇല്ലാതാക്കണോ?'],
"Saved":['सहेजा गया','ಉಳಿಸಲಾಗಿದೆ','சேமிக்கப்பட்டது','సేవ్ చేయబడింది','സംരക്ഷിച്ചു'],
"Deleted":['हटाया गया','ಅಳಿಸಲಾಗಿದೆ','நீக்கப்பட்டது','తొలగించబడింది','ഇല്ലാതാക്കി'],
"Saved, but reminders could not be created.":['सहेजा गया, लेकिन रिमाइंडर नहीं बन सके।','ಉಳಿಸಲಾಗಿದೆ, ಆದರೆ ರಿಮೈಂಡರ್‌ಗಳನ್ನು ರಚಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ.','சேமிக்கப்பட்டது, ஆனால் நினைவூட்டல்களை உருவாக்க முடியவில்லை.','సేవ్ చేయబడింది, కానీ రిమైండర్లను సృష్టించలేకపోయాం.','സംരക്ഷിച്ചു, പക്ഷേ റിമൈൻഡറുകൾ സൃഷ്ടിക്കാൻ കഴിഞ്ഞില്ല.']
});
Object.assign(ICONS,{
edit:'<path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
trash:'<path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6M10 11v6M14 11v6"/>',
check:'<path d="M5 12l5 5 9-10"/>'});

const storedId=Number(localStorage.getItem("user_id"))||0,uid=storedId||1;
const esc=s=>String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function toast(m){const t=$("toast");t.textContent=m;t.classList.add("on");clearTimeout(toast.t);toast.t=setTimeout(()=>t.classList.remove("on"),2800)}
const p2=n=>String(n).padStart(2,"0");
const dstr=d=>d.getFullYear()+"-"+p2(d.getMonth()+1)+"-"+p2(d.getDate());
const dtloc=d=>dstr(d)+"T"+p2(d.getHours())+":"+p2(d.getMinutes());
const today=()=>dstr(new Date());
const fdate=(s,o)=>new Date(s+"T00:00").toLocaleDateString(LOC[lang]||[],o||{month:"short",day:"numeric",year:"numeric"});
const ftime=t=>new Date("2000-01-01T"+t).toLocaleTimeString(LOC[lang]||[],{hour:"numeric",minute:"2-digit"});
const apDate=a=>new Date(a.date+"T"+(a.time||"00:00"));
function relT(d){
  const f=new Intl.RelativeTimeFormat(LOC[lang]||"en",{numeric:"auto"}),dd=Math.round((new Date(d.toDateString())-new Date(new Date().toDateString()))/864e5);
  if(dd)return f.format(dd,"day");
  const m=Math.round((d-Date.now())/6e4);return Math.abs(m)>=60?f.format(Math.round(m/60),"hour"):f.format(m,"minute");
}
// Medicines and appointments are kept in this browser (per user). Reminders go through the existing /api/reminders endpoints.
const K={m:"meds_"+uid,a:"appts_"+uid,t:"taken_"+uid};
const load=(k,d)=>{try{return JSON.parse(localStorage.getItem(k))||d}catch{return d}};
const save=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v))}catch{toast("Could not save")}};
let meds=load(K.m,[]),appts=load(K.a,[]),taken=load(K.t,{}),tab=location.hash==="#appointments"?"appt":"med",apTab="up",editM=null,editA=null;
const nid=()=>Date.now().toString(36)+Math.random().toString(36).slice(2,6);
const FQ={once:["Once daily",["08:00"]],twice:["Twice daily",["08:00","20:00"]],thrice:["Three times daily",["08:00","14:00","20:00"]],weekly:["Weekly",["08:00"]],asneeded:["As needed",[]],custom:["Custom",["08:00"]]};
$("mFreq").innerHTML=Object.keys(FQ).map(k=>'<option value="'+k+'">'+FQ[k][0]+'</option>').join("");

// ---- schedule helpers ----
const activeOn=(m,d)=>m.freq!=="asneeded"&&m.start<=d&&(!m.end||m.end>=d)&&(m.freq!=="weekly"||new Date(m.start+"T00:00").getDay()===new Date(d+"T00:00").getDay());
const sched=d=>meds.flatMap(m=>activeOn(m,d)?m.times.map(t=>({m,t,k:m.id+"|"+t})):[]).sort((a,b)=>a.t.localeCompare(b.t));
const isTaken=(d,k)=>!!(taken[d]&&taken[d][k]);
const nowT=()=>{const n=new Date();return p2(n.getHours())+":"+p2(n.getMinutes())};
const ib=(c,i,l,a,id)=>'<button type="button" class="ibt '+c+'" data-a="'+a+'" data-id="'+id+'" title="'+l+'" aria-label="'+l+'"><svg viewBox="0 0 24 24" aria-hidden="true">'+ICONS[i]+'</svg></button>';

// ---- rendering ----
function renderStats(){
  const td=today(),s=sched(td),done=s.filter(x=>isTaken(td,x.k)).length,nt=nowT();
  let exp=0,got=0;
  for(let i=0;i<7;i++){const d=dstr(new Date(Date.now()-i*864e5));sched(d).forEach(x=>{const tk=isTaken(d,x.k);if(d===td&&x.t>nt&&!tk)return;exp++;if(tk)got++})}
  const up=appts.filter(a=>apDate(a)>new Date()).sort((a,b)=>apDate(a)-apDate(b)),n=up[0];
  const card=(c,i,l,v,u,d)=>'<div class="stat '+c+'"><div class="t"><span class="ic">'+ic(i)+'</span><span>'+l+'</span></div><div class="v">'+v+' <small>'+u+'</small></div><div class="d">'+d+'</div></div>';
  $("stats").innerHTML=
    card("c-blue","pill","Medicines",meds.filter(m=>!m.end||m.end>=td).length,"",done+" / "+s.length+" "+tr("Taken"))+
    card("c-teal","trend","Adherence",exp?Math.round(got/exp*100):"—",exp?"%":"",tr("7D"))+
    card("c-violet","cal","Appointments",up.length,"",tr("Upcoming"))+
    card("c-pink","user","Next appointment",n?fdate(n.date,{month:"short",day:"numeric"}):"—","",n?esc(n.title):"");
}
function renderToday(){
  const td=today(),s=sched(td),done=s.filter(x=>isTaken(td,x.k)).length,nt=nowT();
  $("todayBar").style.width=(s.length?done/s.length*100:0)+"%";
  $("todayCount").textContent=done+" / "+s.length+" "+tr("Taken");
  $("todayList").innerHTML=s.length?s.map(x=>{const dn=isTaken(td,x.k);
    return '<div class="dose'+(dn?" done":x.t<nt?" late":"")+'"><span class="tm">'+ftime(x.t)+'</span><span class="nm nt">'+esc(x.m.name)+(x.m.dose?" · "+esc(x.m.dose):"")+'</span><button type="button" class="tick'+(dn?" on":"")+'" data-k="'+esc(x.k)+'" title="Mark done" aria-label="Mark done"><svg viewBox="0 0 24 24" aria-hidden="true">'+ICONS.check+'</svg></button></div>'}).join(""):
    '<div class="empty">No doses scheduled today.</div>';
}
function renderMeds(){
  const td=today(),el=$("medList");
  if(!meds.length){el.innerHTML='<div class="empty">No medications added yet.</div>';return}
  el.innerHTML=meds.map(m=>{
    const ended=m.end&&m.end<td,meta=[m.dose,tr(FQ[m.freq][0]),m.food?tr(m.food):""].filter(Boolean).map(esc).join(" · ");
    return '<div class="item'+(ended?" off":"")+'"><div class="ic med">'+ic("pill")+'</div><div class="b"><b class="nt">'+esc(m.name)+'</b><small>'+meta+'</small>'+
      (m.times.length?'<div class="chips">'+m.times.map(t=>'<span class="chip nt">'+ftime(t)+'</span>').join("")+'</div>':"")+
      '<small>'+fdate(m.start)+(m.end?" – "+fdate(m.end):"")+(m.note?" · "+esc(m.note):"")+'</small></div><div class="a">'+
      (ended?'<span class="pill p-na">Ended</span>':"")+ib("ed","edit","Edit","edit",m.id)+ib("no","trash","Delete","del",m.id)+'</div></div>'}).join("");
}
function renderAppts(){
  const now=new Date(),el=$("apList"),up=apTab==="up";
  let items=appts.slice().sort((a,b)=>apDate(a)-apDate(b)).filter(a=>up?apDate(a)>=now:apDate(a)<now);
  if(!up)items.reverse();
  if(!items.length){el.innerHTML='<div class="empty">No appointments here yet.</div>';return}
  el.innerHTML=items.map(a=>{
    const d=apDate(a);
    return '<div class="item"><div class="dt"><small>'+d.toLocaleDateString(LOC[lang]||[],{month:"short"})+'</small><span>'+d.getDate()+'</span></div><div class="b"><b class="nt">'+esc(a.title)+'</b>'+
      '<small>'+[a.doctor,ftime(a.time)].filter(Boolean).map(esc).join(" · ")+(up?" · "+esc(relT(d)):"")+'</small>'+
      (a.loc?'<small>'+esc(a.loc)+'</small>':"")+(a.note?'<small>'+esc(a.note)+'</small>':"")+
      '</div><div class="a">'+ib("ed","cal","Add to calendar","ics",a.id)+ib("ed","edit","Edit","edit",a.id)+ib("no","trash","Delete","del",a.id)+'</div></div>'}).join("");
}
function renderAll(){renderStats();renderMeds();renderAppts();renderToday()}
function onLang(){renderAll();drawReminders();pushState()}
function setTab(t){
  tab=t;[...$("tabs").children].forEach(b=>b.classList.toggle("on",b.dataset.t===t));
  $("pMed").hidden=$("todayCard").hidden=t!=="med";$("pAppt").hidden=t!=="appt";
  history.replaceState(null,"",t==="appt"?"#appointments":"#medications");
}

// ---- reminders through the existing API ----
async function mkRem(p){
  const r=await fetch("/api/reminders",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({user_id:storedId,description:null,medicine_name:null,dosage:null,food_instruction:null,recurrence:"none",...p})});
  const d=await r.json().catch(()=>({}));
  if(!r.ok)throw new Error(typeof d.detail==="string"?d.detail:"Could not save");
  return d.id??d.reminder_id??(d.reminder&&d.reminder.id)??null;
}
const cancelRem=ids=>Promise.all((ids||[]).map(id=>fetch("/api/reminders/"+id+"/status?status=cancelled&user_id="+storedId,{method:"PUT"}).catch(()=>{})));
async function medReminders(m){
  const ids=[],now=new Date(),step=m.freq==="weekly"?7:1;
  for(const t of m.times){
    const d=new Date((m.freq==="weekly"?m.start:(m.start>today()?m.start:today()))+"T"+t);
    while(d<now)d.setDate(d.getDate()+step);
    if(m.end&&dstr(d)>m.end)continue;
    const id=await mkRem({reminder_type:"medication",title:m.name,medicine_name:m.name,dosage:m.dose||null,food_instruction:m.food||null,description:m.note||null,scheduled_at:dtloc(d),recurrence:m.freq==="weekly"?"weekly":"daily"});
    if(id!=null)ids.push(id);
  }
  return ids;
}
// When a medicine's end date has passed, its repeating reminders are cancelled automatically
async function cleanup(){
  if(!storedId)return;let ch=false;
  for(const m of meds)if(m.end&&m.end<today()&&m.rids&&m.rids.length){await cancelRem(m.rids);m.rids=[];ch=true}
  if(ch)save(K.m,meds);
}

// ---- medication form ----
function addTime(v){
  const r=document.createElement("div");r.className="tr";
  r.innerHTML='<input type="time" required value="'+v+'"><button type="button" class="ibt no" title="Delete" aria-label="Delete"><svg viewBox="0 0 24 24" aria-hidden="true">'+ICONS.trash+'</svg></button>';
  r.querySelector("button").onclick=()=>r.remove();$("mTimes").appendChild(r);
}
const setTimes=a=>{$("mTimes").innerHTML="";a.forEach(addTime)};
const fz=()=>{const f=$("mFreq").value;$("mTimesWrap").hidden=f==="asneeded";$("mAddTime").hidden=f!=="custom"};
$("mFreq").onchange=()=>{setTimes(FQ[$("mFreq").value][1]);fz()};
$("mAddTime").onclick=()=>addTime("12:00");
$("mStart").onchange=()=>{$("mEnd").min=$("mStart").value};
function openMed(id){
  const m=meds.find(x=>x.id===id)||{name:"",dose:"",freq:"once",times:FQ.once[1],food:"",start:today(),end:"",note:"",rem:true};
  editM=id||null;$("mHead").textContent=id?"Edit medication":"Add medication";
  $("mName").value=m.name;$("mDose").value=m.dose||"";$("mFreq").value=m.freq;setTimes(m.times);fz();
  $("mFood").value=m.food||"";$("mStart").value=m.start;$("mEnd").min=m.start;$("mEnd").value=m.end||"";$("mNote").value=m.note||"";$("mRem").checked=m.rem!==false;
  $("mDlg").showModal();$("mName").focus();
}
$("mForm").onsubmit=async e=>{
  e.preventDefault();
  const fq=$("mFreq").value,tm=fq==="asneeded"?[]:[...new Set([...document.querySelectorAll("#mTimes input")].map(i=>i.value).filter(Boolean))].sort();
  if(fq!=="asneeded"&&!tm.length){toast("Add time");return}
  const rec={id:editM||nid(),name:$("mName").value.trim(),dose:$("mDose").value.trim(),freq:fq,times:tm,food:$("mFood").value,start:$("mStart").value,end:$("mEnd").value,note:$("mNote").value.trim(),rem:$("mRem").checked,rids:[]};
  const old=meds.find(x=>x.id===rec.id);if(old)await cancelRem(old.rids);
  let msg="Saved";
  if(rec.rem&&fq!=="asneeded"){
    if(!storedId)msg="Log in to set reminders.";
    else try{rec.rids=await medReminders(rec)}catch{msg="Saved, but reminders could not be created."}
  }
  meds=old?meds.map(x=>x.id===rec.id?rec:x):[...meds,rec];save(K.m,meds);
  $("mDlg").close();toast(msg);renderAll();loadReminders();
};

// ---- appointment form ----
function openAp(id){
  const a=appts.find(x=>x.id===id)||{title:"",doctor:"",date:today(),time:p2((new Date().getHours()+1)%24)+":00",loc:"",note:"",remind:"1d"};
  editA=id||null;$("aHead").textContent=id?"Edit appointment":"Add appointment";
  $("aTitle").value=a.title;$("aDoc").value=a.doctor||"";$("aDate").value=a.date;$("aTime").value=a.time;$("aLoc").value=a.loc||"";$("aRemind").value=a.remind||"none";$("aNote").value=a.note||"";
  $("aDlg").showModal();$("aTitle").focus();
}
$("aForm").onsubmit=async e=>{
  e.preventDefault();
  const rec={id:editA||nid(),title:$("aTitle").value.trim(),doctor:$("aDoc").value.trim(),date:$("aDate").value,time:$("aTime").value,loc:$("aLoc").value.trim(),note:$("aNote").value.trim(),remind:$("aRemind").value,rids:[]};
  const old=appts.find(x=>x.id===rec.id);if(old)await cancelRem(old.rids);
  let msg="Saved";
  if(rec.remind!=="none"){
    if(!storedId)msg="Log in to set reminders.";
    else try{
      const w=new Date(apDate(rec).getTime()-(rec.remind==="1h"?36e5:864e5));
      if(w>new Date()){const id=await mkRem({reminder_type:"appointment",title:rec.title,description:[rec.doctor,rec.loc].filter(Boolean).join(" · ")||null,scheduled_at:dtloc(w)});if(id!=null)rec.rids.push(id)}
    }catch{msg="Saved, but reminders could not be created."}
  }
  appts=old?appts.map(x=>x.id===rec.id?rec:x):[...appts,rec];save(K.a,appts);
  apTab=apDate(rec)>=new Date()?"up":"hist";[...$("apTabs").children].forEach(x=>x.classList.toggle("on",x.dataset.t===apTab));apTab=apDate(rec)>=new Date()?"up":"hist";[...$("apTabs").children].forEach(x=>x.classList.toggle("on",x.dataset.t===apTab));$("aDlg").close();toast(msg);renderAll();loadReminders();
};
function ics(a){
  const s=apDate(a),e=new Date(s.getTime()+36e5),f=d=>dstr(d).replace(/-/g,"")+"T"+p2(d.getHours())+p2(d.getMinutes())+"00",x=v=>String(v||"").replace(/[\\;,]/g,"\\$&").replace(/\n/g,"\\n");
  const txt=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//Diabetes AI Care//EN","BEGIN:VEVENT","UID:"+a.id+"@diabetes-ai-care","DTSTAMP:"+new Date().toISOString().replace(/[-:]/g,"").slice(0,15)+"Z","DTSTART:"+f(s),"DTEND:"+f(e),"SUMMARY:"+x(a.title),"LOCATION:"+x(a.loc),"DESCRIPTION:"+x([a.doctor,a.note].filter(Boolean).join(" - ")),"END:VEVENT","END:VCALENDAR"].join("\r\n");
  const l=document.createElement("a");l.href=URL.createObjectURL(new Blob([txt],{type:"text/calendar"}));l.download="appointment.ics";l.click();URL.revokeObjectURL(l.href);
}
async function del(w,id){
  if(!confirm(tr("Delete this item and its reminders?")))return;
  const x=(w==="m"?meds:appts).find(y=>y.id===id);if(x)await cancelRem(x.rids);
  if(w==="m"){meds=meds.filter(y=>y.id!==id);save(K.m,meds)}else{appts=appts.filter(y=>y.id!==id);save(K.a,appts)}
  toast("Deleted");renderAll();loadReminders();
}

// ---- events ----
document.querySelectorAll("[data-close]").forEach(b=>b.onclick=()=>b.closest("dialog").close());
$("tabs").onclick=e=>{const b=e.target.closest("button");if(b)setTab(b.dataset.t)};
$("apTabs").onclick=e=>{const b=e.target.closest("button");if(!b)return;apTab=b.dataset.t;[...$("apTabs").children].forEach(x=>x.classList.toggle("on",x===b));renderAppts()};
$("addMed").onclick=()=>openMed();$("qMed").onclick=()=>{setTab("med");openMed()};
$("addAppt").onclick=()=>openAp();$("qAppt").onclick=()=>{setTab("appt");openAp()};
$("medList").onclick=e=>{const b=e.target.closest("button[data-a]");if(!b)return;b.dataset.a==="edit"?openMed(b.dataset.id):del("m",b.dataset.id)};
$("apList").onclick=e=>{
  const b=e.target.closest("button[data-a]");if(!b)return;
  if(b.dataset.a==="edit")openAp(b.dataset.id);else if(b.dataset.a==="del")del("a",b.dataset.id);else ics(appts.find(x=>x.id===b.dataset.id));
};
$("todayList").onclick=e=>{
  const b=e.target.closest(".tick");if(!b)return;
  const d=today(),k=b.dataset.k;taken[d]=taken[d]||{};
  if(taken[d][k])delete taken[d][k];else taken[d][k]=1;
  const old=dstr(new Date(Date.now()-60*864e5));Object.keys(taken).forEach(x=>{if(x<old)delete taken[x]});
  save(K.t,taken);renderStats();renderToday();
};
function toggleMed(){$("medFields").hidden=$("reminderType").value!=="medication"}
$("reminderType").onchange=toggleMed;
$("qRem").onclick=()=>{
  if(!storedId){toast("Log in to set reminders.");return}
  $("reminderForm").reset();$("reminderType").value=tab==="appt"?"appointment":"medication";$("rDlg").showModal();toggleMed();
};
async function loadName(){
  if(!storedId)return;
  try{const r=await fetch("/api/profile/"+storedId);const p=await r.json();if(p.name){$("uname").textContent=p.name;$("av").textContent=p.name[0].toUpperCase()}}catch{}
}
'''

INIT_JS = r'''
renderAll();setTab(tab);cleanup().finally(loadReminders);loadName();pushState();applyLang();'''

page = (head + EXTRA_CSS + "</style>\n</head>\n<body>\n<div class=\"app\">\n" + aside + "\n\n<main>\n" + header + "\n\n" +
        PAGE_HTML.replace("{{REM_CARD}}", rem_card) + "\n</main>\n</div>\n\n" + DIALOGS + "\n\n" + rem_dlg +
        '\n<div id="toast" role="status"></div>\n\n<script>\n' + lang_js + "\n" + NEW_JS + "\n" + rem_js + "\n" + push_js +
        INIT_JS + "\n</script>\n</body>\n</html>\n")
out = path.parent / "medications-appointments.html"
out.write_text(page, encoding="utf-8")
print("\nDone. Wrote", path.name, "(backup: monitoring.backup.html) and", out.name)
print("Remember to add a route for /medications-appointments in your backend.")
