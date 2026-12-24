#!/usr/bin/env python3
"""
Usage:  python add_pdf_download.py [path/to/monitoring.html]

Makes "Download Data" on the Monitoring page produce a PDF report
(summary cards, glucose trend chart, readings table) instead of a CSV file.
Backs up the original to monitoring.before_pdf.html first. Safe to run twice.
"""
import sys, pathlib

path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "frontend/monitoring.html")
src = path.read_text(encoding="utf-8")
if "/* PDF-DOWNLOAD */" in src:
    sys.exit("Already added - nothing to do.")
if "</body>" not in src or 'id="qCsv"' not in src:
    sys.exit("This does not look like monitoring.html (no Download Data button found).")

BLOCK = r'''<script>
/* PDF-DOWNLOAD */
// Download Data -> PDF report. Replaces the old CSV download.
(function(){
const JS="https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js",AT="https://cdnjs.cloudflare.com/ajax/libs/jspdf-autotable/3.8.2/jspdf.plugin.autotable.min.js";
const load=src=>new Promise((ok,no)=>{const s=document.createElement("script");s.src=src;s.onload=ok;s.onerror=no;document.head.appendChild(s)});
const clean=s=>String(s==null?"":s).replace(/[^\x20-\x7E\xA0-\xFF]/g,"?");
const dtf=d=>d.toLocaleString("en-GB",{day:"2-digit",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit",hour12:false});
function mealTxt(e){
  const t=ts(e.timestamp).getTime();let b=null;
  mealsList.forEach(x=>{const d=t-ts(x.eaten_at).getTime();if(d>=36e5&&d<=108e5&&(!b||d<b.d))b={d,x}});
  if(!b)return "-";const s=b.x.meal_type+" - "+b.x.description;return s.length>44?s.slice(0,44)+"...":s;
}
$("qCsv").onclick=async()=>{
  if(!entries.length){toast("No data to download.");return}
  try{
    if(!(window.jspdf&&window.jspdf.jsPDF))await load(JS);
    if(!(new window.jspdf.jsPDF()).autoTable)await load(AT);
  }catch{toast("Could not load the PDF tool. Check your internet connection.");return}
  try{
    const {jsPDF}=window.jspdf,doc=new jsPDF({unit:"mm",format:"a4"}),W=210,M=14;
    doc.setFont("helvetica","bold");doc.setFontSize(18);doc.setTextColor(40,120,248);doc.text("Diabetes AI Care",M,18);
    doc.setFontSize(13);doc.setTextColor(16,37,77);doc.text("Health Monitoring Report",M,26);
    doc.setFont("helvetica","normal");doc.setFontSize(9);doc.setTextColor(91,111,150);
    doc.text(clean($("uname").textContent)+"   |   Generated "+dtf(new Date()),M,32);
    // summary cards (same values and statuses as the website)
    const g=entries[0],v=vitals||{},gv=g?Number(g.glucose):null;
    const hy=v.hydration==null?["-"]:v.hydration<30?["Alert"]:(v.hydration<45||v.hydration>90)?["Check"]:["Good"];
    const cards=[
      ["Latest Glucose",gv,"mg/dL",gStat(gv),[238,245,255],[40,120,248]],
      ["Heart Rate",v.heart_rate,"bpm",rStat(v.heart_rate,40,130,50,110),[255,241,243],[224,71,91]],
      ["Temperature",v.temperature,"\xB0C",rStat(v.temperature,35,39,36,37.8),[244,240,255],[122,90,248]],
      ["Hydration",v.hydration,"%",hy,[237,250,247],[14,159,138]]];
    const cw=(W-2*M-12)/4;
    cards.forEach((c,i)=>{
      const x=M+i*(cw+4);
      doc.setFillColor(c[4][0],c[4][1],c[4][2]);doc.roundedRect(x,38,cw,26,3,3,"F");
      doc.setFont("helvetica","normal");doc.setFontSize(8);doc.setTextColor(91,111,150);doc.text(c[0],x+4,45);
      doc.setFont("helvetica","bold");doc.setFontSize(14);doc.setTextColor(16,37,77);doc.text((c[1]==null?"-":String(c[1]))+" "+c[2],x+4,54);
      doc.setFontSize(8);doc.setTextColor(c[5][0],c[5][1],c[5][2]);doc.text(c[3][0]==="\u2014"?"-":c[3][0],x+4,60);
    });
    // glucose trend chart, taken from the chart on the page
    let y=74;
    const cvs=$("cv");
    if(pts.length&&cvs.width&&cvs.height){
      doc.setFont("helvetica","bold");doc.setFontSize(11);doc.setTextColor(16,37,77);doc.text("Glucose Trend (last "+days+" days)",M,y);
      const iw=W-2*M,ih=Math.min(70,iw*cvs.height/cvs.width);
      doc.addImage(cvs.toDataURL("image/png"),"PNG",M,y+3,iw,ih);
      y+=ih+12;
    }
    doc.setFont("helvetica","bold");doc.setFontSize(11);doc.setTextColor(16,37,77);doc.text("Readings",M,y);
    doc.autoTable({
      startY:y+3,
      head:[["Date & time","Glucose (mg/dL)","Type","Status","After meal"]],
      body:entries.map(e=>[dtf(ts(e.timestamp)),e.glucose,e.source==="simulated"?"Demo":"Manual",gStat(Number(e.glucose))[0],clean(mealTxt(e))]),
      styles:{fontSize:8.5,cellPadding:2.2,textColor:[16,37,77]},
      headStyles:{fillColor:[40,120,248],textColor:255},
      alternateRowStyles:{fillColor:[246,249,255]},
      margin:{left:M,right:M,bottom:18},
      didParseCell:d=>{
        if(d.section==="body"&&d.column.index===3){
          const s=String(d.cell.raw);d.cell.styles.fontStyle="bold";
          d.cell.styles.textColor=s==="Normal"?[12,122,95]:/^Very/.test(s)?[179,40,61]:[154,98,0];
        }
      }
    });
    const n=doc.internal.getNumberOfPages();
    for(let i=1;i<=n;i++){
      doc.setPage(i);doc.setFont("helvetica","normal");doc.setFontSize(8);doc.setTextColor(91,111,150);
      doc.text("Tracking aid only. Follow your doctor's advice.",M,290);doc.text("Page "+i+" of "+n,W-M,290,{align:"right"});
    }
    doc.save("diabetes-report-"+new Date().toISOString().slice(0,10)+".pdf");
  }catch(e){console.error(e);toast("Could not create the PDF.")}
};
})();
</script>
'''

backup = path.with_name("monitoring.before_pdf.html")
backup.write_text(src, encoding="utf-8")
i = src.rindex("</body>")
path.write_text(src[:i] + BLOCK + src[i:], encoding="utf-8")
print("Done. Backup saved as", backup.name)
