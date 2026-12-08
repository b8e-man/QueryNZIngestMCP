"""InfoCouncil listing parser (NZ instances).

Verified on christchurch.infocouncil.biz, 2026-12-04.

Listing surface (no auth, plain HTML, no bot wall):
  base URL  e.g. https://christchurch.infocouncil.biz/
            or  https://infocouncil.fndc.govt.nz/
  Filters   ASP.NET postback selects: ddlCommittee, ddlYear, ddlMonth.
            The YEAR select is the archive walk axis: one page per year
            enumerates the whole archive (Christchurch: 2013..2026 -> 14 pages).
            There is NO pager; the default page is the current year only.

Page structure per meeting:
  <div class="meeting-row">
    <div class="meeting-date">10 Dec 2026</div>   <div class="meeting-time">4.30 pm</div>
    <div class="meeting-title">Waipuna Halswell-Hornby-Riccarton Community Board</div>
    <div class="meeting-location">...</div>
    <div class="paper-group-header ...">Agenda (HTML/PDF)</div>
    <div class="paper-items">
      <a class="paper-link" title="Agenda for 10 December 2026"
         href="RedirectToDoc.aspx?URL=Open/2026/12/HHRB_20261210_AGN_11882_AT_WEB.htm">View HTML</a>
      <a class="paper-link" title="Agenda PDF for 10 December 2026 (29.5MB)"
         href="RedirectToDoc.aspx?URL=Open/2026/12/HHRB_20261210_AGN_11882_AT.PDF">...</a>
    </div>
  </div>

Document filename grammar (Open/<yyyy>/<mm>/):
  <BODY>_<yyyymmdd>_<AGN|MIN|ATT>_<docid>[ _SUP | _ATT | _ATT_EXCLUDED ][_AT][_WEB] .(htm|PDF)

The title attribute publishes the DOCUMENT SIZE for PDFs
("Agenda PDF for 10 December 2026 (29.5MB)") -- so corpus volume can be
computed from listings alone, before downloading a single byte.
"""
import html
import re
import ssl
import time
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
PACE = 2.0  # 2 s floor per host (politeness hard rule)
TIMEOUT = 60

_CTX = ssl.create_default_context()
_last = [0.0]

ROW_RE = re.compile(r'<div\s+class="meeting-row"[^>]*>(.*?)</div>\s*</div>\s*</div>\s*</div>',
                    re.I | re.S)
ROW_SPLIT = re.compile(r'<div\s+class="meeting-row"', re.I)
FIELD = {
    "date": re.compile(r'class="meeting-date"[^>]*>(.*?)</div>', re.I | re.S),
    "time": re.compile(r'class="meeting-time"[^>]*>(.*?)</div>', re.I | re.S),
    "title": re.compile(r'class="meeting-title"[^>]*>(.*?)</div>', re.I | re.S),
    "location": re.compile(r'class="meeting-location"[^>]*>(.*?)</div>', re.I | re.S),
}
GROUP_RE = re.compile(r'class="paper-group-header[^"]*"[^>]*>(.*?)</div>', re.I | re.S)
LINK_RE = re.compile(r'<a\b([^>]*class="paper-link"[^>]*)>(.*?)</a>', re.I | re.S)
ATTR = re.compile(r'(\w+)="([^"]*)"')

DOC_RE = re.compile(
    r'Open/(\d{4})/(\d{2})/([A-Za-z0-9\-]+)_(\d{8})_(AGN|MIN|ATT)(?:_(\d+))?'
    r'((?:_[A-Z]+)*)\.(htm|PDF)', re.I)
VARIANT_TOKENS = {"SUP", "ATT", "EXCLUDED", "PLANS", "EXTRA"}
SIZE_RE = re.compile(r'\(([\d.]+)\s*(KB|MB|GB)\)', re.I)
MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def _throttle():
    wait = PACE - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()


def fetch(url):
    _throttle()
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                              "Accept": "text/html,*/*"})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_CTX) as r:
        return r.read(), dict(r.headers), r.status


def _txt(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())


def _attrs(tag):
    return {k.lower(): v for k, v in ATTR.findall(tag)}


def parse_size_bytes(title):
    m = SIZE_RE.search(title or "")
    if not m:
        return None
    return int(float(m.group(1)) * {"KB": 1024, "MB": 1048576, "GB": 1073741824}[m.group(2).upper()])


def parse_doc_path(path):
    """Open/2026/12/HHRB_20261210_AGN_11882_AT_WEB.htm -> structured dict."""
    m = DOC_RE.search(path or "")
    if not m:
        return None
    yr, mo, body, ymd, kind, docid, suffix, ext = m.groups()
    toks = [t for t in (suffix or "").upper().split("_") if t]
    variant = next((t for t in toks if t in VARIANT_TOKENS), None)
    # the 8-digit date is yyyymmdd on most instances but ddmmyyyy on some
    # (e.g. mpdc "C_09122026_AGN_AT.PDF" = 9 Dec 2026); a first quad that is
    # a plausible year reads as yyyymmdd, otherwise ddmmyyyy.
    if 2000 <= int(ymd[:4]) <= 2100:
        date_iso = "%s-%s-%s" % (ymd[0:4], ymd[4:6], ymd[6:8])
    else:
        date_iso = "%s-%s-%s" % (ymd[4:8], ymd[2:4], ymd[0:2])
    return {
        "body_code": body,
        "doc_id": docid,
        "kind": kind.upper(),          # AGN | MIN | ATT
        "variant": variant,            # SUP | ATT | EXCLUDED | PLANS | EXTRA | None
        "has_at": "AT" in toks,
        "is_web": "WEB" in toks,
        "suffix_tokens": toks,
        "ext": ext.lower(),            # htm | pdf
        "date": date_iso,
        "year": yr, "month": mo,
    }


