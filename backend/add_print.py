#!/usr/bin/env python3
"""
Usage:  python add_print_report.py [path/to/monitoring.html]

"Download Data" now opens the browser's Save-as-PDF dialog with the Monitoring
page laid out exactly as on the website (summary cards, glucose chart, ALL
readings, AI suggestions) without the sidebar, top bar and buttons.
If the earlier jsPDF version (add_pdf_download.py) is present it is removed first.
Backs up to monitoring.before_print.html. Safe to run twice.
"""
import sys, pathlib

path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "frontend/monitoring.html")
src = path.read_text(encoding="utf-8")
if "/* PRINT-REPORT */" in src:
    sys.exit("Already added - nothing to do.")
if "</body>" not in src or 'id="qCsv"' not in src:
    sys.exit("This does not look like monitoring.html (no Download Data button found).")

BLOCK = r'''<style>
/* PRINT-REPORT */
#printChart,#printHead{display:none}
@media print{
  @page{size:A4;margin:10mm}
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
  body{background:#fff}
  .side,.top,#range,#all,#tip,#toast,dialog,.card:has(.qa){display:none!important}
  .app{display:block}
  .page{padding:0}
  .grid{display:block}
  .col{display:block}
  .col>*{margin-bottom:12px}
  .card{box-shadow:none;break-inside:avoid}
  .stats{grid-template-columns:repeat(4,1fr);gap:8px}
  .stat{padding:10px}.stat .v{font-size:22px;margin:8px 0 6px}
  .chart{height:auto}
  #cv{display:none}
  #printChart{display:block;width:100%;height:auto}
  #printHead{display:block;margin:0 0 10px;padding-bottom:8px;border-bottom:2px solid #2878f8;color:#5b6f96;font-size:12px}
  #printHead b{color:#2878f8;font-size:18px;margin-right:8px}
  .card:has(table){break-inside:auto}
  tr{break-inside:avoid}
}
</style>
<script>
// Download Data -> PDF (via the browser's Save as PDF), same look as the page
(function(){
const head=document.createElement("div");head.id="printHead";
document.querySelector(".page").prepend(head);
$("qCsv").onclick=async()=>{
  if(!entries.length){toast("No data to download.");return}
  const cvs=$("cv");let img=$("printChart");
  if(!img){img=document.createElement("img");img.id="printChart";img.alt="";cvs.parentNode.appendChild(img)}
  img.src=cvs.toDataURL("image/png");
  head.innerHTML="<b>Diabetes AI Care</b>"+tr("Health Monitoring")+" &middot; "+$("uname").textContent+" &middot; "+new Date().toLocaleString(LOC[lang]||[]);
  const oldTitle=document.title,oldAll=showAll;
  showAll=true;renderRows();
  document.title="Diabetes-AI-Care-Report-"+new Date().toISOString().slice(0,10);
  try{await img.decode()}catch{}
  const done=()=>{document.title=oldTitle;showAll=oldAll;renderRows();removeEventListener("afterprint",done)};
  addEventListener("afterprint",done);
  window.print();
};
})();
</script>
'''

old_marker = "/* PDF-DOWNLOAD */"
if old_marker in src:
    m = src.index(old_marker)
    a = src.rindex("<script>", 0, m)
    b = src.index("</script>", m) + len("</script>")
    if src[b:b + 1] == "\n":
        b += 1
    src = src[:a] + src[b:]
    print("Removed the earlier jsPDF version.")

backup = path.with_name("monitoring.before_print.html")
backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
i = src.rindex("</body>")
path.write_text(src[:i] + BLOCK + src[i:], encoding="utf-8")
print("Done. Backup saved as", backup.name)
