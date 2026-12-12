from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '创新创业计划书-LensFlow.pptx'
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BG = RGBColor(246, 243, 237)
INK = RGBColor(35, 39, 43)
ACC = RGBColor(141, 91, 65)
MUTED = RGBColor(90, 96, 99)

def box(slide, text, x, y, w, h, size=22, bold=False, color=INK):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    for i, line in enumerate(text.split('\n')):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.font.name = 'Microsoft YaHei'
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.color.rgb = color
        p.space_after = Pt(12)
    return shape

def slide(title, lines, note=None):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid(); s.background.fill.fore_color.rgb = BG
    box(s, title, .7, .45, 11.9, .65, 30, True)
    box(s, '\n'.join(lines), .8, 1.55, 11.65, 4.9, 20)
    if note:
        box(s, note, .8, 6.6, 11.6, .42, 11, False, MUTED)
    return s

s = prs.slides.add_slide(prs.slide_layouts[6]); s.background.fill.solid(); s.background.fill.fore_color.rgb = BG
box(s, 'LensFlow｜时隙', .8, 1.35, 11.7, .9, 44, True)
box(s, '大学生创新创业计划书', .82, 2.5, 11.4, .8, 31, True, ACC)
box(s, '摄影预约、智能初筛与安全交付协作平台', .84, 3.55, 11.0, .65, 22)
box(s, '申报草案｜2026年10月26日\n申请团队、学校及联系人：[待填写]', .84, 5.65, 11.2, .9, 15, False, MUTED)

slide('目录', ['01 项目概要     02 项目背景     03 行业与市场', '04 产品与技术   05 商业模式     06 团队与组织', '07 财务分析     08 发展规划     09 风险分析', '10 其他         附件与佐证材料'])
slide('01 项目概要', ['面向独立摄影师和小型工作室，串起预约、订单、选片、修图反馈与交付。', 'Web 工作台配合微信小程序及 HarmonyOS 客户端。', '当前处于研发和验证阶段；尚无可核验的客户规模、收入或市场份额。'], '资料来源：三个本地仓库的产品说明和阶段报告。')
slide('02 项目背景', ['摄影服务常跨聊天工具、日历、网盘与修图软件，信息和文件容易分散。', '项目以订单状态、客户选片和安全交付减少沟通与权限管理负担。', '大学生创业支持政策提供环境依据；项目补贴和资格须单独申请核实。'], '痛点仍需通过摄影师与客户访谈验证。')
slide('03 行业与市场', ['2024年规模以上文化及相关产业企业营收 141510 亿元，同比增长 6.0%。', '目标付费客户：独立摄影师、小型工作室；终端用户：摄影客户。', '替代方案：聊天工具＋网盘、通用预约工具、摄影行业 SaaS。', '摄影工作流软件的市场规模、付费意愿和占有率：待专项调研。'], '统计数据来自国家统计局；文化产业总量不能直接视为本项目市场规模。')
slide('04 产品与技术', ['业务闭环：预约 → 确认 → 订单 → 上传 → 初筛 → 人工复核 → 选片 → 交付。', 'FastAPI/React 主平台；微信原生客户端；ArkTS/ArkUI 鸿蒙客户端。', '关键设计：服务端状态、选片版本冲突处理、私有媒体短时授权。', '图像分析仅给出风险提示，原片保留，摄影师作最终判断。'])
slide('04 当前开发阶段', ['微信 M6：内部开发候选，780 项自动测试通过；正式发布仍受阻。', 'HarmonyOS H5：282 项合并回归通过，有未签名 HAP 与模拟器证据。', '正式 HTTPS、真机、云短信及部分系统权限流程仍待验收。'], '测试数量反映工程检查，不代表销量或真实用户量。')
slide('05 商业模式', ['拟面向摄影师/工作室提供 SaaS 服务。', '收费假设：工作室订阅、订单或存储用量、团队协作功能。', '试点渠道：摄影师社群、院校摄影团队、地方工作室和转介绍。', '定价须以用户访谈、付费转化、存储/流量/短信成本验证。'], '目前无已验证收费合同和营业收入。')
slide('06 团队与组织', ['创始人、学校、专业、年级及职责：[待填写]', '核心团队、指导教师和顾问：[待填写]', '申请主体、员工结构、决策机制与股权结构：[待核实]', '建议覆盖产品研究、后端安全、多端客户端、测试运维和试点运营。'])
slide('07 财务分析', ['现有可核验成果主要为代码、契约、测试、构建与模拟器验证。', '历史收入、成本、利润、客户数、获奖和资质材料：[待补充凭证]', '预测框架：收入＝付费工作室×月费＋按量收入；成本含云存储、流量、短信、研发和运营。'], '不将研发测试结果写成商业经营成果。')
slide('08 发展规划', ['0—3个月：完成访谈、成本基线和真实环境接入检查。', '3—6个月：有限试点，验证真实订单闭环、效率改善与付费意愿。', '6—12个月：达到稳定性与合规门槛后评估标准化套餐。', '融资金额、用途及财务预测：[由团队基于实际数据填写]'])
slide('09 风险分析', ['需求风险：小规模试点和指标复盘。', '隐私风险：最小权限、短时授权、日志脱敏与数据生命周期。', '初筛误判：风险提示＋人工复核，不自动删片。', '上线风险：完成 HTTPS、真机、隐私和平台审核门禁。', '成本与状态风险：额度告警、单位成本测算、冲突提示和失败对账。'])
slide('10 其他与附件', ['知识产权、商标、素材授权、用户协议：[待核实]', '营业执照：如已注册请附扫描件；未注册则注明。', '佐证材料：仓库阶段报告、测试/构建日志、授权截图、访谈及试点协议。', '提交前补齐团队、财务、市场调研和真实环境验收证据。'])
slide('资料来源', ['LensFlow：README、项目构建计划书、架构与接口文档。', 'LensFlow-Wechat：README、里程碑、M6 最终报告。', 'LensFlow-HarmonyOS：README、H5 测试和交付报告。', '国家统计局 2024 年文化产业数据；国务院及人社部创业支持文件。'], '完整链接与说明见同名 Markdown 正文。')
prs.save(OUT)
print(OUT)
