"""Readable, source-linked academic forensic reports via ReportLab Platypus."""
import io
import re
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    LongTable,
    TableStyle,
)
from reportlab.graphics.shapes import Drawing, Rect, Line, String, PolyLine

# Shared chart & document palette aligned with Graphite & Mineral Teal
INK = colors.HexColor('#182026')
TEAL = colors.HexColor('#1F7A6B')
ACCENT_BARS = {
    'account_compromise': colors.HexColor('#3B9E8C'),
    'insider_misuse': colors.HexColor('#5A7FA3'),
    'authorized_backup': colors.HexColor('#C29243'),
}
MUTED = colors.HexColor('#53616C')
PALE = colors.HexColor('#F1F5F6')
BORDER = colors.HexColor('#CBD5DA')
WARN_BG = colors.HexColor('#FDF5E7')
DANGER = colors.HexColor('#B84A4A')

_base = getSampleStyleSheet()
STYLES = {
    'Title': ParagraphStyle(
        name='AxiomTitle',
        parent=_base['Title'],
        fontSize=19,
        leading=24,
        textColor=INK,
        spaceAfter=4,
        alignment=0,
    ),
    'Subtitle': ParagraphStyle(
        name='AxiomSubtitle',
        parent=_base['BodyText'],
        fontSize=10.5,
        leading=14,
        textColor=MUTED,
        spaceAfter=10,
    ),
    'Heading': ParagraphStyle(
        name='AxiomHeading',
        parent=_base['Heading2'],
        fontSize=12.5,
        leading=17,
        textColor=TEAL,
        spaceBefore=12,
        spaceAfter=5,
        keepWithNext=False,
    ),
    'Subheading': ParagraphStyle(
        name='AxiomSubheading',
        parent=_base['Heading3'],
        fontSize=10.5,
        leading=14,
        textColor=INK,
        spaceBefore=7,
        spaceAfter=3,
        keepWithNext=False,
    ),
    'Body': ParagraphStyle(
        name='AxiomBody',
        parent=_base['BodyText'],
        fontSize=10.5,
        leading=14.5,
        textColor=INK,
        spaceAfter=5,
    ),
    'Mono': ParagraphStyle(
        name='AxiomMono',
        parent=_base['BodyText'],
        fontName='Courier',
        fontSize=8.5,
        leading=11.5,
        textColor=INK,
        spaceAfter=4,
        wordWrap='CJK',
    ),
    'Cell': ParagraphStyle(
        name='AxiomCell',
        parent=_base['BodyText'],
        fontSize=9,
        leading=12,
        textColor=INK,
    ),
    'CellMono': ParagraphStyle(
        name='AxiomCellMono',
        parent=_base['BodyText'],
        fontName='Courier',
        fontSize=8,
        leading=10.5,
        textColor=INK,
        wordWrap='CJK',
    ),
    'HeadCell': ParagraphStyle(
        name='AxiomHeadCell',
        parent=_base['BodyText'],
        fontSize=9,
        leading=12,
        textColor=colors.white,
        wordWrap='CJK',
    ),
}


def safe_text(value) -> str:
    return escape(str(value if value is not None and value != '' else 'Not specified'))


def p(value, style='Body') -> Paragraph:
    return Paragraph(safe_text(value), STYLES[style])


def p_markup(markup, style='Body') -> Paragraph:
    return Paragraph(markup, STYLES[style])


def pretty(value) -> str:
    return str(value or 'Not available').replace('_', ' ')


def _case_ref(case: dict) -> str:
    slug = re.sub(r'[^A-Za-z0-9]+', '-', case.get('name', 'CASE')).strip('-').upper()[:20]
    short = str(case.get('id', '0000')).split('-')[0].upper()
    return f'{slug or "CASE"}-{short}'


def _ev_display_map(evidence: list[dict]) -> dict[str, str]:
    return {
        e['id']: e.get('display_id') or f'EVD-{idx:03d}'
        for idx, e in enumerate(evidence, 1)
    }


def _short_cell(value, limit=180) -> str:
    s = str(value if value is not None and value != '' else '—')
    return s if len(s) <= limit else s[:limit] + '… (full text in section narrative)'


