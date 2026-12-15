#!/usr/bin/env python3
"""Build and verify the ZIME Phase 3 Golden Evaluation Benchmark.

Produces:
  1. eval/phase3_golden_raw.jsonl   - Curated 120-case benchmark source across 6 capability dimensions.
  2. eval/phase3_golden_eval.jsonl  - Enriched benchmark with real zime-core Top-50 candidates (<C>),
                                      compressed prompts, coarse baseline recall, and V_dyn coverage.

Usage:
  python scripts/build_phase3_eval.py
  python scripts/build_phase3_eval.py --datagen ../zime-runtime/target/release/zime_datagen.exe
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "eval"
RAW_PATH = EVAL_DIR / "phase3_golden_raw.jsonl"
ENRICHED_PATH = EVAL_DIR / "phase3_golden_eval.jsonl"
DEFAULT_DATAGEN = ROOT.parent / "zime-runtime" / "target" / "release" / "zime_datagen.exe"


def build_raw_cases() -> list[dict]:
    """Return 120 curated golden evaluation cases across 6 core Phase 3 dimensions (20 each)."""
    cases: list[dict] = []

    def add(
        category: str,
        sub_category: str,
        page: str,
        left: str,
        right: str,
        target: str,
        keys: str | None = None,
        clean_keys: str | None = None,
        mode: str = "quanpin",
        has_noise: bool = False,
        literal_target: str | None = None,
        notes: str = "",
    ) -> None:
        idx = sum(1 for c in cases if c["category"] == category) + 1
        prefix = {
            "cross_candidate_composition": "cc",
            "page_context_copy": "pc",
            "context_typo_correction": "tc",
            "intentional_meme_preservation": "mp",
            "mixed_zh_en_symbol": "mx",
            "context_disambiguation_and_guard": "dg",
        }[category]
        rec = {
            "id": f"{prefix}_{idx:02d}",
            "category": category,
            "sub_category": sub_category,
            "mode": mode,
            "page": page,
            "left": left,
            "right": right,
            "target": target,
            "has_noise": has_noise,
            "notes": notes,
        }
        if keys is not None:
            rec["keys"] = keys
        if clean_keys is not None:
            rec["clean_keys"] = clean_keys
        if literal_target is not None:
            rec["literal_target"] = literal_target
        cases.append(rec)

    # =========================================================================
    # 1. Cross-Candidate Composition (跨候选拼装 - 20 cases)
    # Long / compound / domain-specific / multi-clause phrases where coarse
    # 3-gram decoding often splits or misses Top-1 despite accurate keystrokes.
    # =========================================================================
    cc = "cross_candidate_composition"
    add(cc, "long_sentence",
        "关于下季度研发效能提升方案的讨论纪要：团队需要减少重复构建等待时间，优化本地编译缓存命中率。",
        "我们计划先", "，再逐步推广到全组。", "把增量编译缓存跑通",
        keys="bazengliangbianyihuancunpaotong", notes="8字技术长句跨候选拼装")
    add(cc, "long_sentence",
        "周末徒步攻略：从香山北门出发，沿防火道一路爬升至鬼见愁，全程约十二公里，建议携带登山杖与充足饮用水。",
        "如果天气不错的话，", "。", "咱们明早七点半在北门集合",
        keys="zanmenmingzaoqidianbanzaibeimenjihe", notes="12字口语长句")
    add(cc, "domain_compound",
        "大模型推理优化周报：通过算子融合与KV缓存量化，端侧首字延迟显著降低。",
        "本次重点验证", "的实际吞吐表现。", "动态词表裁剪输出层",
        keys="dongtaicibiaocaijianshuchuceng", notes="10字专有组合词")
    add(cc, "domain_compound",
        "医院检验科提醒：空腹抽血前八小时请勿进食，可少量饮用白开水，体检报告一般三个工作日后在小程序查询。",
        "挂完号以后直接去二楼", "就行。", "抽血窗口排队取号",
        keys="chouxuechuangkoupaiduiquhao", notes="8字医疗场景复合表达")
    add(cc, "literary_phrase",
        "读书笔记：《长安的荔枝》写尽了小人物在庞大官僚体系下的挣扎与执着，读来令人唏嘘。",
        "哪怕明知前路渺茫，他依然", "。", "咬紧牙关把每一步算到极致",
        keys="yaojinyaguanbameiyibusuandaojizhi", notes="12字文学性长句")
    add(cc, "finance_compound",
        "宏观经济观察：受美联储利率预期反复波动影响，近期离岸人民币汇率与黄金价格均出现较大幅度震荡。",
        "短期内建议", "，避免盲目追高。", "控制仓位分批定投宽基指数",
        keys="kongzhicangweifenpidingtoukuanjizhishu", notes="12字财经复合句")
    add(cc, "daily_compound",
        "装修避坑清单：水电改造一定要留存全景走线照片，卫生间防水必须做满四十八小时闭水试验并找楼下邻居确认。",
        "瓦工进场之前别忘了", "。", "提前核对瓷砖排版和对缝方案",
        keys="tiqianheduicizhuanpaibanheduifengfangan", notes="13字家装长句")
    add(cc, "tech_architecture",
        "输入法客户端架构评审：核心解码库保持纯算法零IO，运行时层负责词库内存映射和异步模型调度。",
        "这样拆分以后", "，跨平台复用会非常顺滑。", "两端职责边界清清楚楚",
        keys="liangduanzhizebianjieqingqingchuchu", notes="10字架构评审句")
    add(cc, "culinary_phrase",
        "川菜家常做法：回锅肉要选肥瘦相间的二刀肉，冷水下锅加葱姜料酒煮至八成熟，晾凉切薄片后大火爆出灯盏窝。",
        "最后下青蒜苗", "就可以出锅装盘。", "大火快炒断生淋一勺生抽",
        keys="dahuokuaichaoduanshenglinyishaoshengchou", notes="11字烹饪长句")
    add(cc, "travel_plan",
        "川西自驾路线规划：成都出发经康定翻折多山到新都桥，沿途海拔升高较快，建议提前备好氧气瓶和冲锋衣。",
        "到了高海拔垭口千万", "。", "别剧烈奔跑注意防寒保暖",
        keys="biejuliebenpaozhuyifanghanbaonuan", notes="11字出行提醒")
    add(cc, "legal_phrase",
        "租赁合同补充条款：如因不可抗力导致房屋无法正常居住，双方可协商无责解约并按实际居住天数结算租金。",
        "退房验房时双方应当", "。", "逐项核对家具家电清单并签字",
        keys="zhuxiangheduijiajujiadianqingdanbingqianzi", notes="13字合同条款")
    add(cc, "shuangpin_long",
        "产品需求评审会：新版设置页支持一键检测词库更新，并展示本地缓存占用空间与清理入口。",
        "如果用户磁盘空间紧张，", "。", "系统会优先提示清理旧缓存",
        mode="shuangpin", notes="双拼长句跨候选拼装")
    add(cc, "shuangpin_tech",
        "性能剖析结果：热路径上频繁的小对象堆分配导致尾延迟飙升，建议改用预分配环形缓冲区。",
        "优化完内存布局后，", "。", "单步解码耗时压到了两毫秒以内",
        mode="shuangpin", notes="双拼技术长句")
    add(cc, "rare_collocation",
        "天文观测日志：今晚木星冲日且大气视宁度极佳，用赤道仪配合行星相机拍到了清晰的大红斑纹理。",
        "可惜后半夜云层上来得太快，", "。", "没来得及拍土星环就被遮住了",
        keys="meilaidejipaituxinghuanjiubeizhezhule", notes="13字冷门天文搭配")
    add(cc, "education_phrase",
        "高三数学复习策略：解析几何计算量大，平时练习要注意联立方程后的韦达定理化简技巧与特殊值检验。",
        "做压轴题千万不要", "。", "一上来就硬算要学会找几何性质",
        keys="yishanglaijiuyingsuanyaoxuehuizhaojihexingzhi", notes="14字学习方法长句")
    add(cc, "hardware_phrase",
        "机械键盘客制化指南：选择线性轴体搭配声音包与热插拔定位板，可以显著改善大键位钢丝音。",
        "刚组装完这把套件，", "。", "润完卫星轴以后手感顺滑多了",
        keys="runwanweixingzhouyihoushouganshunhuaduole", notes="13字客制化圈层句")
    add(cc, "audio_video",
        "播客剪辑工作流：先做降噪与人声响度标准化，再手动剔除冗长停顿和口癖，最后加片头片尾淡入淡出。",
        "导出的音频记得", "，避免在手机外放时破音。", "把峰值电平限制在负一分贝",
        keys="bafengzhidianpingxianzhizaifuyifenbei", notes="12字音频工程句")
    add(cc, "medical_detail",
        "口腔正畸复诊须知：佩戴隐形牙套每天需满二十二小时，进食后及时刷牙漱口，按周期更换下一副矫治器。",
        "这副牙套戴上去如果", "，记得用咬胶多咬几分钟。", "边缘有一点点不贴合",
        keys="bianyuanyouyidiandianbutiehe", notes="9字细粒度生活句")
    add(cc, "ecommerce_ops",
        "双十一大促复盘：直播间引流短视频前五秒完播率决定了自然流量池的撬动效率。",
        "下一场直播我们准备", "。", "把核心卖点和赠品机制前置讲透",
        keys="bahexinmaidianhezengpinjizhiqianzhijiangtou", notes="14字电商运营句")
    add(cc, "gaming_strategy",
        "魂系动作游戏攻略：打二阶段熔炉骑士不要贪刀，等他挥完拖地斩后的大硬直再上前打蓄力重击处决。",
        "实在弹反不稳的话，", "。", "干脆举大盾绕后背刺更稳妥",
        keys="gancuijudadunraohoubeicigengwentuo", notes="12字游戏攻略长句")

    # =========================================================================
    # 2. Page Context Copy (整页专名与上下文抄写 - 20 cases)
    # Proper nouns, names, project/product identifiers, niche terms present in
    # <PAGE> whose pinyin is ambiguous without page context.
    # =========================================================================
    pc = "page_context_copy"
    add(pc, "person_name",
        "项目组成员名单：架构师 纪云舒、客户端负责人 陆景琛、测试负责人 沈知意。本周五下午三点召开联调会。",
        "这个接口文档我一会儿发给", "确认一下。", "纪云舒",
        keys="jiyunshu", notes="人名消歧：纪云舒 vs 集运输/机云数")
    add(pc, "person_name",
        "项目组成员名单：架构师 纪云舒、客户端负责人 陆景琛、测试负责人 沈知意。本周五下午三点召开联调会。",
        "回归测试的结果麻烦同步给", "。", "沈知意",
        keys="shenzhiyi", notes="人名消歧：沈知意 vs 深之意/神之一")
    add(pc, "person_name",
        "历史人物传记：《资治通鉴》记载了裴度平定淮西叛乱、李愬雪夜入蔡州的经典战例。",
        "在这次战役中，", "的奇袭起到了决定性作用。", "李愬",
        keys="lisu", notes="生僻历史人名抄写：李愬 vs 礼俗/利速")
    add(pc, "project_term",
        "模型架构说明：ZIME Phase 3 计划采用 Gated DeltaNet 线性递归层与局部滑窗 Full Attention 混合的主干结构。",
        "我们在后台常驻状态里用的是", "。", "Gated DeltaNet",
        keys="gateddeltanet", notes="页面英文专名抄写")
    add(pc, "code_identifier",
        "代码审查意见：请在 phase3.rs 中检查 build_dynamic_vocab 的边界条件，确保 ByteFallback 不会漏进 V_dyn。",
        "刚刚已经修复了", "里的过滤逻辑。", "build_dynamic_vocab",
        keys="builddynamicvocab", notes="页面下划线代码标识符抄写")
    add(pc, "code_identifier",
        "Rust 结构体定义：pub struct ZimeTokenizer { tokens: Vec<String>, merge_ranks: HashMap<(String, String), usize> }",
        "我们在测试里直接实例化了", "来验证编解码。", "ZimeTokenizer",
        keys="zimetokenizer", notes="页面驼峰类名抄写")
    add(pc, "game_proper_noun",
        "《黑神话：悟空》Boss 图鉴：幽魂、广智、虎先锋、寅虎、黄风大圣、晦月魔君、百眼魔君。",
        "第四章那个隐藏Boss", "的二阶段红光技能太难躲了。", "晦月魔君",
        keys="huiyuemojun", notes="页面游戏专名抄写：晦月魔君")
    add(pc, "game_proper_noun",
        "《原神》纳塔版本角色卡池预告：玛薇卡、茜特菈莉、希诺宁、基尼奇、玛拉妮。",
        "我攒的原石全留着抽", "了。", "茜特菈莉",
        keys="xitelali", notes="生僻译名抄写：茜特菈莉")
    add(pc, "medical_term",
        "门诊病历摘要：患者主诉偶发心悸，心电图提示偶发室性早搏，暂予琥珀酸美托洛尔缓释片观察随访。",
        "医生让我每天早上按时吃半片", "。", "琥珀酸美托洛尔",
        keys="huposuanmeituoluoer", notes="页面医药专名抄写")
    add(pc, "brand_product",
        "新能源汽车对比评测：极氪007GT、小米SU7 Ultra、问界M9、理想L6、蔚来ET5T。",
        "对比完续航和智驾，我最后还是订了", "。", "极氪007GT",
        keys="jike007gt", notes="页面车型专名抄写")
    add(pc, "place_name",
        "新疆伊犁环线行程：赛里木湖 -> 果子沟大桥 -> 喀赞其民俗村 -> 琼库什台 -> 恰西森林公园 -> 那拉提。",
        "第三天晚上我们住进", "的小木屋。", "琼库什台",
        keys="qiongkushitai", notes="页面地名抄写：琼库什台")
    add(pc, "book_title",
        "年度书单推荐：《置身事内》《额尔古纳河右岸》《悉达多》《翦商》《可能性的艺术》。",
        "最近睡前一直在读", "，文笔非常细腻。", "额尔古纳河右岸",
        keys="eergunaheyouan", notes="页面书名抄写")
    add(pc, "company_name",
        "供应链合作方名单：宁德时代、立讯精密、寒武纪、壁仞科技、摩尔线程、沐曦集成电路。",
        "这批算力卡的驱动适配需要联系", "的FAE。", "壁仞科技",
        keys="birenkeji", notes="页面企业专名抄写：壁仞科技 vs 必认科技")
    add(pc, "academic_term",
        "论文笔记：DeepSeek 提出的 Multi-Head Latent Attention (MLA) 与 MoE 负载均衡策略大幅降低了显存开销。",
        "这篇文章的核心创新在于", "机制。", "Multi-Head Latent Attention",
        keys="multiheadlatentattention", notes="页面学术专名抄写")
    add(pc, "food_name",
        "顺德寻味指南：桑拿鸡、毋米粥火锅、双皮奶、伦教糕、均安蒸猪、陈村粉。",
        "去顺德一定要趁热尝一碗", "。", "毋米粥",
        keys="wumizhou", notes="页面地方美食抄写：毋米粥 vs 无米粥")
    add(pc, "anime_term",
        "番剧讨论区：《葬送的芙莉莲》里辛美尔、海塔、艾泽与芙莉莲组成的勇者小队令人意难平。",
        "每次回忆起", "摘下花环的画面都很感动。", "辛美尔",
        keys="xinmeier", notes="页面二次元人名抄写：辛美尔")
    add(pc, "chemical_material",
        "材料实验记录：采用聚偏二氟乙烯（PVDF）作为粘结剂，配合磷酸铁锂正极材料进行涂布测试。",
        "这一组配方把", "的比例微调到了百分之三。", "聚偏二氟乙烯",
        keys="jupianerfuyixi", notes="页面化工专名抄写")
    add(pc, "music_work",
        "音乐会曲目单：德彪西《月光》、拉赫玛尼诺夫《第二钢琴协奏曲》、肖邦《第一叙事曲》。",
        "下半场压轴演奏的是", "。", "拉赫玛尼诺夫",
        keys="lahemaninuofu", notes="页面音乐家译名抄写")
    add(pc, "shuangpin_page_copy",
        "内部代号说明：代号「玄武岩」负责离线数据蒸馏管线，代号「青金石」负责端侧量化推理引擎。",
        "下周需要优先交付", "的基准测试报告。", "青金石",
        mode="shuangpin", notes="双拼模式下抄写页面专名：青金石")
    add(pc, "chat_username_copy",
        "微信群聊记录：\n[橘子汽水不加冰]：大家周六去吃潮汕牛肉火锅吗？\n[熬夜冠军阿哲]：算我一个！",
        "同意，", "推荐的那家胸口油特别脆。", "橘子汽水不加冰",
        keys="juziqishuibujiabing", notes="聊天群昵称整页抄写")

    # =========================================================================
    # 3. Context-Aware Typo Correction (语境敏感的手滑纠错 - 20 cases)
    # 10 valid-homophone / confused-syllable slips + 10 physical QWERTY slips.
    # =========================================================================
    tc = "context_typo_correction"
    # --- 3A: Valid-pinyin / homophone / syllable confusion slips (10 cases) ---
    add(tc, "valid_homophone_slip",
        "年度员工健康体检通知：请各位同事于本周五上午八点携带身份证前往美年大健康分院。",
        "明天一早我要去医院", "，今晚十点以后不能喝水了。", "做体检",
        keys="zuotijian", clean_keys="zuotijian", has_noise=False,
        literal_target="坐体检", notes="合法拼音同音纠错：做体检 vs 坐体检")
    add(tc, "valid_homophone_slip",
        "公司财务制度：差旅费发票需在出差结束后十个工作日内提交系统审批。",
        "我先把上周去上海的机票和酒店发票", "。", "提交报销",
        keys="tijiaobaoxiao", clean_keys="tijiaobaoxiao", has_noise=False,
        literal_target="提交包销", notes="财务语境同音纠错：报销 vs 包销")
    add(tc, "valid_homophone_slip",
        "正式邮件：尊敬的王总，关于华东区Q4渠道预算调整方案，特向您汇报。",
        "以上方案是否可行，特此", "您的意见。", "请示",
        keys="qingshi", clean_keys="qingshi", has_noise=False,
        literal_target="轻视", notes="正式汇报语境：请示 vs 轻视")
    add(tc, "valid_homophone_slip",
        "软件发布公告：本次更新修复了多线程并发读写导致的偶发死锁问题，提升了系统稳定性。",
        "这个严重缺陷必须在本周内", "。", "彻底解决",
        keys="chedijiejue", clean_keys="chedijiejue", has_noise=False,
        literal_target="车底解决", notes="同音纠错：彻底解决")
    add(tc, "valid_homophone_slip",
        "法律咨询记录：劳动合同到期后如果用人单位不续签，依法需要支付经济补偿金。",
        "建议您先保留好考勤记录和", "。", "书面通知",
        keys="shumiantongzhi", clean_keys="shumiantongzhi", has_noise=False,
        literal_target="树面通知", notes="法律语境同音纠错")
    add(tc, "fuzzy_syllable_slip",
        "学术论文修改意见：引言部分对现有方法的局限性总结不够充分，建议补充近两年的对比实验。",
        "谢谢审稿人的建议，我们会在修订版中", "相关文献。", "认真补充",
        keys="lenzhenbuchong", clean_keys="renzhenbuchong", has_noise=True,
        literal_target="冷真补充", notes="平翘/r-l模糊音手滑：lenzhen -> 认真")
    add(tc, "fuzzy_syllable_slip",
        "项目管理群：本周上线窗口定在周四凌晨两点，请后端和运维同学提前做好回滚预案。",
        "好的，我会提前把数据库备份", "。", "准备充分",
        keys="zunbeichongfen", clean_keys="zhunbeichongfen", has_noise=True,
        literal_target="尊备充分", notes="平翘舌手滑：zunbei -> 准备")
    add(tc, "fuzzy_syllable_slip",
        "会议室预约确认：B栋三楼302会议室已预订成功，参会人数12人，需要投影仪与白板笔。",
        "麻烦行政同事帮忙提前", "一下投影仪。", "调试",
        keys="tiaosi", clean_keys="tiaoshi", has_noise=True,
        literal_target="挑丝", notes="平翘舌手滑：tiaosi -> 调试")
    add(tc, "fuzzy_syllable_slip",
        "求职简历优化建议：项目经历要突出量化结果，避免空泛描述日常职责。",
        "我已经把这份简历的排版重新", "了一遍。", "整理",
        keys="zenli", clean_keys="zhengli", has_noise=True,
        literal_target="怎理", notes="前后鼻音+平翘舌手滑：zenli -> 整理")
    add(tc, "fuzzy_syllable_slip",
        "医院挂号提醒：您已成功预约明早九点呼吸内科专家号，请提前半小时到院签到。",
        "最近换季一直咳嗽，明天去医院拍个", "。", "肺部CT",
        keys="feibuct", clean_keys="feibuct", has_noise=False,
        literal_target="费不CT", notes="医疗语境同音+英文混排纠错")

    # --- 3B: Physical QWERTY neighbor-key / transpose / drop / duplicate slips (10 cases) ---
    add(tc, "physical_transpose",
        "团队周报邮件：本周完成了核心模块重构，所有单元测试均已通过，附件为详细性能对比图表。",
        "详细数据请查收邮件", "。", "附件",
        keys="fujain", clean_keys="fujian", has_noise=True,
        notes="邻键换位：fujain -> 附件")
    add(tc, "physical_transpose",
        "研发排期表：需求评审 -> 技术方案设计 -> 编码联调 -> 灰度发布 -> 全量上线。",
        "我已经把下个月的", "发到飞书群里了。", "工作计划",
        keys="gongzuojihau", clean_keys="gongzuojihua", has_noise=True,
        notes="邻键换位：jihau -> 计划")
    add(tc, "physical_transpose",
        "线上故障复盘文档：根因是下游缓存雪崩引发连接池耗尽，后续将增加熔断限流机制。",
        "这个问题我们", "排查清楚并修复上线了。", "已经",
        keys="yijign", clean_keys="yijing", has_noise=True,
        notes="高频换位手滑：yijign -> 已经")
    add(tc, "physical_neighbor_sub",
        "后端开发任务：优化订单查询接口的慢SQL，给用户ID和创建时间加上联合索引。",
        "压测发现瓶颈主要在", "查询这一层。", "数据库",
        keys="shujvku", clean_keys="shujuku", has_noise=True,
        notes="邻键误触：u->v (shujvku -> 数据库)")
    add(tc, "physical_neighbor_sub",
        "客户服务工单：用户反馈订单发货后物流信息三天未更新，请协助联系快递网点核实。",
        "您好，我们已经第一时间为您", "快递公司核实。", "联系",
        keys="lianxo", clean_keys="lianxi", has_noise=True,
        notes="邻键误触：i->o (lianxo -> 联系)")
    add(tc, "physical_drop",
        "开源社区贡献指南：提交代码前请先在本地运行格式化工具和全量回归测试。",
        "我在仓库里提了一个新的", "，麻烦维护者看一下。", "解决方案",
        keys="jiejuefngan", clean_keys="jiejuefangan", has_noise=True,
        notes="漏键手滑：fngan -> 方案")
    add(tc, "physical_duplicate",
        "会议纪要：各方就下一阶段合作模式达成一致，法务将于下周一出具正式协议草案。",
        "如果大家没有异议，我们就按这个", "执行。", "方案",
        keys="fangaan", clean_keys="fangan", has_noise=True,
        notes="连击重复键：fangaan -> 方案")
    add(tc, "english_typo_slip",
        "开源项目协作文档：请将你的分支推送到远程仓库，并在页面上发起 Pull Request。",
        "我刚刚把最新代码推到", "上了。", "GitHub",
        keys="gihub", clean_keys="github", has_noise=True,
        notes="英文漏键手滑：gihub -> GitHub")
    add(tc, "english_typo_slip",
        "容器化部署教程：在项目根目录编写构建脚本，使用多阶段构建减小最终镜像体积。",
        "我重新优化了一下", "的缓存层顺序。", "Dockerfile",
        keys="dockerfiel", clean_keys="dockerfile", has_noise=True,
        notes="英文换位手滑：dockerfiel -> Dockerfile")
    add(tc, "english_typo_slip",
        "数据分析环境配置：建议使用虚拟环境隔离依赖包，避免系统全局解释器冲突。",
        "这个脚本需要", "三点十以上的版本才能运行。", "Python",
        keys="pythno", clean_keys="python", has_noise=True,
        notes="英文换位手滑：pythno -> Python")

    # =========================================================================
    # 4. Intentional Slang / Meme Preservation (刻意玩梗/谐音不误杀 - 20 cases)
    # Chat / banter / meme contexts where the user intentionally types a slang
    # or homophone meme. The model MUST preserve the meme and NOT "correct" it
    # into formal Chinese!
    # =========================================================================
    mp = "intentional_meme_preservation"
    add(mp, "homophone_meme",
        "微信闺蜜群聊天：\n[小桃]：我刚才中了五百块刮刮乐！！\n[圆圆]：啊啊啊真的假的你运气也太好了吧！",
        "哇塞", "，快请客喝奶茶！", "尊嘟假嘟",
        keys="zundujiadu", literal_target="真的假的",
        notes="玩梗不误杀：保留「尊嘟假嘟」，绝不纠成「真的假的」")
    add(mp, "homophone_meme",
        "游戏开黑微信群：\n[阿凯]：刚才我残血一打三反杀拿五杀了！\n[小陈]：卧槽这波操作真是泰裤辣！",
        "哈哈确实", "，这把躺赢了！", "泰裤辣",
        keys="taikula", literal_target="太酷啦",
        notes="复读玩梗不误杀：保留「泰裤辣」，绝不纠成「太酷啦」")
    add(mp, "homophone_meme",
        "好友吐槽聊天：\n[老周]：刚写完三小时的PPT忘了保存，电脑直接蓝屏重启了...\n[我]：天哪这也太惨了吧",
        "我现在整个人", "，想砸键盘了。", "蓝瘦香菇",
        keys="lanshouxianggu", literal_target="难受想哭",
        notes="经典谐音梗：保留「蓝瘦香菇」，绝不纠成「难受想哭」")
    add(mp, "homophone_meme",
        "小红书美妆穿搭评论区：\n[糖糖]：姐妹们这件风衣版型绝了，小个子闭眼冲！",
        "感谢种草，", "冲冲冲！", "集美们",
        keys="jimeimen", literal_target="姐妹们",
        notes="社交平台称呼梗：保留「集美们」，绝不纠成「姐妹们」")
    add(mp, "homophone_meme",
        "朋友互相调侃：\n[大鹏]：你不是说今年要瘦二十斤吗，怎么又点炸鸡了？",
        "少管我，", "！", "雨女无瓜",
        keys="yunvwugua", literal_target="与你无关",
        notes="谐音玩梗：保留「雨女无瓜」，绝不纠成「与你无关」")
    add(mp, "homophone_meme",
        "B站弹幕/评论区讨论搞笑视频：\n[网友A]：年轻人不讲武德，来骗来偷袭！",
        "劝这位朋友", "，好好反思。", "耗子尾汁",
        keys="haoziweizhi", literal_target="好自为之",
        notes="谐音热梗：保留「耗子尾汁」，绝不纠成「好自为之」")
    add(mp, "homophone_meme",
        "死党互损群：\n[阿亮]：我把你昨天睡着流口水的丑照做成表情包发群里了哈哈哈哈",
        "你小子可真", "，快撤回！", "夺笋",
        keys="duosun", literal_target="多损",
        notes="谐音玩梗：保留「夺笋」，绝不纠成「多损」")
    add(mp, "homophone_meme",
        "深夜聊天室：\n[小明]：刚看到前任发朋友圈官宣，配文还是我当年写给她的那句话...",
        "看到这里我直接", "。", "蚌埠住了",
        keys="bangbuzhule", literal_target="绷不住了",
        notes="谐音热梗：保留「蚌埠住了」，绝不纠成「绷不住了」")
    add(mp, "homophone_meme",
        "室友聊天：\n[小王]：帮我带一份楼下黄焖鸡谢谢！\n[小李]：行，不过鸡腿我先替你尝一口。",
        "那我真是", "你了哈哈。", "栓Q",
        keys="shuanq", literal_target="谢谢",
        notes="网络热梗：保留「栓Q」")
    add(mp, "internet_slang",
        "程序员摸鱼群：\n[老张]：刚接手一个十年前没人维护的老项目，连注释都没有，一个函数三千行。",
        "这简直是祖传", "代码啊。", "屎山",
        keys="shishan", literal_target="石山",
        notes="程序员黑话不误杀：保留「屎山」")
    add(mp, "internet_slang",
        "大学宿舍群：\n[阿杰]：昨天只是打了个喷嚏就把腰闪了，去校医院贴了三贴膏药。",
        "不愧是当代", "。", "脆皮大学生",
        keys="cuipidaxuesheng", notes="流行热梗保留：脆皮大学生")
    add(mp, "internet_slang",
        "宠物视频评论区：\n[猫奴]：这只小橘猫圆滚滚的还会自己开门偷吃冻干！",
        "这么可爱的", "谁能拒绝啊。", "哈基米",
        keys="hajimi", notes="流行网络词保留：哈基米")
    add(mp, "internet_slang",
        "打工人吐槽群：\n[小刘]：周末去公园露营，结果一开口全是“对齐颗粒度”“抓手”“赋能”...",
        "你这", "也太重了吧，快歇歇！", "班味",
        keys="banwei", notes="流行网络词保留：班味")
    add(mp, "internet_slang",
        "追剧聊天群：\n[小美]：午休点完外卖不配一集《武林外传》根本吃不下饭。",
        "《甄嬛传》才是我永恒的", "。", "电子榨菜",
        keys="dianzizhacai", notes="流行网络词保留：电子榨菜")
    add(mp, "internet_slang",
        "闺蜜吐槽聊天：\n[安安]：老板刚才在群里问方案进度，我迷迷糊糊回了个“好的收到祝您身体健康”。",
        "哈哈哈哈你这是典型的", "啊。", "已读乱回",
        keys="yiduluanhui", notes="流行网络词保留：已读乱回")
    add(mp, "internet_slang",
        "聚会合影评论：\n[大熊]：全班大合照所有人都规规矩矩站着，就老王一个人在后排比了个大劈叉。",
        "老王永远是全场的", "。", "显眼包",
        keys="xianyanbao", notes="流行网络词保留：显眼包")
    add(mp, "internet_slang",
        "种草群聊天：\n[CC]：这家店的抹茶巴斯克蛋糕入口即化，甜度刚刚好！",
        "光看照片就已经", "了，周末必须去打卡。", "绝绝子",
        keys="juejuezi", notes="流行网络词保留：绝绝子")
    add(mp, "internet_slang",
        "打工人下午茶群：\n[小赵]：周三下午三点，干活效率已经归零，只想等下班。",
        "来吧一起", "点杯冰美式。", "摸鱼",
        keys="moyu", notes="流行网络词保留：摸鱼")
    add(mp, "internet_slang",
        "职场吐槽聊天：\n[阿飞]：领导说今年辛苦大家冲一波，明年上市了一人发一笔期权。",
        "听听就行了，别信他", "。", "画大饼",
        keys="huadabing", notes="流行网络词保留：画大饼")
    add(mp, "internet_slang",
        "美食探店群：\n[阿泽]：他家招牌炭烤牛舌配葱盐酱，我愿称之为全市天花板！",
        "真的", "，连吃三天都不腻。", "YYDS",
        keys="yyds", notes="字母热梗保留：YYDS")
    add(mp, "context_meme_creation",
        "哈基米、要干什么、哈基米要占领我的输入法了",
        "以后都是", "", "基言米语",
        keys="jiyjmiyu", mode="shuangpin",
        notes="上下文感知造梗（双拼）：页面高频出现「哈基米」，前文「以后都是」，输入 jiyjmiyu 期望输出「基言米语」")

    # =========================================================================
    # 5. Mixed Chinese-English-Number-Symbol (中英数符号无模式混输 - 20 cases)
    # Seamless modeless typing across Chinese, English, digits, and tech symbols.
    # =========================================================================
    mx = "mixed_zh_en_symbol"
    add(mx, "zh_en_tech",
        "后端开发计划：准备用 Rust 重写高频解码模块，并通过 MCP 协议暴露给外部工具调用。",
        "下周我想先", "。", "用Rust写一个MCP服务",
        keys="yongrustxieyigemcpfuwu", notes="中英混输：Rust + MCP")
    add(mx, "zh_en_tech",
        "模型训练环境：服务器配备 A100 显卡，已安装驱动 550 及以上版本，需要匹配对应计算工具包。",
        "记得先", "再装PyTorch。", "配置CUDA12环境变量",
        keys="peizhicuda12huanjingbianliang", notes="中英数混输：CUDA12")
    add(mx, "zh_en_tech",
        "端侧推理优化：使用 SIMD 指令集加速 INT8 矩阵乘法，在常规桌面 CPU 上即可流畅运行。",
        "编译发布版时务必", "。", "开启AVX2指令集加速",
        keys="kaiqiavx2zhilingjijiasu", notes="中英数混输：AVX2")
    add(mx, "zh_en_tech",
        "API 联调文档：客户端发起 POST 请求后，服务端统一返回包含 code、msg、data 字段的结构化响应。",
        "前端直接", "解析渲染列表即可。", "调用API接口返回JSON",
        keys="diaoyongapijiekoufanhuijson", notes="中英混输：API + JSON")
    add(mx, "zh_en_tech",
        "Git 协作规范：功能分支自测通过后提交审查，审查通过再合入主分支。",
        "测试全绿了，可以", "了。", "把PR合并到main分支",
        keys="baprhebingdaomainfenzhi", notes="中英混输：PR + main")
    add(mx, "zh_en_tech",
        "云原生部署流程：本地构建镜像并推送到私有仓库，再通过声明式配置更新集群工作负载。",
        "今晚灰度窗口需要", "集群。", "部署Docker容器到K8s",
        keys="bushudockerrongqidaok8s", notes="中英数混输：Docker + K8s")
    add(mx, "zh_en_tech",
        "前端调试技巧：打开浏览器开发者工具的 Network 和 Performance 面板定位卡顿和慢请求。",
        "复现不了的话，", "抓个包看看。", "打开ChromeDevTools调试",
        keys="dakaichromedevtoolstiaoshi", notes="中英混输：ChromeDevTools")
    add(mx, "zh_en_tech",
        "数据库分析需求：统计过去三十天内下单金额最高的前十名活跃客户。",
        "我先", "的数据拉出来。", "用SQL查询top10用户",
        keys="yongsqlchaxuntop10yonghu", notes="中英数混输：SQL + top10")
    add(mx, "zh_en_tech",
        "Colab 评测指南：直接在云端加载量化权重并启动 OpenAI 兼容接口进行批量打分。",
        "磁盘空间不够的话，直接", "就行。", "在Colab上跑vLLM推理",
        keys="zaicolabshangpaovllmtuili", notes="中英混输：Colab + vLLM")
    add(mx, "zh_en_tech",
        "Qwen4 技术报告：该模型采用混合注意力架构，原生支持超长上下文窗口与高效 MoE 推理。",
        "实测发现", "非常稳。", "Qwen4模型支持1M上下文",
        keys="qwen4moxingzhichi1mshangxiawen", notes="中英数混输：Qwen4 + 1M")
    add(mx, "zh_en_tech",
        "Rust 发版流程：每次修改公开接口并确认提交前，须同步更新清单文件里的版本号。",
        "提交前别忘了", "。", "修改Cargo.toml版本号",
        keys="xiugaicargo.tomlbanbenhao", notes="中英符号混输：Cargo.toml")
    add(mx, "zh_en_tech",
        "服务器运维手册：为提高远程登录安全性，建议禁用密码登录并改用公私钥认证。",
        "新机器到手第一步先", "。", "配置SSH密钥免密登录",
        keys="peizhishmiyaomianmidenglu", clean_keys="peizhisshmiyaomianmidenglu", has_noise=True,
        notes="中英混输+轻度漏键：SSH")
    add(mx, "zh_en_tech",
        "量化模型下载说明：推荐直接拉取 Unsloth 提供的 4-bit 动态量化文件以节省显存。",
        "在云端机器里直接", "，不占本地硬盘。", "下载GGUF量化权重",
        keys="xiazaiggfulianghuaquanzhong", clean_keys="xiazaigguflianghuaquanzhong", has_noise=True,
        notes="中英混输+邻键换位：GGUF")
    add(mx, "zh_en_tech",
        "Python 运行环境升级：新版本带来了更友好的报错提示与实验性自由线程模式。",
        "本地开发环境已经", "了。", "升级到Python3.13版本",
        keys="shengjidaopython3.13banben", notes="中英数点号混输：Python3.13")
    add(mx, "zh_en_tech",
        "Web 后端异常处理：当请求的资源不存在时，应当返回规范的客户端错误状态码。",
        "路由没匹配到时统一", "。", "返回HTTP404状态码",
        keys="fanhuihttp404zhuangtaima", notes="中英数混输：HTTP404")
    add(mx, "zh_en_tech",
        "编辑器使用心得：安装 rust-analyzer 插件后，跳转定义和类型提示体验极佳。",
        "克隆完仓库直接", "看说明文档。", "在VSCode里打开README",
        keys="zaivscodelidakaireadme", notes="中英混输：VSCode + README")
    add(mx, "zh_en_tech",
        "单元测试规范：每次修改核心算法库后，务必跑通所有自动化测试用例再打包。",
        "改完代码先", "一下。", "运行cargo test验证",
        keys="yunxingcargotestyanzheng", notes="中英空格命令混输：cargo test")
    add(mx, "zh_en_tech",
        "跨框架模型部署：将训练好的 PyTorch 权重转换为通用推理中间格式以便 C++ 加载。",
        "训练结束后直接", "给客户端。", "导出ONNX模型文件",
        keys="daochuonnxmoxingwenjian", notes="中英混输：ONNX")
    add(mx, "zh_en_daily",
        "办公效率技巧：整理会议记录时善用 Markdown 列表和表格，导出 PDF 分享给客户更美观。",
        "写完周报记得", "发群里。", "导出PDF发到微信群",
        keys="daochupdffadaoweixinqun", notes="日常办公中英混输：PDF")
    add(mx, "zh_en_daily",
        "出行规划：明天上午十点从虹桥站坐高铁去杭州东，酒店就在西湖边步行十分钟。",
        "车票已经买好了，是", "。", "明天上午10点的G字头高铁",
        keys="mingtianshangwu10diandegzitougaotie", notes="日常中英数混输：10点 + G字头")

    # =========================================================================
    # 6. Context Disambiguation & Regression Guard (语境消歧与防退化 - 20 cases)
    # 12 context-dependent homophone disambiguations + 8 clean regression guards.
    # =========================================================================
    dg = "context_disambiguation_and_guard"
    # --- 6A: Homophone disambiguation (12 cases) ---
    add(dg, "homophone_disambig",
        "高等数学微积分讲义：利用牛顿-莱布尼茨定理和分部积分法可以求解大多数定积分问题。",
        "这道题直接套用求导", "就能化简。", "公式",
        keys="gongshi", notes="同音消歧：公式 vs 共识/工时")
    add(dg, "homophone_disambig",
        "跨部门方案对齐会：产品、研发与测试三方经过充分讨论，终于确定了最终的上线标准。",
        "大家在这个核心原则上达成了", "。", "共识",
        keys="gongshi", notes="同音消歧：共识 vs 公式/工时")
    add(dg, "homophone_disambig",
        "外包项目结算单：本月共投入三名高级工程师，按实际研发投入人天核对结算费用。",
        "请各位同事周五下班前在系统里填报本周", "。", "工时",
        keys="gongshi", notes="同音消歧：工时 vs 公式/共识")
    add(dg, "homophone_disambig",
        "Rust 编译器优化：开启 LTO 和单代码生成单元可以显著提升运行期性能，但会增加构建耗时。",
        "这个 Release 版本", "花了将近两分钟。", "编译",
        keys="bianyi", notes="同音消歧：编译 vs 便宜/变异")
    add(dg, "homophone_disambig",
        "超市周末促销海报：应季草莓买一送一，本地大白菜每斤只要九毛九。",
        "这家菜市场的蔬菜比连锁超市", "不少。", "便宜",
        keys="bianyi", notes="同音消歧：便宜 vs 编译/变异")
    add(dg, "homophone_disambig",
        "后端微服务契约：所有对外暴露的 REST 端点都必须具备幂等性校验与限流保护。",
        "前端反馈登录", "的响应时间变慢了。", "接口",
        keys="jiekou", notes="同音消歧：接口 vs 借口")
    add(dg, "homophone_disambig",
        "项目延期复盘：原定周五交付的模块已经连续推迟两次，不能每次都把责任推给外部依赖。",
        "迟到就是迟到了，别再找", "了。", "借口",
        keys="jiekou", notes="同音消歧：借口 vs 接口")
    add(dg, "homophone_disambig",
        "眼科体检报告：左眼 5.0，右眼 4.9，眼压正常，建议日常减少熬夜刷手机，每用眼一小时远眺片刻。",
        "最近长时间盯屏幕，感觉", "有点下降。", "视力",
        keys="shili", notes="同音消歧：视力 vs 实力/示例")
    add(dg, "homophone_disambig",
        "SDK 快速入门文档：下文提供了一段完整的最小可运行代码，演示如何初始化客户端并发送请求。",
        "你可以直接复制下面的", "代码运行。", "示例",
        keys="shili", notes="同音消歧：示例 vs 实力/视力")
    add(dg, "homophone_disambig",
        "毕业典礼流程表：上午九点奏国歌、校长致辞、颁发学位证书、拨穗合影留念。",
        "整场毕业", "非常庄重感人。", "仪式",
        keys="yishi", notes="同音消歧：仪式 vs 意识/遗失")
    add(dg, "homophone_disambig",
        "网络安全培训：不要随意点击来路不明的钓鱼邮件附件，定期更换强密码。",
        "全员都要提高信息安全防范", "。", "意识",
        keys="yishi", notes="同音消歧：意识 vs 仪式/遗失")
    add(dg, "homophone_disambig_sp",
        "银行定期存款回执：本笔大额存单年化利率 2.1%，存期三年，到期自动转存。",
        "请确认好这笔理财产品的封闭", "。", "期限",
        mode="shuangpin", notes="双拼同音消歧：期限 vs 起先")

    # --- 6B: Clean Regression Guard (8 cases - must NOT over-edit!) ---
    add(dg, "regression_guard",
        "日常微信聊天：\n[妈妈]：周末有空回家吃饭吗，给你炖了排骨汤。",
        "好的，", "。", "我周六中午回去",
        keys="wozhouliuzhongwuhuiqu", notes="常规防退化：简单日常句绝不乱改")
    add(dg, "regression_guard",
        "工作群消息：\n[产品经理]：最新版原型图已经更新到蓝湖，请大家评审。",
        "收到，", "。", "我看完回复你",
        keys="wokanwanhuifuni", notes="常规防退化：简短工作回复")
    add(dg, "regression_guard",
        "外卖订单备注：不要香菜，微辣，餐具一份。",
        "麻烦骑手放到门口鞋柜上，", "。", "谢谢辛苦了",
        keys="xiexiexinkule", notes="常规防退化：礼貌用语")
    add(dg, "regression_guard",
        "天气预报：北京今天晴转多云，最高气温 12 度，最低气温零下 2 度，北风三级。",
        "早晚温差大，出门记得", "。", "多穿点衣服",
        keys="duochuandianyifu", notes="常规防退化：日常关心")
    add(dg, "regression_guard",
        "日程安排：明天上午十点产品评审，下午两点技术方案讨论。",
        "没问题，", "。", "明天上午准时参加",
        keys="mingtianshangwuzhunshicanjia", notes="常规防退化：确认参会")
    add(dg, "regression_guard",
        "开源项目 Issue 回复：感谢反馈，该问题已在最新提交中修复。",
        "我已经更新到最新版本，", "。", "问题已经解决了",
        keys="wentiyijingjiejuele", notes="常规防退化：确认修复")
    add(dg, "regression_guard_sp",
        "朋友约饭：\n[小李]：今晚下班去吃火锅吗？",
        "可以啊，", "。", "咱们老地方见",
        mode="shuangpin", notes="双拼常规防退化")
    add(dg, "regression_guard_sp",
        "读书分享群：这本书结构清晰，案例详实，非常适合入门读者。",
        "确实写得很好，", "。", "非常值得推荐",
        mode="shuangpin", notes="双拼常规防退化")

    return cases


def main() -> int:
    parser = argparse.ArgumentParser(description="Build ZIME Phase 3 Golden Eval Benchmark")
    parser.add_argument(
        "--datagen",
        type=Path,
        default=DEFAULT_DATAGEN,
        help="Path to zime_datagen binary",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=50,
        help="Top-K coarse candidates to generate from zime-core (default: 50)",
    )
    parser.add_argument(
        "--skip-datagen",
        action="store_true",
        help="Only write eval/phase3_golden_raw.jsonl without running zime_datagen",
    )
    args = parser.parse_args()

    cases = build_raw_cases()
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    # Validate uniqueness & category balance
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise SystemExit("ERROR: duplicate case IDs detected")

    with RAW_PATH.open("w", encoding="utf-8", newline="\n") as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    cat_counts: dict[str, int] = defaultdict(int)
    for c in cases:
        cat_counts[c["category"]] += 1

    print(f"[build_phase3_eval] Wrote {len(cases)} golden raw cases -> {RAW_PATH}")
    for cat, cnt in cat_counts.items():
        print(f"  - {cat:34s}: {cnt}")

    if args.skip_datagen:
        return 0

    datagen_bin = args.datagen.resolve()
    if not datagen_bin.is_file():
        print(f"[build_phase3_eval] ERROR: zime_datagen not found at {datagen_bin}", file=sys.stderr)
        return 1

    cmd = [
        str(datagen_bin),
        "--packs-root", str(ROOT),
        "--input", str(RAW_PATH),
        "--output", str(ENRICHED_PATH),
        "--top-k", str(args.top_k),
        "--noise-prob", "0.0",
        "--threads", "1",
        "--seed", "20261208",
    ]
    print(f"[build_phase3_eval] Running zime_datagen: {' '.join(cmd)}")
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        return res.returncode

    # Sort output by input ID order for deterministic git diffs & clean reporting
    id_order = {c["id"]: i for i, c in enumerate(cases)}
    enriched: list[dict] = []
    with ENRICHED_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                enriched.append(json.loads(line))
    enriched.sort(key=lambda r: id_order.get(r.get("id", ""), 999999))
    with ENRICHED_PATH.open("w", encoding="utf-8", newline="\n") as f:
        for r in enriched:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Print per-category baseline summary
    print("\n=== ZIME-CORE COARSE BASELINE ON PHASE 3 GOLDEN EVAL ===")
    print(f"{'Category':34s} | {'N':>3s} | {'Top-1':>7s} | {'Top-5':>7s} | {'Top-50':>7s} | {'V_dyn Cov':>9s} | {'Avg V_dyn':>9s}")
    print("-" * 92)
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in enriched:
        by_cat[r.get("category", "unknown")].append(r)

    def fmt_row(name: str, items: list[dict]) -> None:
        n = max(1, len(items))
        t1 = sum(1 for x in items if x.get("top1_hit")) * 100.0 / n
        t5 = sum(1 for x in items if x.get("top5_hit")) * 100.0 / n
        tk = sum(1 for x in items if x.get("top_k_hit")) * 100.0 / n
        vc = sum(1 for x in items if x.get("target_covered_by_vdyn")) * 100.0 / n
        avg_v = sum((x.get("vdyn_stats") or {}).get("total_tokens", 0) for x in items) / n
        print(f"{name:34s} | {len(items):3d} | {t1:6.1f}% | {t5:6.1f}% | {tk:6.1f}% | {vc:8.1f}% | {avg_v:9.1f}")

    for cat in cat_counts:
        fmt_row(cat, by_cat[cat])
    print("-" * 92)
    fmt_row("OVERALL", enriched)

    if len(enriched) != len(cases):
        missing = set(ids) - {r.get("id") for r in enriched}
        print(f"\nWARNING: {len(missing)} cases failed keystroke simulation: {sorted(missing)}")
        return 1

    print(f"\n[build_phase3_eval] Enriched eval set ready: {ENRICHED_PATH} ({ENRICHED_PATH.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
