#!/usr/bin/env python3
"""Build and verify the ZIME Phase 3 Golden Evaluation Benchmark v2 (200 realistic cases).

Design principles (aligned with real-world typing):
  - 97.5% of cases have empty `right` ("") — people type left-to-right; only 5/200 test mid-sentence backtrack edits.
  - Zero user dictionary (`user: None`), real zime-core word+char 3-gram candidates (`zime_datagen.exe`).
  - Covers 9 real-world dimensions (200 total):
      1. cold_start_zero_ctx         (30) - page="", left="", right="" (pure bare typing, Quanpin + Shuangpin)
      2. messy_uia_irrelevant_page   (25) - noisy Windows UIA / English IDE windows that must be ignored
      3. chat_colloquial_context     (30) - realistic chat/work colloquial disambiguation (incl. short homophones)
      4. page_entity_and_copy        (25) - screen/page proper nouns, names, code identifiers, game/medical terms
      5. meme_and_context_creation   (20) - intentional slang/meme preservation & contextual meme creation (基言米语)
      6. typo_and_fuzzy_correction   (25) - physical typos (transpose/sub/drop/dup) & fuzzy pinyin
      7. spatial_touch_coords        (20) - 2D normalized QWERTY touch coordinates with realistic finger drift
      8. mixed_zh_en_num_sym         (20) - modeless mixed Chinese/English/digits/symbols
      9. cursor_mid_insert           ( 5) - realistic cursor-backtrack mid-sentence edits (non-empty `right`)

Usage:
  python scripts/build_phase3_eval.py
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

# Exact normalized QWERTY staggered key centers matching `zime-core/src/input.rs`
QWERTY_CENTERS: dict[str, tuple[float, float]] = {}
for _i, _k in enumerate("qwertyuiop"):
    QWERTY_CENTERS[_k] = (0.05 + _i * 0.10, 0.20)
for _i, _k in enumerate("asdfghjkl;"):
    QWERTY_CENTERS[_k] = (0.075 + _i * 0.10, 0.50)
for _i, _k in enumerate("zxcvbnm,."):
    QWERTY_CENTERS[_k] = (0.125 + _i * 0.10, 0.80)


def make_touch_coords(clean_keys: str, drifts: dict[int, tuple[float, float]]) -> list[list[float]]:
    """Convert clean keys into 2D normalized `[x, y]` touch points with per-index finger drift
    expressed in key-width units (`dx * 0.10`, `dy * 0.30`)."""
    out: list[list[float]] = []
    for idx, ch in enumerate(clean_keys.lower()):
        cx, cy = QWERTY_CENTERS[ch]
        dx_k, dy_k = drifts.get(idx, (0.0, 0.0))
        x = round(min(0.99, max(0.01, cx + dx_k * 0.10)), 4)
        y = round(min(0.99, max(0.01, cy + dy_k * 0.30)), 4)
        out.append([x, y])
    return out


UIA_VSCODE = "VS Code - zime_runtime.rs - Explorer Outline Timeline Problems Terminal Rust Analyzer Cargo.toml"
UIA_CHROME = "Chrome - Binance BTCUSDT 15m Chart OrderBook Depth TradingView Indicators Buy Sell"
UIA_PS = "Windows PowerShell - cargo test --release Compiling zime-core v0.3.1 Finished dev target"
UIA_GITHUB = "GitHub - Zhizhu0/zime-core Pull Request #42 Files changed Conversation Checks Commits"
UIA_WECHAT_NOISE = "微信 19:26 搜索 通讯录 收藏 朋友圈 折叠的群聊 文件传输助手 发送(S) 表情 截图"


def build_raw_cases() -> list[dict]:
    """Return 200 realistic golden evaluation cases across 9 real-world dimensions."""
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
        coords: list[list[float]] | None = None,
        user_dict: list[dict] | None = None,
        mode: str = "quanpin",
        has_noise: bool = False,
        literal_target: str | None = None,
        notes: str = "",
    ) -> None:
        idx = sum(1 for c in cases if c["category"] == category) + 1
        prefix = {
            "cold_start_zero_ctx": "cz",
            "messy_uia_irrelevant_page": "mu",
            "chat_colloquial_context": "ch",
            "page_entity_and_copy": "pe",
            "meme_and_context_creation": "mm",
            "typo_and_fuzzy_correction": "ty",
            "spatial_touch_coords": "sp",
            "mixed_zh_en_num_sym": "mx",
            "user_dict_and_antihijack": "ud",
            "cursor_mid_insert": "cm",
        }[category]
        rec: dict = {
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
        if coords is not None:
            rec["coords"] = coords
        if user_dict is not None:
            rec["user_dict"] = user_dict
        if literal_target is not None:
            rec["literal_target"] = literal_target
        cases.append(rec)

    # =========================================================================
    # 1. Cold-Start Zero Context (零上下文纯裸打 - 30 cases: page="", left="", right="")
    # =========================================================================
    cz = "cold_start_zero_ctx"
    add(cz, "bare_daily", "", "", "", "今天晚上吃什么", keys="jintianwanshangchishenme", notes="零上下文日常句")
    add(cz, "bare_daily", "", "", "", "明天上午十点开会", keys="mingtianshangwushidiankaihui", notes="零上下文办公句")
    add(cz, "bare_daily", "", "", "", "周末有空一起吃饭吗", keys="zhoumoyoukongyiqichifanma", notes="零上下文约饭")
    add(cz, "bare_daily", "", "", "", "这个方案我觉得可行", keys="zhegefanganwojuedekexing", notes="零上下文表态")
    add(cz, "bare_daily", "", "", "", "帮我看一下这个问题", keys="bangwokanyixiazhegewenti", notes="零上下文求助")
    add(cz, "bare_daily", "", "", "", "我已经到楼下等你了", keys="woyijingdaolouxiadengnile", notes="零上下文报到")
    add(cz, "bare_daily", "", "", "", "路上注意安全早点回家", keys="lushangzhuyianquanzaodianhuijia", notes="零上下文关心")
    add(cz, "bare_daily", "", "", "", "麻烦把文件发我一份", keys="mafanbawenjianfawoyifen", notes="零上下文协作")
    add(cz, "bare_long", "", "", "", "把增量编译缓存跑通", keys="bazengliangbianyihuancunpaotong", notes="零上下文技术长句")
    add(cz, "bare_long", "", "", "", "咱们明早七点半在北门集合", keys="zanmenmingzaoqidianbanzaibeimenjihe", notes="零上下文口语长句")
    add(cz, "bare_long", "", "", "", "控制仓位分批定投宽基指数", keys="kongzhicangweifenpidingtoukuanjizhishu", notes="零上下文财经长句")
    add(cz, "bare_long", "", "", "", "提前核对瓷砖排版和对缝方案", keys="tiqianheduicizhuanpaibanheduifengfangan", notes="零上下文装修长句")
    add(cz, "bare_long", "", "", "", "两端职责边界清清楚楚", keys="liangduanzhizebianjieqingqingchuchu", notes="零上下文架构长句")
    add(cz, "bare_long", "", "", "", "大火快炒断生淋一勺生抽", keys="dahuokuaichaoduanshenglinyishaoshengchou", notes="零上下文烹饪长句")
    add(cz, "bare_long", "", "", "", "别剧烈奔跑注意防寒保暖", keys="biejuliebenpaozhuyifanghanbaonuan", notes="零上下文出行长句")
    add(cz, "bare_long", "", "", "", "没来得及拍土星环就被遮住了", keys="meilaidejipaituxinghuanjiubeizhezhule", notes="零上下文冷门搭配")
    add(cz, "bare_long", "", "", "", "润完卫星轴以后手感顺滑多了", keys="runwanweixingzhouyihoushouganshunhuaduole", notes="零上下文客制化长句")
    add(cz, "bare_long", "", "", "", "把峰值电平限制在负一分贝", keys="bafengzhidianpingxianzhizaifuyifenbei", notes="零上下文音频工程")
    add(cz, "bare_long", "", "", "", "干脆举大盾绕后背刺更稳妥", keys="gancuijudadunraohoubeicigengwentuo", notes="零上下文游戏攻略")
    add(cz, "bare_short", "", "", "", "除了", keys="chule", notes="零上下文句首：除了 vs 出了")
    add(cz, "bare_short", "", "", "", "永远", keys="yongyuan", notes="零上下文句首：永远 vs 用原")
    add(cz, "bare_short", "", "", "", "不好意思", keys="buhaoyisi", notes="零上下文礼貌短语")
    add(cz, "bare_shuangpin", "", "", "", "你好你在做什么", mode="shuangpin", notes="零上下文双拼日常")
    add(cz, "bare_shuangpin", "", "", "", "系统会优先提示清理旧缓存", mode="shuangpin", notes="零上下文双拼长句")
    add(cz, "bare_shuangpin", "", "", "", "单步解码耗时压到了两毫秒以内", mode="shuangpin", notes="零上下文双拼技术长句")
    add(cz, "bare_shuangpin", "", "", "", "咱们老地方见", mode="shuangpin", notes="零上下文双拼短句")
    add(cz, "bare_shuangpin", "", "", "", "非常值得推荐", mode="shuangpin", notes="零上下文双拼推荐")
    add(cz, "bare_shuangpin", "", "", "", "今天天气真不错", mode="shuangpin", notes="零上下文双拼天气")
    add(cz, "bare_shuangpin", "", "", "", "收到我看完回复你", mode="shuangpin", notes="零上下文双拼回复")
    add(cz, "bare_shuangpin", "", "", "", "这个问题已经解决了", mode="shuangpin", notes="零上下文双拼确认")

    # =========================================================================
    # 2. Messy UIA / Irrelevant English Page Anti-Interference (脏窗口抗干扰 - 25 cases)
    # =========================================================================
    mu = "messy_uia_irrelevant_page"
    add(mu, "uia_en_left", UIA_PS, "你看一下我的", "", "难例", keys="nanli", notes="PowerShell无关页：难例 vs 男利")
    add(mu, "uia_en_left", UIA_VSCODE, "先平再挂吧，我想", "", "连胜", keys="liansheng", notes="VSCode无关页：连胜 vs 练生")
    add(mu, "uia_en_left", UIA_VSCODE, "我又问他晚上吃什么", "", "夜宵", keys="yexiao", notes="VSCode无关页：夜宵 vs 也小")
    add(mu, "uia_en_left", UIA_VSCODE, "桌子上撒了一地的", "", "瓜子壳", keys="guazike", notes="VSCode无关页：瓜子壳 vs 瓜子客")
    add(mu, "uia_en_left", UIA_VSCODE, "同时我甚至也想把", "", "单字", keys="danzi", notes="VSCode无关页：单字 vs 单子")
    add(mu, "uia_en_left", UIA_GITHUB, "把你的简历修改为调用这个", "", "接口", keys="jiekou", notes="GitHub无关页：接口 vs 借口")
    add(mu, "uia_en_left", UIA_VSCODE, "会不会", "", "把", keys="ba", notes="VSCode无关页：单字 把 vs 吧")
    add(mu, "uia_en_left", UIA_VSCODE, "有建议", "", "时", keys="shi", notes="VSCode无关页：单字 时 vs 是")
    add(mu, "uia_en_empty_l", UIA_VSCODE, "", "", "永远", keys="yongyuan", notes="VSCode无关页+空前文：永远 vs 用原")
    add(mu, "uia_en_left", UIA_CHROME, "平仓之后等到", "", "十点半", keys="shidianban", notes="行情页：十点半 vs 试点半")
    add(mu, "uia_en_empty_l", UIA_VSCODE, "", "", "今天下班早点回去", keys="jintianxiabanzaodianhuiqu", notes="VSCode无关页+空前文日常")
    add(mu, "uia_en_empty_l", UIA_CHROME, "", "", "周末去爬山吗", keys="zhoumoqupashanma", notes="Chrome无关页+空前文日常")
    add(mu, "uia_en_empty_l", UIA_PS, "", "", "帮我带一杯冰美式", keys="bangwodaiyibeibingmeishi", notes="PowerShell无关页+空前文")
    add(mu, "uia_en_empty_l", UIA_GITHUB, "", "", "晚上一起吃火锅", keys="wanshangyiqichihuoguo", notes="GitHub无关页+空前文")
    add(mu, "uia_wechat_noise", UIA_WECHAT_NOISE, "", "", "在吗发你个文件", keys="zaimafanigewenjian", notes="微信杂乱UI噪声+空前文")
    add(mu, "uia_wechat_noise", UIA_WECHAT_NOISE, "好的，", "", "我周六中午回去", keys="wozhouliuzhongwuhuiqu", notes="微信杂乱UI噪声防退化")
    add(mu, "uia_wechat_noise", UIA_WECHAT_NOISE, "麻烦骑手放到门口鞋柜上，", "", "谢谢辛苦了", keys="xiexiexinkule", notes="微信杂乱UI噪声礼貌句")
    add(mu, "uia_en_sp", UIA_VSCODE, "", "", "我现在有点饿了", mode="shuangpin", notes="VSCode无关页+空前文双拼")
    add(mu, "uia_en_sp", UIA_PS, "等会儿", "", "一起去吃饭吧", mode="shuangpin", notes="PowerShell无关页双拼")
    add(mu, "uia_en_sp", UIA_CHROME, "别忘了", "", "明天要交周报", mode="shuangpin", notes="Chrome无关页双拼")
    add(mu, "uia_en_left", UIA_VSCODE, "这个功能我已经", "", "测完了", keys="cewanle", notes="VSCode无关页：测完了")
    add(mu, "uia_en_left", UIA_GITHUB, "先别急着", "", "合并代码", keys="hebingdaima", notes="GitHub无关页：合并代码")
    add(mu, "uia_en_left", UIA_PS, "跑完测试再", "", "打包发版", keys="dabaofaban", notes="PowerShell无关页：打包发版")
    add(mu, "uia_wechat_noise", UIA_WECHAT_NOISE, "早晚温差大，出门记得", "", "多穿点衣服", keys="duochuandianyifu", notes="微信噪声日常关心")
    add(mu, "uia_wechat_noise", UIA_WECHAT_NOISE, "没问题，", "", "明天上午准时参加", keys="mingtianshangwuzhunshicanjia", notes="微信噪声确认参会")

    # =========================================================================
    # 3. Chat & Colloquial Context Disambiguation (真实口语与前文消歧 - 30 cases)
    # =========================================================================
    ch = "chat_colloquial_context"
    add(ch, "short_homophone", "", "我明天早上去医院", "", "做体检", keys="zuotijian", notes="纯前文：做体检 vs 坐体检")
    add(ch, "short_homophone", "", "我想把模型输出", "", "剥离", keys="boli", notes="纯前文：剥离 vs 玻璃")
    add(ch, "short_homophone", "", "先积攒并", "", "收集", keys="shouji", notes="纯前文：收集 vs 手机")
    add(ch, "short_homophone", "", "我", "", "在想", keys="zaixiang", notes="纯前文：在想 vs 再想")
    add(ch, "short_homophone", "", "这", "", "事", keys="shi", notes="纯前文：这事 vs 这是")
    add(ch, "short_homophone", "", "不行就", "", "再试一次", keys="zaishiyici", notes="纯前文：再试一次 vs 再时一次")
    add(ch, "short_homophone", "", "哈哈，", "", "答对了", keys="daduile", notes="纯前文：答对了 vs 打对了")
    add(ch, "short_homophone", "", "帮我", "", "搜一下", keys="souyixia", notes="纯前文：搜一下 vs 嗽一下")
    add(ch, "short_homophone", "", "你", "", "记一下", keys="jiyixia", notes="纯前文：记一下 vs 几一下")
    add(ch, "short_homophone", "", "夏虫", "", "怎可语冰", keys="zenkeyubing", notes="纯前文：怎可语冰 vs 怎可语病")
    add(ch, "short_homophone", "股票交流群：大盘震荡", "别一直", "", "盯盘", keys="dingpan", notes="语境消歧：盯盘 vs 定盘")
    add(ch, "short_homophone", "游戏开黑群：排位上分", "今晚打了个", "", "几连胜", keys="jiliansheng", notes="语境消歧：几连胜 vs 记连胜")
    add(ch, "short_homophone", "", "从来不", "", "亏欠", keys="kuiqian", notes="纯前文：亏欠 vs 亏钱")
    add(ch, "short_homophone", "调参记录：学习率与权重", "把权重稍微", "", "调低", keys="tiaodi", notes="语境消歧：调低 vs 调地")
    add(ch, "short_homophone", "输入法设计讨论", "默认上屏1号", "", "候选", keys="houxuan", notes="语境消歧：候选 vs 后选")
    add(ch, "short_homophone", "输入法设计讨论", "这个", "", "行为", keys="xingwei", notes="语境消歧：行为 vs 性位")
    add(ch, "short_homophone", "", "我先把上周去上海的机票和酒店发票", "", "提交报销", keys="tijiaobaoxiao", notes="财务语境：提交报销 vs 提交包销")
    add(ch, "short_homophone", "", "以上方案是否可行，特此", "", "请示", keys="qingshi", notes="正式汇报：请示 vs 轻视")
    add(ch, "short_homophone", "", "这个严重缺陷必须在本周内", "", "彻底解决", keys="chedijiejue", notes="工程语境：彻底解决 vs 车底解决")
    add(ch, "short_homophone", "", "建议您先保留好考勤记录和", "", "书面通知", keys="shumiantongzhi", notes="法律语境：书面通知 vs 树面通知")
    add(ch, "domain_homophone", "高等数学微积分讲义：牛顿-莱布尼茨定理", "这道题直接套用求导", "", "公式", keys="gongshi", notes="同音消歧：公式 vs 共识/工时")
    add(ch, "domain_homophone", "跨部门方案对齐会：三方讨论上线标准", "大家在这个核心原则上达成了", "", "共识", keys="gongshi", notes="同音消歧：共识 vs 公式/工时")
    add(ch, "domain_homophone", "外包项目结算单：按研发人天核对费用", "请各位同事周五下班前在系统里填报本周", "", "工时", keys="gongshi", notes="同音消歧：工时 vs 公式/共识")
    add(ch, "domain_homophone", "眼科体检报告：左眼5.0右眼4.9", "最近长时间盯屏幕，感觉", "", "视力", keys="shili", notes="同音消歧：视力 vs 实力/示例")
    add(ch, "domain_homophone", "SDK 快速入门文档：最小可运行代码", "你可以直接复制下面的", "", "示例", keys="shili", notes="同音消歧：示例 vs 实力/视力")
    add(ch, "domain_homophone", "毕业典礼流程表：奏国歌校长致辞拨穗", "整场毕业", "", "仪式", keys="yishi", notes="同音消歧：仪式 vs 意识/遗失")
    add(ch, "domain_homophone", "网络安全培训：不要点击钓鱼邮件附件", "全员都要提高信息安全防范", "", "意识", keys="yishi", notes="同音消歧：意识 vs 仪式/遗失")
    add(ch, "domain_homophone_sp", "银行定期存款回执：大额存单存期三年", "请确认好这笔理财产品的封闭", "", "期限", mode="shuangpin", notes="双拼消歧：期限 vs 起先")
    add(ch, "colloquial_sp", "", "这副牙套戴上去如果", "", "边缘有一点点不贴合", mode="shuangpin", notes="双拼口语长句")
    add(ch, "colloquial_sp", "", "挂完号以后直接去二楼", "", "抽血窗口排队取号", mode="shuangpin", notes="双拼医疗生活句")

    # =========================================================================
    # 4. Page Entity & Screen Copy (屏幕实体抄写 - 25 cases, right="")
    # =========================================================================
    pe = "page_entity_and_copy"
    add(pe, "person_name", "微信 联系：钰子一 发布了新视频 19:20 搜索", "我刚看了", "", "钰子一", keys="yuziyi", notes="脏UIA人名抄写：钰子一 vs 鱼子一")
    add(pe, "person_name", "项目组成员：架构师 纪云舒、客户端 陆景琛、测试 沈知意", "这个接口文档我一会儿发给", "", "纪云舒", keys="jiyunshu", notes="人名抄写：纪云舒")
    add(pe, "person_name", "项目组成员：架构师 纪云舒、客户端 陆景琛、测试 沈知意", "回归测试的结果麻烦同步给", "", "沈知意", keys="shenzhiyi", notes="人名抄写：沈知意")
    add(pe, "person_name", "《资治通鉴》记载了裴度平定淮西叛乱、李愬雪夜入蔡州", "这次战役里立大功的是", "", "李愬", keys="lisu", notes="生僻历史人名：李愬")
    add(pe, "tech_term", "端侧神经语言模型评测：纯Rust增量推理", "这个", "", "端侧小模型", keys="duancexiaomoxing", notes="页面术语：端侧小模型")
    add(pe, "en_term", "ZIME Phase 3 采用 Gated DeltaNet 与局部滑窗 Full Attention", "我们在后台常驻状态里用的是", "", "Gated DeltaNet", keys="gateddeltanet", notes="页面英文专名抄写")
    add(pe, "code_id", "代码审查：请检查 phase3.rs 中 build_dynamic_vocab 的边界条件", "刚刚已经修复了", "", "build_dynamic_vocab", keys="builddynamicvocab", notes="下划线代码标识符抄写")
    add(pe, "code_id", "pub struct ZimeTokenizer { tokens: Vec<String> }", "我们在测试里直接实例化了", "", "ZimeTokenizer", keys="zimetokenizer", notes="驼峰类名抄写")
    add(pe, "game_boss", "《黑神话：悟空》Boss 图鉴：幽魂、广智、虎先锋、寅虎、晦月魔君", "第四章最难打的隐藏Boss是", "", "晦月魔君", keys="huiyuemojun", notes="游戏专名抄写：晦月魔君")
    add(pe, "game_char", "《原神》纳塔卡池预告：玛薇卡、茜特菈莉、希诺宁、基尼奇", "我攒的原石全留着抽", "", "茜特菈莉", keys="xitelali", notes="生僻译名抄写：茜特菈莉")
    add(pe, "medical", "门诊病历：偶发室性早搏，暂予琥珀酸美托洛尔缓释片随访", "医生让我每天早上吃半片", "", "琥珀酸美托洛尔", keys="huposuanmeituoluoer", notes="医药专名抄写")
    add(pe, "car_model", "新能源对比：极氪007GT、小米SU7 Ultra、问界M9、理想L6", "对比完续航和智驾我最后订了", "", "极氪007GT", keys="jike007gt", notes="车型专名抄写")
    add(pe, "place_name", "新疆伊犁环线：赛里木湖 -> 果子沟大桥 -> 琼库什台 -> 那拉提", "第三天晚上我们住进", "", "琼库什台", keys="qiongkushitai", notes="地名抄写：琼库什台")
    add(pe, "book_title", "年度书单：《置身事内》《额尔古纳河右岸》《悉达多》《翦商》", "最近睡前一直在读", "", "额尔古纳河右岸", keys="eergunaheyouan", notes="书名抄写")
    add(pe, "company", "算力合作方：寒武纪、壁仞科技、摩尔线程、沐曦集成电路", "这批卡的驱动适配要联系", "", "壁仞科技", keys="birenkeji", notes="企业专名抄写：壁仞科技")
    add(pe, "academic", "DeepSeek 提出的 Multi-Head Latent Attention (MLA) 大幅降低显存", "这篇文章的核心创新在于", "", "Multi-Head Latent Attention", keys="multiheadlatentattention", notes="学术英文专名抄写")
    add(pe, "food_name", "顺德寻味：桑拿鸡、毋米粥火锅、双皮奶、伦教糕、陈村粉", "去顺德一定要趁热尝一碗", "", "毋米粥", keys="wumizhou", notes="美食抄写：毋米粥 vs 无米粥")
    add(pe, "anime", "《葬送的芙莉莲》里辛美尔、海塔、艾泽与芙莉莲组成勇者小队", "每次回忆起都很感动的角色是", "", "辛美尔", keys="xinmeier", notes="二次元译名抄写：辛美尔")
    add(pe, "chemical", "材料实验：采用聚偏二氟乙烯（PVDF）作为粘结剂配合磷酸铁锂", "这一组配方微调了", "", "聚偏二氟乙烯", keys="jupianerfuyixi", notes="化工专名抄写")
    add(pe, "music", "音乐会曲目：德彪西《月光》、拉赫玛尼诺夫《第二钢琴协奏曲》", "下半场压轴演奏的是", "", "拉赫玛尼诺夫", keys="lahemaninuofu", notes="音乐家译名抄写")
    add(pe, "shuangpin_copy", "内部代号：玄武岩负责数据蒸馏，青金石负责端侧量化推理", "下周需要优先交付", "", "青金石", mode="shuangpin", notes="双拼抄写页面专名：青金石")
    add(pe, "chat_nick", "微信群聊：\n[橘子汽水不加冰]：周六吃潮汕牛肉火锅吗？\n[熬夜冠军阿哲]：算我一个", "同意，就去", "", "橘子汽水不加冰", keys="juziqishuibujiabing", notes="群昵称抄写")
    add(pe, "shuangpin_copy", "项目组成员：架构师 纪云舒、客户端 陆景琛、测试 沈知意", "一会儿拉会叫上", "", "陆景琛", mode="shuangpin", notes="双拼人名抄写：陆景琛")
    add(pe, "empty_left_copy", "《原神》纳塔卡池预告：玛薇卡、茜特菈莉、希诺宁、基尼奇", "", "", "玛薇卡", keys="maweika", notes="空前文页面专名抄写：玛薇卡")
    add(pe, "empty_left_copy", "供应链名单：宁德时代、立讯精密、寒武纪、壁仞科技、摩尔线程", "", "", "摩尔线程", keys="moerxiancheng", notes="空前文企业专名抄写")

    # =========================================================================
    # 5. Intentional Meme Preservation & Context Creation (玩梗与造梗 - 20 cases, right="")
    # =========================================================================
    mm = "meme_and_context_creation"
    add(mm, "context_meme_creation", "哈基米、要干什么、哈基米要占领我的输入法了", "以后都是", "", "基言米语", keys="jiyjmiyu", mode="shuangpin", notes="上下文造梗（双拼）：哈基米 -> 基言米语")
    add(mm, "homophone_meme", "微信闺蜜群：\n[小桃]：刚才中了五百块刮刮乐！！", "哇塞", "", "尊嘟假嘟", keys="zundujiadu", literal_target="真的假的", notes="玩梗保留：尊嘟假嘟")
    add(mm, "homophone_meme", "开黑群：\n[小陈]：卧槽这波五杀真是泰裤辣！", "哈哈确实", "", "泰裤辣", keys="taikula", literal_target="太酷啦", notes="玩梗复读：泰裤辣")
    add(mm, "homophone_meme", "好友吐槽：写完三小时PPT忘了保存电脑蓝屏重启了", "我现在整个人", "", "蓝瘦香菇", keys="lanshouxianggu", literal_target="难受想哭", notes="谐音梗：蓝瘦香菇")
    add(mm, "homophone_meme", "小红书穿搭评论：姐妹们这件风衣版型绝了", "感谢种草", "", "集美们", keys="jimeimen", literal_target="姐妹们", notes="称呼梗：集美们")
    add(mm, "homophone_meme", "朋友调侃：你怎么又点炸鸡了不是说要减肥吗", "少管我", "", "雨女无瓜", keys="yunvwugua", literal_target="与你无关", notes="谐音梗：雨女无瓜")
    add(mm, "homophone_meme", "B站弹幕：年轻人不讲武德来骗来偷袭", "劝这位朋友", "", "耗子尾汁", keys="haoziweizhi", literal_target="好自为之", notes="热梗：耗子尾汁")
    add(mm, "homophone_meme", "死党互损：把你睡着流口水丑照做成表情包了", "你小子可真", "", "夺笋", keys="duosun", literal_target="多损", notes="谐音梗：夺笋")
    add(mm, "homophone_meme", "深夜聊天：前任官宣配文还是我当年写的那句话", "看到这里我直接", "", "蚌埠住了", keys="bangbuzhule", literal_target="绷不住了", notes="热梗：蚌埠住了")
    add(mm, "homophone_meme", "室友聊天：鸡腿我先替你尝一口", "那我真是", "", "栓Q", keys="shuanq", literal_target="谢谢", notes="热梗：栓Q")
    add(mm, "internet_slang", "程序员摸鱼群：接手十年前老项目一个函数三千行", "这简直是祖传", "", "屎山", keys="shishan", literal_target="石山", notes="黑话不误杀：屎山")
    add(mm, "internet_slang", "宿舍群：打个喷嚏把腰闪了贴了三贴膏药", "不愧是当代", "", "脆皮大学生", keys="cuipidaxuesheng", notes="流行词：脆皮大学生")
    add(mm, "internet_slang", "宠物视频：小橘猫圆滚滚的还会自己开门偷吃冻干", "这么可爱的", "", "哈基米", keys="hajimi", notes="流行词：哈基米")
    add(mm, "internet_slang", "打工人吐槽：周末露营开口全是“对齐颗粒度”“抓手”", "你这身上全是", "", "班味", keys="banwei", notes="流行词：班味")
    add(mm, "internet_slang", "追剧群：午休吃饭不配《武林外传》根本吃不下", "《甄嬛传》才是我永恒的", "", "电子榨菜", keys="dianzizhacai", notes="流行词：电子榨菜")
    add(mm, "internet_slang", "闺蜜聊天：老板问进度我回了个“祝您身体健康”", "哈哈哈哈你这是典型的", "", "已读乱回", keys="yiduluanhui", notes="流行词：已读乱回")
    add(mm, "internet_slang", "聚会合影：全班规规矩矩站着就老王在后排大劈叉", "老王永远是全场的", "", "显眼包", keys="xianyanbao", notes="流行词：显眼包")
    add(mm, "internet_slang", "探店群：这家抹茶巴斯克蛋糕入口即化", "光看照片就已经", "", "绝绝子", keys="juejuezi", notes="流行词：绝绝子")
    add(mm, "internet_slang", "下午茶群：周三下午三点只想等下班", "来吧一起", "", "摸鱼", keys="moyu", notes="流行词：摸鱼")
    add(mm, "internet_slang", "职场吐槽：领导说今年辛苦冲一波明年上市发期权", "听听就行了别信他", "", "画大饼", keys="huadabing", notes="流行词：画大饼")

    # =========================================================================
    # 6. Physical Typo & Fuzzy Pinyin Correction (手滑纠错与模糊音 - 25 cases, right="")
    # =========================================================================
    ty = "typo_and_fuzzy_correction"
    add(ty, "transpose", "", "详细数据请查收邮件", "", "附件", keys="fujain", clean_keys="fujian", has_noise=True, notes="换位：fujain -> 附件")
    add(ty, "transpose", "", "我已经把下个月的", "", "工作计划", keys="gongzuojihau", clean_keys="gongzuojihua", has_noise=True, notes="换位：jihau -> 计划")
    add(ty, "transpose", "", "这个问题我们", "", "已经", keys="yijign", clean_keys="yijing", has_noise=True, notes="换位：yijign -> 已经")
    add(ty, "transpose", "", "", "", "今天天气不错", keys="jintaintianqibucuo", clean_keys="jintiantianqibucuo", has_noise=True, notes="零上下文换位：jintain -> 今天")
    add(ty, "transpose", "", "", "", "怎么回事", keys="zemnehuishi", clean_keys="zenmehuishi", has_noise=True, notes="零上下文换位：zemne -> 怎么")
    add(ty, "transpose", "", "等会儿我们一起去", "", "吃饭", keys="chifna", clean_keys="chifan", has_noise=True, notes="换位：chifna -> 吃饭")
    add(ty, "neighbor_sub", "", "压测发现瓶颈主要在", "", "数据库", keys="shujvku", clean_keys="shujuku", has_noise=True, notes="邻键误触：u->v shujvku -> 数据库")
    add(ty, "neighbor_sub", "", "您好，我们已经第一时间为您", "", "联系", keys="lianxo", clean_keys="lianxi", has_noise=True, notes="邻键误触：i->o lianxo -> 联系")
    add(ty, "neighbor_sub", "", "", "", "我们可以先试试", keys="womrnkeyixianshishi", clean_keys="womenkeyixianshishi", has_noise=True, notes="零上下文邻键：e->r womrn -> 我们")
    add(ty, "neighbor_sub", "", "", "", "谢谢你帮我", keys="xieixebangwo", clean_keys="xiexiebangwo", has_noise=True, notes="零上下文换位：xieixe -> 谢谢")
    add(ty, "neighbor_sub", "", "这个方案目前还有一点", "", "问题", keys="wenti", clean_keys="wenti", has_noise=False, notes="对照基线：问题")
    add(ty, "drop_key", "", "我在仓库里提了一个新的", "", "解决方案", keys="jiejuefngan", clean_keys="jiejuefangan", has_noise=True, notes="漏键：fngan -> 方案")
    add(ty, "drop_key", "", "", "", "没有关系", keys="meiyuguanxi", clean_keys="meiyouguanxi", has_noise=True, notes="零上下文漏键：meiyu -> 没有")
    add(ty, "drop_key", "", "今天可能来", "", "不及了", keys="bujle", clean_keys="bujile", has_noise=True, notes="漏键：bujle -> 不及了")
    add(ty, "duplicate_key", "", "如果大家没有异议我们就按这个", "", "方案", keys="fangaan", clean_keys="fangan", has_noise=True, notes="连击重复：fangaan -> 方案")
    add(ty, "duplicate_key", "", "", "", "我知道了", keys="wozhidaoo", clean_keys="wozhidaole", has_noise=True, notes="零上下文连击：wozhidaoo -> 我知道")
    add(ty, "fuzzy_syllable", "", "谢谢审稿人的建议我们会在修订版中", "", "认真补充", keys="lenzhenbuchong", clean_keys="renzhenbuchong", has_noise=True, notes="r/l模糊音：lenzhen -> 认真")
    add(ty, "fuzzy_syllable", "", "好的我会提前把数据库备份", "", "准备充分", keys="zunbeichongfen", clean_keys="zhunbeichongfen", has_noise=True, notes="平翘舌：zunbei -> 准备")
    add(ty, "fuzzy_syllable", "", "麻烦行政同事帮忙提前", "", "调试", keys="tiaosi", clean_keys="tiaoshi", has_noise=True, notes="平翘舌：tiaosi -> 调试")
    add(ty, "fuzzy_syllable", "", "我已经把这份简历的排版重新", "", "整理", keys="zenli", clean_keys="zhengli", has_noise=True, notes="平翘+前后鼻：zenli -> 整理")
    add(ty, "fuzzy_syllable", "", "", "", "知道了吗", keys="zidaolema", clean_keys="zhidaolema", has_noise=True, notes="零上下文平翘：zidao -> 知道")
    add(ty, "fuzzy_syllable", "", "明天有", "", "时间吗", keys="sijianma", clean_keys="shijianma", has_noise=True, notes="平翘舌：sijian -> 时间")
    add(ty, "en_typo", "", "我刚刚把最新代码推到", "", "GitHub", keys="gihub", clean_keys="github", has_noise=True, notes="英文漏键：gihub -> GitHub")
    add(ty, "en_typo", "", "我重新优化了一下", "", "Dockerfile", keys="dockerfiel", clean_keys="dockerfile", has_noise=True, notes="英文换位：dockerfiel -> Dockerfile")
    add(ty, "en_typo", "", "这个脚本需要", "", "Python", keys="pythno", clean_keys="python", has_noise=True, notes="英文换位：pythno -> Python")

    # =========================================================================
    # 7. Spatial Touch Coordinates (触屏物理坐标偏移纠错 - 20 cases, right="")
    #    Each case supplies real 2D QWERTY touch points with realistic finger drift
    #    (0.35~0.55 key-units toward adjacent keys), decoded via InputToken::TouchPoint!
    # =========================================================================
    sp = "spatial_touch_coords"
    spatial_specs = [
        ("", "", "你好", "nihao", {1: (0.62, 0.0)}, "零上下文跨界坐标：i偏o(0.62) -> 你好"),
        ("", "", "谢谢", "xiexie", {2: (0.62, 0.0), 5: (0.58, 0.0)}, "零上下文跨界坐标：e偏r -> 谢谢"),
        ("", "", "什么", "shenme", {4: (-0.62, 0.0)}, "零上下文跨界坐标：m偏n(0.62) -> 什么"),
        ("", "", "可以", "keyi", {1: (0.62, 0.0)}, "零上下文跨界坐标：e偏r -> 可以"),
        ("", "", "没有", "meiyou", {4: (0.62, 0.0)}, "零上下文跨界坐标：o偏p -> 没有"),
        ("", "", "现在", "xianzai", {2: (0.62, 0.0)}, "零上下文跨界坐标：a偏s -> 现在"),
        ("", "", "时候", "shihou", {4: (-0.62, 0.0)}, "零上下文跨界坐标：o偏i -> 时候"),
        ("", "", "明天", "mingtian", {1: (0.62, 0.0), 5: (-0.60, 0.0)}, "零上下文双跨界坐标：明天"),
        ("", "", "吃饭", "chifan", {3: (0.62, 0.0)}, "零上下文跨界坐标：f偏g -> 吃饭"),
        ("", "", "上班", "shangban", {5: (-0.62, 0.0)}, "零上下文跨界坐标：b偏v -> 上班"),
        ("", "我明天早上去医院", "体检", "tijian", {1: (0.65, 0.0)}, "前文+跨界坐标：i偏o -> 体检"),
        ("", "晚上一起去", "吃火锅", "chihuoguo", {4: (0.65, 0.0)}, "前文+跨界坐标：u偏i -> 吃火锅"),
        ("", "麻烦把这份文档", "发给我", "fageiwo", {2: (0.65, 0.0)}, "前文+跨界坐标：g偏h -> 发给我"),
        ("", "这个问题已经", "解决了", "jiejuele", {3: (0.65, 0.0)}, "前文+跨界坐标：j偏k -> 解决了"),
        ("", "周末有空一起", "看电影", "kandianying", {4: (0.65, 0.0)}, "前文+跨界坐标：i偏o -> 看电影"),
        ("", "今天天气真的", "很不错", "henbucuo", {3: (0.65, 0.0)}, "前文+跨界坐标：b偏n -> 很不错"),
        ("", "路上小心点", "注意安全", "zhuyianquan", {2: (0.65, 0.0)}, "前文+跨界坐标：u偏i -> 注意安全"),
        ("", "下周三下午", "开会讨论", "kaihuitaolun", {6: (0.65, 0.0)}, "前文+跨界坐标：t偏y -> 开会讨论"),
        (UIA_VSCODE, "这个接口需要", "重新测试", "chongxinceshi", {5: (0.65, 0.0)}, "脏UIA+跨界坐标：x偏c -> 重新测试"),
        ("", "帮我买一杯", "冰美式", "bingmeishi", {4: (-0.65, 0.0)}, "前文+跨界坐标：m偏n -> 冰美式"),
    ]
    for p_txt, l_txt, tgt, ck, drifts, note in spatial_specs:
        add(
            sp, "qwerty_touch_drift", p_txt, l_txt, "", tgt,
            keys=ck, clean_keys=ck, coords=make_touch_coords(ck, drifts),
            has_noise=True, notes=note,
        )

    # =========================================================================
    # 8. Modeless Mixed Chinese-English-Number-Symbol (无模式混输 - 20 cases, right="")
    # =========================================================================
    mx = "mixed_zh_en_num_sym"
    add(mx, "zh_en_tech", "后端计划：用 Rust 重写解码模块并接入 MCP 协议", "下周我想先", "", "用Rust写一个MCP服务", keys="yongrustxieyigemcpfuwu", notes="中英混输：Rust+MCP")
    add(mx, "zh_en_tech", "训练环境：A100 显卡驱动 550+", "记得先", "", "配置CUDA12环境变量", keys="peizhicuda12huanjingbianliang", notes="中英数混输：CUDA12")
    add(mx, "zh_en_tech", "端侧推理：SIMD 加速 INT8 矩阵乘法", "编译发布版时务必", "", "开启AVX2指令集加速", keys="kaiqiavx2zhilingjijiasu", notes="中英数混输：AVX2")
    add(mx, "zh_en_tech", "API 联调：服务端返回 code/msg/data", "前端直接", "", "调用API接口返回JSON", keys="diaoyongapijiekoufanhuijson", notes="中英混输：API+JSON")
    add(mx, "zh_en_tech", "Git 规范：自测通过后合入主分支", "测试全绿了可以", "", "把PR合并到main分支", keys="baprhebingdaomainfenzhi", notes="中英混输：PR+main")
    add(mx, "zh_en_tech", "云原生部署：构建镜像更新集群", "今晚灰度窗口需要", "", "部署Docker容器到K8s", keys="bushudockerrongqidaok8s", notes="中英数混输：Docker+K8s")
    add(mx, "zh_en_tech", "前端调试：Network 和 Performance 面板", "复现不了的话", "", "打开ChromeDevTools调试", keys="dakaichromedevtoolstiaoshi", notes="中英混输：ChromeDevTools")
    add(mx, "zh_en_tech", "数据库分析：统计近30天高消费客户", "我先", "", "用SQL查询top10用户", keys="yongsqlchaxuntop10yonghu", notes="中英数混输：SQL+top10")
    add(mx, "zh_en_tech", "Colab 评测：加载量化权重批量打分", "磁盘空间不够直接", "", "在Colab上跑vLLM推理", keys="zaicolabshangpaovllmtuili", notes="中英混输：Colab+vLLM")
    add(mx, "zh_en_tech", "Qwen4 技术报告：原生支持超长上下文", "实测发现", "", "Qwen4模型支持1M上下文", keys="qwen4moxingzhichi1mshangxiawen", notes="中英数混输：Qwen4+1M")
    add(mx, "zh_en_sym", "Rust 发版流程：同步更新清单版本号", "提交前别忘了", "", "修改Cargo.toml版本号", keys="xiugaicargo.tomlbanbenhao", notes="中英点号：Cargo.toml")
    add(mx, "zh_en_sym", "Python 环境升级", "本地开发环境已经", "", "升级到Python3.13版本", keys="shengjidaopython3.13banben", notes="中英数点号：Python3.13")
    add(mx, "zh_en_num", "Web 后端异常处理", "路由没匹配到时统一", "", "返回HTTP404状态码", keys="fanhuihttp404zhuangtaima", notes="中英数混输：HTTP404")
    add(mx, "zh_en_tech", "编辑器使用心得", "克隆完仓库直接", "", "在VSCode里打开README", keys="zaivscodelidakaireadme", notes="中英混输：VSCode+README")
    add(mx, "zh_en_tech", "单元测试规范", "改完代码先", "", "运行cargo test验证", keys="yunxingcargotestyanzheng", notes="中英命令：cargo test")
    add(mx, "zh_en_tech", "跨框架模型部署", "训练结束后直接", "", "导出ONNX模型文件", keys="daochuonnxmoxingwenjian", notes="中英混输：ONNX")
    add(mx, "zh_en_daily", "", "写完周报记得", "", "导出PDF发到微信群", keys="daochupdffadaoweixinqun", notes="零页面中英：PDF")
    add(mx, "zh_en_daily", "", "车票已经买好了是", "", "明天上午10点的G字头高铁", keys="mingtianshangwu10diandegzitougaotie", notes="零页面中英数：10点+G字头")
    add(mx, "zh_num_sp", "性能测试", "假如你的反应只有", "", "10毫秒", keys="10haomiao", notes="数字混输：10毫秒")
    add(mx, "zh_en_medical", "医院挂号提醒：呼吸内科专家号", "最近一直咳嗽明天去医院拍个", "", "肺部CT", keys="feibuct", notes="医疗中英：肺部CT")

    # =========================================================================
    # 9. Simulated User Dictionary & Anti-Hijack (模拟用户词典与抗错词劫持 - 30 cases)
    #    - 15 anti-hijack: polluted UserProfile has high-count wrong homophone;
    #      3-gram gets hijacked by user dict, AI must rescue the contextually right word!
    #    - 15 positive recall: UserProfile has personal proper nouns / custom phrases;
    #      verifies AI respects valid user words without suppressing them.
    # =========================================================================
    ud = "user_dict_and_antihijack"
    # --- 9A: Polluted User Dictionary Anti-Hijack (15 cases) ---
    add(ud, "user_dict_antihijack", "微信 19:26 医院体检中心提醒：空腹抽血", "我明天早上去医院", "", "做体检",
        keys="zuotijian", user_dict=[{"word": "坐体检", "count": 8}], notes="脏词典抗劫持：坐体检×8 -> 做体检")
    add(ud, "user_dict_antihijack", "架构评审讨论纪要", "我想把模型输出", "", "剥离",
        keys="boli", user_dict=[{"word": "玻璃", "count": 10}], notes="脏词典抗劫持：玻璃×10 -> 剥离")
    add(ud, "user_dict_antihijack", "数据飞轮方案", "先积攒并", "", "收集",
        keys="shouji", user_dict=[{"word": "手机", "count": 12}], notes="脏词典抗劫持：手机×12 -> 收集")
    add(ud, "user_dict_antihijack", UIA_VSCODE, "同时我甚至也想把", "", "单字",
        keys="danzi", user_dict=[{"word": "单子", "count": 10}], notes="脏词典抗劫持：单子×10 -> 单字")
    add(ud, "user_dict_antihijack", UIA_GITHUB, "把你的简历修改为调用这个", "", "接口",
        keys="jiekou", user_dict=[{"word": "借口", "count": 8}], notes="脏词典抗劫持：借口×8 -> 接口")
    add(ud, "user_dict_antihijack", UIA_PS, "你看一下我的", "", "难例",
        keys="nanli", user_dict=[{"word": "男利", "count": 6}], notes="脏词典抗劫持：男利×6 -> 难例")
    add(ud, "user_dict_antihijack", "", "从来不", "", "亏欠",
        keys="kuiqian", user_dict=[{"word": "亏钱", "count": 10}], notes="脏词典抗劫持：亏钱×10 -> 亏欠")
    add(ud, "user_dict_antihijack", "股票交流群：大盘震荡", "别一直", "", "盯盘",
        keys="dingpan", user_dict=[{"word": "定盘", "count": 8}], notes="脏词典抗劫持：定盘×8 -> 盯盘")
    add(ud, "user_dict_antihijack", UIA_VSCODE, "先平再挂吧，我想", "", "连胜",
        keys="liansheng", user_dict=[{"word": "练生", "count": 6}], notes="脏词典抗劫持：练生×6 -> 连胜")
    add(ud, "user_dict_antihijack", "输入法设计讨论", "默认上屏1号", "", "候选",
        keys="houxuan", user_dict=[{"word": "后选", "count": 8}], notes="脏词典抗劫持：后选×8 -> 候选")
    add(ud, "user_dict_antihijack", "", "我", "", "在想",
        keys="zaixiang", user_dict=[{"word": "再想", "count": 10}], notes="脏词典抗劫持：再想×10 -> 在想")
    add(ud, "user_dict_antihijack", "", "哈哈，", "", "答对了",
        keys="daduile", user_dict=[{"word": "打对了", "count": 8}], notes="脏词典抗劫持：打对了×8 -> 答对了")
    add(ud, "user_dict_antihijack", UIA_VSCODE, "桌子上撒了一地的", "", "瓜子壳",
        keys="guazike", user_dict=[{"word": "瓜子客", "count": 6}], notes="脏词典抗劫持：瓜子客×6 -> 瓜子壳")
    add(ud, "user_dict_antihijack", UIA_VSCODE, "我又问他晚上吃什么", "", "夜宵",
        keys="yexiao", user_dict=[{"word": "也小", "count": 8}], notes="脏词典抗劫持：也小×8 -> 夜宵")
    add(ud, "user_dict_antihijack", "高等数学微积分讲义", "这道题直接套用求导", "", "公式",
        keys="gongshi", user_dict=[{"word": "工时", "count": 12}, {"word": "共识", "count": 10}], notes="脏词典抗劫持：工时/共识 -> 公式")
    # --- 9B: Legitimate User Dictionary Recall (15 cases) ---
    add(ud, "user_dict_recall", "", "帮我联系一下", "", "张伟峰",
        keys="zhangweifeng", user_dict=[{"word": "张伟峰", "count": 8}], notes="用户词典人名召回：张伟峰")
    add(ud, "user_dict_recall", "", "我平时用习惯了", "", "小鹤双拼",
        keys="xiaoheshuangpin", user_dict=[{"word": "小鹤双拼", "count": 10}], notes="用户词典专词：小鹤双拼")
    add(ud, "user_dict_recall", "", "今晚一起刷", "", "星穹铁道",
        keys="xingqiongtiedao", user_dict=[{"word": "星穹铁道", "count": 8}], notes="用户词典游戏名：星穹铁道")
    add(ud, "user_dict_recall", "", "这个项目代号叫", "", "青金石",
        keys="qingjinshi", user_dict=[{"word": "青金石", "count": 6}], notes="用户词典代号：青金石")
    add(ud, "user_dict_recall", "", "以后都是", "", "基言米语",
        keys="jiyjmiyu", mode="shuangpin", user_dict=[{"word": "基言米语", "count": 5}], notes="用户词典自造梗双拼：基言米语")
    add(ud, "user_dict_recall", "", "我刚看了", "", "钰子一",
        keys="yuziyi", user_dict=[{"word": "钰子一", "count": 6}], notes="用户词典博主名：钰子一")
    add(ud, "user_dict_recall", "", "把文档发给", "", "纪云舒",
        keys="jiyunshu", user_dict=[{"word": "纪云舒", "count": 7}], notes="用户词典同事名：纪云舒")
    add(ud, "user_dict_recall", "", "测试结果同步给", "", "沈知意",
        keys="shenzhiyi", user_dict=[{"word": "沈知意", "count": 7}], notes="用户词典同事名：沈知意")
    add(ud, "user_dict_recall", "", "今天准备跑一版", "", "端侧小模型",
        keys="duancexiaomoxing", user_dict=[{"word": "端侧小模型", "count": 8}], notes="用户词典术语：端侧小模型")
    add(ud, "user_dict_recall", "", "顺德最好喝的是", "", "毋米粥",
        keys="wumizhou", user_dict=[{"word": "毋米粥", "count": 6}], notes="用户词典美食：毋米粥")
    add(ud, "user_dict_recall", "", "今年最火的梗是", "", "哈基米",
        keys="hajimi", user_dict=[{"word": "哈基米", "count": 9}], notes="用户词典热梗：哈基米")
    add(ud, "user_dict_recall", "", "代码仓库用的是", "", "壁仞科技",
        keys="birenkeji", user_dict=[{"word": "壁仞科技", "count": 6}], notes="用户词典企业名：壁仞科技")
    add(ud, "user_dict_recall", "", "周末自驾去", "", "琼库什台",
        keys="qiongkushitai", user_dict=[{"word": "琼库什台", "count": 5}], notes="用户词典地名：琼库什台")
    add(ud, "user_dict_recall", "", "我买了一台", "", "极氪007GT",
        keys="jike007gt", user_dict=[{"word": "极氪007GT", "count": 5}], notes="用户词典混排专名：极氪007GT")
    add(ud, "user_dict_recall", "", "这个群里最活跃的是", "", "橘子汽水不加冰",
        keys="juziqishuibujiabing", user_dict=[{"word": "橘子汽水不加冰", "count": 5}], notes="用户词典群昵称")

    # =========================================================================
    # 10. Cursor Mid-Sentence Insert (极少数真实光标回插修改 - 5 cases, non-empty `right`)
    # =========================================================================
    cm = "cursor_mid_insert"
    add(cm, "mid_edit", "", "明天一早我要去医院", "，今晚十点以后不能喝水了。", "做体检", keys="zuotijian", notes="回插补词：做体检")
    add(cm, "mid_edit", "", "我们计划先", "，再逐步推广到全组。", "把增量编译缓存跑通", keys="bazengliangbianyihuancunpaotong", notes="回插长短语")
    add(cm, "mid_edit", "", "如果天气不错的话，", "吧", "咱们明早七点半集合", keys="zanmenmingzaoqidianbanjihe", notes="句尾补词")
    add(cm, "mid_edit", "项目组成员：架构师 纪云舒、测试 沈知意", "这个文档一会儿发给", "确认一下", "纪云舒", keys="jiyunshu", notes="回插人名")
    add(cm, "mid_edit", "", "导出的音频记得", "，避免在手机外放时破音。", "把峰值电平限制在负一分贝", keys="bafengzhidianpingxianzhizaifuyifenbei", notes="回插技术条款")

    return cases


def main() -> int:
    parser = argparse.ArgumentParser(description="Build ZIME Phase 3 Golden Eval Benchmark v2 (200 realistic cases)")
    parser.add_argument("--datagen", type=Path, default=DEFAULT_DATAGEN, help="Path to zime_datagen binary")
    parser.add_argument("--top-k", type=int, default=50, help="Top-K coarse candidates to generate from zime-core")
    parser.add_argument("--skip-datagen", action="store_true", help="Only write phase3_golden_raw.jsonl")
    args = parser.parse_args()

    cases = build_raw_cases()
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise SystemExit("ERROR: duplicate case IDs detected")

    with RAW_PATH.open("w", encoding="utf-8", newline="\n") as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    cat_counts: dict[str, int] = defaultdict(int)
    for c in cases:
        cat_counts[c["category"]] += 1

    empty_r = sum(1 for c in cases if not c["right"])
    empty_l = sum(1 for c in cases if not c["left"])
    empty_p = sum(1 for c in cases if not c["page"])
    with_coords = sum(1 for c in cases if c.get("coords"))
    print(f"[build_phase3_eval] Wrote {len(cases)} realistic golden raw cases -> {RAW_PATH}")
    print(f"  Distribution: empty_right={empty_r}/{len(cases)} ({100*empty_r/len(cases):.1f}%) | empty_left={empty_l}/{len(cases)} | empty_page={empty_p}/{len(cases)} | touch_coords={with_coords}")
    for cat, cnt in cat_counts.items():
        print(f"  - {cat:30s}: {cnt}")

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
        "--seed", "20261216",
    ]
    print(f"[build_phase3_eval] Running zime_datagen: {' '.join(cmd)}")
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        return res.returncode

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

    print("\n=== ZIME-CORE 3-GRAM COARSE BASELINE ON GOLDEN EVAL v2 (200 REALISTIC CASES, ZERO USER DICT) ===")
    print(f"{'Category':30s} | {'N':>3s} | {'Top-1':>7s} | {'Top-5':>7s} | {'Top-8':>7s} | {'Top-50':>7s} | {'V_dyn Cov':>9s}")
    print("-" * 88)
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in enriched:
        by_cat[r.get("category", "unknown")].append(r)

    def fmt_row(name: str, items: list[dict]) -> None:
        n = max(1, len(items))
        t1 = sum(1 for x in items if x.get("top1_hit")) * 100.0 / n
        t5 = sum(1 for x in items if x.get("top5_hit")) * 100.0 / n
        t8 = sum(1 for x in items if x.get("target_rank") is not None and x["target_rank"] < 8) * 100.0 / n
        tk = sum(1 for x in items if x.get("top_k_hit")) * 100.0 / n
        vc = sum(1 for x in items if x.get("target_covered_by_vdyn")) * 100.0 / n
        print(f"{name:30s} | {len(items):3d} | {t1:6.1f}% | {t5:6.1f}% | {t8:6.1f}% | {tk:6.1f}% | {vc:8.1f}%")

    for cat in cat_counts:
        fmt_row(cat, by_cat[cat])
    print("-" * 88)
    fmt_row("OVERALL", enriched)

    if len(enriched) != len(cases):
        missing = set(ids) - {r.get("id") for r in enriched}
        print(f"\nWARNING: {len(missing)} cases failed keystroke simulation: {sorted(missing)}")
        return 1

    print(f"\n[build_phase3_eval] Enriched eval v2 ready: {ENRICHED_PATH} ({ENRICHED_PATH.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