def _build_table(headers, rows, widths, mono_cols=()):
    if not rows:
        return p('No records available.')
    header_row = [p(h, 'HeadCell') for h in headers]
    body_rows = [
        [p(cell, 'CellMono' if idx in mono_cols else 'Cell') for idx, cell in enumerate(row)]
        for row in rows
    ]
    tbl = LongTable([header_row] + body_rows, colWidths=widths, repeatRows=1, hAlign='LEFT', splitByRow=1)
    tbl.setStyle(
        TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), TEAL),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, PALE]),
            ('LINEBELOW', (0, 0), (-1, 0), 0.6, TEAL),
            ('GRID', (0, 0), (-1, -1), 0.25, BORDER),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (-1, -1), 5),
            ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ])
    )
    return tbl


def _probability_chart(posterior: dict) -> Drawing:
    d = Drawing(470, 95)
    d.add(String(0, 82, 'Competing Hypothesis Posterior Support (Illustrative Model)', fontName='Helvetica-Bold', fontSize=9.5, fillColor=INK))
    y = 58
    for hyp, prob in posterior.items():
        bar_w = max(1, prob * 250)
        d.add(String(0, y + 4, pretty(hyp).title(), fontName='Helvetica', fontSize=9, fillColor=INK))
        d.add(Rect(135, y + 1, 250, 11, fillColor=PALE, strokeColor=BORDER, strokeWidth=0.5))
        d.add(Rect(135, y + 1, bar_w, 11, fillColor=ACCENT_BARS.get(hyp, TEAL), strokeColor=None))
        d.add(String(395, y + 4, f'{prob * 100:.2f}%', fontName='Courier', fontSize=8.5, fillColor=INK))
        y -= 22
    return d


def _entropy_chart(history: list[dict]) -> Drawing | None:
    if len(history) < 1:
        return None
    d = Drawing(470, 115)
    d.add(String(0, 102, 'Shannon Entropy Progression Across Recorded Iterations (bits)', fontName='Helvetica-Bold', fontSize=9.5, fillColor=INK))
    ox, oy, w, h = 42, 20, 405, 72
    d.add(Line(ox, oy, ox + w, oy, strokeColor=MUTED, strokeWidth=0.75))
    d.add(Line(ox, oy, ox, oy + h, strokeColor=MUTED, strokeWidth=0.75))
    for tick in (0.0, 0.8, 1.585):
        ty = oy + (tick / 1.6) * h
        d.add(Line(ox - 3, ty, ox + w, ty, strokeColor=BORDER, strokeWidth=0.4))
        d.add(String(4, ty - 3, f'{tick:.2f}', fontName='Courier', fontSize=7.5, fillColor=MUTED))
    pts = []
    n = len(history)
    for i, item in enumerate(history):
        ent = min(1.6, max(0.0, float(item['result'].get('entropy_bits', 0))))
        px = ox + (w * 0.5 if n == 1 else (i / (n - 1)) * w)
        py = oy + (ent / 1.6) * h
        pts.extend([px, py])
        d.add(Rect(px - 2.5, py - 2.5, 5, 5, fillColor=TEAL, strokeColor=INK, strokeWidth=0.4))
        d.add(String(px - 4, oy - 11, f'#{i + 1}', fontName='Courier', fontSize=7.5, fillColor=MUTED))
    if len(pts) >= 4:
        d.add(PolyLine(pts, strokeColor=TEAL, strokeWidth=1.6))
    return d


