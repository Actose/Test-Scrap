import asyncio
import html
import random
import re
import math
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlencode

from apify import Actor
from playwright.async_api import async_playwright, TimeoutError as PwTimeout

# ======================
# Configuration optimisée
# ======================
UA_LIST = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]

VIEWPORT_LIST = [
    {"width": 1366, "height": 768},
    {"width": 1920, "height": 1080},
]

# Timeouts optimisés
GOTO_TIMEOUT = 50000  # 50s pour networkidle
SEL_TIMEOUT = 25000   # 25s pour sélecteurs

BASE = "https://fr.indeed.com"
RESULTS_PER_PAGE = 15
OFFSET_STEP = 10

# Délais réduits
PAGE_DELAY_MIN = 2.0
PAGE_DELAY_MAX = 4.0

# Retry réduit
MAX_RETRIES = 2
RETRY_DELAYS = [3, 8]  # secondes

EXTRA_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",  # "none" car première navigation
    "Sec-Fetch-User": "?1",
}

# Stealth minimal mais efficace
STEALTH_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
Object.defineProperty(navigator, 'languages', { get: () => ['fr-FR', 'fr'] });
window.chrome = { runtime: {} };
"""

# ======================
# Utils
# ======================
def to_abs(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    return url if url.startswith("http") else urljoin(BASE, url)

def clean_text(t: Optional[str]) -> Optional[str]:
    if not t:
        return None
    t = html.unescape(t).strip()
    return re.sub(r"\s+", " ", t)

def build_search_url(query: str, location: str, offset: int = 0) -> str:
    params = {"q": query, "l": location}
    if offset > 0:
        params["start"] = str(offset)
    return f"{BASE}/jobs?{urlencode(params)}"

# ======================
# Proxy avec session longue durée
# ======================
async def get_proxy_with_session(country_code: str = 'FR') -> Dict[str, Any]:
    """Proxy avec session qui dure plusieurs minutes"""
    session_id = f"indeed_{random.randint(100000, 999999)}"

    proxy_conf = await Actor.create_proxy_configuration(
        groups=['RESIDENTIAL'],
        country_code=country_code
    )
    proxy_info = await proxy_conf.new_proxy_info(session_id=session_id)

    return {
        "server": f"{proxy_info.scheme}://{proxy_info.hostname}:{proxy_info.port}",
        "username": proxy_info.username,
        "password": proxy_info.password,
    }

# ======================
# Fetch SIMPLIFIÉ - Direct sur recherche (PAS de warmup)
# ======================
async def fetch_page_direct(query: str, location: str, offset: int, page_num: int, retry: int = 0, country_code: str = 'FR') -> Optional[str]:
    """
    Approche SIMPLIFIÉE :
    1. Nouvelle IP résidentielle
    2. VA DIRECTEMENT sur la page de recherche (PAS de warmup homepage)
    3. Accepte cookies si besoin
    4. Capture HTML
    5. Ferme
    """

    if retry > 0:
        Actor.log.info(f"[PAGE {page_num}] 🔄 Retry {retry}/{MAX_RETRIES} (proxy: {country_code})")
    else:
        Actor.log.info(f"[PAGE {page_num}] 🌍 Proxy: {country_code}")

    proxy_conf = await get_proxy_with_session(country_code)

    p = await async_playwright().start()

    browser = await p.chromium.launch(
        headless=True,
        proxy=proxy_conf,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-dev-shm-usage",
        ]
    )

    ua = random.choice(UA_LIST)
    viewport = random.choice(VIEWPORT_LIST)

    context = await browser.new_context(
        user_agent=ua,
        viewport=viewport,
        locale="fr-FR",
        timezone_id="Europe/Paris",
        extra_http_headers=EXTRA_HEADERS,
    )
    await context.add_init_script(STEALTH_SCRIPT)

    # Bloquer images/media/fonts pour être rapide
    await context.route("**/*", lambda route: (
        route.abort() if route.request.resource_type in ["image", "media", "font", "stylesheet"]
        else route.continue_()
    ))

    html_content = None

    try:
        page = await context.new_page()

        # ===== VA DIRECTEMENT SUR LA RECHERCHE (PAS DE WARMUP) =====
        search_url = build_search_url(query, location, offset)
        Actor.log.info(f"[PAGE {page_num}] 🔍 Direct search offset={offset}")

        try:
            # Pour les pages avec offset, attendre networkidle (JS asynchrone)
            wait_mode = "networkidle" if offset > 0 else "domcontentloaded"
            resp = await page.goto(search_url, wait_until=wait_mode, timeout=GOTO_TIMEOUT)
            status = resp.status if resp else None

            if not status:
                raise Exception("Pas de réponse")

            if status == 403:
                Actor.log.warning(f"[PAGE {page_num}] ❌ 403 - Proxy probablement détecté")
                raise Exception("403 Forbidden")

            if status >= 400:
                Actor.log.warning(f"[PAGE {page_num}] ❌ Status {status}")
                raise Exception(f"Status {status}")

            Actor.log.info(f"[PAGE {page_num}] ✓ Status {status} (wait={wait_mode})")

        except Exception as e:
            Actor.log.warning(f"[PAGE {page_num}] ❌ Erreur navigation: {str(e)[:60]}")
            raise

        # Attendre plus longtemps pour les pages offset (lazy loading)
        wait_time = random.uniform(2.0, 3.5) if offset > 0 else random.uniform(1.0, 2.0)
        await asyncio.sleep(wait_time)

        # Vérifier si challenge
        title = await page.title()
        if "instant" in title.lower() or "moment" in title.lower():
            Actor.log.info(f"[PAGE {page_num}] ⏳ Challenge détecté, attente...")

            # Attendre résolution (max 30s)
            for _ in range(30):
                await asyncio.sleep(1)
                new_title = await page.title()
                if "instant" not in new_title.lower():
                    Actor.log.info(f"[PAGE {page_num}] ✓ Challenge résolu")
                    break
            else:
                Actor.log.warning(f"[PAGE {page_num}] ⚠️ Challenge timeout")
                raise Exception("Challenge timeout")

        # Accepter cookies
        try:
            btn = page.locator("#onetrust-accept-btn-handler").first
            if await btn.is_visible(timeout=2000):
                await btn.click()
                await asyncio.sleep(0.5)
                Actor.log.info(f"[PAGE {page_num}] ✓ Cookies acceptés")
        except:
            pass

        # Attendre les jobs avec plusieurs sélecteurs possibles
        job_found = False
        selectors = [
            "div.cardOutline.tapItem",           # Sélecteur principal
            "div.job_seen_beacon",               # Alternatif 1
            "a.jcs-JobTitle",                    # Alternatif 2
            "[data-testid='job-card']",          # Alternatif 3
        ]

        for selector in selectors:
            try:
                await page.wait_for_selector(selector, timeout=8000)
                Actor.log.info(f"[PAGE {page_num}] ✓ Jobs trouvés (selector: {selector})")
                job_found = True
                break
            except PwTimeout:
                continue

        if not job_found:
            # Dernière chance : vérifier si HTML contient des jobs
            content = await page.content()

            if "aucun résultat" in content.lower() or "no results" in content.lower():
                Actor.log.info(f"[PAGE {page_num}] 📭 Fin des résultats")
                return None

            # Vérifier si il y a au moins "job" dans le contenu
            if "jobTitle" in content or "job_seen_beacon" in content:
                Actor.log.warning(f"[PAGE {page_num}] ⚠️ Jobs présents mais sélecteurs échoués, tentative extraction...")
            else:
                Actor.log.warning(f"[PAGE {page_num}] ❌ Pas de jobs détectés")
                raise Exception("Pas de jobs")

        # Capturer HTML
        html_content = await page.content()

        # Vérifier nombre de jobs
        job_count = await page.locator("div.cardOutline.tapItem").count()
        Actor.log.info(f"[PAGE {page_num}] ✅ {job_count} jobs ({len(html_content)} bytes)")

    except Exception as e:
        Actor.log.error(f"[PAGE {page_num}] ❌ {str(e)[:80]}")
        html_content = None
    finally:
        try:
            await context.close()
            await browser.close()
            await p.stop()
        except:
            pass

    return html_content

# ======================
# Fetch avec retry et rotation pays proxy
# ======================
async def fetch_page_with_retry(query: str, location: str, offset: int, page_num: int) -> Optional[str]:
    """Retry avec nouvelle IP et rotation pays si 403"""

    # Essayer différents pays si FR bloqué
    COUNTRIES = ['FR', 'BE', 'CH', 'LU']  # France, Belgique, Suisse, Luxembourg
    country_idx = 0

    for attempt in range(MAX_RETRIES):
        # Alterner les pays si 403 répétés
        country = COUNTRIES[country_idx % len(COUNTRIES)]

        html_content = await fetch_page_direct(query, location, offset, page_num, retry=attempt, country_code=country)

        if html_content:
            return html_content

        # Si échec, essayer un autre pays au prochain retry
        country_idx += 1

        # Attendre avant retry
        if attempt < MAX_RETRIES - 1:
            delay = RETRY_DELAYS[attempt]
            Actor.log.info(f"[PAGE {page_num}] ⏱️ Attente {delay}s avant retry (prochain pays: {COUNTRIES[country_idx % len(COUNTRIES)]})...")
            await asyncio.sleep(delay)

    Actor.log.error(f"[PAGE {page_num}] ❌ Échec après {MAX_RETRIES} tentatives")
    return None

# ======================
# Parse HTML
# ======================
async def parse_html_locally(html_pages: List[str], limit_jobs: int) -> List[Dict[str, Any]]:
    """Parse les HTMLs en local"""
    Actor.log.info(f"[PARSE] Extraction de {len(html_pages)} pages...")

    p = await async_playwright().start()
    browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
    context = await browser.new_context()

    jobs: List[Dict[str, Any]] = []
    seen_urls: set = set()

    try:
        for i, html_doc in enumerate(html_pages):
            if len(jobs) >= limit_jobs:
                break

            page = await context.new_page()
            await page.set_content(html_doc, wait_until="domcontentloaded")

            # Essayer plusieurs sélecteurs pour extraire les jobs
            cards = await page.evaluate(f"""
            () => {{
                // Essayer le sélecteur principal
                let elements = Array.from(document.querySelectorAll("div.cardOutline.tapItem"));

                // Si vide, essayer sélecteurs alternatifs
                if (elements.length === 0) {{
                    elements = Array.from(document.querySelectorAll("div.job_seen_beacon"));
                }}
                if (elements.length === 0) {{
                    elements = Array.from(document.querySelectorAll("[data-testid='job-card']"));
                }}

                return elements.slice(0, {RESULTS_PER_PAGE}).map(card => {{
                    const titleEl = card.querySelector("h2.jobTitle span, a.jcs-JobTitle span, h2 a span");
                    const companyEl = card.querySelector("span[data-testid='company-name'], .companyName");
                    const locEl = card.querySelector("div[data-testid='text-location'], .companyLocation");
                    const salaryEl = card.querySelector("li.salary-snippet-container div, .salary-snippet");
                    const linkEl = card.querySelector("h2.jobTitle a, a.jcs-JobTitle");
                    return {{
                        title: titleEl ? titleEl.textContent.trim() : null,
                        company: companyEl ? companyEl.textContent.trim() : null,
                        location: locEl ? locEl.textContent.trim() : null,
                        salary: salaryEl ? salaryEl.textContent.trim() : null,
                        url: linkEl ? linkEl.getAttribute('href') : null
                    }};
                }});
            }}
            """)

            page_jobs = 0
            for c in cards:
                if len(jobs) >= limit_jobs:
                    break
                url = to_abs(c.get("url"))
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    jobs.append({
                        "title": clean_text(c.get("title")),
                        "company": clean_text(c.get("company")),
                        "location": clean_text(c.get("location")),
                        "salary": clean_text(c.get("salary")),
                        "url": url,
                    })
                    page_jobs += 1

            Actor.log.info(f"[PARSE] Page {i+1}: +{page_jobs} jobs (total: {len(jobs)})")
            await page.close()

    finally:
        try:
            await context.close()
            await browser.close()
            await p.stop()
        except:
            pass

    return jobs

# ======================
# Orchestrateur
# ======================
async def scrape_indeed(query: str, location: str, limit_jobs: int) -> List[Dict[str, Any]]:
    """
    Stratégie OPTIMISÉE V12:
    1. Direct sur recherche (PAS de warmup)
    2. Retry avec nouvelle IP
    3. Parse local
    """
    needed_pages = max(1, math.ceil(limit_jobs / RESULTS_PER_PAGE))

    Actor.log.info(f"[MAIN] 🎯 Objectif: {limit_jobs} jobs (~{needed_pages} pages)")
    Actor.log.info(f"[MAIN] 📥 FETCH direct (sans warmup)")

    html_pages: List[str] = []
    consecutive_failures = 0
    max_consecutive_failures = 3

    for page_num in range(needed_pages):
        offset = page_num * OFFSET_STEP

        Actor.log.info(f"[MAIN] 📄 Page {page_num + 1}/{needed_pages} (offset={offset})")

        html_content = await fetch_page_with_retry(query, location, offset, page_num + 1)

        if html_content:
            html_pages.append(html_content)
            consecutive_failures = 0
            Actor.log.info(f"[MAIN] ✅ Page {page_num + 1} OK ({len(html_pages)} total)")
        else:
            consecutive_failures += 1
            Actor.log.warning(f"[MAIN] ⚠️ Échec page {page_num + 1} ({consecutive_failures}/{max_consecutive_failures})")

            if consecutive_failures >= max_consecutive_failures:
                Actor.log.warning(f"[MAIN] 🛑 Arrêt après {consecutive_failures} échecs")
                break

        # Délai entre pages
        if page_num < needed_pages - 1 and html_content:
            delay = random.uniform(PAGE_DELAY_MIN, PAGE_DELAY_MAX)
            await asyncio.sleep(delay)

    Actor.log.info(f"[MAIN] ✓ {len(html_pages)}/{needed_pages} pages récupérées")

    if not html_pages:
        Actor.log.error("[MAIN] ❌ Aucune page récupérée")
        return []

    # Parse
    Actor.log.info(f"[MAIN] 📄 PARSE des jobs")
    jobs = await parse_html_locally(html_pages, limit_jobs)

    return jobs

# ======================
# Main
# ======================
async def main():
    async with Actor:
        actor_input = await Actor.get_input() or {}
        query = actor_input.get("query", "Comptable")
        location = actor_input.get("location", "Toulouse")
        limit_jobs = int(actor_input.get("limit", 100))

        Actor.log.info("=" * 60)
        Actor.log.info("🚀 INDEED SCRAPER V12 - Optimized Direct")
        Actor.log.info("=" * 60)
        Actor.log.info(f"📋 Query: '{query}'")
        Actor.log.info(f"📍 Location: '{location}'")
        Actor.log.info(f"🎯 Limite: {limit_jobs} jobs")
        Actor.log.info("=" * 60)

        jobs = await scrape_indeed(query, location, limit_jobs)

        if not jobs:
            Actor.log.warning("[MAIN] ❌ Aucun job extrait")
            return

        await Actor.push_data(jobs)

        Actor.log.info("=" * 60)
        Actor.log.info(f"🎉 SUCCÈS: {len(jobs)} jobs extraits!")
        Actor.log.info("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())
