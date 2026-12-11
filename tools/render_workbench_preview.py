"""Browser previews of the workbench home and acquisition page (NOT Qt screenshots).

Uses the real design tokens, line icons and SVG art from workbench/, so colour,
iconography and the pipeline picture match the app; Qt layout and fonts differ in
detail.  Output: docs/workbench_preview/*.png.  Needs Playwright + Chromium.
"""
import base64, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from workbench import art, icons, tokens as design

import json
OUT = ROOT / "docs" / "workbench_preview"
BRAND = json.loads((ROOT / "workbench" / "brand.json").read_text(encoding="utf-8"))

def emblem(mode):
    return "data:image/png;base64," + base64.b64encode((ROOT / "studio/assets" / f"emblem_{mode}.png").read_bytes()).decode()

def device_colors(t):
    return {"disc": t["disc"], "ring": t["primary"], "glyph": t["primary"], "accent": t["primary"],
            "good": t["success"], "bad": t["error"]}

def pc(t):
    return {"road": t["road"], "road_alpha": t["road_alpha"], "dash": t["dash"], "dash_alpha": t["dash_alpha"], "lit": t["hero_gold"],
            "node_fill": t["node_fill"], "ring": t["hero_ink"], "ring_done": t["hero_gold"], "icon": t["hero_ink"],
            "icon_muted": t["hero_muted"], "badge_ink": t["hero_bottom"]}

STAGES = [dict(title="数据采集", icon="brush", state="done", desc="连接毛笔，录制运笔与传感数据", headline="已有 6 份录制",
               tag="Data", value=6, unit="份录制", caption="最近 12-09 16:42"),
          dict(title="模型训练", icon="reservoir", state="active", desc="用多份独立录制训练储备池模型", headline="1 个任务运行中",
               tag="Training", value=4, unit="个实验", caption="1 个任务运行中"),
          dict(title="预测评估", icon="evaluate", state="idle", desc="回放预测，与持续性基线对比", headline="等待第一个模型",
               tag="Evaluate", value=0, unit="个模型", caption="完成一次训练后可用")]
MODULES = [("pose", "姿态映射校准", "UP0 七步引导，锁定笔杆坐标"), ("magnet", "霍尔外参标定", "多姿态采集，求解安装外参"),
           ("camera", "相机与视觉验证", "RGB-D、SAM3 掩膜与轴向比对"), ("handoff", "数据交接", "生成移交清单，一键导入训练"),
           ("lab", "直觉实验室", "五步认识回声状态网络"), ("book", "学习中心", "控件说明与新手课程")]
SERIF = "Georgia,'Noto Serif CJK SC',serif"

