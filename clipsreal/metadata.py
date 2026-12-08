"""SEO: título, descrição, hashtags e tags (Shorts, Reels, TikTok e vídeo longo) com Gemini + fallback genérico."""
from __future__ import annotations

import logging
import re

from . import lang as lang_utils
from .llm import get_llm

log = logging.getLogger("clipsreal.metadata")

SHORT_PROMPT_PT = """Você é especialista em SEO e crescimento de canais de cortes no YouTube Brasil, Instagram Reels e TikTok.
Canal: {name} ({handle}) — nicho/estilo: {niche}. Idioma: {lang}. CTA padrão: "{cta}".
Vídeo de origem: "{source_title}".

Para CADA corte abaixo, gere metadados que maximizem CTR e retenção, 100% fiéis ao assunto real do vídeo de origem e da fala do corte, sem clickbait mentiroso:
- "title": 40-70 caracteres, gap de curiosidade sobre o tema real do vídeo, no máx 1 emoji, sem < ou >.
- "description": 3-5 linhas curtas em português: 1ª linha = gancho com palavras-chave do tema do vídeo; contexto do momento; CTA; e por último 3-5 hashtags.
- "hashtags": 3-6 hashtags relevantes ao tema real do vídeo + #Shorts, sem espaços.
- "tags": 12-20 tags em português ligadas ao assunto real do vídeo, nomes citados, tema e nicho — total < 450 caracteres.
- "thumb_text": 2-4 palavras impactantes em português para capa.

REGRA ESTRITA DE IDIOMA: Escreva title, description, hashtags, tags e thumb_text 100% em PORTUGUÊS (mantendo apenas nomes próprios citados no vídeo). Não misture frases em inglês.

CORTES:
{items}

Responda SOMENTE JSON: {{"items":[{{"i":0,"title":"...","description":"...","hashtags":["#Shorts","#Cortes"],"tags":["cortes","shorts"],"thumb_text":"..."}}]}}
"""

SHORT_PROMPT_EN = """You are an expert in YouTube Shorts, Instagram Reels, and TikTok SEO and channel growth across all niches.
Channel: {name} ({handle}) — niche/style: {niche}. Language: {lang}. Default CTA: "{cta}".
Source video: "{source_title}".

For EACH clip below, generate metadata that maximizes CTR and retention, 100% tailored to the actual subject of the source video and clip content without misleading clickbait:
- "title": 40-70 characters, curiosity gap tied to the clip's real topic, max 1 emoji, no < or >.
- "description": 3-5 short lines in English: line 1 = keyword hook about the video's subject; brief context; CTA; and finally 3-5 hashtags.
- "hashtags": 3-6 English hashtags relevant to the clip's real topic + #Shorts, no spaces.
- "tags": 12-20 tags strictly in ENGLISH ONLY tied to the video's actual topic, people/subjects mentioned, and format — total < 450 characters. NEVER use Portuguese tags.
- "thumb_text": 2-4 punchy English words for thumbnail.

STRICT LANGUAGE RULE: Every single word in title, description, hashtags, tags, and thumb_text MUST be in ENGLISH ONLY. Never mix in Portuguese or any other language.

CLIPS:
{items}

Reply ONLY with valid JSON: {{"items":[{{"i":0,"title":"...","description":"...","hashtags":["#Shorts","#Clips"],"tags":["shorts","clips"],"thumb_text":"..."}}]}}
"""

LONG_PROMPT_PT = """Você é especialista em SEO de vídeos longos de melhores momentos / compilações no YouTube Brasil.
Canal: {name} ({handle}) — nicho: {niche}. CTA: "{cta}".
Este vídeo longo é uma compilação dos melhores momentos abaixo (capítulos com tempo):
{chapters}

Gere:
- "title": até 70 caracteres, altíssimo CTR (ex.: listas, superlativos, curiosidade) fiel ao tema dos capítulos, sem < ou >.
- "description": 1º parágrafo (2 linhas) rico em palavras-chave do assunto; parágrafo de contexto; a lista de CAPÍTULOS exatamente
  com os tempos fornecidos (formato "00:00 Título"); CTA para inscrever/ativar sino; 3 hashtags no fim.
- "hashtags": 3 hashtags relevantes ao assunto.
- "tags": 25-35 tags em português de cauda curta e longa ligadas ao conteúdo real dos capítulos, total < 480 caracteres.
- "thumb_text": 2-4 palavras em português para a thumbnail.
- "chapter_titles": lista com um título curto em português (máx 40 caracteres) para cada capítulo, na mesma ordem.

REGRA ESTRITA DE IDIOMA: Tudo 100% em PORTUGUÊS (mantendo apenas nomes próprios).

Responda SOMENTE JSON: {{"title":"","description":"","hashtags":[],"tags":[],"thumb_text":"","chapter_titles":[]}}
"""

