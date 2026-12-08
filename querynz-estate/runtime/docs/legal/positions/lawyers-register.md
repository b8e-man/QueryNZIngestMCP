# The New Zealand Law Society's public register of lawyers (draft position, estate-lawyers-all@2026-12-07)

hosts: www.lawsociety.org.nz

Class: the register of lawyers the New Zealand Law Society (NZLS) keeps and opens to the public at
`www.lawsociety.org.nz`: the statutory registry lookup the site itself calls the "Public Register of Lawyers"
(the name search at `/registry-lookup/`, whose entries are the `/register/<name-slug>/` pages), the
find-a-lawyer member directory (`/for-the-public/find-a-lawyer/`, whose listing lines link to the same
`/register/` entry pages), and those entry pages — covering lawyers currently holding a practising
certificate and lawyers the register shows as not currently holding one. Lane: `registers/lawyers`.
Corpus: estate-lawyers (consumer ask estate-lawyers-all@2026-12-07, amending estate-lawyers-register@2026-12-05).
Draft, in this folder; the integrator moves it. Reconnoitred 6 December 2026 (7 page reads) and re-confirmed
9 December 2026 (10 browser reads, listed below); the collection pass starts the night of 9 December 2026.

1. **Is the page open?** Yes, by browser. Every page asked in recon answered HTTP 200 with no login, key or
   challenge: the find-a-lawyer listing (empty search "Showing 10 of 6,215 results", 9 December 2026), the
   registry-lookup name search ("smith" → "Showing 10 of 197 results"), the entry page
   `/register/joshua-smith/`, and the privacy/copyright/disclaimer page. Both search surfaces are
   JavaScript-rendered and read the way a browser reads them. The **plain non-browser HTTP client is
   refused**: it gets an Imperva/Incapsula JavaScript interstitial instead of the page (observed on
   robots.txt, 6 December 2026, and confirmed by the fetch-layer behaviour) — that refusal is a recipe fix,
   not a hold: the lane reads through a standard automated browser, the way a human reader reaches the site,
   and no challenge or CAPTCHA was ever met on that browser leg. No login or member-only area is touched
   ("LOG IN TO REGISTRY" is a link only; never followed). No robots directive was ever retrieved: the
   plain-client robots.txt read met the interstitial (a failed read, logged 6 December 2026 and not
   repeated — the gate's robots cache is seeded "unreadable" so the lane sends no further plain requests),
   so "no directive found" is honoured by keeping the stricter 5 s floor regardless.
2. **Is storing it lawful copying?** The register of lawyers is a statutory public register, kept under the
   Lawyers and Conveyancers Act 2006 (ss 313–314: NZLS must maintain a register of lawyers and make it
   available for public inspection), and the lookup page opens it to anyone without login. The site's
   copyright page has moved (a 404 observed at the old `/about-us/copyright/` address on 9 December 2026);
   the consolidated "Privacy, copyright and disclaimer" page (`/about-us/contact/privacy-copyright-and-disclaimer/`,
   read 9 December 2026) carries the Website Terms and Conditions ("The information available here is
   intended to provide general information to the public …"). Nothing read in recon states a bar on
   reproducing the public register's entries for research with attribution, but the whole terms page is
   captured whole on the first pass and a lawyer confirms before anything is sold (track G). Attribution on
   every row and view: "Source: New Zealand Law Society public register (www.lawsociety.org.nz)".
3. **What terms did we accept?** None by click (the cookie banner is declined by closing it; no consent
   given beyond what a normal visit implies). The disclaimer read bars nothing we do: the information "is
   not legal advice" and may be amended without notice — the lane serves the register as it printed on the
   day and re-reads changed entries. The lookup page's own note — "If you have any concerns about the
   information returned as a result of your search, please call 0800 22 30 30" — is a contact for concerns,
   and a direct request from NZLS to stop is honoured immediately and the pass halts.
4. **What does privacy law, or the register's statute, limit?** The entry prints the lawyer's name,
   practising-certificate status and dates, employer/firm and its business post address, business email,
   admission court and date, and a PAGE UPDATED date. These are the details of a regulated professional
   published so the public can check practising status — the register's statutory purpose — and the
   as-received entry is captured whole. No home address appears on the open entry; no former/other-names
   field exists (reported absent, never inferred); no numeric registry id is shown (the name-slug URL is
   the entry's own address). The lane serves what the entry prints for the business; the consumer's ask
   wants no personal contact detail beyond that, and nothing is extracted or enriched beyond the entry.

Crawl delay: none stated (robots.txt unreadable behind the interstitial — logged failed read, never
repeated). Floor: 5 s, one connection, one request at a time, off-peak (22:00 to 06:00 NZ time), a hard
nightly read budget, nothing fetched twice (per-slug seen set, per-surname done set; per-URL manifest
dedupe). A challenge or CAPTCHA on the browser leg is a failed read: logged in the gap ledger, the run
stops, nothing is solved. Author: lawyers-1 session (cron one-shot), 9 December 2026.