def _entity_summary_diagram(timeline: list[dict]) -> Drawing | None:
    """Render one concise entity-level relationship overview from valid relevant events."""
    valid_rel = [e for e in timeline if e.get('valid') and e.get('relevance_level') != 'background']
    if not valid_rel:
        return None
    accounts = sorted({e['details'].get('username') for e in valid_rel if e['details'].get('username')})[:4]
    hosts = sorted({e['details'].get('hostname') for e in valid_rel if e['details'].get('hostname')})[:4]
    targets = sorted({
        *(e['details'].get('destination_ip') for e in valid_rel if e['details'].get('destination_ip')),
        *(e['details'].get('file_name') for e in valid_rel if e['details'].get('file_name')),
    })[:4]
    if not hosts:
        return None
    rows = max(len(accounts), len(hosts), len(targets), 1)
    height = rows * 26 + 34
    d = Drawing(470, height)
    d.add(String(0, height - 12, 'Entity-Level Forensic Relationship Summary (Relevant Valid Records)', fontName='Helvetica-Bold', fontSize=9.5, fillColor=INK))

    def draw_col(items, x, header):
        d.add(String(x, height - 26, header, fontName='Helvetica-Bold', fontSize=8, fillColor=MUTED))
        coords = {}
        for idx, val in enumerate(items):
            y = height - 48 - idx * 24
            d.add(Rect(x, y, 125, 18, fillColor=PALE, strokeColor=TEAL, strokeWidth=0.7))
            d.add(String(x + 5, y + 5, str(val)[:20], fontName='Courier', fontSize=8, fillColor=INK))
            coords[val] = (x, y + 9)
        return coords

    acc_xy = draw_col(accounts, 0, 'Accounts')
    host_xy = draw_col(hosts, 170, 'Hosts')
    tgt_xy = draw_col(targets, 340, 'Files / Destinations')

    drawn = set()
    for e in valid_rel:
        det = e['details']
        u, h = det.get('username'), det.get('hostname')
        t = det.get('destination_ip') or det.get('file_name')
        if u in acc_xy and h in host_xy and (u, h) not in drawn:
            drawn.add((u, h))
            d.add(Line(acc_xy[u][0] + 125, acc_xy[u][1], host_xy[h][0], host_xy[h][1], strokeColor=TEAL, strokeWidth=0.9))
        if h in host_xy and t in tgt_xy and (h, t) not in drawn:
            drawn.add((h, t))
            d.add(Line(host_xy[h][0] + 125, host_xy[h][1], tgt_xy[t][0], tgt_xy[t][1], strokeColor=MUTED, strokeWidth=0.9))
    return d


def _readable_scope(scope: dict) -> str:
    if not scope or not any(scope.values()):
        return 'unrestricted case scope'
    parts = []
    if scope.get('account'):
        parts.append(f"account {scope['account']}")
    if scope.get('target_hostname'):
        parts.append(f"host {scope['target_hostname']}")
    if scope.get('destination_ip'):
        parts.append(f"destination {scope['destination_ip']}")
    if scope.get('start_time') and scope.get('end_time'):
        parts.append(f"between {scope['start_time']} and {scope['end_time']}")
    elif scope.get('start_time'):
        parts.append(f"from {scope['start_time']}")
    elif scope.get('end_time'):
        parts.append(f"through {scope['end_time']}")
    return 'activity involving ' + ', '.join(parts)


