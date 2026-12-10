"""Readable, source-linked laboratory reports. Values come from the current case."""
import io
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.graphics.shapes import Drawing, Rect, Line, String

INK=colors.HexColor('#183331'); TEAL=colors.HexColor('#087e70'); MUTED=colors.HexColor('#536c68'); PALE=colors.HexColor('#eaf3f0')
styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='AxiomTitle',parent=styles['Title'],fontSize=21,leading=26,textColor=INK,spaceAfter=12))
styles.add(ParagraphStyle(name='AxiomHeading',parent=styles['Heading2'],fontSize=12,leading=16,textColor=TEAL,spaceBefore=14,spaceAfter=7,keepWithNext=True))
styles.add(ParagraphStyle(name='AxiomBody',parent=styles['BodyText'],fontSize=9,leading=13,textColor=INK,spaceAfter=5,wordWrap='CJK'))
styles.add(ParagraphStyle(name='AxiomSmall',parent=styles['BodyText'],fontSize=7.5,leading=10,textColor=INK,wordWrap='CJK'))
styles.add(ParagraphStyle(name='AxiomHeadCell',parent=styles['BodyText'],fontSize=7.5,leading=10,textColor=colors.white))

def text(value): return escape(str(value if value is not None else 'Not specified'))
def paragraph(value,style='AxiomBody'): return Paragraph(text(value),styles[style])
def pretty(value): return str(value or 'Not available').replace('_',' ')

