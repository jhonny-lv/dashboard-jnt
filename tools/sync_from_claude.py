#!/usr/bin/env python3
"""Build index.html (GitHub Pages version) from the Claude dashboard page.

Usage: python3 tools/sync_from_claude.py <claude-page-index.html>
The Claude page reads Google Sheets through the Claude connector and saves files
through the Claude runtime. On GitHub Pages those do not exist, so this script swaps
them for the CSV loader (config.js links) and a normal browser download.
Exits with an error (and writes nothing) when an expected pattern is missing.
"""
import sys, pathlib
src = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
repo = pathlib.Path(__file__).resolve().parent.parent
cur = (repo / "index.html").read_text(encoding="utf-8")

# 1) strip the wrapper added by the Claude artifact service
i = src.find("</head><body>")
if 0 < i < 3000:
    src = src[i + len("</head><body>"):].rstrip()
    assert src.endswith("</body></html>"), "unexpected wrapper end"
    src = src[:-len("</body></html>")].lstrip("\n")
assert src.startswith("<!DOCTYPE html>"), "page does not start with doctype"

# 2) CSV loader block from the current GitHub page
a = cur.find("(function(){\nfunction csv(t)")
b = cur.find("render();setLang(LANG);")
assert 0 < a < b, "CSV loader not found in current index.html"
loader = cur[a:b]
assert "tick();setInterval" in loader

# 3) replace the Claude (MCP) data loader
i = src.find("(async function(){var mcp=null;")
j = src.find('render();setLang(LANG);document.getElementById("lg").onchange')
assert 0 < i < j, "MCP loader not found in Claude page"
out = src[:i] + loader + src[j:]

# 4) browser download instead of Claude downloads capability
dl = '(async function(){try{DL=await claude.use("downloads")}catch(e){}if(!DL)document.body.classList.add("nodl")})();'
assert out.count(dl) == 1, "downloads snippet not found"
out = out.replace(dl, 'DL={save:function(o){return new Promise(function(ok){var u=URL.createObjectURL(o.data),a=document.createElement("a");a.href=u;a.download=o.filename;document.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(u);a.remove()},500);ok()})}};')

# 5) load config.js (links to the published CSV tabs)
assert out.count("</head>") == 1
out = out.replace("</head>", '<script src="config.js?v=3"></script>\n</head>', 1)
assert "claude.use" not in out, "Claude-only API left in page"
(repo / "index.html").write_text(out, encoding="utf-8")
print("index.html written:", len(out), "bytes")