def _executive_narrative(case, result, evidence, ev_map) -> list[str]:
    meta = case.get('case_metadata', {})
    scope = meta.get('scope', {})
    active_ev = [e for e in evidence if e.get('is_active', True)]
    verified_cats = sorted({pretty(e['source_type']) for e in active_ev if e['integrity_status'] == 'VERIFIED'})
    scope_desc = _readable_scope(scope)
    lead = result.get('leading_hypothesis')
    tied = result.get('leading_hypotheses', [])
    review = case.get('review')
    response = case.get('response')

    paras = []
    paras.append(
        f"This investigation ({case['name']}, ref {_case_ref(case)}) was initiated under {meta.get('severity', 'medium')} severity "
        f"concerning {scope_desc}. "
        f"{len(active_ev)} active evidence artifact(s) were registered across categories: "
        f"{', '.join(verified_cats) if verified_cats else 'none verified'}."
    )

    observed_findings = [f for f in result.get('findings', []) if f.get('status') == 'observed']
    if observed_findings:
        summary_bits = [f"{f['rule_id']} ({f['title']})" for f in observed_findings]
        paras.append(
            f"Deterministic rule evaluation identified {len(observed_findings)} informative source finding(s): "
            + '; '.join(summary_bits)
            + '.'
        )
    else:
        paras.append('No source category produced a definitive informative observation under current integrity and baseline rules.')

    if lead:
        support_pct = result['posterior'][lead] * 100
        paras.append(
            f"The categorical Bayesian model assigns highest support to {pretty(lead)} ({support_pct:.2f}%), "
            f"with Shannon entropy {result['entropy_bits']:.3f} bits and status {pretty(result['status'])}."
        )
    elif tied:
        paras.append(
            f"No unique leading explanation emerged; equally supported hypotheses are {', '.join(map(pretty, tied))} "
            f"(entropy {result['entropy_bits']:.3f} bits)."
        )
    else:
        paras.append(f"Observations remain insufficient to differentiate hypotheses (entropy {result['entropy_bits']:.3f} bits).")

    contras = [m for m in result.get('matrix', []) if m.get('contradiction')]
    if contras:
        paras.append(
            f"Active potential contradiction(s) detected: {', '.join(pretty(c['outcome']) for c in contras)}. "
            "Human disposition and supporting evidence evaluation are required before finalizing a supported conclusion."
        )

    if review:
        fresh_note = 'current' if review.get('fresh', True) else 'outdated due to subsequent case changes'
        basis = review.get('conclusion_basis')
        if basis == 'manual_investigator_interpretation':
            sel_sup = review.get('selected_hypothesis_support')
            sup_str = f" ({sel_sup * 100:.2f}% model support)" if sel_sup is not None else ''
            paras.append(
                f"Investigator review status ({fresh_note}): recorded as a manual investigator interpretation "
                f"({pretty(review.get('conclusion'))}{sup_str}), which disagrees with the Bayesian model and is NOT model-supported."
            )
        elif basis == 'model_supported':
            paras.append(f"Investigator review status ({fresh_note}): model-supported {pretty(review.get('conclusion'))}.")
        else:
            paras.append(f"Investigator review status ({fresh_note}): {pretty(review.get('conclusion'))}.")
    else:
        paras.append('No investigator-reviewed conclusion has been recorded yet; this report reflects preliminary model state.')

    if response:
        paras.append(f"Advisory incident response priority: {response.get('priority')} ({'current' if response.get('fresh', True) else 'outdated'}).")
    elif result.get('recommendations'):
        paras.append(f"Recommended next acquisition target: {pretty(result['recommendations'][0]['source_type'])}.")

    return paras


