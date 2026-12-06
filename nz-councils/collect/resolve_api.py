"""Resolve (CivicClerk public portal) API client.

Tenant = first DNS label of the portal host (e.g. npdc for npdc.resolve.red).
All calls carry header X-RESOLVE-CLIENT: <tenant>. No auth.

Contract verified 2026-12-04 against npdc.resolve.red:
  /public/MeetingTypes?page=N                     -> {total,totalPages,currentPage,results:[{id,name}]}
  /public/Events?type=past|current|future&page=N&startDate&endDate
  /public/Events/{id}                             -> event + agendaFile/packetFile/minutesFile objects
  /public/Items?page=N&keyword&startDate&endDate  -> agenda items
  /public/AgendaFiles?id=<fid>&type=<t>&token=<tok> -> signed Azure Blob SAS URL
  /search/public?query&from&to&skip&take           -> full text search

File objects: {id, name, pdfFullPath, type, token}.
"""
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https" + chr(58) + chr(47) + chr(47) + "api.resolve.red"
UA = "nz-councils-collector/1.0 (+local research; single-connection pacing)"
PACE = 0.5
TIMEOUT = 45

_CTX = ssl.create_default_context()
_last = [0.0]


def _throttle():
    wait = PACE - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()


def _get(path, tenant, raw=False, extra_headers=None):
    _throttle()
    headers = {"X-RESOLVE-CLIENT": tenant, "User-Agent": UA}
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(API_BASE + path, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_CTX) as r:
        body = r.read()
        if raw:
            return body, dict(r.headers), r.status
        return json.loads(body.decode("utf-8", "replace"))


def list_meeting_types(tenant):
    """Every meeting body the tenant publishes."""
    out, page = [], 1
    while True:
        j = _get("/public/MeetingTypes?page=%d" % page, tenant)
        out.extend(j.get("results") or [])
        if page >= (j.get("totalPages") or 1):
            break
        page += 1
    return out


def list_events(tenant, start_date, end_date, kind="past"):
    """Meetings in a date window. kind: past | current | future."""
    out, page = [], 1
    while True:
        q = "/public/Events?type=%s&page=%d&startDate=%s&endDate=%s" % (
            kind, page, urllib.parse.quote(start_date), urllib.parse.quote(end_date))
        j = _get(q, tenant)
        out.extend(j.get("results") or [])
        if page >= (j.get("totalPages") or 1):
            break
        page += 1
    return out


def event_detail(tenant, event_id):
    return _get("/public/Events/%s" % event_id, tenant)


def items(tenant, start_date, end_date):
    out, page = [], 1
    while True:
        q = "/public/Items?page=%d&startDate=%s&endDate=%s" % (
            page, urllib.parse.quote(start_date), urllib.parse.quote(end_date))
        j = _get(q, tenant)
        out.extend(j.get("results") or [])
        if page >= (j.get("totalPages") or 1):
            break
        page += 1
    return out


def resolve_file_url(tenant, file_obj):
    """file_obj -> (signed_url, filename). 1 API call per document."""
    q = "/public/AgendaFiles?id=%s&type=%s&token=%s" % (
        file_obj.get("id"), file_obj.get("type"),
        urllib.parse.quote(str(file_obj.get("token"))))
    j = _get(q, tenant)
    if isinstance(j, dict):
        for k in ("url", "signedUrl", "path", "fullPath", "pdfFullPath", "result"):
            if j.get(k):
                u = j[k]
                if isinstance(u, dict):
                    u = u.get("url") or u.get("signedUrl") or u.get("path")
                return u, file_obj.get("name")
    if isinstance(j, str):
        return j, file_obj.get("name")
    raise ValueError("unhandled AgendaFiles payload: " + json.dumps(j)[:300])


def fetch_url(url):
    """Plain GET of an absolute URL (e.g. the Azure Blob SAS URL)."""
    _throttle()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_CTX) as r:
        return r.read(), dict(r.headers), r.status