def make_report(case, result, evidence, timeline, history, custody, generated_at, detailed=True):
 out=io.BytesIO(); doc=SimpleDocTemplate(out,pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=22*mm,bottomMargin=18*mm,title='AxiomDFIR investigation report')
 story=[]
 def heading(title): story.append(Paragraph(text(title),styles['AxiomHeading']))
 def body(value): story.append(paragraph(value))
 def table(headers,rows,widths):
  if not rows: body('No records available.'); return
  data=[[paragraph(v,'AxiomHeadCell') for v in headers]]+[[paragraph(v,'AxiomSmall') for v in row] for row in rows]
  t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT',splitByRow=1)
  t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),TEAL),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,PALE]),('LINEBELOW',(0,0),(-1,0),.4,TEAL),('BOTTOMPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),6)])); story.append(t)
 def footer(canvas, document):
  canvas.saveState(); canvas.setStrokeColor(colors.HexColor('#c7d8d3')); canvas.line(18*mm,15*mm,192*mm,15*mm); canvas.setFillColor(MUTED); canvas.setFont('Helvetica',8); canvas.drawString(18*mm,10*mm,'AxiomDFIR | Local laboratory investigation'); canvas.drawRightString(192*mm,10*mm,str(document.page)); canvas.restoreState()
 story.append(paragraph('AXIOMDFIR  /  FORENSIC INVESTIGATION','AxiomTitle'))
 body('Detailed forensic report' if detailed else 'Investigation summary report')
 review=case.get('review'); state='Reviewed' if review and review.get('fresh',True) else 'Draft - review outdated' if review else 'Draft - not reviewed'
 body(f"Case: {case['name']} | {state} | Generated: {generated_at}")
 heading('Case information'); metadata=case.get('case_metadata',{}); scope=metadata.get('scope',{})
 for title,value in [('Case ID',case['id']),('Description',case['description']),('Investigator',metadata.get('investigator')),('Severity',metadata.get('severity')),('Scope',', '.join(f'{k}: {v}' for k,v in scope.items() if v) or 'Not specified')]: body(f'{title}: {value or "Not specified"}')
 heading('Executive summary'); lead=result.get('leading_hypothesis'); tied=result.get('leading_hypotheses',[])
 body(f"Investigation status: {pretty(result['status'])}. " + (f'Leading model explanation: {pretty(lead)}.' if lead else f"No unique leading explanation. Equally supported: {', '.join(map(pretty,tied))}." if tied else 'No informative observations establish a leading explanation.'))
 body(f"Entropy: {result['entropy_bits']:.3f} bits. Support is model-dependent and is not a probability of guilt.")
 heading('Evidence inventory'); table(['File / category','Integrity','Source / collector'],[[e['original_filename']+' / '+pretty(e['source_type']),e['integrity_status'],e['metadata'].get('source_description','')+' / '+e['metadata'].get('collector','')] for e in evidence],[70*mm,31*mm,73*mm])
 heading('Hypothesis evaluation'); table(['Explanation','Model support'],[[pretty(h),f'{p*100:.2f}%'] for h,p in result['posterior'].items()],[120*mm,54*mm])
 heading('Evidence reasoning matrix'); table(['Observation','Account','Insider','Backup','Contradiction'],[[pretty(row['outcome'])]+[f"{row['likelihoods'][name]:.2f}" for name in ('account_compromise','insider_misuse','authorized_backup')]+['Yes' if row['contradiction'] else 'No'] for row in result.get('matrix',[])],[70*mm,20*mm,20*mm,20*mm,44*mm])
 heading('Forensic findings');
 for finding in result.get('findings',[]): body(f"{finding['title']} - evidence: {', '.join(finding['evidence_ids']) or 'none'}; events: {', '.join(finding['event_ids']) or 'none'}")
 if not result.get('findings'): body('No informative findings are available.')
 heading('Contradictions and next evidence');
 for row in result.get('matrix',[]):
  if row.get('contradiction'): body(f"Potential contradiction: {pretty(row['outcome'])} favors {', '.join(pretty(x) for x in row.get('favored_hypotheses',[])) or pretty(row['favored_hypothesis'])}.")
 for item in result.get('recommendations',[]):
  risk=item.get('potential_contradiction_risk'); risk_text=f'{risk*100:.1f}%' if risk is not None else 'unavailable without a unique leader'
  body(f"{pretty(item['source_type'])}: expected information gain {item['information_gain_bits']:.3f} bits; modeled cost {item['estimated_cost_minutes']} minutes; potential contradiction risk {risk_text}.")
 if not result.get('recommendations'): body('No eligible unexamined evidence source is currently recommended.')
 heading('Response and investigator conclusion'); response=case.get('response')
 if response:
  body(f"Response priority: {response.get('priority')} ({'current' if response.get('fresh',True) else 'outdated'}).")
  for i,action in enumerate(response.get('actions',[])):
   entry=response.get('checklist',{}).get(str(i),{}); body('- '+action+' | '+pretty(entry.get('status','pending'))+' | '+entry.get('notes',''))
 else: body('No response plan recorded.')
 if review:
  body(f"Review: {pretty(review.get('conclusion'))} ({'current' if review.get('fresh',True) else 'outdated'}). Notes: {review.get('notes','')}")
  if review.get('disagreement_justification'): body('Model disagreement: '+review['disagreement_justification'])
  if review.get('contradiction_acknowledgment'): body('Contradiction acknowledgment: '+review['contradiction_acknowledgment'])
  if review.get('supporting_evidence_ids'): body('Supporting evidence: '+', '.join(review['supporting_evidence_ids']))
 else: body('No investigator-reviewed conclusion recorded.')
 heading('Methodology and limitations');
 for limitation in result['limitations']: body('- '+limitation)
 body('Custody history is basic documentation, not a tamper-proof legal chain of custody. Recommendations are advisory. A documented backup authorization is not independently authenticated.')
 if detailed:
  heading('Reconstructed timeline'); table(['Timestamp (UTC)','Source / event','Reference / integrity'],[[e['timestamp_utc'],pretty(e['source_type'])+' / '+e['details'].get('event_id',''),e['raw_reference']+' / '+('valid' if e['valid'] else 'invalid')] for e in timeline],[48*mm,65*mm,61*mm])
  heading('Evidence relationships'); body('All recorded associations below are source-linked; shared attributes do not establish causation.')
  diagram_events=[e for e in timeline if e['valid'] and e['details'].get('hostname')]
  if diagram_events:
   body('All event-to-host associations are shown below. The table additionally lists other recorded attributes and source references.')
   for offset in range(0,len(diagram_events),6):
    group=diagram_events[offset:offset+6]; drawing=Drawing(490,len(group)*30+12)
    for index,event in enumerate(group):
     y=len(group)*30-index*30-14
     drawing.add(Rect(0,y-7,130,20,fillColor=PALE,strokeColor=TEAL)); drawing.add(String(5,y,str(event['details'].get('event_id',event['id']))[:20],fontSize=8,fillColor=INK))
     drawing.add(Line(130,y+3,240,y+3,strokeColor=TEAL)); drawing.add(Rect(240,y-7,180,20,fillColor=PALE,strokeColor=TEAL)); drawing.add(String(245,y,str(event['details']['hostname'])[:28],fontSize=8,fillColor=INK))
    story.append(drawing)
  association_rows=[]
  for event in timeline:
   if not event['valid']: continue
   event_label=event['details'].get('event_id',event['id'])
   for key in ('hostname','username','source_ip','destination_ip','session_id','file_name','job_id'):
    if event['details'].get(key): association_rows.append([event_label,pretty(key),event['details'][key]])
   for ref in event.get('source_references',[]):
    if ref.get('valid'): association_rows.append([event_label,'source evidence',ref['evidence_id']+' / '+ref['raw_reference']])
  table(['Event','Recorded relationship','Value'],association_rows,[38*mm,53*mm,83*mm])
  heading('Investigation history'); table(['Timestamp','Status / model support / entropy'],[[h['timestamp'],pretty(h['result']['status'])+' / '+', '.join(f'{pretty(k)} {v*100:.1f}%' for k,v in h['result']['posterior'].items())+f" / {h['result']['entropy_bits']:.3f} bits"] for h in history],[48*mm,126*mm])
  heading('Prior investigator reviews');
  for item in metadata.get('review_history',[]): body(f"{item.get('timestamp','')} - {pretty(item.get('conclusion'))} - {item.get('notes','')} ({'current' if item.get('fresh',True) else 'outdated'})")
  if not metadata.get('review_history'): body('No previous reviews recorded.')
  heading('Evidence hashes and provenance');
  for e in evidence:
   body(f"Source: {e['metadata'].get('source_description','Not documented')} | Collector: {e['metadata'].get('collector','Not documented')} | Acquisition: {e['metadata'].get('acquisition_method','Not documented')} | Provenance: {e['metadata'].get('provenance_notes') or 'Not documented'}")
   body(f"{e['original_filename']} | Reference SHA-256: {e['sha256']} | Current: {e.get('current_sha256') or 'Unavailable'} | Last verified: {e.get('verified_at') or 'Unknown'} | {e['integrity_status']}")
  heading('Custody history'); table(['Timestamp / action','Evidence / actor','Details'],[[x['timestamp']+' / '+x['action'],x['evidence_id']+' / '+x['performed_by'],x['details']] for x in custody],[62*mm,67*mm,45*mm])
 doc.build(story,onFirstPage=footer,onLaterPages=footer); out.seek(0); return out
