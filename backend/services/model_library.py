"""Real open-licensed 3D (.glb) model discovery, fetching, and local caching service."""

from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

logger = logging.getLogger(__name__)

MODEL_CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "models"
MODEL_CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Verified open-source / public-domain GLB sources indexed for instant lookup
KNOWN_GLB_SOURCES: dict[str, dict[str, str]] = {
    "heart": {
        "filename": "heart.glb",
        "url": "https://raw.githubusercontent.com/yakkun-shinchian/yakubon-3d-heart/main/public/models/heart.glb",
        "animation": "heartbeat",
    },
    "kidney": {
        "filename": "kidney.glb",
        "url": "https://raw.githubusercontent.com/yihalem123/Human-Organ3D/main/models/kidney.glb",
        "animation": "rotation",
    },
    "liver": {
        "filename": "liver.glb",
        "url": "https://raw.githubusercontent.com/yihalem123/Human-Organ3D/main/models/liver.glb",
        "animation": "rotation",
    },
    "lung": {
        "filename": "lung.glb",
        "url": "https://raw.githubusercontent.com/yihalem123/Human-Organ3D/main/models/lung.glb",
        "animation": "scale",
    },
    "stomach": {
        "filename": "stomach.glb",
        "url": "https://raw.githubusercontent.com/yihalem123/Human-Organ3D/main/models/stomach.glb",
        "animation": "rotation",
    },
    "apollo": {
        "filename": "apollo_lunar_module.glb",
        "url": "https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/3D%20Models/Apollo%20Lunar%20Module/Apollo%20Lunar%20Module.glb",
        "animation": "rotation",
    },
    "asteroid": {
        "filename": "asteroid_rq36.glb",
        "url": "https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/3D%20Models/1999%20RQ36%20asteroid/1999%20RQ36%20asteroid.glb",
        "animation": "rotation",
    },
    "telescope": {
        "filename": "atlast_telescope.glb",
        "url": "https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/3D%20Models/Advanced%20Technology%20Large-Aperture%20Space%20Telescope%20(ATLAST)/Advanced%20Technology%20Large-Aperture%20Space%20Telescope%20(ATLAST).glb",
        "animation": "rotation",
    },
    "sun": {
        "filename": "planet_sun.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/sun.glb",
        "animation": "rotation",
    },
    "mercury": {
        "filename": "planet_mercury.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/mercury.glb",
        "animation": "rotation",
    },
    "venus": {
        "filename": "planet_venus.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/venus.glb",
        "animation": "rotation",
    },
    "earth": {
        "filename": "planet_earth.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/earth.glb",
        "animation": "rotation",
    },
    "mars": {
        "filename": "planet_mars.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/mars.glb",
        "animation": "rotation",
    },
    "jupiter": {
        "filename": "planet_jupiter.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/jupiter.glb",
        "animation": "rotation",
    },
    "saturn": {
        "filename": "planet_saturn.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/saturn.glb",
        "animation": "rotation",
    },
    "uranus": {
        "filename": "planet_uranus.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/uranus.glb",
        "animation": "rotation",
    },
    "neptune": {
        "filename": "planet_neptune.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/neptune.glb",
        "animation": "rotation",
    },
    "moon": {
        "filename": "planet_moon.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/moon.glb",
        "animation": "rotation",
    },
    "dna": {
        "filename": "dna_helix.glb",
        "url": "https://raw.githubusercontent.com/Nathandona/Google-DeepMind---Hackathon/main/dna.glb",
        "animation": "rotation",
    },
    "v8_engine": {
        "filename": "v8_engine.glb",
        "url": "https://raw.githubusercontent.com/Nathandona/Google-DeepMind---Hackathon/main/v8_engine.glb",
        "animation": "rotation",
    },
    "iss": {
        "filename": "iss_station.glb",
        "url": "https://raw.githubusercontent.com/shreyaa-web/CelestaView/main/public/models/International_Space_Station.glb",
        "animation": "rotation",
    },
    "rocket": {
        "filename": "jupiter_c_rocket.glb",
        "url": "https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/3D%20Models/Explorer%20Jupiter-C%20Rocket/Explorer%20Jupiter-C%20Rocket.glb",
        "animation": "rotation",
    },
    "rover": {
        "filename": "mars_perseverance_rover.glb",
        "url": "https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/3D%20Models/Mars%202020%20Perseverance%20Rover/Mars%202020%20Perseverance%20Rover.glb",
        "animation": "rotation",
    },
    "voyager": {
        "filename": "voyager_probe.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/voyager.glb",
        "animation": "rotation",
    },
    "jwst": {
        "filename": "james_webb_jwst.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/jwst.glb",
        "animation": "rotation",
    },
    "hubble": {
        "filename": "hubble_telescope.glb",
        "url": "https://raw.githubusercontent.com/vodkashot-star/solar-system/main/client/public/models/hubble.glb",
        "animation": "rotation",
    },
    "robot": {
        "filename": "robot_expressive.glb",
        "url": "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/models/gltf/RobotExpressive/RobotExpressive.glb",
        "animation": "rotation",
    },
    "flower": {
        "filename": "flower_botanical.glb",
        "url": "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/models/gltf/Flower/Flower.glb",
        "animation": "rotation",
    },
}

