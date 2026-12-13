"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import re

MEDIA_RE = re.compile(r"\n*\[MEDIA:([^|\]\n]+)\|([^|\]\n]+)\|([^|\]\n]+)\|([^\]\n]+)\]")


def split_media(content: str):
    media = []
    def take(match):
        media.append({
            "name": match.group(1),
            "mime": match.group(2),
            "size": int(match.group(3) or 0),
            "data_url": match.group(4),
        })
        return ""
    return MEDIA_RE.sub(take, content or "").strip(), media


def data_payload(data_url: str):
    if not data_url.startswith("data:") or "," not in data_url:
        return ""
    return data_url.split(",", 1)[1]
