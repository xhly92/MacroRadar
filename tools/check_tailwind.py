#!/usr/bin/env python3
"""扫描 site/index.html 与 app.js 中使用的 Tailwind 类，检查是否都被 tailwind.css 覆盖。"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = "\n".join(
    (ROOT / "site" / "assets" / name).read_text(encoding="utf-8")
    for name in ("tailwind.css", "custom.css")
)
SRC_FILES = [ROOT / "site" / "index.html", ROOT / "site" / "assets" / "app.js"]


def esc_token(t: str) -> str:
    out = []
    for c in t:
        out.append(c if (c.isalnum() or c in "-_") else "\\" + c)
    return "".join(out)


def has_class(token: str) -> bool:
    return ("." + esc_token(token)) in CSS


TOKEN_RE = re.compile(r"[A-Za-z0-9_\-:\[\]\/\.%#()]+")

# 只检查看起来像 Tailwind 工具类的词
PREFIX = re.compile(
    r"^(?:[a-z0-9]+:)*(?:-?m[trblxy]?|p[trblxy]?|w|h|min-w|min-h|max-w|max-h|gap|space-[xy]|"
    r"text|bg|border|rounded|shadow|ring|flex|grid|col|row|items|justify|font|leading|tracking|"
    r"opacity|overflow|absolute|relative|fixed|sticky|z|top|bottom|left|right|inset|inline|block|"
    r"hidden|transition|duration|animate|backdrop|from|via|to|cursor|truncate|whitespace|shrink|"
    r"order|self|pointer|line-clamp|antialiased|scroll-smooth|tabular-nums|uppercase|lowercase|"
    r"select|resize|placeholder|divide|outline|appearance|object|aspect|scale|translate|rotate)"
)

candidates: set[str] = set()
for f in SRC_FILES:
    text = f.read_text(encoding="utf-8")
    # 提取所有引号内出现的类名候选
    for m in re.finditer(r"[\"'`]([^\"'`]{1,400})[\"'`]", text):
        for tok in TOKEN_RE.findall(m.group(1)):
            if "/" in tok and not tok.startswith(("data-", "assets/", "http")):
                pass
            if PREFIX.match(tok) and len(tok) <= 48:
                candidates.add(tok)

# 去掉明显不是类名的（路径等）
candidates = {c for c in candidates if not c.startswith(("assets/", "data/", ".js", ".css", ".json"))
              and "(" not in c and ")" not in c and not c.endswith(".")}

missing = sorted(c for c in candidates if not has_class(c))
print(f"candidates: {len(candidates)}, missing: {len(missing)}")
for c in missing:
    print("  MISSING:", c)
sys.exit(1 if missing else 0)
