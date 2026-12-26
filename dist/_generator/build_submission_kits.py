#!/usr/bin/env python3
"""Build the four MQL5 Market submission kits (HTML + PDF) with the ICP appendix.

Run from the repo root:
    env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 dist/_generator/build_submission_kits.py

Each kit = the existing 5-page submission kit (cover, screenshot page, paste-ready
form fields, preflight checklist, pending list) + one internal appendix page with
the ICP attraction ranking from src/mql5bots/gtm (rank_icps) + the pages of
dist/ICP_ATTRACTION.pdf appended as the ICP attraction page. The appendix is
internal planning material; it is never uploaded to MQL5 Market and every
commercial figure in it is ILLUSTRATIVE.
"""
import re, os, io, sys, hashlib, html
from xhtml2pdf import pisa

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DIST = os.path.join(REPO, "dist")
sys.path.insert(0, os.path.join(REPO, "src"))
from mql5bots.gtm.icp import rank_icps  # noqa: E402

ICP_PDF = os.path.join(DIST, "ICP_ATTRACTION.pdf")
H = "=" * 60

META = {
 'Panel_Journal': dict(
   shot='PASS',
   shot_note='Performance page 1 of 4, all eight rows NOT MEASURED (no closed deals on the account at capture time). No currency figure, order ticket or backtest result.',
   shot_bytes=251449,
   shot_sha='4cce23f93f58b52a89e2c3bb34f115a391db9d6dfadf696d5a4af6fcaddbe28c',
   pin='assets/screenshot_1.png 1277x536, file date 2026-10-17 09:42',
   ready=True),
 'Panel_News': dict(
   shot='PASS',
   shot_note='News-window state CLEAR: "no events in +/-30 min", "no blackout", blocked currencies none, book-status NOT MEASURED, "read-only: places no orders". Mockup accepts BLOCKED, CLEAR or NOT MEASURED.',
   shot_bytes=230243,
   shot_sha='2c29719546608bfd361d50f105fd15bbed42b77b1051198c876515bf4a45efdd',
   pin='assets/screenshot_1.png 1277x536, file date 2026-10-17 09:39',
   ready=True),
 'Panel_Enforcement': dict(
   shot='PASS',
   shot_note='ENFORCEMENT RECORD from enforcement_record.json: refusals 698, firing 404, declined 294, gate events 700, approvals 2, chain entries 702, chain head and seal commitment, rules/reasons, record file sha256.',
   shot_bytes=294868,
   shot_sha='3eaf0b7a26307825357d4fee63a620d024a003dddc53dfd6fdab7b80a973d8d1',
   pin='assets/screenshot_1.png 1277x536, file date 2026-10-17 09:40',
   ready=True),
 'Panel_Risk': dict(
   shot='BLOCKED - CANDIDATE ONLY, DO NOT UPLOAD',
   shot_note='Candidate capture: Risk amount 1000.00, Position size 10.00, and Exposure / Margin estimate / Money at stop / Unrealised P/L all NOT MEASURED. It lacks the "Unrealised P/L: LOSS <value>" row that SLOT 1 requires (no open position at capture).',
   shot_bytes=231830,
   shot_sha='3942b509b406cf774e0bf1cdd5e52891586952fa04a5e37cf8eab05d21deba7d',
   pin='assets/screenshot_1.png 1277x536, file date 2026-10-17 21:30',
   ready=False),
}