LONG_PROMPT_EN = """You are an expert in long-form compilation YouTube SEO (English-speaking audience).
Channel: {name} ({handle}) — niche: {niche}. CTA: "{cta}".
This long video is a compilation of the best moments below (chapters with timestamps):
{chapters}

Generate:
- "title": up to 70 characters, very high CTR (lists, superlatives, curiosity) matching the actual chapters topic, no < or >.
- "description": 1st paragraph (2 lines) rich in topic keywords; context paragraph; the exact CHAPTERS list
  with the provided timestamps ("00:00 Title" format); CTA to subscribe/hit the bell; 3 hashtags at the end.
- "hashtags": 3 topic-relevant English hashtags.
- "tags": 25-35 short and long-tail ENGLISH-ONLY tags matching the real topics in the chapters, total < 480 characters. No Portuguese words/tags.
- "thumb_text": 2-4 punchy English words for the thumbnail.
- "chapter_titles": list with a short English title (max 40 characters) for each chapter, in the exact same order.

STRICT LANGUAGE RULE: Write everything 100% in ENGLISH ONLY. Never mix in Portuguese.

Reply ONLY with valid JSON: {{"title":"","description":"","hashtags":[],"tags":[],"thumb_text":"","chapter_titles":[]}}
"""


# ----------------------------------------------------------------- sanitização
def clean_title(t: str, limit: int = 100) -> str:
    t = re.sub(r"[<>]", "", (t or "").replace("\n", " ")).strip()
    return t[:limit].rstrip()


def clean_hashtags(tags: list[str], defaults: list[str], limit: int = 15) -> list[str]:
    out: list[str] = []
    for h in [*(tags or []), *defaults]:
        h = "#" + re.sub(r"[^\w]", "", str(h).lstrip("#"), flags=re.U)
        if len(h) > 1 and h.lower() not in [x.lower() for x in out]:
            out.append(h)
    return out[:limit]


def clean_tags(tags: list[str], max_total: int = 480) -> list[str]:
    out, total = [], 0
    for t in tags or []:
        t = re.sub(r"[<>,#]", "", str(t)).strip()
        if not t or t.lower() in [x.lower() for x in out] or len(t) > 100:
            continue
        cost = len(t) + (2 if " " in t else 0) + 1
        if total + cost > max_total:
            break
        out.append(t)
        total += cost
    return out


def clean_description(d: str, hashtags: list[str]) -> str:
    d = re.sub(r"[<>]", "", d or "").strip()
    if hashtags and not any(h.lower() in d.lower() for h in hashtags[:2]):
        d += "\n\n" + " ".join(hashtags[:5])
    return d.encode("utf-8")[:4900].decode("utf-8", "ignore")