def css(t):
    return f"""*{{box-sizing:border-box}} body{{margin:0;width:1440px;height:900px;background:{t['surface']};color:{t['text']};
 font:14px 'Noto Sans CJK SC',sans-serif;overflow:hidden;position:relative}}
.bg{{position:absolute;inset:0;z-index:0}} .wrap{{position:relative;z-index:1;padding:8px 10px 0}}
.top{{height:92px;border-radius:6px;border:1px solid {t['border']};border-top-color:{t['gold']}80;display:flex;align-items:center;padding:0 14px 0 18px;gap:8px;
 background:linear-gradient(180deg,{t['sky_top']},{t['sky_bottom']})}}
.brand{{display:flex;align-items:center;gap:10px;margin-right:16px}} .brand img{{width:40px}}
.wm{{font:700 19px/1.1 {SERIF};letter-spacing:3px}} .tl{{color:{t['gold']};font-size:11px;letter-spacing:2px;margin-top:3px}}
.tab{{display:flex;align-items:center;gap:6px;padding:8px 12px 12px 10px;color:{t['muted']};font-weight:600;position:relative}}
.tab.on{{color:{t['primary']}}} .tab.on:after{{content:"";position:absolute;left:24%;right:24%;bottom:2px;height:5px;border-radius:50%;background:{t['primary']}}}
.journey{{flex:1;height:70px;border-radius:4px;opacity:.9;background:
 radial-gradient(60% 140% at 50% 120%,{t['hill_near']} 0 40%,transparent 41%),radial-gradient(50% 120% at 20% 130%,{t['hill_mid']} 0 45%,transparent 46%),
 radial-gradient(45% 120% at 80% 130%,{t['hill_far']} 0 45%,transparent 46%);position:relative}}
.journey span{{position:absolute;left:46%;top:16px;font:12px {SERIF};color:{t['muted']};background:{t['paper']};padding:2px 8px;border:1px solid {t['border']}}}
.lamp{{display:flex;align-items:center;gap:8px;font-size:13px;margin:0 6px}} .lamp i{{width:8px;height:8px;border-radius:50%;background:{t['success']};box-shadow:0 0 0 5px {t['success']}33}}
.pill{{background:{t['primary']};color:{t['on_primary']};border-radius:17px;padding:8px 18px 8px 14px;font-weight:700;display:flex;gap:6px;align-items:center}}
.ib{{width:36px;height:36px;border-radius:18px;border:1px solid {t['gold']}73;display:grid;place-items:center;background:{t['surface']}99}}
.status{{position:absolute;bottom:0;left:0;right:0;height:26px;border-top:1px solid {t['border']};display:flex;align-items:center;gap:6px;padding:0 12px;color:{t['muted']};font-size:12px}}
.chip{{border-radius:9px;padding:1px 9px;background:{t['surface_high']};font-size:11px}} .g{{color:{t['success']}}} .w{{color:{t['warning']}}}
"""

def topbar(t, mode, active):
    tabs = [("home", "首页"), ("brush", "数据采集"), ("reservoir", "模型训练"), ("lab", "直觉实验室")]
    h = "".join(f'<div class="tab{" on" if i == active else ""}">{icons.svg(ic, t["primary"] if i == active else t["muted"], size=18)}{name}</div>'
                for i, (ic, name) in enumerate(tabs))
    return f"""<div class=top><div class=brand><img src="{emblem(mode)}"><div><div class=wm>{BRAND['wordmark']}</div><div class=tl>{BRAND['tagline']}</div></div></div>
{h}<div class=journey><span>第三回 · 上路</span></div><div class=lamp><i></i>上路 · 200 Hz</div>
<div class=pill>{icons.svg('search', t['on_primary'], size=16)}扫描设备</div>
<div class=ib>{icons.svg('sun' if mode=='dark' else 'moon', t['text'], size=18)}</div><div class=ib>{icons.svg('wave', t['text'], size=18)}</div><div class=ib>{icons.svg('help', t['text'], size=18)}</div></div>"""

def status(t):
    return f"""<div class=status><span style="flex:1">采集质量良好 · 主机接收 199.6 Hz · 帧缺口 0.00%</span><span class="chip g">毛笔 · 数据流动</span>
<span class=chip>相机 · 未启用</span><span class="chip g">训练服务 · 就绪</span><span>工作台 1.0.0 · 协议 v1</span></div>"""