INDEXED_PUBLIC_GLB_REPOS: list[tuple[str, str]] = [
    ("nasa/NASA-3D-Resources", "master"),
    ("mrdoob/three.js", "dev"),
    ("KhronosGroup/glTF-Sample-Assets", "main"),
    ("KhronosGroup/glTF-Sample-Models", "master"),
    ("google/model-viewer", "master"),
    ("vodkashot-star/solar-system", "main"),
    ("shreyaa-web/CelestaView", "main"),
    ("StarKnightt/brain-explorer", "main"),
    ("yihalem123/Human-Organ3D", "main"),
]

_REPO_GLB_INDEX: list[tuple[str, str, str, int]] = []  # (repo, branch, path, size)
_REPO_INDEX_LOCK = asyncio.Lock()

SOLAR_SYSTEM_BODIES: list[dict[str, Any]] = [
    {"key": "sun", "label": "Sun", "radius": 0.0, "orbit_speed": 0.0, "phase": 0.0, "scale": 0.65},
    {"key": "mercury", "label": "Mercury", "radius": 1.9, "orbit_speed": 1.60, "phase": 0.4, "scale": 0.16},
    {"key": "venus", "label": "Venus", "radius": 2.7, "orbit_speed": 1.18, "phase": 1.7, "scale": 0.22},
    {"key": "earth", "label": "Earth", "radius": 3.6, "orbit_speed": 0.92, "phase": 3.1, "scale": 0.24},
    {"key": "mars", "label": "Mars", "radius": 4.5, "orbit_speed": 0.72, "phase": 4.5, "scale": 0.20},
    {"key": "jupiter", "label": "Jupiter", "radius": 5.9, "orbit_speed": 0.46, "phase": 0.9, "scale": 0.46},
    {"key": "saturn", "label": "Saturn", "radius": 7.5, "orbit_speed": 0.34, "phase": 2.6, "scale": 0.42},
    {"key": "uranus", "label": "Uranus", "radius": 8.9, "orbit_speed": 0.24, "phase": 5.1, "scale": 0.30},
    {"key": "neptune", "label": "Neptune", "radius": 10.2, "orbit_speed": 0.18, "phase": 3.9, "scale": 0.29},
]

SKIP_KEYWORDS = {
    "pendulum",
    "water",
    "h2o",
    "molecule",
    "nacl",
    "atom",
    "wave",
    "sine",
    "oscillator",
    "projectile",
    "beam",
    "circuit",
    "binary search",
    "sort",
    "dfs",
    "tree",
    "logistic",
    "banking",
    "inclined",
    "friction",
    "ohm",
    "kirchhoff",
    "doppler",
    "bernoulli",
    "lens",
    "mirror",
    "refraction",
    "centripetal",
    "torque",
    "momentum",
    "thermodynamics",
    "ideal gas",
    "entropy",
    "optics",
    "angle",
}

