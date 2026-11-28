"""Fetching public web pages for research, politely and safely.

* Only public http(s) addresses (internal / private networks are blocked, every redirect is re-checked).
* robots.txt is respected for our user agent.
* LinkedIn is never fetched (no scraping); its pages may only be referenced as URLs found elsewhere.
"""

import ipaddress
import re
import socket
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import frappe
import requests

from savyant_hq.utils import root_domain

USER_AGENT = "Mozilla/5.0 (compatible; SavyantHQ/2.0; B2B business research)"
ROBOTS_AGENT = "SavyantHQ"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}")
_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js")
_INTERESTING_LINK = re.compile(r"about|team|leadership|management|contact|career|job|news|press|media|investor", re.I)
MAX_BYTES = 2_000_000
NO_FETCH_DOMAINS = {"linkedin.com", "lnkd.in"}


class FetchBlocked(ValueError):
	pass


def _check_public(url: str) -> str:
	parsed = urlparse(url if "://" in url else "https://" + url)
	if parsed.scheme not in ("http", "https") or not parsed.hostname:
		raise FetchBlocked(f"Only http(s) URLs are allowed: {url}")
	if root_domain(parsed.hostname) in NO_FETCH_DOMAINS:
		raise FetchBlocked("LinkedIn pages are never fetched (no scraping). Use other public sources.")
	try:
		infos = socket.getaddrinfo(parsed.hostname, None)
	except socket.gaierror as e:
		raise FetchBlocked(f"Cannot resolve host {parsed.hostname}") from e
	for info in infos:
		ip = ipaddress.ip_address(info[4][0])
		if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
			raise FetchBlocked(f"Blocked non-public address for {parsed.hostname}")
	return parsed.geturl()


def robots_allowed(url: str) -> bool:
	"""True if robots.txt allows our agent to fetch this URL. Cached per host for a day."""
	parsed = urlparse(url)
	key = f"hq_robots::{parsed.scheme}://{parsed.netloc}"
	cached = frappe.cache.get_value(key)
	if cached is None:
		try:
			resp = requests.get(f"{parsed.scheme}://{parsed.netloc}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=10)
			cached = resp.text if resp.status_code == 200 else ""
		except requests.RequestException:
			cached = ""
		frappe.cache.set_value(key, cached, expires_in_sec=86400)
	if not cached:
		return True
	rp = robotparser.RobotFileParser()
	rp.parse(cached.splitlines())
	return rp.can_fetch(ROBOTS_AGENT, url) and rp.can_fetch("*", url)


def fetch_url(url: str, max_chars: int = 12000) -> dict:
	url = _check_public(url)
	if not robots_allowed(url):
		raise FetchBlocked(f"robots.txt does not allow fetching {url}")
	session = requests.Session()
	resp = None
	for _ in range(6):  # follow redirects by hand so every hop is checked
		resp = session.get(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en"}, timeout=20, allow_redirects=False, stream=True)
		if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
			url = _check_public(urljoin(url, resp.headers.get("location", "")))
			resp.close()
			continue
		break
	else:
		raise FetchBlocked("Too many redirects")

	ctype = resp.headers.get("content-type", "")
	if "html" not in ctype and "text" not in ctype:
		resp.close()
		return {"url": url, "status": resp.status_code, "error": f"Unsupported content type: {ctype or 'unknown'}"}

	raw = resp.raw.read(MAX_BYTES, decode_content=True)
	resp.close()
	html = raw.decode(resp.encoding or "utf-8", errors="ignore")

	from bs4 import BeautifulSoup

	soup = BeautifulSoup(html, "html.parser")
	title = soup.title.get_text(strip=True) if soup.title else ""
	emails = sorted({e for e in EMAIL_RE.findall(html) if not e.lower().endswith(_IMAGE_EXT)})[:30]
	links = []
	for a in soup.find_all("a", href=True):
		label = a.get_text(" ", strip=True)[:60]
		href = urljoin(url, a["href"])
		if _INTERESTING_LINK.search(label + " " + a["href"]) and href.startswith("http") and href not in [l["url"] for l in links]:
			links.append({"text": label, "url": href})
		if len(links) >= 25:
			break
	for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
		tag.decompose()
	text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
	return {
		"url": url,
		"status": resp.status_code,
		"title": title,
		"text": text[:max_chars],
		"truncated": len(text) > max_chars,
		"emails_on_page": emails,
		"useful_links": links,
	}


def email_on_page(email: str, url: str) -> tuple[bool, str]:
	"""Re-open the source page and confirm the email is published there. Never guesses."""
	if not email or not url:
		return False, "no email or source URL"
	try:
		page = fetch_url(url, max_chars=400000)
	except Exception as e:
		return False, f"could not open source page ({str(e)[:200]})"
	needle = email.strip().lower()
	if needle in {e.lower() for e in page.get("emails_on_page", [])} or needle in (page.get("text") or "").lower():
		return True, "found on source page"
	return False, "email not found on the source page"