def make_report(case, result, evidence, timeline, history, custody, generated_at, detailed=True):
    out = io.BytesIO()
    case_ref = _case_ref(case)
    ev_map = _ev_display_map(evidence)
    review = case.get('review')
    if review and review.get('fresh', True):
        if review.get('conclusion_basis') == 'manual_investigator_interpretation':
            review_state = 'Manual disagreement (current)'
        elif review.get('conclusion_basis') == 'model_supported':
            review_state = 'Reviewed (model-supported)'
        else:
            review_state = 'Reviewed (current)'
    elif review:
        review_state = 'Draft — review outdated'
    else:
        review_state = 'Draft — not reviewed'
    synthetic_label = 'SYNTHETIC LABORATORY DATA' if case.get('scenario') or case.get('case_metadata', {}).get('synthetic') else 'LOCAL CASE RECORD'
    model_ver = result.get('model_version', '1.0.0')

    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=22 * mm,
        bottomMargin=18 * mm,
        title=f'AxiomDFIR {case_ref} Forensic Report',
    )

    def draw_chrome(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(BORDER)
        canvas.line(18 * mm, A4[1] - 16 * mm, 192 * mm, A4[1] - 16 * mm)
        canvas.setFillColor(MUTED)
        canvas.setFont('Helvetica', 7.5)
        canvas.drawString(18 * mm, A4[1] - 13.5 * mm, f'AxiomDFIR | {case_ref} | {review_state}')
        canvas.drawRightString(192 * mm, A4[1] - 13.5 * mm, f'{synthetic_label} | Model v{model_ver}')

        canvas.line(18 * mm, 14 * mm, 192 * mm, 14 * mm)
        canvas.drawString(18 * mm, 9.5 * mm, f'Generated {generated_at} | Local Academic Prototype')
        canvas.drawRightString(192 * mm, 9.5 * mm, f'Page {document.page}')
        canvas.restoreState()

    story = []
    story.append(p('AXIOMDFIR — FORENSIC INVESTIGATION REPORT', 'Title'))
    story.append(
        p(
            f"{'Detailed Forensic Report' if detailed else 'Investigation Summary Report'} · "
            f"Ref: {case_ref} · Rev: {result.get('assessment_revision', 'n/a')} · {review_state} · {synthetic_label}",
            'Subtitle',
        )
    )

    meta = case.get('case_metadata', {})
    scope = meta.get('scope', {})
    scope_str = ', '.join(f'{k}: {v}' for k, v in scope.items() if v) or 'Unrestricted'

    # 1. Case information
    story.append(p('1. Case Information', 'Heading'))
    story.append(
        _build_table(
            ['Field', 'Value'],
            [
                ['Case Reference / ID', f"{case_ref} ({case['id']})"],
                ['Case Name', case.get('name')],
                ['Investigator', meta.get('investigator') or 'Not specified'],
                ['Severity', str(meta.get('severity') or 'medium').upper()],
                ['Assessment Status / Revision', f"{pretty(result['status'])} (rev {result.get('assessment_revision', 'n/a')})"],
                ['Investigation Scope', scope_str],
                ['Data Designation', synthetic_label],
                ['Generated Timestamp', generated_at],
            ],
            [52 * mm, 122 * mm],
        )
    )
    if case.get('description'):
        story.append(Spacer(1, 5))
        story.append(p_markup(f"<b>Case Description:</b> {safe_text(case['description'])}", 'Body'))

    # 2. Executive summary
    story.append(p('2. Executive Summary', 'Heading'))
    for para in _executive_narrative(case, result, evidence, ev_map):
        story.append(p(para, 'Body'))

    # 3. Evidence inventory
    story.append(p('3. Evidence Inventory', 'Heading'))
    inv_rows = []
    for e in evidence:
        disp = ev_map[e['id']]
        lifecycle = 'Active' if e.get('is_active', True) else f"Superseded by {ev_map.get(e.get('superseded_by'), 'newer copy')}"
        inv_rows.append([
            disp,
            _short_cell(e['original_filename'], 60),
            pretty(e['source_type']),
            e['integrity_status'],
            lifecycle,
            str(e.get('event_count', '—')),
        ])
    story.append(_build_table(['Ref', 'Filename', 'Category', 'Integrity', 'Lifecycle', 'Events'], inv_rows, [20 * mm, 46 * mm, 28 * mm, 30 * mm, 34 * mm, 16 * mm], mono_cols=(0, 1, 5)))

    if detailed:
        # 4. Integrity and provenance (dedicated flowing blocks so long metadata & full SHA-256 never clip or overflow!)
        story.append(p('4. Integrity and Provenance', 'Heading'))
        if not evidence:
            story.append(p('No evidence items registered in this case.'))
        for e in evidence:
            disp = ev_map[e['id']]
            m = e.get('metadata', {})
            story.append(p(f"{disp} — {e['original_filename']} ({pretty(e['source_type'])}) [{e['integrity_status']}]", 'Subheading'))
            story.append(p_markup(f"<b>Registered SHA-256:</b> <font name='Courier' size='8.5'>{safe_text(e['sha256'])}</font>", 'Body'))
            story.append(p_markup(f"<b>Current SHA-256:</b> <font name='Courier' size='8.5'>{safe_text(e.get('current_sha256') or 'Unavailable')}</font>", 'Body'))
            story.append(p(f"Last Verified: {e.get('verified_at') or 'Unknown'} | Collector: {m.get('collector') or 'Not documented'} | Acquisition: {m.get('acquisition_method') or 'Not documented'}", 'Body'))
            story.append(p(f"Source Description: {m.get('source_description') or 'Not documented'}", 'Body'))
            story.append(p(f"Provenance Notes: {m.get('provenance_notes') or 'Not documented'}", 'Body'))
            if e.get('replaces_evidence_id'):
                story.append(p(f"Recovery Lineage: Replaces {ev_map.get(e['replaces_evidence_id'], e['replaces_evidence_id'])} via {e.get('recovery_method') or 're-acquisition'} by {e.get('recovered_by') or 'analyst'}.", 'Body'))

    # 5. Key forensic findings
    story.append(p('5. Key Forensic Findings' if detailed else '4. Key Forensic Findings', 'Heading'))
    findings = result.get('findings', [])
    if not findings:
        story.append(p('No informative source findings are currently available within case scope.'))
    for f in findings:
        refs_str = ', '.join(sorted({ev_map.get(eid, eid[:8]) for eid in f.get('evidence_ids', [])})) or 'None'
        raw_refs = ', '.join(f"{ev_map.get(r['evidence_id'], '?')}:{r.get('raw_reference')}" for r in f.get('source_references', [])[:8]) or 'None'
        story.append(p(f"{f['finding_id']} ({f['rule_id']}): {f['title']} [{f['status']}]", 'Subheading'))
        story.append(p(f"Observed Activity: {f['description']}", 'Body'))
        story.append(p(f"Supporting Evidence: {refs_str} | Source Record References: {raw_refs}", 'Body'))
        if f.get('conflicting_context'):
            story.append(p(f"Conflicting Context: {'; '.join(f['conflicting_context'])}", 'Body'))
        if f.get('limitations'):
            story.append(p(f"Limitations: {'; '.join(f['limitations'])}", 'Body'))

    if detailed:
        # 6. Reconstructed incident timeline
        story.append(p('6. Reconstructed Incident Timeline', 'Heading'))
        tl_rows = []
        for e in timeline:
            det = e.get('details', {})
            ev_disp = ev_map.get(e['evidence_id'], e['evidence_id'][:8])
            acct_host = ' / '.join(x for x in (det.get('username'), det.get('hostname')) if x) or '—'
            tl_rows.append([
                e['timestamp_utc'].replace('T', ' ').replace('+00:00', ' UTC'),
                e.get('description') or pretty(e['source_type']),
                acct_host,
                f"{ev_disp}, {e['raw_reference']}",
                pretty(e.get('relevance_level', 'directly_relevant')),
                'Valid' if e.get('valid') else 'Invalid',
            ])
        story.append(_build_table(['Timestamp (UTC)', 'Observed Activity', 'Account / Host', 'Source Ref', 'Relevance', 'Integrity'], tl_rows, [32 * mm, 52 * mm, 28 * mm, 26 * mm, 21 * mm, 15 * mm], mono_cols=(0, 3)))

        # 7. Important evidence relationships
        story.append(p('7. Important Evidence Relationships', 'Heading'))
        story.append(p('Recorded entity relationships are source-linked; shared attributes or temporal proximity do not prove causation.'))
        diag = _entity_summary_diagram(timeline)
        if diag:
            story.append(diag)
            story.append(Spacer(1, 6))
        else:
            story.append(p('No valid in-scope entity relationships available for diagramming.'))

    # 8. Competing hypotheses
    story.append(p('8. Competing Hypotheses' if detailed else '5. Competing Hypotheses', 'Heading'))
    story.append(_probability_chart(result['posterior']))
    story.append(Spacer(1, 4))
    hyp_rows = [[pretty(h).title(), f"{prob * 100:.2f}%"] for h, prob in result['posterior'].items()]
    story.append(_build_table(['Hypothesis', 'Model Support'], hyp_rows, [120 * mm, 54 * mm], mono_cols=(1,)))
    story.append(Spacer(1, 4))
    story.append(p(f"Model Entropy: {result['entropy_bits']:.3f} bits. Support values are illustrative and do not establish guilt or legal certainty."))

    if detailed:
        # 9. Evidence reasoning matrix
        story.append(p('9. Evidence Reasoning Matrix', 'Heading'))
        mat_rows = [
            [
                pretty(row['outcome']),
                f"{row['likelihoods']['account_compromise']:.2f}",
                f"{row['likelihoods']['insider_misuse']:.2f}",
                f"{row['likelihoods']['authorized_backup']:.2f}",
                'Potential contradiction' if row.get('contradiction') else 'Consistent',
            ]
            for row in result.get('matrix', [])
        ]
        story.append(_build_table(['Categorical Observation', 'Account', 'Insider', 'Backup', 'Review Flag'], mat_rows, [64 * mm, 22 * mm, 22 * mm, 22 * mm, 44 * mm], mono_cols=(1, 2, 3)))

        # 10. Investigation evolution
        story.append(p('10. Investigation Evolution', 'Heading'))
        ent_chart = _entropy_chart(history)
        if ent_chart:
            story.append(ent_chart)
            story.append(Spacer(1, 4))
        hist_rows = [
            [
                str(idx),
                h['timestamp'].replace('T', ' ').replace('+00:00', ' UTC'),
                pretty(h['result']['status']),
                ', '.join(f"{pretty(k)} {v * 100:.1f}%" for k, v in h['result']['posterior'].items()),
                f"{h['result']['entropy_bits']:.3f}",
            ]
            for idx, h in enumerate(history, 1)
        ]
        story.append(_build_table(['#', 'Timestamp', 'Status', 'Posterior Distribution', 'Entropy'], hist_rows, [10 * mm, 34 * mm, 34 * mm, 78 * mm, 18 * mm], mono_cols=(0, 1, 4)))

    # Missing & contradictory evidence
    story.append(p('11. Missing and Contradictory Evidence' if detailed else '6. Contradictions & Recommendations', 'Heading'))
    contras = [m for m in result.get('matrix', []) if m.get('contradiction')]
    if contras:
        for row in contras:
            story.append(p(f"Contradiction ({row['observation_id']}): {pretty(row['outcome'])} favors {', '.join(pretty(x) for x in row.get('favored_hypotheses', []))}."))
    else:
        story.append(p('No active model contradictions detected.'))
    for item in result.get('recommendations', []):
        risk = item.get('potential_contradiction_risk')
        risk_str = f"{risk * 100:.1f}%" if risk is not None else 'Unavailable (tied leader)'
        story.append(p(f"Recommended source — {pretty(item['source_type'])}: {item['information_gain_bits']:.3f} bits gain, {item['estimated_cost_minutes']} min cost, contradiction risk {risk_str}."))

    # Incident response
    story.append(p('12. Incident Response' if detailed else '7. Incident Response & Conclusion', 'Heading'))
    response = case.get('response')
    if response:
        story.append(p(f"Priority: {response.get('priority')} ({'current' if response.get('fresh', True) else 'outdated'})."))
        if response.get('inputs', {}).get('notes'):
            story.append(p(f"Response Notes: {response['inputs']['notes']}"))
        resp_rows = []
        long_notes = []
        for i, act_text in enumerate(response.get('actions', [])):
            entry = response.get('checklist', {}).get(str(i), {})
            cat = response.get('action_details', [{}])[i].get('category', f'Action {i + 1}')
            note_val = entry.get('notes', '') or '—'
            if len(note_val) > 100:
                long_notes.append((cat, note_val))
                cell_note = f'See full note below ({len(note_val)} chars)'
            else:
                cell_note = note_val
            resp_rows.append([cat, act_text, pretty(entry.get('status', 'pending')), cell_note])
        story.append(_build_table(['Category', 'Advisory Action', 'Status', 'Checklist Note'], resp_rows, [32 * mm, 82 * mm, 24 * mm, 36 * mm]))
        for cat, full_note in long_notes:
            story.append(p(f"Checklist Note ({cat}): {full_note}", 'Body'))
    else:
        story.append(p('No advisory incident response plan recorded.'))

    # Investigator-reviewed conclusion
    if detailed:
        story.append(p('13. Investigator-Reviewed Conclusion', 'Heading'))
    if review:
        basis = review.get('conclusion_basis') or ('inconclusive' if review.get('conclusion') == 'inconclusive' else 'model_supported')
        basis_label = (
            'Manual Investigator Interpretation (Disagrees with Model — Not Model-Supported)'
            if basis == 'manual_investigator_interpretation'
            else 'Model-Supported Investigator Finding'
            if basis == 'model_supported'
            else 'Inconclusive Finding'
        )
        story.append(p(f"Conclusion: {pretty(review.get('conclusion'))} ({'current' if review.get('fresh', True) else 'outdated'}). Reviewed at: {review.get('timestamp')} (assessment rev {review.get('assessment_revision', 'n/a')})."))
        story.append(p(f"Conclusion Basis: {basis_label}"))
        if review.get('selected_hypothesis_support') is not None:
            sel_pct = review['selected_hypothesis_support'] * 100
            lead_name = pretty(review.get('model_leading_hypothesis') or 'none')
            lead_pct = (review.get('model_leading_support') or 0) * 100
            story.append(p(f"Model Support Comparison: Selected hypothesis {sel_pct:.2f}% vs leading model hypothesis {lead_name} ({lead_pct:.2f}%)."))
        story.append(p(f"Investigator Notes: {review.get('notes') or 'None'}"))
        if review.get('disagreement_justification'):
            story.append(p(f"Model Disagreement Justification: {review['disagreement_justification']}"))
        if review.get('interpretation_limitations'):
            story.append(p(f"Interpretation Limitations: {review['interpretation_limitations']}"))
        if review.get('supporting_evidence_ids'):
            story.append(p(f"Supporting Evidence: {', '.join(ev_map.get(eid, eid) for eid in review['supporting_evidence_ids'])}"))
        for disp in review.get('contradiction_dispositions', []):
            refs = ', '.join(ev_map.get(eid, eid) for eid in disp.get('related_evidence_ids', [])) or 'None'
            story.append(p(f"Contradiction Disposition [{disp['observation_id']}]: {pretty(disp['status'])} | Evidence: {refs} | Explanation: {disp.get('explanation') or 'None'}"))
    else:
        story.append(p('No investigator-reviewed conclusion recorded.'))

    # Methodology & limitations
    story.append(p('14. Methodology and Limitations' if detailed else '8. Methodology and Limitations', 'Heading'))
    for lim in result.get('limitations', []):
        story.append(p(f"• {lim}"))
    story.append(p('• Custody documentation is a local laboratory log and not a tamper-proof legal chain of custody.'))
    story.append(p('• All response recommendations are strictly advisory and never execute automated infrastructure changes.'))

    if detailed:
        story.append(p('15. Appendices', 'Heading'))
        story.append(p('Appendix A — Complete Evidence Identifiers', 'Subheading'))
        app_ev_rows = [[ev_map[e['id']], e['id'], e['sha256']] for e in evidence]
        story.append(_build_table(['Display Ref', 'Internal Evidence UUID', 'Registered SHA-256'], app_ev_rows, [22 * mm, 66 * mm, 86 * mm], mono_cols=(0, 1, 2)))

        story.append(p('Appendix B — Source-Linked Event Attributes & References', 'Subheading'))
        assoc_rows = []
        for event in timeline:
            if not event.get('valid'):
                continue
            ev_lbl = event['details'].get('event_id', event['id'])
            attrs = [f"{k}={event['details'][k]}" for k in ('hostname', 'username', 'source_ip', 'destination_ip', 'session_id', 'file_name', 'job_id') if event['details'].get(k)]
            src_refs = [f"{ev_map.get(ref['evidence_id'], ref['evidence_id'])}/{ref['raw_reference']}" for ref in event.get('source_references', []) if ref.get('valid')]
            assoc_rows.append([
                f"{ev_lbl}\n{event['timestamp_utc'].replace('T', ' ').replace('+00:00', 'Z')}",
                ', '.join(src_refs) or '—',
                '; '.join(attrs) or '—',
            ])
        story.append(_build_table(['Event / UTC', 'Source Evidence Ref', 'Recorded Forensic Attributes'], assoc_rows, [38 * mm, 42 * mm, 94 * mm], mono_cols=(0, 1)))

        story.append(p('Appendix C — Custody History Log', 'Subheading'))
        cust_rows = [
            [
                x['timestamp'].replace('T', ' ').replace('+00:00', ' UTC'),
                pretty(x['action']),
                ev_map.get(x['evidence_id'], x['evidence_id'][:8]),
                x['performed_by'],
                x['details'] or '—',
            ]
            for x in custody
        ]
        story.append(_build_table(['Timestamp', 'Action', 'Evidence', 'Actor', 'Details'], cust_rows, [34 * mm, 34 * mm, 20 * mm, 24 * mm, 62 * mm], mono_cols=(0, 2)))

    doc.build(story, onFirstPage=draw_chrome, onLaterPages=draw_chrome)
    out.seek(0)
    return out
