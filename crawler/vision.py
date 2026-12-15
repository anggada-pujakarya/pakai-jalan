"""Is this a photo of a shoe? Free, on-runner check with an open-source CLIP model.

Every image URL is scored once (cached in data/state/image_checks.json). Without the model installed
(local runs, or the install step failed) nothing is filtered: `available` is False and every image passes.

News cards must have at least one verified shoe photo; store products whose photos are all non-shoe
(hats, bags, warmers...) are dropped; event photos may be non-shoe but shoe photos are shown first."""
from __future__ import annotations

import hashlib
import io
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor

from common import DATA_DIR, load_json, save_json

log = logging.getLogger("vision")

CACHE_FILE = os.path.join(DATA_DIR, "state", "image_checks.json")
SHOE_THRESHOLD = 0.5
MAX_NEW_PER_RUN = 400
MAX_CACHE = 12000

SHOE_PROMPTS = [
    "a product photo of a shoe", "a photo of sneakers", "a photo of running shoes", "a photo of leather boots",
    "a photo of sandals", "a photo of flip flops", "a photo of high heels", "a photo of loafers",
    "a photo of a pair of shoes on feet", "a close-up photo of a shoe sole", "a photo of football boots",
]
OTHER_PROMPTS = [
    "a photo of people at an event", "a group photo of people posing", "a portrait of a person",
    "a photo of a store front", "a photo of a shop interior", "a poster with text", "a logo", "a screenshot of text",
    "a photo of a t-shirt", "a photo of a jacket", "a photo of a bag", "a photo of a hat", "a photo of socks",
    "a photo of food", "a photo of a stage with a crowd", "a photo of a building", "a photo of a trekking pole",
    "a photo of a hand warmer", "a banner with a discount", "a photo of a mall",
]


def _key(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]


class ShoeVision:
    def __init__(self, http=None, enabled: bool = True, scorer=None):
        """`scorer(list[bytes]) -> list[float]` can be injected (tests); otherwise CLIP is loaded lazily."""
        self.http = http
        self.cache: dict[str, float] = load_json(CACHE_FILE, {}) or {}
        self._scorer = scorer
        self._lock = threading.Lock()
        self.new_checks = 0
        self.available = False
        if scorer is not None:
            self.available = True
        elif enabled:
            self.available = self._load_clip()

    # ------------------------------------------------------------------ model
    def _load_clip(self) -> bool:
        try:
            import open_clip  # type: ignore
            import torch  # type: ignore
            from PIL import Image  # noqa: F401
        except Exception:
            log.info("vision: open_clip/torch not installed, photo check disabled")
            return False
        try:
            torch.set_num_threads(max(1, os.cpu_count() or 2))
            model, _, preprocess = open_clip.create_model_and_transforms("ViT-B-32", pretrained="laion2b_s34b_b79k")
            tokenizer = open_clip.get_tokenizer("ViT-B-32")
            model.eval()
            with torch.no_grad():
                text = tokenizer(SHOE_PROMPTS + OTHER_PROMPTS)
                tf = model.encode_text(text)
                tf = tf / tf.norm(dim=-1, keepdim=True)
            self._torch, self._model, self._pre, self._text = torch, model, preprocess, tf
            self._scorer = self._clip_scores
            log.info("vision: CLIP ready")
            return True
        except Exception as exc:  # download / load problem: run without the check
            log.warning("vision: CLIP failed to load (%s)", exc)
            return False

    def _clip_scores(self, blobs: list[bytes]) -> list[float]:
        from PIL import Image

        torch = self._torch
        out: list[float] = []
        for raw in blobs:
            try:
                img = Image.open(io.BytesIO(raw)).convert("RGB")
                with torch.no_grad():
                    f = self._model.encode_image(self._pre(img).unsqueeze(0))
                    f = f / f.norm(dim=-1, keepdim=True)
                    probs = (100.0 * f @ self._text.T).softmax(dim=-1)[0]
                out.append(float(probs[: len(SHOE_PROMPTS)].sum()))
            except Exception:
                out.append(-1.0)
        return out

    # ------------------------------------------------------------------ scoring
    def score(self, url: str) -> float | None:
        """Shoe probability 0..1, or None when unknown (no model / could not download)."""
        hit = self.cache.get(_key(url))
        if hit is not None:
            return None if hit < 0 else hit
        return None

    def check_many(self, urls: list[str], deadline=None) -> None:
        """Download + score URLs not seen before (bounded per run)."""
        if not self.available:
            return
        todo = [u for u in dict.fromkeys(urls) if u and _key(u) not in self.cache][: max(0, MAX_NEW_PER_RUN - self.new_checks)]
        if not todo:
            return

        def fetch(u: str) -> tuple[str, bytes | None]:
            if deadline is not None and deadline.expired(reserve=120):
                return u, None
            try:
                resp = self.http.request("GET", u, "vision_fetch", check_robots=False) if self.http else None
                data = resp.content if resp is not None and resp.status_code == 200 else None
                return u, data if data and len(data) < 8_000_000 else None
            except Exception:
                return u, None

        with ThreadPoolExecutor(max_workers=6) as pool:
            fetched = list(pool.map(fetch, todo))
        ok = [(u, b) for u, b in fetched if b]
        scores = self._scorer([b for _, b in ok]) if ok else []
        with self._lock:
            for (u, _), s in zip(ok, scores):
                self.cache[_key(u)] = round(s, 3)
            for u, b in fetched:
                if not b:
                    self.cache.setdefault(_key(u), -1.0)  # unreachable: unknown (kept, never blocks a store photo)
            self.new_checks += len(todo)

    def verdict(self, images: list[str]) -> str:
        """'shoe' (a verified shoe photo), 'no_shoe' (all checked: none is a shoe / all unreachable),
        'unknown' (some not checked yet, e.g. over this run's budget)."""
        if any(self.is_shoe(u) is True for u in images):
            return "shoe"
        if any(_key(u) not in self.cache for u in images):
            return "unknown"
        if any(self.is_shoe(u) is False for u in images):
            return "no_shoe"
        return "unreachable"

    def is_shoe(self, url: str) -> bool | None:
        s = self.score(url)
        return None if s is None else s >= SHOE_THRESHOLD

    def filter_images(self, images: list[str], allow_non_shoe: bool = False) -> list[str]:
        """Shoe photos first; non-shoe photos removed unless allowed (events). Unknown ones are kept."""
        if not self.available:
            return images
        shoes = [u for u in images if self.is_shoe(u) is True]
        unknown = [u for u in images if self.is_shoe(u) is None]
        others = [u for u in images if self.is_shoe(u) is False]
        return shoes + unknown + (others if allow_non_shoe else [])

    def save(self) -> None:
        if len(self.cache) > MAX_CACHE:
            self.cache = dict(list(self.cache.items())[-MAX_CACHE:])
        save_json(CACHE_FILE, self.cache)