GRID_ROW = re.compile(r'<tr\s+class="bpsGrid(?:Menu|MenuAlt)Item"[^>]*>(.*?)</tr>', re.I | re.S)
GRID_TD = re.compile(r'<td\s+class="(bpsGrid\w+)"[^>]*>(.*?)</td>', re.I | re.S)
GRID_LINK = re.compile(r'<a\b([^>]*)>(.*?)</a>', re.I | re.S)
GRID_COL_KIND = {
    "bpsGridAgenda": ("Agenda", "AGN"),
    "bpsGridAttachments": ("Attachments", "ATT"),
    "bpsGridMinutes": ("Minutes", "MIN"),
    "bpsGridMinutesAttachments": ("Minutes Attachments", "ATT"),
}


def _first_text(fragment):
    """Text before the first <br/> or <span> -- the primary value of a cell."""
    cut = re.split(r'<br\s*/?>|<span', fragment, maxsplit=1, flags=re.I)[0]
    return _txt(cut)


def _span_text(fragment):
    m = re.search(r'<span[^>]*>(.*?)</span>', fragment, re.I | re.S)
    return _txt(m.group(1)) if m else ""


def parse_listing_grid(page_html, base_url):
    """Template B (classic bpsGrid table): Southland, Far North, ..."""
    out = []
    for m in GRID_ROW.finditer(page_html):
        cells = {}
        for c in GRID_TD.finditer(m.group(1)):
            cells[c.group(1)] = c.group(2)
        if "bpsGridDate" not in cells:
            continue
        date_txt = _first_text(cells["bpsGridDate"])
        time_txt = _span_text(cells["bpsGridDate"])
        body_txt = _first_text(cells.get("bpsGridCommittee", ""))
        loc_txt = _span_text(cells.get("bpsGridCommittee", ""))

        dm = re.match(r'(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})', date_txt)
        date_iso = None
        if dm:
            d, mon, y = dm.groups()
            date_iso = "%s-%02d-%02d" % (y, MONTHS.get(mon.lower(), 0), int(d))

        papers = []
        for cls, (group, default_kind) in GRID_COL_KIND.items():
            for lm in GRID_LINK.finditer(cells.get(cls, "")):
                a = _attrs(lm.group(1))
                href = html.unescape(a.get("href", ""))
                title = html.unescape(a.get("title", ""))
                target = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("URL", [href])[0]
                doc = parse_doc_path(target)
                if not doc:
                    continue
                papers.append({
                    "group": group,
                    "label": _txt(lm.group(2)),
                    "title": title,
                    "doc_url": urllib.parse.urljoin(base_url, target),
                    "wrapper_url": urllib.parse.urljoin(base_url, href),
                    "size_bytes": parse_size_bytes(title),
                    **doc,
                })
        if papers:
            out.append({"date": date_txt, "time": time_txt, "title": body_txt,
                        "location": loc_txt, "date_iso": date_iso, "papers": papers})
    return out


def parse_listing(page_html, base_url):
    """Auto-detect template A (meeting-row cards) or B (bpsGrid table)."""
    if "meeting-row" in page_html:
        return _parse_listing_cards(page_html, base_url)
    if "bpsGrid" in page_html:
        return parse_listing_grid(page_html, base_url)
    return []


def _parse_listing_cards(page_html, base_url):
    """Template A (newer card layout): Christchurch, ..."""
    out = []
    chunks = ROW_SPLIT.split(page_html)[1:]
    for chunk in chunks:
        row = {}
        for key, rx in FIELD.items():
            m = rx.search(chunk)
            row[key] = _txt(m.group(1)) if m else ""
        dm = re.match(r'(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})', row["date"])
        if dm:
            d, mon, y = dm.groups()
            row["date_iso"] = "%s-%02d-%02d" % (y, MONTHS.get(mon.lower(), 0), int(d))
        else:
            row["date_iso"] = None

        papers, group = [], None
        for m in re.finditer(r'class="paper-group-header[^"]*"[^>]*>(.*?)</div>'
                             r'|<a\b([^>]*class="paper-link"[^>]*)>(.*?)</a>', chunk, re.I | re.S):
            if m.group(1) is not None:
                group = _txt(m.group(1))
                continue
            a = _attrs(m.group(2))
            href = html.unescape(a.get("href", ""))
            title = html.unescape(a.get("title", ""))
            label = _txt(m.group(3))
            q = urllib.parse.urlparse(href).query
            target = urllib.parse.parse_qs(q).get("URL", [href])[0]
            doc = parse_doc_path(target)
            if not doc:
                continue
            papers.append({
                "group": group,
                "label": label,
                "title": title,
                "doc_url": urllib.parse.urljoin(base_url, target),
                "wrapper_url": urllib.parse.urljoin(base_url, href),
                "size_bytes": parse_size_bytes(title),
                **doc,
            })
        row["papers"] = papers
        if papers:
            out.append(row)
    return out


def list_year(base_url, year):
    """One request per year. year=None -> current year (the site default)."""
    url = base_url
    if year is not None:
        sep = "&" if "?" in base_url else "?"
        url = base_url + sep + "year=" + str(year)
    body, headers, status = fetch(url)
    return parse_listing(body.decode("utf-8", "replace"), base_url), status, len(body)


def archive_years(page_html):
    """Year select options = the archive depth, published by the platform.
    Control id varies between templates, so match any select whose id or name
    mentions a year."""
    m = re.search(r'<select\b[^>]*(?:id|name)="[^"]*[Yy]ear[^"]*"[^>]*>(.*?)</select>',
                  page_html, re.I | re.S)
    if not m:
        return []
    return [int(v) for v in re.findall(r'value="(\d{4})"', m.group(1))]