def home(mode, anchors=None):
    """anchors = (base_y, peak_x, top_y) of the far range, measured from the laid-out page."""
    t = design.tokens(mode)
    lay = art.pipeline_layout(330, 400, 3)
    pipe = art.pipeline_svg(lay, STAGES, pc(t))
    labels = ""
    for i, (s, n) in enumerate(zip(STAGES, lay["nodes"])):
        lx, ly, lw, _ = n["label"]; bw = min(lw, 214); bx = lx + (lw - bw if n["side"] == "left" else 0)
        col = t["hero_gold"] if s["state"] in ("done", "active") else t["hero_ink"]
        labels += (f'<div style="position:absolute;left:{bx}px;top:{ly}px;width:{bw}px;display:flex;gap:8px">'
                   f'<div style="font:700 30px/1 {SERIF};color:{col};width:26px">{i+1}</div><div><div style="font-weight:700;font-size:16px">{s["title"]}</div>'
                   f'<div style="font-size:12px;color:{t["hero_muted"]};line-height:1.45">{s["desc"]}</div><div style="font-size:12px;font-weight:700;color:{col};margin-top:2px">{s["headline"]}</div></div></div>')
    cards = "".join(f"""<div class=card><div style="display:flex;justify-content:space-between"><div class=tile>{icons.svg(s['icon'], t['tile_fg'], size=22)}</div><span class=tag>{s['tag']}</span></div>
<div style="font-weight:700;font-size:15px;margin-top:22px">{s['title']}</div><div><span class=num>{s['value']}</span><span style="color:{t['muted']};font-weight:600;margin-left:6px">{s['unit']}</span></div>
<div style="color:{t['muted']};font-weight:600;font-size:13px;display:flex;gap:4px;align-items:center;margin-top:auto">{s['caption']}{icons.svg('arrow-right', t['muted'], size=14)}</div></div>""" for s in STAGES)
    tiles = "".join(f"""<div class=mod><div class=tile style="width:38px;height:38px">{icons.svg(ic, t['tile_fg'], size=20)}</div><div style="flex:1"><div style="font-weight:700">{ti}</div>
<div style="font-size:12px;color:{t['muted']}">{de}</div></div>{icons.svg('arrow-right', t['muted'], size=16)}</div>""" for ic, ti, de in MODULES)
    dev = art.device_svg("streaming", device_colors(t))
    base, peak, top = anchors or (560, 1040, 150)
    con = (art.constellation_svg(1440, 900, {"line": t["line"], "star": t["star"], "star_alpha": t["star_alpha"]},
                                 lines=False, y_max=900 * 0.45, keep=0.45)
           + '<div style="position:absolute;inset:0">' + art.far_range_svg(
               1440, 900, {k: t[k] for k in ("range_far", "range_near", "range_alpha")}, base_y=base, peak_x=peak, top_y=top) + "</div>")
    chips = "".join(f'<span class="chip g" style="font-size:12px;padding:3px 10px;border:1px solid {t["border"]}">{c}</span>' for c in ("200 Hz", "缺口 0.00%", "IMU 有效 / 新鲜", "Hall 有效"))
    return f"""<html><head><meta charset=utf-8><style>{css(t)}
.home{{display:flex;gap:20px;padding:18px 26px;height:760px}}
.hero{{width:362px;flex:none;border-radius:20px;color:{t['hero_ink']};position:relative;padding:22px 26px;box-shadow:0 10px 24px #0002;
 background:radial-gradient(120% 50% at 50% 15%,{t['hero_glow']}99,transparent 70%),linear-gradient(135deg,{t['hero_top']},{t['hero_bottom']});border:1px solid {t['hero_gold']}45}}
.stats{{width:262px;display:flex;flex-direction:column;gap:16px;padding:6px 0 14px}}
.card{{flex:1;background:{t['card']};border:1px solid {t['border']};border-top-color:{t['gold']}73;border-radius:14px;padding:18px 20px 14px;display:flex;flex-direction:column}}
.tile{{width:40px;height:40px;border-radius:10px;background:{t['tile_bg']};display:grid;place-items:center}}
.tag{{background:{t['tag_bg']};color:{t['muted']};border-radius:10px;padding:2px 10px;font-size:11px;font-weight:700;height:fit-content}}
.num{{font:700 42px/1.15 {SERIF}}} .right{{flex:1;display:flex;flex-direction:column}}
.dev{{flex:6;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;text-align:center}}
.mods{{display:grid;grid-template-columns:1fr 1fr;gap:12px}} .mod{{display:flex;gap:12px;align-items:center;background:{t['card']};border:1px solid {t['border']};border-radius:11px;padding:10px 14px;min-height:70px}}
.sec{{font:700 16px {SERIF};letter-spacing:1px;margin:6px 0 2px}}</style></head><body><div class=bg>{con}</div><div class=wrap>{topbar(t, mode, 0)}
<div class=home><div class=hero><div style="text-align:center"><img src="{emblem('dark')}" style="width:128px"><div style="font:700 13px {SERIF};letter-spacing:4px;opacity:.85;margin-top:4px">{BRAND['wordmark']}</div></div>
<div style="font:700 36px/1.4 {SERIF};letter-spacing:2px;margin-top:18px">{BRAND['hero_title']}</div><div style="color:{t['hero_muted']};font-size:14px">{BRAND['hero_subtitle']}</div>
<div style="position:absolute;left:6px;bottom:16px;width:330px;height:400px">{pipe}{labels}</div></div>
<div class=stats>{cards}</div><div class=right><div class=dev>{dev}<div style="font:700 20px {SERIF}">EBrush-C3 · 数据流动中</div>
<div style="color:{t['muted']};font-size:13px;max-width:470px">C3 蓝牙直连；时钟已同步。采集质量良好</div><div style="display:flex;gap:6px">{chips}</div>
<div style="display:flex;gap:10px;margin-top:4px"><div class=pill>{icons.svg('arrow-right', t['on_primary'], size=16)}进入采集</div>
<div class=pill style="background:transparent;color:{t['text']};border:1px solid {t['border']}">{icons.svg('search', t['text'], size=16)}重新扫描</div></div></div>
<div class=sec>其他模块</div><div class=mods>{tiles}</div></div></div></div>{status(t)}</body></html>"""

