"""跨策略的参数快照。调用端传入版本，返回独立、可 JSON 序列化的字典。"""
from copy import deepcopy
from dataclasses import asdict

from functools import lru_cache

RAW_SCORE = {
    'volume_rally': '急拉涨幅35、速度15、放量25、均价抬升15、最小均价溢价10，分项封顶',
    'bottom_surge': '量能、分钟速度和低位加权，权重见筛选快照',
    'bottom_volume_board': '首板放量倍数', 'market_regime_strategy': '多窗口加权贡献 × 100',
    'railroad_strategy': 'RPS120 + RPS250', 'weak_to_strong': '近十日涨停次数',
    'conditional_strength': '三态调和均值', 'offensive_intraday': '窗口脉冲与末日强度加权',
    'tiger_capture': 'B 日涨幅', 'tiger_strategy': 'B/A 成交量比',
    'index_rebound': {'抗跌':20, '拉升':25, '斜率':25, '超额':20, '量比':10},
}
SCORES = {
    'support': dict(缩量=35, 支撑=25, 收盘位置=20, 二十日涨幅=20),
    'rail': dict(RPS=40, 贴线=35, 回撤=25, 均线乖离上限=.15),
    'moderate': dict(原始强度=40, 二十日涨幅=35, 五日涨幅=25, 二十日涨幅上限=.25),
    'base': dict(低点抬升=35, 维持量=30, 底部位置=35, 要求抬升=True),
    'gap': dict(高开=40, 量比=30, 板数=30, 高开上限百分数=4, 近十日板数上限=3),
    'auction': dict(高开=40, 量比=30, 板数=30),
}


@lru_cache(maxsize=None)
def heat_spec(key, strict):
    tiger = key.startswith('tiger')
    limit = {'railroad_strategy':.35, 'market_regime_strategy':.20, 'conditional_strength':.10}.get(key,.25)
    result = dict(二十日涨幅上限=limit, 六十日涨幅上限=1. if key=='railroad_strategy' else .6,
                  量比上限=2.5 if tiger else 2., 五日涨幅上限=None,
                  形态=25, 二十日涨幅=25, 量比=20, 五日涨幅=15, 波动=15)
    if strict:
        result.update(五日涨幅上限=.15 if tiger else .06, 量比上限=2. if tiger else 1.1)
    if key=='weak_to_strong':
        result.update(近十日板数上限=3, 高开上限百分数=5)
    return result


@lru_cache(maxsize=None)
def rank_spec(key, tag):
    result = dict(形态=35, 稳定=30, 短涨幅=20, 二十日涨幅=15)
    tiger = key.startswith('tiger')
    if tag=='P2':
        result.update(波动上限百分数=4.5 if tiger else 3, 短涨幅上限百分数=6, 二十日涨幅上限百分数=25)
    if tag=='P3':
        result.update(指数均线=20, 理想量比=1.5 if tiger else .8, 量比分=20, P1比例=.8)
    if tag in ('P4','P5'):
        result.update(原始分=60, P1比例=.4)
    if tag=='P5':
        result.update(振幅倍数=1.5, 收盘分位=.25, 下行波动分=30, P4比例=.7)
    return result


@lru_cache(maxsize=None)
def pulse_weights(pattern, turnover_score):
    if pattern=='三日累计':
        return dict(排序='三日强度之和除以三，无脉冲日记零',强日要求='至少一天连续双脉冲')
    if pattern=='日内连续':
        return dict(当日=.35, 双脉冲=25, 频率=20, 留存=10, 低换手=10)
    shape = dict(前日=.9) if pattern=='横盘' else dict(当日=.5,前日=.25,加速=15)
    return {**shape, '前置量':10, '基础比例':.85 if turnover_score else 1,
            '低换手':15 if turnover_score else None}


def score_spec(key, tag, style):
    if style=='rank':
        return rank_spec(key, tag)
    if style in ('active', 'balanced'):
        return dict(R2a=heat_spec(key, False), 活跃分="50 × (min(振幅中位数 / 5%, 1) + min(强涨日数 / 4, 1))",
                    合成="R2a × (1 − 活跃权重) + 活跃分 × 活跃权重")
    if style in ('cool','reset'):
        return heat_spec(key,style=='reset')
    if style=='short':
        from .strategies.offensive_intraday.short import DAY, CONFIGS
        cfg=CONFIGS[tag]
        if hasattr(cfg,'rules'):
            return dict(单波分项=['净涨幅','整段量倍数','上涨分钟量占比','波内抗跌','末端留存','确认期留存'],
                        日强度='单波平均分 × 0.8 + 次数分 × 0.2',
                        榜单='原始日强度 × 0.9 + 低换手奖励 10 分' if cfg.pattern=='日内连续' else '连续三日的日强度均值')
        return {**pulse_weights(cfg.pattern,cfg.turnover_score), '单日脉冲':asdict(DAY)}
    return SCORES.get(style,RAW_SCORE.get(key))


def reference_parameters(strategy):
    config = dict(lookback=strategy.lookback_days)
    if strategy.defaults:
        config.update(条件=deepcopy(strategy.params), 强度字段=strategy.score_field)
    else:
        config.update(条件={k:v for k,v in vars(strategy).items() if not k.startswith('_') and k!='params'},
                      强度字段='距窗口最高收盘的比例' if strategy.name=='fifty_two_week_high' else '超额动量')
    return config


def snapshot(key, version, *, supplement=False):
    """历史参数以当时导出为准。仅在一次性审核过的旧批次上补录原算法常量。"""
    tag,style = version['tag'], version['style']
    if style=='tiger':
        from .tiger import PARAMS
        return deepcopy(PARAMS[tag])
    config=deepcopy(version['config'])
    if supplement:
        from .astra import PARAMETERS
        from .strategies.registry import get_strategy
        if style=='astra':
            config={**deepcopy(PARAMETERS[key][tag]), **config}
        elif key not in RAW_SCORE:
            config={**reference_parameters(get_strategy(key)), **config}
            if key=='ref_new_stock_drawdown':
                config['校验上市日']=tag=='S2'
    result={'筛选':config, '排序':{'算法':tag if style=='rank' else style, '去重交易日':version['cooldown']}}
    if style!='astra' and key in RAW_SCORE:
        result['排序']['评分规则']=deepcopy(score_spec(key,tag,style))
    if version.get('exit_rule'):
        result['退出']=version['exit_rule']
    return result