def fmt_ts(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t // 60 % 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


# ----------------------------------------------------------------- fallback
BASE_TAGS_PT = ["shorts", "cortes", "melhores momentos", "viral", "entretenimento", "react", "live",
                "podcast", "reels", "tiktok", "cortes virais", "humor", "curiosidades"]

BASE_TAGS_EN = ["shorts", "clips", "best moments", "viral", "highlights", "reaction", "livestream",
                "podcast", "reels", "tiktok", "viral clips", "funny moments", "trending"]

BASE_TAGS = BASE_TAGS_PT


def _topic_keywords(text: str) -> list[str]:
    stop = {"para", "com", "uma", "sobre", "isso", "this", "that", "with", "from", "your", "have",
            "live", "video", "youtube", "http", "https", "watch", "mp4", "source"}
    words = re.findall(r"[A-Za-zÀ-ÿ0-9]{3,}", text or "")
    out: list[str] = []
    for w in words:
        lw = w.lower()
        if lw in stop or lw in [x.lower() for x in out]:
            continue
        out.append(w)
        if len(out) >= 6:
            break
    return out


def _target_lang(cfg: dict, clips: list[dict] | None = None, source_title: str = "") -> str:
    sample = " ".join((c.get("transcript") or "") for c in (clips or [])[:3])
    return lang_utils.effective_language(cfg, transcript_text=sample, title=source_title)


def _fallback_short(c: dict, cfg: dict, target_lang: str | None = None, source_title: str = "") -> dict:
    en = lang_utils.is_english(target_lang or _target_lang(cfg, [c], source_title=source_title))
    hook = (c.get("hook") or "").strip()
    cat = (c.get("category") or "").strip()
    txt = (c.get("transcript") or "").strip()
    topics = _topic_keywords(source_title)
    extra_hash = [f"#{re.sub(r'[^\\w]', '', w)}" for w in topics[:2]]
    if cat:
        extra_hash.append("#" + re.sub(r"[^\w]", "", cat, flags=re.U))
    if hook:
        title = hook.rstrip("!?.")
        if title.isupper():
            title = title.capitalize()
            for kw in ("AI", "IA", "FPS", "IRL", "POV", "VIP", "TV", "CEO", "I"):
                title = re.sub(r"\b" + re.escape(kw) + r"\b", kw, title, flags=re.I)
        if "😱" not in title and "🔥" not in title:
            title += " 🔥"
    elif topics:
        title = f"{' '.join(topics[:4])} — {'Must Watch 😱' if en else 'Olha Isso 😱'}"
    else:
        title = "Wait until the end of this clip 😱" if en else "Espera até o final desse corte 😱"
    hashtags = clean_hashtags(extra_hash, cfg["channel"].get("default_hashtags") or ["#Shorts", "#Viral"])
    default_lead = "Watch this standout moment!" if en else "Olha só o que rolou nesse momento!"
    lead = txt[:130].rstrip(" ,;.") + ("..." if len(txt) > 130 else "") if txt else default_lead
    reason = (c.get("reason") or "").strip()
    cta = cfg["channel"].get("cta") or ""
    body_lines = [p for p in (lead, reason, cta) if p]
    desc = "\n".join(body_lines) + "\n\n" + " ".join(hashtags)
    topic_tags = [w.lower() for w in topics]
    tags = topic_tags + (BASE_TAGS_EN if en else BASE_TAGS_PT)
    default_thumb = "INSANE CLIP" if en else "CORTE INSANO"
    return {"title": clean_title(title), "description": desc, "hashtags": hashtags,
            "tags": clean_tags(tags), "thumb_text": (hook or default_thumb)[:36]}


# ----------------------------------------------------------------- geração
def shorts_metadata(clips: list[dict], cfg: dict, source_title: str) -> list[dict]:
    target_lang = _target_lang(cfg, clips, source_title)
    cfg = lang_utils.apply_language_cfg(cfg, target_lang)
    en = lang_utils.is_english(target_lang)
    ch = cfg["channel"]
    results = [_fallback_short(c, cfg, target_lang=target_lang, source_title=source_title) for c in clips]
    llm = get_llm()
    if not llm.available or not clips:
        return results
    prompt_tpl = SHORT_PROMPT_EN if en else SHORT_PROMPT_PT
    base_tags = BASE_TAGS_EN if en else BASE_TAGS_PT
    for b in range(0, len(clips), 6):
        batch = clips[b:b + 6]
        if en:
            items = "\n".join(
                f"[{i}] hook: {c.get('hook', '')} | category: {c.get('category', '')} | reason: {c.get('reason', '')}"
                f" | transcript: {(c.get('transcript') or '(no speech)')[:600]}"
                for i, c in enumerate(batch))
        else:
            items = "\n".join(
                f"[{i}] gancho: {c.get('hook', '')} | categoria: {c.get('category', '')} | motivo: {c.get('reason', '')}"
                f" | fala: {(c.get('transcript') or '(sem fala)')[:600]}"
                for i, c in enumerate(batch))
        try:
            data = llm.generate_json(
                prompt_tpl.format(
                    name=ch.get("name") or "ClipsReal",
                    handle=ch.get("handle") or "",
                    niche=ch.get("niche") or "",
                    lang=ch.get("language") or target_lang,
                    cta=ch.get("cta") or "",
                    source_title=source_title,
                    items=items,
                ),
                temperature=0.8,
            )
            raw_items = data.get("items", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
            for pos, it in enumerate(raw_items):
                if not isinstance(it, dict):
                    continue
                try:
                    raw_i = int(it.get("i", pos))
                except (TypeError, ValueError):
                    raw_i = pos
                idx = b + raw_i if 0 <= raw_i < len(batch) else raw_i
                if not 0 <= idx < len(results):
                    continue
                hashtags = clean_hashtags(it.get("hashtags", []), ch.get("default_hashtags") or ["#Shorts"])
                results[idx] = {
                    "title": clean_title(it.get("title") or results[idx]["title"]),
                    "description": clean_description(it.get("description", ""), hashtags),
                    "hashtags": hashtags,
                    "tags": clean_tags(it.get("tags") or base_tags),
                    "thumb_text": (it.get("thumb_text") or results[idx]["thumb_text"])[:40],
                }
        except Exception as e:  # noqa: BLE001
            log.warning("Metadados via Gemini falharam (usando template): %s", e)
    return results


def long_metadata(chapters: list[tuple[float, str]], cfg: dict) -> dict:
    target_lang = lang_utils.effective_language(cfg, title=" ".join(t for _, t in chapters))
    cfg = lang_utils.apply_language_cfg(cfg, target_lang)
    en = lang_utils.is_english(target_lang)
    ch = cfg["channel"]
    chap_txt = "\n".join(f"{fmt_ts(t)} {title}" for t, title in chapters)
    hashtags = clean_hashtags(["#Highlights", "#Compilation"] if en else ["#MelhoresMomentos", "#Compilação"],
                              ch.get("default_hashtags") or [])
    chap_heading = "CHAPTERS:" if en else "CAPÍTULOS:"
    meta = {
        "title": clean_title(
            f"TOP {len(chapters)} BEST MOMENTS COMPILATION" if en else f"OS {len(chapters)} MELHORES MOMENTOS",
            100,
        ),
        "description": (
            (f"The funniest, craziest, and best moments gathered in one compilation!\n\n"
             f"{chap_heading}\n{chap_txt}\n\n{ch.get('cta') or ''}\n\n" + " ".join(hashtags))
            if en else
            (f"Os momentos mais marcantes, engraçados e intensos reunidos em um só vídeo!\n\n"
             f"{chap_heading}\n{chap_txt}\n\n{ch.get('cta') or ''}\n\n" + " ".join(hashtags))
        ),
        "hashtags": hashtags,
        "tags": clean_tags((BASE_TAGS_EN + ["compilation", "best highlights"]) if en
                           else (BASE_TAGS_PT + ["compilação", "melhores momentos"])),
        "thumb_text": "BEST MOMENTS" if en else "MELHORES MOMENTOS",
        "chapter_titles": [c[1] for c in chapters],
    }
    llm = get_llm()
    if not llm.available:
        return meta
    prompt_tpl = LONG_PROMPT_EN if en else LONG_PROMPT_PT
    try:
        data = llm.generate_json(
            prompt_tpl.format(
                name=ch.get("name") or "ClipsReal",
                handle=ch.get("handle") or "",
                niche=ch.get("niche") or "",
                cta=ch.get("cta") or "",
                chapters=chap_txt,
            ),
            temperature=0.8,
        )
        titles = data.get("chapter_titles") or []
        if len(titles) == len(chapters):
            chap_txt2 = "\n".join(f"{fmt_ts(t)} {clean_title(n, 60)}" for (t, _), n in zip(chapters, titles))
            desc = (data.get("description") or "").replace(chap_txt, chap_txt2)
            if chap_txt2 not in desc:
                desc = desc + f"\n\n{chap_heading}\n" + chap_txt2
        else:
            desc = data.get("description") or meta["description"]
            if "00:00" not in desc:
                desc += f"\n\n{chap_heading}\n" + chap_txt
        hashtags = clean_hashtags(data.get("hashtags", []), ch.get("default_hashtags") or ["#Highlights"], limit=5)
        meta.update({
            "title": clean_title(data.get("title") or meta["title"]),
            "description": clean_description(desc, hashtags),
            "hashtags": hashtags,
            "tags": clean_tags(data.get("tags") or meta["tags"]),
            "thumb_text": (data.get("thumb_text") or meta["thumb_text"])[:40],
            "chapter_titles": titles or meta["chapter_titles"],
        })
    except Exception as e:  # noqa: BLE001
        log.warning("Metadados longos via Gemini falharam: %s", e)
    return meta


def export_txt(meta: dict, path, score: float | None = None, breakdown: dict | None = None) -> None:
    lines = [f"TÍTULO:\n{meta.get('title', '')}\n", f"DESCRIÇÃO:\n{meta.get('description', '')}\n",
             f"HASHTAGS:\n{' '.join(meta.get('hashtags', []))}\n", f"TAGS:\n{', '.join(meta.get('tags', []))}\n"]
    if score is not None:
        lines.append(f"SCORE VIRAL: {score}  {breakdown or ''}")
    path.write_text("\n".join(lines), encoding="utf-8")