def acquire(mode):
    t = design.tokens(mode)
    secs = [("bluetooth", "毛笔连接", "已连接", True), ("mask", "SAM3 分割", "", False), ("layers", "深度色彩", "", False),
            ("axes", "映射快捷调试", "", False), ("terminal", "运行状态", "", False)]
    body = f"""<div style="padding:2px 14px 14px 16px;display:flex;flex-direction:column;gap:8px;font-size:12px">
<div style="display:flex;gap:8px;align-items:center">连接方式<div class=field style="flex:1">C3 · 蓝牙直连 ▾</div></div>
<div class=g style="font-size:12px">状态: 已收到合法 DATA ✓ (184,226 帧)</div><div style="color:{t['muted']}">设备: C3 BLE · BLE:EBrush-C3 | 时钟: 已同步</div>
<div style="color:{t['muted']}">Hall [+0.0412, -0.0130, +0.2210] mT | frame 184226</div><div style="display:flex;gap:8px"><div class=btn>手动重连</div><div style="align-self:center">☑ 自动重连</div></div></div>"""
    sections = "".join(f"""<div style="border-bottom:1px solid {t['border']}"><div style="display:flex;align-items:center;gap:10px;height:42px;padding:0 12px 0 14px">
{icons.svg(ic, t['primary'], size=18)}<b style="font-size:13px;flex:1">{ti}</b>{f'<span class="chip g">{b}</span>' if b else ''}{icons.svg('chevron-down' if op else 'chevron-right', t['muted'], size=14)}</div>{body if op else ''}</div>""" for ic, ti, b, op in secs)
    navs = "".join(f'<span style="font:600 15px {SERIF};padding:0 12px;color:{t["primary"] if n=="相机" else t["muted"]};{"border-bottom:3px solid "+t["primary"] if n=="相机" else ""}">{n}</span>'
                   for n in ("总览", "传感器", "相机", "标定", "诊断", "Agent 流程", "RC 交接"))
    modes = "".join(f'<div class=ib style="border-radius:8px;{"background:"+t["primary_container"] if i==0 else "border-color:transparent"}">{icons.svg(n, t["muted"], size=18)}</div>' for i, n in enumerate(("grid", "columns", "rows", "tabs")))
    view = lambda name: f'<div style="flex:1;background:{t["card"]}ee;border:1px solid {t["border"]};border-radius:6px;padding:8px;font-weight:600;color:{t["gold"]}">{name}<div style="height:88%;margin-top:8px;border-radius:4px;background:{t["surface_high"]}"></div></div>'
    con = art.constellation_svg(1440, 900, {"line": t["line"], "line_alpha": t["line_alpha"], "star": t["star"], "star_alpha": t["star_alpha"]})
    return f"""<html><head><meta charset=utf-8><style>{css(t)}
.panel{{width:308px;flex:none;background:{t['surface_low']}e6;border:1px solid {t['border']};border-top-color:{t['gold']}73;border-radius:8px;display:flex;flex-direction:column}}
.field{{border:1px solid {t['border']};border-radius:4px;padding:5px 8px;background:{t['surface_low']}}} .btn{{border:1px solid {t['border']};border-radius:4px;padding:6px 12px;font-weight:600;background:{t['surface_high']}}}
</style></head><body><div class=bg>{con}</div><div class=wrap>{topbar(t, mode, 1)}<div style="display:flex;gap:10px;margin-top:8px;height:756px">
<div class=panel><div style="display:flex;align-items:center;padding:10px 8px 10px 16px;border-bottom:1px solid {t['border']}"><b style="font:700 15px {SERIF};flex:1">设备与参数</b>{icons.svg('panel-close', t['muted'], size=18)}</div>
{sections}<div style="flex:1"></div></div>
<div style="flex:1;display:flex;flex-direction:column;gap:6px"><div style="height:48px;display:flex;align-items:center;gap:4px">{navs}<div style="flex:1"></div>{modes}
<div style="border:1px solid {t['border']};border-radius:15px;padding:5px 12px;display:flex;gap:6px;align-items:center">{icons.svg('eye', t['muted'], size=16)}视图 3/12</div>
<div class=ib style="border-color:transparent">{icons.svg('panel-close', t['muted'], size=18)}</div><div class=ib style="border-color:transparent">{icons.svg('reset', t['muted'], size=18)}</div></div>
<div style="flex:1;display:grid;grid-template-columns:1fr 1fr;gap:8px">{view('彩色图像')}{view('深度图')}{view('SAM3 掩膜叠加')}</div></div></div></div>{status(t)}</body></html>"""

