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
# Réglages
# ======================
UA_LIST = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]
VIEWPORT_LIST = [
    {"width": 1280, "height": 800},
    {"width": 1366, "height": 768},
    {"width": 1920, "height": 1080},
]

# Timeouts augmentés
GOTO_TIMEOUT = 60000
SEL_TIMEOUT = 30000
CHALLENGE_TIMEOUT = 60000

BASE = "https://fr.indeed.com"
RESULTS_PER_PAGE = 15
OFFSET_STEP = 10

# Délai entre pages augmenté
PAGE_DELAY_MIN = 3.0
PAGE_DELAY_MAX = 6.0

# Retry configuration
MAX_RETRIES = 3
RETRY_DELAYS = [5, 10, 20]  # secondes

EXTRA_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.6,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "sec-ch-ua": '"Chromium";v="120", "Google Chrome";v="120", "Not=A?Brand";v="99"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}

# Script stealth amélioré
STEALTH_SCRIPT = """
// Webdriver
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });

// Plugins
Object.defineProperty(navigator, 'plugins', {
    get: () => {
        const plugins = [
            { name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer' },
            { name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai' },
            { name: 'Native Client', filename: 'internal-nacl-plugin' }
        ];
        return plugins;
    }
});

// Languages
Object.defineProperty(navigator, 'languages', { get: () => ['fr-FR', 'fr', 'en-US', 'en'] });

// Platform
Object.defineProperty(navigator, 'platform', { get: () => 'Win32' });

// Hardware concurrency
Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8 });

// Device memory
Object.defineProperty(navigator, 'deviceMemory', { get: () => 8 });

// Permissions
const originalQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (parameters) => (
    parameters.name === 'notifications' ?
        Promise.resolve({ state: Notification.permission }) :
        originalQuery(parameters)
);

// Chrome runtime
window.chrome = {
    runtime: {}
};

// WebGL vendor
const getParameter = WebGLRenderingContext.prototype.getParameter;
WebGLRenderingContext.prototype.getParameter = function(parameter) {
    if (parameter === 37445) return 'Intel Inc.';
    if (parameter === 37446) return 'Intel Iris OpenGL Engine';
    return getParameter.apply(this, arguments);
};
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

async def random_mouse_movements(page, num_moves: int = 3):
    """Simule des mouvements de souris aléatoires"""
    try:
        for _ in range(num_moves):
            x = random.randint(100, 800)
            y = random.randint(100, 600)
            await page.mouse.move(x, y)
            await asyncio.sleep(random.uniform(0.1, 0.3))
    except:
        pass

async def random_scroll(page, scrolls: int = 3):
    """Scroll aléatoire sur la page"""
    try:
        for _ in range(scrolls):
            scroll_amount = random.randint(200, 500)
            await page.evaluate(f"window.scrollBy(0, {scroll_amount})")
            await asyncio.sleep(random.uniform(0.3, 0.8))

        # Remonter un peu
        await page.evaluate(f"window.scrollBy(0, -{random.randint(100, 300)})")
        await asyncio.sleep(random.uniform(0.2, 0.5))
    except:
        pass

async def wait_for_challenge(page, timeout: int = CHALLENGE_TIMEOUT) -> bool:
    """Attend que le challenge 'Un instant...' se résolve"""
    start = asyncio.get_event_loop().time()

    Actor.log.info("⏳ Détection de challenge en cours...")

    while (asyncio.get_event_loop().time() - start) < (timeout / 1000):
        try:
            title = await page.title()

            # Si le titre ne contient pas "instant" ou "moment", on est bon
            if "instant" not in title.lower() and "moment" not in title.lower():
                # Vérifier qu'on a bien du contenu
                count = await page.locator("div.cardOutline.tapItem, body").count()
                if count > 0:
                    Actor.log.info("✓ Challenge résolu")
                    return True

            # Simuler activité pendant l'attente
            if random.random() < 0.3:
                await random_mouse_movements(page, 1)

        except Exception as e:
            Actor.log.debug(f"Erreur détection challenge: {str(e)[:50]}")

        await asyncio.sleep(1.0)

    Actor.log.warning("⚠️ Challenge timeout")
    return False

# ======================
# Proxy frais
# ======================
async def get_fresh_proxy() -> Dict[str, Any]:
    """Nouvelle IP résidentielle à chaque appel"""
    session_id = f"indeed_{random.randint(100000, 999999)}_{int(asyncio.get_event_loop().time() * 1000)}"

    proxy_conf = await Actor.create_proxy_configuration(
        groups=['RESIDENTIAL'],
        country_code='FR'
    )
    proxy_info = await proxy_conf.new_proxy_info(session_id=session_id)

    return {
        "server": f"{proxy_info.scheme}://{proxy_info.hostname}:{proxy_info.port}",
        "username": proxy_info.username,
        "password": proxy_info.password,
    }

# ======================
# Fetch avec WARMUP et comportement humain
# ======================
async def fetch_page_with_warmup(query: str, location: str, offset: int, page_num: int, retry: int = 0) -> Optional[str]:
    """
    Pour chaque page:
    1. Nouvelle IP résidentielle
    2. Visite homepage (warmup) + comportement humain
    3. Accepte cookies
    4. Va sur la page de recherche avec offset
    5. Capture HTML
    6. Ferme tout
    """

    if retry > 0:
        Actor.log.info(f"[PAGE {page_num}] 🔄 Retry {retry}/{MAX_RETRIES}")

    proxy_conf = await get_fresh_proxy()

    p = await async_playwright().start()

    browser = await p.chromium.launch(
        headless=True,
        proxy=proxy_conf,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-web-security",
            "--disable-features=IsolateOrigins,site-per-process",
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
        geolocation={"latitude": 43.6047, "longitude": 1.4442},  # Toulouse
        permissions=["geolocation"],
    )
    await context.add_init_script(STEALTH_SCRIPT)

    # Bloquer ressources lourdes MAIS garder certaines images pour paraître réel
    await context.route("**/*", lambda route: (
        route.abort() if route.request.resource_type in ["media", "font"]
        or (route.request.resource_type == "image" and random.random() < 0.7)  # 70% d'images bloquées
        else route.continue_()
    ))

    html_content = None

    try:
        page = await context.new_page()

        # ===== ÉTAPE 1: WARMUP SUR HOMEPAGE =====
        Actor.log.info(f"[PAGE {page_num}] 🏠 Warmup homepage...")

        try:
            resp = await page.goto(BASE, wait_until="domcontentloaded", timeout=GOTO_TIMEOUT)
            if not resp or resp.status >= 400:
                Actor.log.warning(f"[PAGE {page_num}] ❌ Homepage status {resp.status if resp else None}")
                raise Exception(f"Homepage status {resp.status if resp else None}")
        except Exception as e:
            Actor.log.warning(f"[PAGE {page_num}] ❌ Homepage erreur: {str(e)[:60]}")
            raise

        # Attendre un peu pour charger
        await asyncio.sleep(random.uniform(1.0, 2.0))

        # Attendre challenge homepage si nécessaire
        title = await page.title()
        if "instant" in title.lower() or "moment" in title.lower():
            Actor.log.info(f"[PAGE {page_num}] ⏳ Challenge homepage détecté")
            if not await wait_for_challenge(page, CHALLENGE_TIMEOUT):
                Actor.log.warning(f"[PAGE {page_num}] ❌ Challenge homepage timeout")
                raise Exception("Challenge homepage timeout")

        # Accepter cookies
        try:
            btn = page.locator("#onetrust-accept-btn-handler, button:has-text('Tout accepter')").first
            if await btn.is_visible(timeout=3000):
                await asyncio.sleep(random.uniform(0.5, 1.0))
                await btn.click()
                Actor.log.info(f"[PAGE {page_num}] ✓ Cookies acceptés")
                await asyncio.sleep(random.uniform(0.3, 0.6))
        except:
            pass

        # Comportement humain sur homepage
        Actor.log.info(f"[PAGE {page_num}] 🖱️ Simulation comportement humain...")
        await random_mouse_movements(page, random.randint(2, 4))
        await random_scroll(page, random.randint(2, 3))

        # Délai avant recherche
        await asyncio.sleep(random.uniform(2.0, 3.5))

        # ===== ÉTAPE 2: PAGE DE RECHERCHE =====
        search_url = build_search_url(query, location, offset)
        Actor.log.info(f"[PAGE {page_num}] 🔍 Recherche offset={offset}...")

        try:
            resp = await page.goto(search_url, wait_until="domcontentloaded", timeout=GOTO_TIMEOUT)
            status = resp.status if resp else None

            if not status:
                raise Exception("Pas de réponse")

            if status == 403:
                Actor.log.warning(f"[PAGE {page_num}] ❌ 403 Forbidden - Détection bot")
                raise Exception("403 Forbidden")

            if status >= 400:
                Actor.log.warning(f"[PAGE {page_num}] ❌ Recherche status {status}")
                raise Exception(f"Status {status}")

        except Exception as e:
            Actor.log.warning(f"[PAGE {page_num}] ❌ Recherche erreur: {str(e)[:60]}")
            raise

        # Attendre un peu
        await asyncio.sleep(random.uniform(1.5, 2.5))

        # Challenge après recherche?
        title = await page.title()
        if "instant" in title.lower() or "moment" in title.lower():
            Actor.log.info(f"[PAGE {page_num}] ⏳ Challenge recherche détecté")
            if not await wait_for_challenge(page, CHALLENGE_TIMEOUT):
                Actor.log.warning(f"[PAGE {page_num}] ❌ Challenge recherche timeout")
                raise Exception("Challenge recherche timeout")

        # Comportement humain sur page de résultats
        await random_mouse_movements(page, random.randint(1, 3))
        await asyncio.sleep(random.uniform(0.5, 1.0))

        # Attendre les jobs
        try:
            await page.wait_for_selector("div.cardOutline.tapItem", timeout=SEL_TIMEOUT)
        except PwTimeout:
            # Vérifier si fin des résultats
            content = await page.content()
            if "aucun résultat" in content.lower() or "no results" in content.lower():
                Actor.log.info(f"[PAGE {page_num}] 📭 Fin des résultats")
                return None

            Actor.log.warning(f"[PAGE {page_num}] ⚠️ Pas de jobs trouvés (timeout)")
            raise Exception("Pas de jobs trouvés")

        # Scroll sur les résultats
        await random_scroll(page, random.randint(2, 4))
        await asyncio.sleep(random.uniform(0.5, 1.0))

        # Capturer le HTML
        html_content = await page.content()

        # Vérifier qu'on a bien des jobs
        job_count = await page.locator("div.cardOutline.tapItem").count()
        Actor.log.info(f"[PAGE {page_num}] ✅ {job_count} jobs trouvés, HTML capturé ({len(html_content)} bytes)")

    except Exception as e:
        Actor.log.error(f"[PAGE {page_num}] ❌ Erreur globale: {str(e)[:80]}")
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
# Fetch avec retry
# ======================
async def fetch_page_with_retry(query: str, location: str, offset: int, page_num: int) -> Optional[str]:
    """Tente de fetch une page avec retry et backoff exponentiel"""

    for attempt in range(MAX_RETRIES):
        html_content = await fetch_page_with_warmup(query, location, offset, page_num, retry=attempt)

        if html_content:
            return html_content

        # Si échec et qu'il reste des tentatives, attendre avant retry
        if attempt < MAX_RETRIES - 1:
            delay = RETRY_DELAYS[attempt]
            Actor.log.info(f"[PAGE {page_num}] ⏱️ Attente {delay}s avant retry...")
            await asyncio.sleep(delay)

    Actor.log.error(f"[PAGE {page_num}] ❌ Échec après {MAX_RETRIES} tentatives")
    return None

# ======================
# Parse HTML localement
# ======================
async def parse_html_locally(html_pages: List[str], limit_jobs: int) -> List[Dict[str, Any]]:
    """Parse les HTMLs en local, SANS proxy."""
    Actor.log.info(f"[PARSE] Extraction locale de {len(html_pages)} pages...")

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

            cards = await page.evaluate(f"""
            () => Array.from(document.querySelectorAll("div.cardOutline.tapItem"))
              .slice(0, {RESULTS_PER_PAGE})
              .map(card => {{
                const titleEl = card.querySelector("h2.jobTitle span");
                const companyEl = card.querySelector("span[data-testid='company-name']");
                const locEl = card.querySelector("div[data-testid='text-location']");
                const salaryEl = card.querySelector("li.salary-snippet-container div");
                const linkEl = card.querySelector("h2.jobTitle a");
                return {{
                    title: titleEl ? titleEl.textContent.trim() : null,
                    company: companyEl ? companyEl.textContent.trim() : null,
                    location: locEl ? locEl.textContent.trim() : null,
                    salary: salaryEl ? salaryEl.textContent.trim() : null,
                    url: linkEl ? linkEl.getAttribute('href') : null
                }};
              }})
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

            Actor.log.info(f"[PARSE] Page {i+1}/{len(html_pages)}: +{page_jobs} jobs (total: {len(jobs)})")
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
    Stratégie:
    1. Pour chaque page: nouvelle IP → warmup homepage → comportement humain → recherche → capture HTML
    2. Retry automatique en cas d'échec
    3. Parse tout en local sans proxy
    """
    needed_pages = max(1, math.ceil(limit_jobs / RESULTS_PER_PAGE))

    Actor.log.info(f"[MAIN] 🎯 Objectif: {limit_jobs} jobs (~{needed_pages} pages)")

    html_pages: List[str] = []
    consecutive_failures = 0
    max_consecutive_failures = 3  # Augmenté à 3

    # PHASE 1: Fetch avec warmup
    Actor.log.info(f"\n{'='*50}")
    Actor.log.info(f"📥 PHASE 1: FETCH (warmup + comportement humain)")
    Actor.log.info(f"{'='*50}\n")

    for page_num in range(needed_pages):
        offset = page_num * OFFSET_STEP

        Actor.log.info(f"{'─'*50}")
        Actor.log.info(f"📄 Page {page_num + 1}/{needed_pages} (offset={offset})")
        Actor.log.info(f"{'─'*50}")

        html_content = await fetch_page_with_retry(query, location, offset, page_num + 1)

        if html_content:
            html_pages.append(html_content)
            consecutive_failures = 0
            Actor.log.info(f"[MAIN] ✅ Page {page_num + 1} récupérée ({len(html_pages)} total)")
        else:
            consecutive_failures += 1
            Actor.log.warning(f"[MAIN] ⚠️ Échec page {page_num + 1} ({consecutive_failures}/{max_consecutive_failures})")

            if consecutive_failures >= max_consecutive_failures:
                Actor.log.warning(f"[MAIN] 🛑 Trop d'échecs consécutifs, arrêt du scraping")
                break

        # Délai entre pages (sauf dernière)
        if page_num < needed_pages - 1 and html_content:
            delay = random.uniform(PAGE_DELAY_MIN, PAGE_DELAY_MAX)
            Actor.log.info(f"[MAIN] ⏱️ Pause de {delay:.1f}s avant page suivante...\n")
            await asyncio.sleep(delay)

    Actor.log.info(f"\n{'='*50}")
    Actor.log.info(f"[FETCH] ✓ {len(html_pages)}/{needed_pages} pages récupérées")
    Actor.log.info(f"{'='*50}\n")

    if not html_pages:
        Actor.log.error("[MAIN] ❌ Aucune page récupérée")
        return []

    # PHASE 2: Parse local
    Actor.log.info(f"{'='*50}")
    Actor.log.info(f"📄 PHASE 2: EXTRACTION DES JOBS")
    Actor.log.info(f"{'='*50}\n")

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
        Actor.log.info("🚀 INDEED SCRAPER V11 - Anti-Bot Enhanced")
        Actor.log.info("=" * 60)
        Actor.log.info(f"📋 Query: '{query}'")
        Actor.log.info(f"📍 Location: '{location}'")
        Actor.log.info(f"🎯 Limite: {limit_jobs} jobs")
        Actor.log.info("=" * 60)

        jobs = await scrape_indeed(query, location, limit_jobs)

        if not jobs:
            Actor.log.warning("\n[MAIN] ❌ Aucun job extrait")
            return

        await Actor.push_data(jobs)

        Actor.log.info("\n" + "=" * 60)
        Actor.log.info(f"🎉 SUCCÈS: {len(jobs)} jobs extraits et sauvegardés!")
        Actor.log.info("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())
