# -*- coding: utf-8 -*-
"""生成《中期报告书》DOCX 与 Markdown 版本。"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
OUT_DOCX = ROOT / "docs" / "中期报告书_灵犀手机助手.docx"
OUT_MD = ROOT / "docs" / "中期报告书_灵犀手机助手.md"

TEAL = RGBColor(0x0F, 0x4C, 0x45)
DARK = RGBColor(0x1A, 0x1D, 0x1F)
GRAY = RGBColor(0x6A, 0x7A, 0x74)
LIGHT_LINE = "C9D5CF"
HEADER_FILL = "E8F1EC"
LABEL_FILL = "F4F8F5"

META = [
    ("项目名称", "面向老年人居家照料的语音驱动智能服务助手系统"),
    ("系统名称", "悦龄·适老智能生活助手"),
    ("项目编号", "（待填）"),
    ("项目负责人", "赵紫涵"),
    ("项目组成员", "丁婉淇、孙若晴"),
    ("指导教师", "朱静雯"),
    ("所在学院", "软件学院"),
    ("项目期限", "一年（2026年3月—2027年3月）"),
    ("中期检查时间", "2026年11月"),
    ("项目总预算", "2000元（以实际批复为准）"),
]


def set_run_font(run, size=11, bold=False, east="宋体", ascii_font="Times New Roman", color=DARK):
    run.font.name = ascii_font
    run.font.size = Pt(size)
    run.bold = bold
    run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    rfonts.set(qn("w:eastAsia"), east)


def add_bottom_border(paragraph, color="0F4C45", size="6"):
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), color)
    pbdr.append(bottom)
    ppr.append(pbdr)


def shade_cell(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def set_table_borders(table):
    tblpr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), LIGHT_LINE)
        borders.append(el)
    tblpr.append(borders)


def add_field(paragraph, instruction: str, placeholder: str = "1"):
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = placeholder
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(separate)
    run._r.append(text)
    run._r.append(end)


def add_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, 9, True, "黑体", "Arial", GRAY)


def add_note(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run(text)
    set_run_font(r, 8.5, False, "宋体", "Times New Roman", GRAY)


def add_table(doc, caption, headers, rows, widths, note=None):
    if caption:
        add_caption(doc, caption)
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.allow_autofit = False
    set_table_borders(table)

    header = table.rows[0]
    trpr = header._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    trpr.append(tbl_header)

    for i, text in enumerate(headers):
        cell = header.cells[i]
        cell.width = Cm(widths[i])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        shade_cell(cell, HEADER_FILL)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(text)
        set_run_font(r, 9.2, True, "黑体", "Arial", TEAL)

    for row_data in rows:
        row = table.add_row()
        trpr = row._tr.get_or_add_trPr()
        cant = OxmlElement("w:cantSplit")
        cant.set(qn("w:val"), "true")
        trpr.append(cant)
        for i, text in enumerate(row_data):
            cell = row.cells[i]
            cell.width = Cm(widths[i])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            cell.text = ""
            lines = str(text).split("\n")
            for j, line in enumerate(lines):
                p = cell.paragraphs[0] if j == 0 else cell.add_paragraph()
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(1)
                p.paragraph_format.line_spacing = 1.12
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                r = p.add_run(line)
                set_run_font(r, 8.8, False, "宋体", "Times New Roman")
    if note:
        add_note(doc, note)
    else:
        doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_h1(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, 15, True, "黑体", "Arial", TEAL)
    add_bottom_border(p, "0F4C45", "8")


def add_h2(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, 11.8, True, "黑体", "Arial", RGBColor(0x1F, 0x3A, 0x34))


def add_p(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Pt(22)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    set_run_font(r, 10.8, False, "宋体", "Times New Roman", DARK)


def add_bullet(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Cm(0.74)
    p.paragraph_format.first_line_indent = Cm(-0.37)
    p.paragraph_format.line_spacing = 1.4
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run("• " + text)
    set_run_font(r, 10.8, False, "宋体", "Times New Roman", DARK)


def add_plain(doc, text, size=10.8, bold=False, color=DARK, align=WD_ALIGN_PARAGRAPH.LEFT,
              space_before=0, space_after=3):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    r = p.add_run(text)
    set_run_font(r, size, bold, "宋体", "Times New Roman", color)
    return p


# ---------------------------------------------------------------------------
# 正文内容
# ---------------------------------------------------------------------------
CONTENT = [
    ("h1", "一、已取得成果"),
    ("p", "项目自立项以来，围绕“自然语言输入—意图理解—受控任务编排—用户确认—执行—结果反馈”的闭环开展研发。截至中期，已完成可运行的系统原型、核心意图与工具链、外卖沙箱平台、双端界面和自动化测试，形成了可演示、可复核的阶段性成果。项目原申请覆盖健康监测、智能家居、情感陪伴与跨应用操作等较宽范围；结合一年期、约2000元经费和三人团队的实际情况，中期将研究范围收敛为“自然语言→意图理解→受控任务执行”的核心闭环，适老交互保留为可选模式，具体说明见第二部分。"),

    ("h2", "1.1 可运行系统"),
    ("p", "（1）服务端。基于 FastAPI + SQLite 实现会话、意图、订单、提醒、联系人、地址、偏好和审计等接口，提供统一的 JSON 协议与卡片协议；所有任务状态以服务端为准，客户端不保存“已确认”状态。"),
    ("p", "（2）Web 端。基于 React 19、Vite 7、TypeScript 实现可安装的 PWA，支持文字/语音输入、TTS 播报、确认卡片、订单追踪、提醒管理、联系人与地址管理，以及实时展示意图、置信度、槽位与风险等级的调试面板。"),
    ("p", "（3）移动端。基于 Expo/React Native 实现原生客户端，支持原生语音识别、系统通知、拨号与短信深链，以及服务端地址配置；与 Web 端共用同一套 API。"),
    ("p", "目前系统已实现 23 类意图、7 家沙箱商户、27 个菜品；56 项自动化测试全部通过，20 项接口验收全部通过。"),

    ("h2", "1.2 意图理解与多轮对话"),
    ("p", "（1）中文时间解析。支持今天/明天/后天/大后天、周一/下周一、3月5号、下午三点半、晚上7点、19:30、半小时后、一个半小时后、三天后等表达；只给日期或时段而未给具体时刻时，系统会追问；时间已过去时会提示更换，不会静默创建。"),
    ("p", "（2）联系人与地址解析。支持姓名、别名（如“妈/母亲/老妈”）、关系、号码尾号匹配；多个候选时追问；地址支持“家/公司/学校”等标签和详情关键词，未保存的地址不会静默创建。"),
    ("p", "（3）结构化理解结果。每次理解输出 intent、confidence、slots、missing、risk、reason、trace 等字段，前端可直接展示“为什么这样理解”，避免把推测当成事实。"),
    ("p", "（4）多轮对话。实现 collect（缺什么问什么）与 confirm（执行前确认）状态机；支持确认阶段的修改（如“微辣”“送到公司”“再加一份可乐”）、复合句（“点一份牛肉面，再提醒我半小时后取外卖”）、跨商家冲突提示，以及新需求覆盖旧任务。"),
    ("p", "（5）可选大模型。配置 DeepSeek/OpenAI 兼容接口后，仅在规则置信度较低时调用，模型只输出“意图 + 标准指令”的 JSON，再由规则引擎重新解析；模型没有工具执行权限。"),

    ("h2", "1.3 受控执行与安全机制"),
    ("p", "执行层采用白名单工具与三级风险策略：只读/本地可逆动作直接执行；电话、短信、外卖、打车、导航、紧急求助必须先展示预览并由用户确认；转账、账户凭据、医疗诊断、侵犯隐私等请求直接拦截。服务端只在当前会话 pending 处于 confirm 且收到确认动作时才执行，客户端无法绕过。"),
    ("table", {
        "caption": "表1  风险分级与执行策略",
        "headers": ["风险级别", "覆盖范围", "系统行为"],
        "widths": [3.0, 7.2, 5.7],
        "rows": [
            ["auto\n直接执行", "提醒、闹钟、倒计时、天气、日期、日程、备忘、翻译、搜索、音乐、打开应用、设备状态",
             "直接执行并返回结果，界面提供撤销或删除入口"],
            ["confirm\n执行前确认", "电话、短信、外卖、打车、导航、紧急求助",
             "展示对象、内容、价格、地址等预览，用户确认后才调用工具"],
            ["blocked\n拒绝执行", "转账汇款、账户凭据、医疗诊断/用药、破解监控、学术不端",
             "不调用任何工具，说明原因并给出安全替代路径"],
        ],
    }),
    ("p", "所有工具执行写入审计表，记录意图、工具、参数、风险、状态与结果。测试中未出现未经确认的订单创建或对外动作。紧急求助提供 120/110/119 与紧急联系人入口，并明确提示“不能替代急救服务，也无法确认对方接听”。"),

    ("h2", "1.4 外卖沙箱全链路"),
    ("p", "外卖是本期重点场景，已实现从选店、选品、数量/口味、地址、配送费/包装费/满减、合计、确认、下单到配送状态的完整沙箱链路。算价规则为：商品小计 + 配送费 + 包装费 - 满减；支付明确标注为“模拟支付”，不采集支付凭据。"),
    ("p", "订单状态为：已提交→商家接单→制作中→配送中→已送达，前端可查看时间线并演示推进。真实外卖平台需要商户授权与开放平台资质，当前未接入；代码已预留平台适配接口，不以模拟点击或保存账号密码的方式绕过平台授权。"),

    ("h2", "1.5 工程与测试"),
    ("p", "项目形成源代码、可运行演示、自动化测试、技术文档与演示材料：56 项 pytest 覆盖时间解析、意图、槽位、复合句、多轮补全、跨商家、价格、订单状态机、短信/电话确认、策略拦截和紧急求助；20 项接口验收覆盖健康检查、PWA、会话、下单、确认、配送、提醒、拦截等；文档包括 README、架构设计、安装运行、API、演示脚本、依赖清单和答辩要点，共 7 份。"),
    ("p", "核心代码约 7000 行（不含第三方依赖），其中后端约 3000 行、测试约 340 行、Web 端约 2800 行、移动端约 1000 行。"),
    ("table", {
        "caption": "表2  阶段性成果清单",
        "headers": ["类别", "成果", "状态"],
        "widths": [3.1, 9.4, 3.4],
        "rows": [
            ["软件系统", "悦龄助手 v2.0：FastAPI 服务端 + 可安装 PWA + Expo 原生端", "可运行"],
            ["意图引擎", "23 类意图；时间、联系人、地址解析；多轮对话与复合句", "已完成"],
            ["外卖沙箱", "7 家商户、27 个菜品；算价、确认、订单与配送状态机", "已完成"],
            ["测试", "56 项 pytest；20 项接口验收", "全部通过"],
            ["文档", "README、架构设计、安装运行、API、演示脚本、依赖清单、答辩要点", "已完成"],
            ["演示材料", "桌面/手机截图 5 张；2 分钟/10 分钟演示脚本", "已完成"],
            ["软件著作权", "源代码、说明书、演示视频材料", "准备中，未授权"],
            ["论文/竞赛", "拟投稿/参赛", "计划中，未发表"],
            ["Android APK", "Expo 原生端源码", "源码完成，未打包"],
        ],
    }),
    ("table", {
        "caption": "表3  阶段性量化指标",
        "headers": ["指标", "数值", "说明"],
        "widths": [4.0, 3.2, 8.7],
        "rows": [
            ["支持意图", "23 类", "覆盖通讯、外卖、提醒、出行、生活、安全等场景"],
            ["自动化测试", "56 项", "后端单元与接口行为测试"],
            ["接口验收", "20/20", "健康检查、PWA、会话、下单、确认、配送、提醒、拦截"],
            ["沙箱商户/菜品", "7 家 / 27 个", "演示数据，非真实平台"],
            ["客户端", "2 套", "PWA + Expo 原生端，共用同一 API"],
            ["核心代码", "约 7000 行", "不含第三方依赖"],
            ["未授权对外动作", "0", "测试覆盖范围内"],
            ["技术文档", "7 份", "含架构、API、安装、演示等"],
            ["用户研究", "尚未开展", "计划在后续 4 个月完成"],
        ],
        "note": "注：表中为工程指标，不是用户研究中的意图准确率；正式准确率需在标注语料上评测，计划见第三部分。",
    }),

    ("h1", "二、项目进展状况小结"),
    ("p", "项目于2026年3月立项，研究周期一年，现进入第8个月。前8个月完成了从需求分析到系统实现的主要工程工作；用户研究与正式评估因招募、课程安排和方向调整，进度晚于原计划。"),

    ("h2", "2.1 阶段进展"),
    ("table", {
        "caption": "表4  项目阶段进展对照",
        "headers": ["阶段", "计划时间", "主要工作", "完成情况"],
        "widths": [3.2, 3.4, 6.1, 3.2],
        "rows": [
            ["需求与方案", "2026.03—04", "文献与竞品梳理、需求与风险分析、技术路线", "基本完成；深度访谈不足"],
            ["架构与原型", "2026.04—06", "技术选型、系统架构、交互原型", "完成"],
            ["核心功能", "2026.06—09", "意图、对话、外卖、提醒、通讯、出行", "完成"],
            ["双端与交互", "2026.09—10", "PWA、Expo、确认卡片、语音与通知", "完成"],
            ["测试与文档", "2026.10—11", "自动化测试、接口验收、文档与截图", "完成"],
            ["用户研究", "2026.10—12", "形成性测试、对照测试、数据分析", "准备中（尚未开展）"],
            ["安全与部署", "2026.12—2027.02", "鉴权、HTTPS、限流、APK、兼容性", "未完成"],
            ["结题总结", "2027.02—03", "软著、论文/竞赛、最终报告与演示", "未开始"],
        ],
    }),
    ("p", "完成度判断：工程实现约85%，研究评估约40%，总体约65%。中期目标“可运行、可演示、可测试”已达到；结题目标“用户研究、正式评估、软件著作权/论文”尚未完成。"),

    ("pagebreak", None),
    ("h2", "2.2 研究方向调整说明"),
    ("p", "原申请书覆盖健康监测、智能家居、情感陪伴、跨应用操作等多项内容。结合一年期、约2000元经费、三人团队和平台授权实际，项目组在中期将范围收敛为“语音—意图—受控执行”的核心闭环。具体处理如下。"),
    ("table", {
        "caption": "表5  研究范围调整对照",
        "headers": ["原申请内容", "中期处理", "主要原因"],
        "widths": [4.2, 7.0, 4.7],
        "rows": [
            ["健康监测硬件", "不纳入本期，作为后续拓展", "无硬件经费、伦理审批与足够时间"],
            ["智能家居控制", "不纳入，预留工具接口", "无设备与协议授权，跨平台成本高"],
            ["情感陪伴虚拟人", "保留语音播报与关怀提醒，不做多角色", "时间有限，研究重点在任务闭环"],
            ["跨应用自动操作", "改为系统深链 + 用户确认，不做无障碍自动点击", "平台政策与安全风险"],
            ["外卖点餐", "沙箱全链路", "真实平台需商户授权与支付合规"],
            ["适老交互", "保留大字、语音、确认、撤销", "核心价值，必须保留"],
        ],
    }),
    ("p", "上述调整拟在中期检查中向指导教师和项目管理办公室说明，并按学校要求提交书面变更。调整不是放弃原目标，而是把可验证的核心做深：原申请中的“语音意图理解、手机操作辅助、适老交互、用户评估”仍是主线；健康监测、智能家居、情感陪伴作为后续拓展。结题考核建议以调整后的范围为准，具体以学校批复为准。"),

    ("h2", "2.3 与原计划指标的对照"),
    ("table", {
        "caption": "表6  原计划指标与中期状态",
        "headers": ["原计划", "中期状态", "说明"],
        "widths": [4.6, 4.0, 7.3],
        "rows": [
            ["覆盖至少4类常见任务", "已覆盖并扩展", "通讯、外卖、提醒、出行、生活、安全等"],
            ["语音/大字/确认/取消", "已实现", "双端界面 + 适老模式"],
            ["工具白名单/风险分级", "已实现", "auto/confirm/blocked + 审计"],
            ["用户研究20—30人", "未完成", "计划8—12人形成性 + 15—20人对照"],
            ["软件著作权/论文", "未完成", "材料准备中，尚未申报/发表"],
            ["真实外卖平台", "未接入", "沙箱闭环，预留适配器"],
            ["Android APK", "未构建", "原生端源码完成，缺 JDK/SDK"],
        ],
    }),
    ("p", "关键决策有三点：一是不采用端到端大模型直接执行，改为“规则/LLM 理解 + 白名单工具”，保证可解释与安全；二是外卖不做“假装真实下单”，用沙箱闭环验证交互与风控；三是双端共用 API，优先保证可演示、可测试，再补原生能力。"),

    ("pagebreak", None),
    ("h1", "三、项目今后计划"),
    ("p", "剩余时间约4个月（2026年12月—2027年3月）。按“先真机与语料、再用户研究、最后成果收口”推进，预留2周缓冲，每两周进行一次进度评审。"),

    ("h2", "3.1 时间安排"),
    ("table", {
        "caption": "表7  后续工作安排",
        "headers": ["时间", "重点工作", "交付物"],
        "widths": [4.0, 8.0, 3.9],
        "rows": [
            ["2026.12 上旬", "真机兼容、缺陷修复、APK 构建", "测试报告 v1、可安装 APK"],
            ["2026.12 下旬—2027.01 上旬", "真实语料收集、意图与槽位评测", "100—200 条标注语料、指标表"],
            ["2027.01 下旬—02 上旬", "形成性测试 + 语音/触屏对照测试", "8—12 人 + 15—20 人、评估报告初稿"],
            ["2027.02 下旬", "鉴权、HTTPS、限流、部署与文档", "安全与部署说明、兼容性报告"],
            ["2027.03", "结题材料、软著、论文/竞赛、演示视频", "最终报告、软著材料、演示视频"],
        ],
    }),

    ("h2", "3.2 具体措施"),
    ("p", "（1）真机与兼容性。借用2—3台 Android 手机，覆盖 Android 10—15 及不同厂商 ROM，验证麦克风权限、语音识别、短信/拨号深链、通知与弱网；安装 JDK 17 与 Android Studio/SDK 35，构建 APK；iOS 在具备 Mac 条件时补充。"),
    ("p", "（2）语料与意图评测。收集100—200条真实表达（含省略、口音、噪声），标注意图与槽位，统计意图准确率、槽位抽取准确率、澄清后任务完成率、平均澄清轮数；在正式测试前锁定指标口径，避免事后选择有利数据。"),
    ("p", "（3）用户研究。计划8—12名老年用户做形成性测试，15—20名用户做语音与触屏对照；任务包括点外卖、发短信、设提醒、取消、模糊需求澄清、紧急求助；记录完成率、耗时、错误与恢复；签署知情同意，数据去标识化，报告样本局限，不将小样本结论外推到所有用户。"),
    ("p", "（4）安全与工程化。增加账号/Token 鉴权、HTTPS、速率限制、密钥管理、审计保留与数据删除；在完成前不公网部署。"),
    ("p", "（5）成果沉淀。整理软件著作权材料（源代码、说明书、演示视频），完成结题报告；根据结果投稿或参赛，不把未发表成果写成已发表。"),

    ("h2", "3.3 验收目标"),
    ("table", {
        "caption": "表8  后续验收目标",
        "headers": ["指标", "目标值", "说明"],
        "widths": [4.7, 3.6, 7.6],
        "rows": [
            ["关键任务完成率", "≥80%", "正式测试前锁定，按实际样本报告"],
            ["未授权对外动作", "0", "电话、短信、下单等必须有确认记录"],
            ["关键参数复述正确率", "≥90%", "联系人、时间、金额、地址等"],
            ["真机安装", "2 台以上", "不同 Android 版本/厂商"],
            ["用户样本", "8—12 + 15—20", "形成性 + 对照，视招募情况调整"],
            ["文档与演示", "完整", "报告、代码、测试记录、视频"],
        ],
        "note": "注：以上为目标值，最终以实际测试数据报告，不事后调整口径。",
    }),
    ("h2", "3.4 进度保障"),
    ("p", "（1）每周一次组会检查任务完成情况，每两周向指导教师汇报一次；里程碑未完成时，下一周优先补齐，不把问题留到结题前。"),
    ("p", "（2）采用“功能冻结 + 缺陷优先”策略：2026年12月起不再新增非核心功能，优先修复真机测试和用户测试暴露的问题，保证核心任务闭环稳定。"),
    ("p", "（3）若用户招募不足，先完成8—12人形成性测试并如实报告样本局限，不以外推结论替代数据；若平台授权或设备延迟，按“可验证的缩小范围”调整，并保留书面说明。"),
    ("p", "（4）预留2周机动时间，用于设备借用、伦理审批、平台授权等不可控延迟；关键节点前完成材料归档，避免结题前集中补材料。"),

    ("pagebreak", None),
    ("h1", "四、经费安排计划"),
    ("p", "项目总预算约2000元（以实际批复为准）。截至中期，主要使用免费额度、开源软件与现有设备，尚未发生大额采购；已发生的打印/耗材按实际票据报销。后续经费安排如下。"),
    ("table", {
        "caption": "表9  后续经费安排（单位：元）",
        "headers": ["科目", "预算", "已支出", "后续拟支出", "主要用途"],
        "widths": [4.0, 2.0, 2.1, 2.3, 5.5],
        "rows": [
            ["云服务/模型 API/测试", "500", "0", "500", "大模型 API 充值、云服务器/HTTPS/域名（优先免费额度）"],
            ["用户研究", "600", "0", "600", "交通、被试小礼品/补贴、量表打印、访谈材料"],
            ["设备与耗材", "500", "0", "500", "二手安卓测试机、麦克风、支架、数据线、存储卡"],
            ["软件与资料", "200", "0", "200", "正版软件、文献、打印装订、演示材料"],
            ["机动", "200", "0", "200", "价格波动、临时测试"],
            ["合计", "2000", "0", "2000", "—"],
        ],
        "note": "注：已支出栏为截至报告撰写时的估算，提交前按财务票据据实填写；如实际批复额度不同，按同比例调整。",
    }),
    ("p", "经费执行原则：①优先使用免费额度、学校资源和现有设备；②大模型 API 设置月度限额，Key 只放服务端；③采购前履行审批，保留发票与使用记录；④2027年2月前完成80%支出，留20%机动；⑤不采购支付凭据，不支付平台“代下单”费用。"),

    ("pagebreak", None),
    ("h1", "五、项目存在问题及解决方案"),
    ("p", "中期检查发现的问题主要集中在研究范围、平台授权、意图鲁棒性、用户研究、真机兼容和工程安全六个方面。总体处理原则是：不把沙箱说成真实，不把工程测试说成用户研究，不把未授权能力写成已完成。"),
    ("table", {
        "caption": "表10  主要问题与解决方案",
        "headers": ["序号", "问题", "影响", "已采取措施与后续计划"],
        "widths": [1.0, 4.2, 4.2, 6.5],
        "rows": [
            ["1", "原申请范围较宽，一年期与2000元经费无法全部覆盖", "结题指标可能与申请书不完全对应",
             "中期收敛到“语音—意图—受控执行”核心；提交范围变更说明；健康监测、智能家居、情感陪伴列为后续拓展；结题按调整后范围组织"],
            ["2", "真实外卖平台与支付授权不可得", "“真实下单”能力暂无法验证",
             "使用沙箱全链路，明确标注模拟支付；预留平台适配器；如获授权再接入商家、菜单、报价、下单与支付回调；不伪造支付"],
            ["3", "方言、噪声、省略表达下意图理解不足", "识别错误、澄清轮数增加",
             "补充真实语料；置信度阈值 + 一次一问；LLM 仅做低置信度改写；按意图/槽位/任务完成率评测；保留文字与触控备选"],
            ["4", "用户研究样本招募与伦理审批", "评估数据不足，结论外推风险",
             "计划8—12人形成性 + 15—20人对照；联系社区/学院渠道；知情同意、去标识化；如实报告样本量与局限"],
            ["5", "本机缺少 Android SDK/JDK，APK 未构建", "真机兼容性与安装体验未验证",
             "安装 JDK 17 + Android Studio/SDK 35；借用2—3台安卓机；用 EAS 云构建兜底；建立 Android 10—15 测试矩阵"],
            ["6", "单用户、无鉴权、无 HTTPS", "不能直接公网部署",
             "当前仅本地演示；后续加 Token 鉴权、HTTPS、限流、密钥管理、审计与数据删除；完成前不公网开放"],
            ["7", "剩余约4个月，时间与人力紧张", "用户研究与结题材料可能延期",
             "冻结范围；周计划、两周评审；真机/语料/文档并行；预留2周缓冲；优先保证核心指标与可演示系统"],
            ["8", "LLM 成本、延迟与幻觉", "费用不可控或输出错误",
             "LLM 可选；JSON 结构化输出；规则二次校验；缓存与月度限额；异常回退规则引擎；模型无执行权限"],
        ],
    }),
    ("p", "其中，范围与结题口径、用户研究、真机与平台授权是影响结题的三项关键风险。项目组的处理原则是：不把沙箱说成真实、不把工程测试说成用户研究、不把未授权能力写成已完成；在中期检查中主动说明边界，按调整后范围申请结题。"),
    ("p", "（一）范围收缩与结题口径。原申请包含健康监测、智能家居、情感陪伴、跨应用操作等多项内容，一年期与2000元经费无法全部完成。项目组已主动收敛到“语音—意图—受控执行”核心闭环，并将在中期检查中提交范围变更说明；结题材料按调整后范围组织，同时把未完成部分列为后续拓展，避免“写在报告里等于做完”。"),
    ("p", "（二）真实外卖与支付授权。当前为沙箱订单，不能宣称真实下单。后续如获得平台授权，按适配器接入商家、菜单、报价、下单与支付回调；在未获得授权前，继续用沙箱完成交互与风控研究。"),
    ("p", "（三）用户研究与真机验证。这是当前最大的进度缺口。后续优先借用设备、联系社区/学院渠道招募，先做小样本形成性测试，再做对照；如果样本不足，如实报告样本量与局限，不将小样本结论外推。"),
    ("p", "（四）评测与隐私。正式测试前锁定指标，报告样本量、失败案例与局限；不保存原始录音，最小化收集个人信息，并提供数据删除机制；论文/竞赛材料只使用去标识化数据。"),

    ("pagebreak", None),
    ("h1", "六、中期自评"),
    ("p", "中期目标基本达到：完成了可运行系统、核心任务闭环、自动化测试与技术文档，具备演示和继续研究的基础。主要不足：用户研究与正式评估尚未完成；Android APK 尚未构建；软件著作权、论文/竞赛等成果尚未形成；真实外卖、天气、地图仍为沙箱或模拟数据。"),
    ("p", "后续将按第三部分计划推进，确保2027年3月前完成结题材料；如遇平台授权或样本招募困难，按“可验证的缩小范围”处理，并在报告中明确说明。恳请各位老师批评指正。"),
    ("p", "项目组：赵紫涵、丁婉淇、孙若晴"),
    ("p", "指导教师：朱静雯"),
    ("p", "2026年11月"),

    ("h1", "附录  主要成果与材料"),
    ("bullet", "源代码：server（FastAPI 服务端）、web（PWA）、mobile（Expo 原生端）。"),
    ("bullet", "测试记录：56 项 pytest、20 项接口验收，覆盖意图、槽位、多轮、外卖、通讯、安全。"),
    ("bullet", "技术文档：README、架构设计、安装运行指南、API 文档、演示脚本、依赖清单、答辩要点。"),
    ("bullet", "演示材料：桌面与手机截图 5 张；2 分钟/10 分钟演示脚本。"),
    ("bullet", "软件著作权：源代码、说明书、演示视频材料准备中，尚未授权。"),
    ("bullet", "论文/竞赛：计划中，尚未发表或获奖。"),
]


def build_docx():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(2.54)
    section.right_margin = Cm(2.54)
    section.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(10.8)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(6)

    # 页眉页脚（封面不显示）
    header = section.header
    hp = header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hr = hp.add_run("南开大学大学生创新训练项目中期报告书")
    set_run_font(hr, 8.5, False, "宋体", "Arial", GRAY)
    add_bottom_border(hp, "C9D5CF", "4")

    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run("第 ")
    set_run_font(r, 8.5, False, "宋体", "Arial", GRAY)
    add_field(fp, "PAGE", "1")
    r = fp.add_run(" 页 / 共 ")
    set_run_font(r, 8.5, False, "宋体", "Arial", GRAY)
    add_field(fp, "NUMPAGES", "1")
    r = fp.add_run(" 页")
    set_run_font(r, 8.5, False, "宋体", "Arial", GRAY)

    # 封面
    for _ in range(2):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("南开大学大学生创新训练项目")
    set_run_font(r, 14, True, "黑体", "Arial", TEAL)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    r = p.add_run("中 期 报 告 书")
    set_run_font(r, 28, True, "黑体", "Arial", TEAL)
    add_bottom_border(p, "0F4C45", "12")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8)
    r = p.add_run("（2026年11月）")
    set_run_font(r, 11, False, "宋体", "Arial", GRAY)

    for _ in range(3):
        doc.add_paragraph()

    table = doc.add_table(rows=0, cols=2)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)
    for label, value in META:
        row = table.add_row()
        row.cells[0].width = Cm(4.2)
        row.cells[1].width = Cm(11.4)
        c0, c1 = row.cells
        c0.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        shade_cell(c0, LABEL_FILL)
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(4)
        p0.paragraph_format.space_after = Pt(4)
        r0 = p0.add_run(label)
        set_run_font(r0, 10.5, True, "黑体", "Arial", TEAL)
        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(4)
        p1.paragraph_format.space_after = Pt(4)
        r1 = p1.add_run(value)
        set_run_font(r1, 10.5, False, "宋体", "Times New Roman", DARK)

    for _ in range(3):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("本报告数据来自项目代码、自动化测试与阶段性文档；用户研究与经费数据以实际开展情况和财务票据为准。")
    set_run_font(r, 8.5, False, "宋体", "Arial", GRAY)

    doc.add_page_break()

    for kind, payload in CONTENT:
        if kind == "h1":
            add_h1(doc, payload)
        elif kind == "h2":
            add_h2(doc, payload)
        elif kind == "p":
            add_p(doc, payload)
        elif kind == "bullet":
            add_bullet(doc, payload)
        elif kind == "table":
            add_table(doc, payload.get("caption"), payload["headers"], payload["rows"],
                      payload["widths"], payload.get("note"))
        elif kind == "pagebreak":
            doc.add_page_break()

    doc.core_properties.title = "悦龄助手中期报告书"
    doc.core_properties.author = "赵紫涵、丁婉淇、孙若晴"
    doc.core_properties.subject = "大学生创新训练项目中期报告"
    doc.save(OUT_DOCX)
    print("saved", OUT_DOCX)


def build_md():
    lines = ["# 中期报告书", "", "**项目名称：**面向老年人居家照料的语音驱动智能服务助手系统", "",
             "**系统名称：**悦龄·适老智能生活助手", ""]
    for label, value in META:
        if label in ("项目名称", "系统名称"):
            continue
        lines.append(f"- **{label}：**{value}")
    lines += ["", "---", ""]
    for kind, payload in CONTENT:
        if kind == "h1":
            lines += [f"## {payload}", ""]
        elif kind == "h2":
            lines += [f"### {payload}", ""]
        elif kind == "p":
            lines += [payload, ""]
        elif kind == "bullet":
            lines += [f"- {payload}", ""]
        elif kind == "table":
            if payload.get("caption"):
                lines += [f"**{payload['caption']}**", ""]
            headers = payload["headers"]
            lines.append("| " + " | ".join(headers) + " |")
            lines.append("|" + "|".join([" --- " for _ in headers]) + "|")
            for row in payload["rows"]:
                cells = [str(c).replace("\n", " / ").replace("|", "\\|") for c in row]
                lines.append("| " + " | ".join(cells) + " |")
            lines.append("")
            if payload.get("note"):
                lines += [f"> {payload['note']}", ""]
        elif kind == "pagebreak":
            lines += ["---", ""]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print("saved", OUT_MD)


if __name__ == "__main__":
    build_docx()
    build_md()