BAD_GLB_STEM_TERMS = (
    "test",
    "box",
    "cube",
    "swatch",
    "calibration",
    "dummy",
    "placeholder",
    "sweep",
    "primitive",
)


def _slug_filename(name: str) -> str:
    base = re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_") or "model"
    return f"{base[:48]}.glb"


async def _download_glb(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 1024:
        return True
    try:
        async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": "BuddyDesktop/1.0"})
            resp.raise_for_status()
            if len(resp.content) < 1024 or not resp.content.startswith(b"glTF"):
                return False
            dest.write_bytes(resp.content)
            logger.info("cached_3d_glb", extra={"file": dest.name, "bytes": len(resp.content)})
            return True
    except Exception as exc:
        logger.warning("glb_download_failed", extra={"url": url, "error": str(exc)})
        return False


async def _ensure_glb_index(client: httpx.AsyncClient) -> list[tuple[str, str, str, int]]:
    if _REPO_GLB_INDEX:
        return _REPO_GLB_INDEX
    async with _REPO_INDEX_LOCK:
        if _REPO_GLB_INDEX:
            return _REPO_GLB_INDEX

        async def _load_tree(repo: str, branch: str) -> list[tuple[str, str, str, int]]:
            try:
                tr = await client.get(
                    f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1",
                    headers={"User-Agent": "BuddyDesktop/1.0"},
                )
                if tr.status_code != 200:
                    return []
                return [
                    (repo, branch, n["path"], int(n.get("size") or 0))
                    for n in tr.json().get("tree", [])
                    if n.get("path", "").lower().endswith(".glb")
                    and 2048 < int(n.get("size") or 0) <= 10_000_000
                ]
            except Exception:
                return []

        batches = await asyncio.gather(*(_load_tree(r, b) for r, b in INDEXED_PUBLIC_GLB_REPOS))
        for batch in batches:
            _REPO_GLB_INDEX.extend(batch)
        logger.info("indexed_public_glbs", extra={"count": len(_REPO_GLB_INDEX)})
        return _REPO_GLB_INDEX


async def _search_open_glb_on_web(query: str) -> tuple[str, str] | None:
    """Dynamically discover compact (<10MB) .glb files from indexed NASA/Three.js/Khronos repos and GitHub search."""
    clean_q = re.sub(r"[^a-zA-Z0-9\s]", " ", query).strip()
    if not clean_q:
        return None
    words = [w.lower() for w in clean_q.split() if len(w) >= 3]
    if not words:
        return None
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            # 1) Instant search across indexed public GLB assets (NASA, Three.js, CelestaView, Solar System)
            index = await _ensure_glb_index(client)
            scored: list[tuple[int, int, int, str, str, str]] = []
            for repo, branch, path, sz in index:
                stem = Path(path).stem.lower()
                pl = path.lower()
                if any(bad in stem for bad in BAD_GLB_STEM_TERMS):
                    continue
                hits = sum(1 for w in words if w in stem or w in pl)
                if hits > 0:
                    exact_stem = sum(1 for w in words if re.search(rf"\b{re.escape(w)}\b", stem))
                    scored.append((-exact_stem, -hits, sz, repo, branch, path))
            if scored:
                scored.sort()
                _, _, _, repo, branch, best = scored[0]  # type: ignore[misc]
                raw_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{quote(best)}"
                fname = _slug_filename(Path(best).stem)
                return fname, raw_url

            # 2) Fallback: GitHub repository search for niche 3D models without requiring 'glb' in repo title
            longest = max(words, key=len)
            search_queries = (f"{clean_q} 3d", f"{clean_q} gltf", f"{longest} 3d model")
            seen_repos: set[str] = set()
            for q_term in search_queries:
                gh = await client.get(
                    "https://api.github.com/search/repositories",
                    params={"q": q_term, "per_page": 5},
                    headers={"User-Agent": "BuddyDesktop/1.0"},
                )
                if gh.status_code != 200:
                    continue
                for item in gh.json().get("items", []):
                    repo = item.get("full_name")
                    branch = item.get("default_branch") or "main"
                    if not repo or repo in seen_repos:
                        continue
                    seen_repos.add(repo)
                    tree_resp = await client.get(
                        f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1",
                        headers={"User-Agent": "BuddyDesktop/1.0"},
                    )
                    if tree_resp.status_code != 200:
                        continue
                    glbs = [
                        node
                        for node in tree_resp.json().get("tree", [])
                        if node.get("path", "").lower().endswith(".glb")
                        and 2048 < int(node.get("size") or 0) <= 12_000_000
                        and not any(bad in Path(node.get("path", "")).stem.lower() for bad in BAD_GLB_STEM_TERMS)
                    ]
                    if not glbs:
                        continue
                    # Prefer path matching query tokens first, then smallest clean GLB
                    glbs.sort(
                        key=lambda n: (
                            -sum(1 for w in words if w in n.get("path", "").lower()),
                            int(n.get("size") or 0),
                        )
                    )
                    best = glbs[0]["path"]
                    raw_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{quote(best)}"
                    fname = _slug_filename(Path(best).stem)
                    return fname, raw_url
    except Exception as exc:
        logger.warning("web_glb_search_failed", extra={"query": query, "error": str(exc)})
    return None


async def resolve_or_fetch_3d_model(
    prompt: str,
    base_api_url: str = "http://127.0.0.1:8000",
    allow_general_scrape: bool = False,
) -> dict[str, Any] | None:
    """Resolve a real .glb 3D model ONLY when the prompt asks for a matching physical/biological/aerospace 3D subject."""
    lower = prompt.lower()
    is_dna = bool(re.search(r"\bdna\b", lower))
    if not is_dna and any(re.search(rf"\b{re.escape(k)}\b", lower) for k in SKIP_KEYWORDS):
        return None

    # Never hijack 2D micro-apps, forms, quizzes, code, calculus, or non-3D topics into a GLB viewer
    if re.search(
        r"\b(todo|checklist|form|quiz|flashcards?|tracker|dashboard|calculator|monitor|app|regression|code|python|javascript|rust|sql|integral|derivative|limit|power\s+plant|solar\s+cell|fuel\s+cell|search\s+engine|car\s+rental)\b",
        lower,
    ) and not re.search(r"\b(3d|glb|mesh|anatomy|human\s+heart|human\s+lung|human\s+kidney)\b", lower):
        return None

    # Check indexed real GLB entries using strict word boundaries
    matched_key = None
    if re.search(r"\b(heart|cardiac|myocardium|ventricles?)\b", lower) and not re.search(r"\b(heart\s*rate\s*(?:quiz|tracker|calculator|app))\b", lower):
        matched_key = "heart"
    elif re.search(r"\b(lungs?|respiratory)\b", lower):
        matched_key = "lung"
    elif re.search(r"\b(kidneys?|renal)\b", lower):
        matched_key = "kidney"
    elif re.search(r"\b(liver|hepatic)\b", lower):
        matched_key = "liver"
    elif re.search(r"\b(stomach|gastric)\b", lower):
        matched_key = "stomach"
    elif re.search(r"\b(apollo|lunar\s+module)\b", lower):
        matched_key = "apollo"
    elif re.search(r"\basteroids?\b", lower):
        matched_key = "asteroid"
    elif re.search(r"\b(hubble)\b", lower):
        matched_key = "hubble"
    elif re.search(r"\b(jwst|james\s+webb)\b", lower):
        matched_key = "jwst"
    elif re.search(r"\btelescope\b", lower):
        matched_key = "telescope"
    elif re.search(r"\b(rover|perseverance|curiosity)\b", lower):
        matched_key = "rover"
    elif re.search(r"\brocket\b", lower):
        matched_key = "rocket"
    elif re.search(r"\bvoyager\b", lower):
        matched_key = "voyager"
    elif re.search(r"\brobot\b", lower):
        matched_key = "robot"
    elif re.search(r"\bflower\b", lower):
        matched_key = "flower"
    elif re.search(r"\bdna\b", lower):
        matched_key = "dna"
    elif re.search(r"\b(v8\s*engine|car\s*engine|internal\s+combustion\s+engine)\b", lower):
        matched_key = "v8_engine"
    elif re.search(r"\b(iss|space\s*station)\b", lower):
        matched_key = "iss"
    elif re.search(r"\b(ingenuity|helicopter|spacecraft|cassini|shuttle|satellite)\b", lower):
        matched_key = None  # Let dynamic NASA/public GLB index match the exact craft
    elif re.search(r"\bsaturn\b", lower):
        matched_key = "saturn"
    elif re.search(r"\bjupiter\b", lower):
        matched_key = "jupiter"
    elif re.search(r"\bmars\b", lower):
        matched_key = "mars"
    elif re.search(r"\bearth\b", lower):
        matched_key = "earth"
    elif re.search(r"\bmoon\b", lower):
        matched_key = "moon"
    elif re.search(r"\bsun\b", lower) and re.search(r"\b(3d|model|star|simulat\w*)\b", lower):
        matched_key = "sun"

    if matched_key:
        entry = KNOWN_GLB_SOURCES[matched_key]
        dest = MODEL_CACHE_DIR / entry["filename"]
        if await _download_glb(entry["url"], dest):
            return {
                "asset_id": matched_key,
                "filename": entry["filename"],
                "model_url": f"{base_api_url}/api/v1/canvas/models/{entry['filename']}",
                "animation": entry["animation"],
            }

    # Dynamic open-web GLB search for any concrete 3D object/model/anatomy subject
    wants_3d = allow_general_scrape or bool(
        re.search(r"\b(3d|model|anatomy|glb|diagram|organ|skeleton|simulat\w*|visualiz\w*|canvas)\b", lower)
    )
    if wants_3d:
        stop_words = {
            "create", "build", "make", "design", "generate", "render", "draw", "show",
            "simulate", "simulation", "visualize", "visualization", "explain", "add",
            "using", "with", "in", "on", "to", "for", "of", "the", "a", "an", "and",
            "canvas", "interactive", "3d", "model", "diagram", "object", "scene",
        }
        tokens = [
            t for t in re.findall(r"[a-z]{3,}", lower)
            if t not in stop_words and t not in SKIP_KEYWORDS
        ]
        # Prefer up to 2 meaningful tokens (e.g. "solar rover", "human brain", "jet turbine")
        query_subject = " ".join(tokens[:2]).strip()
        if query_subject:
            found = await _search_open_glb_on_web(query_subject)
            if found:
                fname, raw_url = found
                dest = MODEL_CACHE_DIR / fname
                if await _download_glb(raw_url, dest):
                    return {
                        "asset_id": _slug_filename(query_subject).removesuffix(".glb"),
                        "filename": fname,
                        "model_url": f"{base_api_url}/api/v1/canvas/models/{fname}",
                        "animation": "rotation",
                    }
    return None


async def resolve_or_fetch_solar_system(
    prompt: str, base_api_url: str = "http://127.0.0.1:8000"
) -> list[dict[str, Any]] | None:
    """Download and cache real scraped GLB planet models for an interactive 3D Solar System."""
    lower = prompt.lower()
    if not re.search(r"\b(solar\s+system|planetary\s+(?:orbit|system)|planets?\s+orbit)\b", lower):
        return None
    if re.search(r"\b(quiz|flashcards?|write\s+(?:python|js|code))\b", lower) and not re.search(
        r"\b(3d|simulat\w*|canvas|model)\b", lower
    ):
        return None

    async def _fetch_body(body: dict[str, Any]) -> dict[str, Any] | None:
        entry = KNOWN_GLB_SOURCES[body["key"]]
        dest = MODEL_CACHE_DIR / entry["filename"]
        if await _download_glb(entry["url"], dest):
            return {
                **body,
                "filename": entry["filename"],
                "model_url": f"{base_api_url}/api/v1/canvas/models/{entry['filename']}",
            }
        return None

    fetched = await asyncio.gather(*(_fetch_body(b) for b in SOLAR_SYSTEM_BODIES))
    bodies = [b for b in fetched if b is not None]
    if len(bodies) < 4:
        return None
    return bodies