def main():
    from playwright.sync_api import sync_playwright
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        def measure(mode):
            """Where the far range stands: on the 其他模块 title, behind the device panel's right half."""
            page.set_content(home(mode), wait_until="load")
            return page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect();
                const sec = r('.sec'), dev = r('.dev');
                return [sec.top - 10, dev.left + dev.width * 0.80, dev.top + dev.height * 0.06]; }""")
        for name, build in (("01_home_light", lambda: home("light", measure("light"))),
                            ("02_home_dark", lambda: home("dark", measure("dark"))),
                            ("03_acquire_light", lambda: acquire("light")), ("04_acquire_dark", lambda: acquire("dark"))):
            page.set_content(build(), wait_until="load")
            page.screenshot(path=str(OUT / f"{name}.png"))
        lab = (ROOT / "rcstudio/rcstudio/lab_web/lab.html").as_uri()
        sys.path.insert(0, str(ROOT / "rcstudio"))
        from rcstudio.workbench_module import lab_skin
        page.goto(lab + "?theme=light")
        page.wait_for_timeout(600)
        page.evaluate("s => RCLab.setSkin(s)", lab_skin("light", design.tokens("light")))
        page.wait_for_timeout(500)
        paper = page.evaluate("getComputedStyle(document.body).backgroundColor")
        page.screenshot(path=str(OUT / "05_lab_skin_light.png"))
        page.evaluate("RCLab.setSkin(null)")
        restored = page.evaluate("getComputedStyle(document.body).backgroundColor")
        browser.close()
    print("lab skin:", paper, "-> restored", restored)

if __name__ == "__main__":
    main()