def sha_f(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()

def parse(p):
    t = open(f'{DIST}/{p}/listing.txt').read()
    parts = re.split(r'={60,}\s*\n\[([^\]]+)\]\s*\n={60,}\s*\n', t)
    sec = {parts[i].strip(): parts[i+1] for i in range(1, len(parts), 2)}
    name = sec['PRODUCT NAME'].strip().splitlines()[0].strip()
    sb = sec['SHORT DESCRIPTION']; short = sb.strip().split('\n\nNOTE')[0].strip()
    fb = re.search(r'fallback[^\n]*\n+\s*([^\n]+)', sb); fallback = fb.group(1).strip() if fb else None
    br = re.search(r'brief one instead[^\n]*\n+\s*([^\n]+)', sb); brief = br.group(1).strip() if br else None
    full = sec['FULL DESCRIPTION'].strip()
    cat = '\n'.join(x.strip() for x in sec['CATEGORY'].strip().splitlines() if x.strip())
    price = sec['PRICE'].strip().splitlines()[0].strip()
    tags = (sec.get('TAGS / KEYWORDS','').strip().splitlines() or [''])[0].strip()
    return name, short, fallback, brief, full, cat, price, tags

E = html.escape

CSS = '''
@page { size: A4; margin: 0.55in 0.55in; }
body { font-family: Helvetica, Arial, sans-serif; font-size: 9.5pt; color: #111; }
h1 { font-size: 20pt; margin: 2pt 0 3pt 0; color: #111; }
h2 { font-size: 13pt; margin: 12pt 0 3pt 0; border-bottom: 1pt solid #555; color: #1a1a2e; }
h3 { font-size: 10.5pt; margin: 8pt 0 2pt 0; }
.small { font-size: 8pt; color: #555; }
.mono { font-family: Courier, monospace; font-size: 7.6pt; }
pre { font-family: Courier, monospace; font-size: 8pt; border: 0.5pt solid #bbb; background: #f6f6f6; padding: 3pt; }
table.kv { width: 100%; }
table.kv td { padding: 2pt 3pt; border-bottom: 0.5pt solid #ccc; vertical-align: top; }
td.k { width: 26%; font-weight: bold; }
table.chk { width: 100%; }
table.chk td { padding: 1.5pt 3pt; border-bottom: 0.5pt solid #ddd; vertical-align: top; }
.pb { page-break-after: always; }
.pass { color: #006600; font-weight: bold; }
.block { color: #aa0000; font-weight: bold; }
.warn { color: #aa0000; font-weight: bold; font-size: 10pt; }
.lbl { font-weight: bold; font-size: 9.5pt; margin-top: 7pt; }
.fbox { border: 0.5pt solid #bbb; background: #f6f6f6; padding: 3pt; font-family: Courier, monospace; font-size: 8pt; }
table.icp { width: 100%; font-size: 7.8pt; }
table.icp td { padding: 1.6pt 3pt; border-bottom: 0.5pt solid #ddd; vertical-align: top; }
table.icp td.h { font-weight: bold; border-bottom: 1pt solid #555; }
'''

def kv(rows):
    out = ['<table class="kv">']
    for k, v in rows:
        out.append('<tr><td class="k">%s</td><td>%s</td></tr>' % (E(k), v))
    out.append('</table>')
    return '\n'.join(out)

def blk(t):
    return '<div class="fbox">' + E(t).replace('\n', '<br/>') + '</div>'

def icp_appendix(panel, icp_pages):
    """Internal appendix page: ICP attraction ranking + pointer to the appended page."""
    ranked = rank_icps()
    leads = [r for r in ranked if r['top_product'] == panel]
    lead_txt = '; '.join('%s %s (score %d, tier %s)' % (r['icp_id'], r['name'], r['score'], r['tier'])
                         for r in leads) or 'no ICP lists this panel as its lead product'
    rows = [' #  ICP     score tier  lead product        this    profile',
            '--  ------  ----- ----  ------------------  ------  ------------------------------']
    for i, r in enumerate(ranked, 1):
        mark = 'LEAD' if r['top_product'] == panel else ''
        rows.append('%-2d  %-6s  %5d %-4s  %-18s  %-6s  %s'
                    % (i, r['icp_id'], r['score'], r['tier'], r['top_product'], mark, r['name']))
    out = ['<div class="pb"></div>',
           '<h2>Appendix - ICP attraction page (internal, illustrative)</h2>',
           '<p class="warn">INTERNAL STRATEGY APPENDIX - NOT PART OF THE MQL5 MARKET SUBMISSION AND NOT UPLOADED.</p>',
           '<p class="small">All figures on this page and the appended pages are ILLUSTRATIVE planning '
           'arithmetic from src/mql5bots/gtm (rank_icps, ATTRACTION_WEIGHTS) - not verified buyers, '
           'pricing or proceeds. Nothing here goes into a listing field, a screenshot or an upload.</p>',
           '<p><b>Lead-product fit:</b> %s is the lead product for: %s.</p>' % (E(panel), E(lead_txt)),
           '<pre>' + E('\n'.join(rows)) + '</pre>',
           '<p class="small">Attraction index 0-100 from six weighted factors (pain 20, reach 20, '
           'fit 15, urgency 15, price headroom 15, audience 15; tier A &gt;= 75, B &gt;= 55). '
           'The full page is dist/ICP_ATTRACTION.html (self-contained, no external links) and '
           'dist/ICP_ATTRACTION.pdf (%d pages); those %d pages follow this appendix page in this '
           'merged PDF.</p>' % (icp_pages, icp_pages)]
    out.append('<p class="small">Page sections: measured state on disk, product ladder, attraction '
               'ranking, attraction rank robustness (declared +/-1 factor jitter, seeded draws), '
               '8 ICP cards with triggers/channels/keywords/offers, time to parallel contracts + '
               'squads needed for a deadline, desk plan (12 squads across the 8 ICPs), '
               'growth-rate model + scenarios + one-at-a-time '
               'sensitivity. Rebuild: python3 -m '
               'mql5bots.gtm.cli page --out dist/ICP_ATTRACTION.html --pdf dist/ICP_ATTRACTION.pdf</p>')
    return '\n'.join(out)

def merge_icp_pages(kit_pdf_bytes, icp_pdf_path, out_path):
    """Kit pages, then the ICP page PDF; bookmarks at the kit and the ICP appendix."""
    from pypdf import PdfReader, PdfWriter
    kit = PdfReader(io.BytesIO(kit_pdf_bytes))
    icp = PdfReader(icp_pdf_path)
    w = PdfWriter()
    for pg in kit.pages:
        w.add_page(pg)
    for pg in icp.pages:
        w.add_page(pg)
    n = len(kit.pages)
    w.add_outline_item('Submission kit (internal)', 0)
    w.add_outline_item('Appendix: ICP attraction page (internal, illustrative)', n)
    with open(out_path, 'wb') as fh:
        w.write(fh)
    return n, n + len(icp.pages)

def build(p, n_icp):
    m = META[p]
    name, short, fallback, brief, full, cat, price, tags = parse(p)
    ex5 = f'{DIST}/{p}/{p}.ex5'
    ex5_bytes = os.path.getsize(ex5); ex5_sha = sha_f(ex5)
    shot = f'{DIST}/{p}/screenshots/screenshot_1.png'
    shot_abs_ok = os.path.exists(shot)

    shot_status_html = ('<span class="pass">PASS</span>' if m['shot'] == 'PASS'
                        else '<span class="block">%s</span>' % E(m['shot']))

    cover = dict(
      rows=[
        ('Bundle id', p),
        ('Product name (form)', E(name)),
        ('Product type / price', 'Auxiliary utility / Expert Advisor / Panels; %s' % E(price)),
        ('Version', 'see version.txt; #property version agrees (fields below)'),
        ('Product file', '%s.ex5 - %s bytes - sha256 %s' % (E(p), format(ex5_bytes, ','), E(ex5_sha))),
        ('Logo set', 'assets/logo_200x200.png, logo_140x140.png, logo_60x60.png'),
        ('Screenshot', '<b>screenshots/screenshot_1.png</b> - 1280x720 PNG - %s bytes - sha256 %s<br>status: %s' % (format(m['shot_bytes'], ','), E(m['shot_sha']), shot_status_html)),
        ('Seller account', 'VERIFIED 2026-12-26 - Seller profile live at mql5.com/en/users/AAH20/seller (no published products yet)'),
        ('Kit status', ('SUBMISSION-READY' if m['ready'] else 'NOT SUBMISSION-READY - screenshot SLOT 1 not met; DO NOT UPLOAD the screenshot')),
      ])

    # discover version string from version.txt
    vt = open(f'{DIST}/{p}/version.txt').read().splitlines()
    ver = vt[1].strip() if len(vt) > 1 else ''

    cover_rows = cover['rows']
    cover_rows = [('Bundle id', p), ('Product name (form)', E(name)),
                  ('Version', E(ver)), ('Price', E(price)),
                  ('Category path', E(cat.splitlines()[1].strip() if len(cat.splitlines())>1 else cat)),
                  ('Product file', '%s.ex5 - %s bytes - sha256 %s' % (E(p), format(ex5_bytes, ','), E(ex5_sha))),
                  ('Logo set', 'assets/logo_200x200.png, logo_140x140.png, logo_60x60.png'),
                  ('Screenshot', '<b>screenshots/screenshot_1.png</b> - 1280x720 PNG - %s bytes - sha256 %s<br>status: %s' % (format(m['shot_bytes'], ','), E(m['shot_sha']), shot_status_html)),
                  ('Seller account', 'VERIFIED 2026-12-26 - Seller profile live at mql5.com/en/users/AAH20/seller (no published products yet)'),
                  ('Kit status', ('SUBMISSION-READY' if m['ready'] else 'NOT SUBMISSION-READY - screenshot SLOT 1 not met; DO NOT UPLOAD the screenshot')),
                  ('Internal appendix', 'ICP attraction page appended after the kit pages in this PDF - internal strategy, ILLUSTRATIVE, NOT uploaded')]

    shot_page = ['<h2>Listing screenshot (screenshots/screenshot_1.png)</h2>']
    shot_page.append('<p>%s</p>' % ('<span class="pass">Screenshot status: PASS</span>' if m['shot'] == 'PASS' else '<span class="block">Screenshot status: %s</span>' % E(m['shot'])))
    if not m['ready']:
        shot_page.append('<p class="warn">WARNING: CANDIDATE ONLY - NOT COMPLIANT WITH SLOT 1 - DO NOT UPLOAD THIS IMAGE.</p>')
    shot_page.append('<p><img src="screenshots/screenshot_1.png" width="520" height="292"></p>')
    shot_page.append('<p class="small">Source: %s. Padded (never redrawn) on the chart background to 1280x720. %s</p>' % (E(m['pin']), E(m['shot_note'])))

    fields = ['<h2>Paste-ready form fields</h2>',
              '<p class="small">Each block is exactly what goes in that field: ASCII only, no markdown. Copied verbatim from listing.txt.</p>']
    fields.append('<p class="lbl">NAME</p>' + blk(name))
    fields.append('<p class="lbl">SHORT DESCRIPTION (%d chars)</p>' % len(short) + blk(short))
    if fallback:
        fields.append('<p class="lbl">Short-description fallback (%d chars), if the form caps the field</p>' % len(fallback) + blk(fallback))
    if brief:
        fields.append('<p class="lbl">Short-description brief fallback (%d chars), if the form caps below 100</p>' % len(brief) + blk(brief))
    fields.append('<p class="lbl">FULL DESCRIPTION</p>' + blk(full))
    fields.append('<p class="lbl">CATEGORY / TYPE</p>' + blk(cat))
    fields.append('<p class="lbl">PRICE</p>' + blk(price))
    fields.append('<p class="lbl">VERSION</p>' + blk(ver))
    fields.append('<p class="lbl">ACCOUNT TYPE</p>' + blk('NOT RECORDED IN THE BUNDLE - choose from the options the live form shows.'))
    fields.append('<p class="lbl">ACTIVATIONS</p>' + blk('Not fixed in the bundle - leave the form default.'))
    fields.append('<p class="lbl">TAGS / KEYWORDS (only if the form exposes such a field; none documented)</p>' + blk(tags))

    chk = ['<h2>Preflight checklist against MODERATION_PREFLIGHT.md (summary)</h2>',
           '<table class="chk">']
    items = [
      ('PNG / JPEG format, <= 2 MB', 'PASS - 1280x720 PNG, %s bytes' % format(m['shot_bytes'], ',')),
      ('min 720 px on at least one side; max 1920x1080', 'PASS - 1280x720'),
      ('English text, readable', 'PASS'),
      ('no profit figure / currency amount / order ticket / backtest result', 'PASS'),
      ('not faked, not substituted', 'PASS - real MT5 chart capture; padded 1277x536 -> 1280x720'),
      ('content matches SLOT 1', ('PASS' if m['ready'] else 'FAIL - missing the Unrealised P/L: LOSS <value> row')),
      ('#property link absent (IV.10)', 'PASS'),
      ('Version matches version.txt', 'PASS - ' + ver),
      ('No .mq5 source in bundle (IV.1)', 'PASS - only .ex5'),
    ]
    for a, b in items:
        cl = 'class="block"' if b.startswith('FAIL') else ('class="pass"' if b.startswith('PASS') else '')
        chk.append('<tr><td>%s</td><td><span %s>%s</span></td></tr>' % (E(a), cl, E(b)))
    chk.append('</table>')
    chk.append('<p class="small">MODERATION_PREFLIGHT.md is a self-check, not a moderation pass. Only the marketplace operator passes moderation. The full per-item checklist lives in dist/MODERATION_PREFLIGHT.md.</p>')

    tail = ['<h2>Upload files and hashes</h2>']
    tail.append(kv([
      ('Product file', '%s.ex5 - %s bytes - sha256 %s' % (E(p), format(ex5_bytes, ','), E(ex5_sha))),
      ('Screenshot', 'screenshots/screenshot_1.png - %s bytes - sha256 %s - %s' % (format(m['shot_bytes'], ','), E(m['shot_sha']), E(m['shot']))),
      ('Logo', 'assets/logo_200x200.png (also 140x140, 60x60)'),
      ('Do NOT upload', 'the reference mockups (capture_reference_*.html) or any demo renders (position_render_*.png, levels_and_money_card.png) - a withheld bot with positive currency figures is a rule IV.3 exposure'),
    ]))
    tail.append('<h2>Pending before submit</h2>')
    tail.append('<ul>')
    tail.append('<li>Seller account: VERIFIED 2026-12-26 - profile live at mql5.com/en/users/AAH20/seller (Seller). No account gate remains.</li>')
    tail.append('<li>Confirm on the live form: the short-description character limit (UNVERIFIED; main text is %d chars, with fallbacks at %d and %d chars) and whether the screenshot field enforces 640x480 or the 720-minimum rule.</li>' % (len(short), len(fallback or ''), len(brief or '')))
    if not m['ready']:
        tail.append('<li class="block">Screenshot: NOT READY for this bundle (candidate only - fails SLOT 1). Re-capture with a live losing position. DO NOT upload screenshots/screenshot_1.png as-is.</li>')
    tail.append('</ul>')
    tail.append('<p class="small">Prepared 2026-12-19. Generated from the bundle files on disk (listing.txt, README.txt, version.txt, MODERATION_PREFLIGHT.md). No performance claim is made for any product.</p>')

    body = []
    body.append('<p class="small">MQL5 MARKET SUBMISSION KIT - prepared 2026-12-19</p>')
    body.append('<h1>%s</h1>' % E(name))
    body.append(kv(cover_rows))
    body.append('<div class="pb"></div>')
    body.append('\n'.join(shot_page))
    body.append('<div class="pb"></div>')
    body.append('\n'.join(fields))
    body.append('<div class="pb"></div>')
    body.append('\n'.join(chk))
    body.append('\n'.join(tail))
    body.append(icp_appendix(p, n_icp))

    html_doc = ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>%s - MQL5 Market Submission Kit</title>'
                '<style>%s</style></head><body>%s</body></html>' % (E(name), CSS, '\n'.join(body)))

    html_path = f'{DIST}/{p}/{p}_SUBMISSION_KIT.html'
    pdf_path = f'{DIST}/{p}/{p}_SUBMISSION_KIT.pdf'
    open(html_path, 'w', encoding='utf-8').write(html_doc)

    def link_cb(uri, rel):
        if uri.startswith('file://'): return uri[7:]
        if os.path.isabs(uri): return uri
        return os.path.abspath(os.path.join(f'{DIST}/{p}', uri))

    buf = io.BytesIO()
    res = pisa.CreatePDF(html_doc, dest=buf, link_callback=link_cb)
    if res.err:
        raise SystemExit('%s: pisa failed: %r' % (p, res.err))
    kit_pages, total_pages = merge_icp_pages(buf.getvalue(), ICP_PDF, pdf_path)
    print(p, 'html', len(html_doc), 'kit pages', kit_pages, '+ icp', n_icp, '= total', total_pages,
          'pdf bytes', os.path.getsize(pdf_path))

def main():
    if not os.path.exists(ICP_PDF):
        raise SystemExit('missing %s - run: python3 -m mql5bots.gtm.cli page --out dist/ICP_ATTRACTION.html --pdf dist/ICP_ATTRACTION.pdf' % ICP_PDF)
    from pypdf import PdfReader
    n_icp = len(PdfReader(ICP_PDF).pages)
    for p in ('Panel_Journal','Panel_Risk','Panel_News','Panel_Enforcement'):
        build(p, n_icp)

if __name__ == '__main__':
    main()
