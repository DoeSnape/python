import baostock as bs
import pandas as pd
import numpy as np
from datetime import datetime
import warnings

warnings.filterwarnings('ignore')

# ====================== 1. 全局参数配置 ======================
STOCK_CODE = "sz.000002"  # 万科A代码
STOCK_NAME = "万科A"
HS300_CODE = "sh.000300"  # 沪深300代码
START_DATE = "2010-01-01"
END_DATE = "2025-11-30"
INIT_CAPITAL = 500000.0  # 初始资金
COMMISSION_RATE = 0.0001  # 佣金率0.01%
MIN_COMMISSION = 5.0  # 最低佣金5元
STAMP_DUTY_RATE = 0.0005  # 印花税0.05%（仅卖出）
ADJUST_FLAG = "2"  # 前复权


# ====================== 2. 数据获取函数 ======================
def login_baostock():
    """登陆baostock"""
    lg = bs.login()
    if lg.error_code != '0':
        print(f"登陆失败：{lg.error_msg}")
        exit()
    print("登陆成功")
    return lg


def get_daily_data(code, start_date, end_date, adjust_flag):
    """获取日线数据（前复权）"""
    fields = "date,open,high,low,close,volume,adjustflag"
    rs = bs.query_history_k_data_plus(
        code, fields,
        start_date=start_date, end_date=end_date,
        frequency="d", adjustflag=adjust_flag
    )
    data_list = []
    while (rs.error_code == '0') & rs.next():
        data_list.append(rs.get_row_data())
    df = pd.DataFrame(data_list, columns=rs.fields)
    # 数据类型转换
    for col in ['open', 'high', 'low', 'close']:
        df[col] = pd.to_numeric(df[col])
    df['date'] = pd.to_datetime(df['date']).dt.date
    df = df.sort_values('date').reset_index(drop=True)
    return df


def get_5min_data(code, start_date, end_date, adjust_flag):
    """获取5分钟数据，筛选14:55的记录"""
    fields = "date,time,open,high,low,close"
    rs = bs.query_history_k_data_plus(
        code, fields,
        start_date=start_date, end_date=end_date,
        frequency="5", adjustflag=adjust_flag
    )
    data_list = []
    while (rs.error_code == '0') & rs.next():
        data_list.append(rs.get_row_data())
    df = pd.DataFrame(data_list, columns=rs.fields)
    if df.empty:
        return df
    # 数据类型转换
    for col in ['open', 'high', 'low', 'close']:
        df[col] = pd.to_numeric(df[col])
    df['date'] = pd.to_datetime(df['date']).dt.date
    df['time'] = df['time'].astype(str)
    # 筛选14:55的记录（时间格式：20200102095500000 → 截取第9-12位为时间）
    df['time_short'] = df['time'].str.slice(8, 12)  # 提取HHMM
    df = df[df['time_short'] == '1455'].reset_index(drop=True)
    df = df.drop('time_short', axis=1)
    return df


# ====================== 3. 技术指标计算 ======================
def calculate_ma(df_daily, date, ma_period):
    """计算指定日期的N日均线（包含当前日期）"""
    # 获取该日期及之前的ma_period个交易日数据
    df_filter = df_daily[df_daily['date'] <= date].tail(ma_period)
    if len(df_filter) < ma_period:
        return np.nan
    return df_filter['close'].mean()


def calculate_real_time_ma3(df_5min, df_daily, current_date):
    """计算实时MA3：T0实时（14:55收盘价）+T-1收盘+T-2收盘的平均值"""
    # 获取T0实时价格（14:55收盘价）
    t0_price = df_5min[df_5min['date'] == current_date]['close'].values
    if len(t0_price) == 0:
        return np.nan
    t0_price = t0_price[0]

    # 获取T-1和T-2的收盘价
    df_daily_filter = df_daily[df_daily['date'] < current_date].sort_values('date')
    if len(df_daily_filter) < 2:
        return np.nan
    t1_price = df_daily_filter.iloc[-1]['close']
    t2_price = df_daily_filter.iloc[-2]['close']

    return (t0_price + t1_price + t2_price) / 3


# ====================== 4. 回测核心逻辑 ======================
def backtest():
    # 1. 登陆baostock并获取数据
    lg = login_baostock()
    print("获取日线数据...")
    df_stock_daily = get_daily_data(STOCK_CODE, START_DATE, END_DATE, ADJUST_FLAG)
    df_hs300_daily = get_daily_data(HS300_CODE, START_DATE, END_DATE, ADJUST_FLAG)
    print("获取5分钟数据...")
    df_5min = get_5min_data(STOCK_CODE, START_DATE, END_DATE, ADJUST_FLAG)

    # 2. 初始化回测变量
    trade_dates = sorted(df_5min['date'].unique())  # 有5分钟数据的交易日
    cash = INIT_CAPITAL  # 现金余额
    position = 0  # 持仓股数
    total_asset = INIT_CAPITAL  # 总资产（现金+持仓市值）
    prev_total_asset = INIT_CAPITAL  # 昨日总资产（用于计算当日盈亏）

    # 存储5分钟明细和交易明细
    min5_detail = []
    trade_detail = []
    # 存储每日统计数据
    daily_stats = []

    # 3. 逐交易日执行回测
    for idx, current_date in enumerate(trade_dates):
        print(f"处理日期：{current_date}")

        # ---------- 3.1 获取当日数据 ----------
        # 5分钟数据（14:55）
        min5_data = df_5min[df_5min['date'] == current_date].iloc[0]
        # 日线数据
        daily_data = df_stock_daily[df_stock_daily['date'] == current_date]
        if daily_data.empty:
            continue
        daily_data = daily_data.iloc[0]

        # ---------- 3.2 计算技术指标 ----------
        # 实时MA3
        real_time_ma3 = calculate_real_time_ma3(df_5min, df_stock_daily, current_date)
        # MA6和MA20（当日的6日、20日均线）
        ma6 = calculate_ma(df_stock_daily, current_date, 6)
        ma20 = calculate_ma(df_stock_daily, current_date, 20)

        # 跳过指标计算不完整的日期
        if np.isnan(real_time_ma3) or np.isnan(ma6) or np.isnan(ma20):
            # 记录无交易的明细
            min5_detail.append({
                '日期': current_date,
                '标的': STOCK_NAME,
                '时间': min5_data['time'],
                '开盘价': min5_data['open'],
                '收盘价': min5_data['close'],
                '最高价': min5_data['high'],
                '最低价': min5_data['low'],
                '实时MA3': np.nan,
                'MA6': np.nan,
                'MA20': np.nan,
                '买卖动作': '',
                '价格': np.nan,
                '交易数': 0,
                '交易金额': 0.0,
                '交易后持仓数': position,
                '佣金+税费': 0.0,
                '账户余额': cash,
                '交易后总资产': total_asset
            })
            continue

        # ---------- 3.3 判断交易信号 ----------
        action = ""  # 买卖动作：空仓/50%仓/全仓
        price = min5_data['close']  # 交易价格（14:55收盘价）
        trade_shares = 0  # 交易股数（正为买入，负为卖出）
        trade_amount = 0.0  # 交易金额
        fee_tax = 0.0  # 佣金+税费

        # 信号判断
        full_pos_flag = (real_time_ma3 > ma6) and (ma6 > ma20)
        half_pos_flag = (ma6 > real_time_ma3) and (real_time_ma3 > ma20)
        empty_pos_flag = (real_time_ma3 < ma20) or (ma6 < ma20)

        # ---------- 3.4 执行交易（A股为100股的整数倍） ----------
        if full_pos_flag:
            # 全仓：买入至满仓
            max_possible_shares = int((cash * 1.0) / (price * 100)) * 100  # 100股整数倍
            if max_possible_shares > 0:
                action = "买入（全仓）"
                trade_shares = max_possible_shares - position  # 需要买入的股数
                if trade_shares > 0:
                    # 计算买入费用
                    trade_amount = trade_shares * price
                    commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                    fee_tax = commission
                    # 更新现金和持仓
                    cash -= (trade_amount + fee_tax)
                    position += trade_shares
                else:
                    action = ""  # 已全仓，无需操作
            else:
                action = ""
        elif half_pos_flag:
            # 50%仓：调整至当前总资产的50%市值
            target_asset = total_asset * 0.5  # 目标持仓市值
            target_shares = int(target_asset / (price * 100)) * 100  # 目标持仓股数
            trade_shares = target_shares - position
            if trade_shares > 0:
                # 买入
                action = "买入（50%仓）"
                trade_amount = trade_shares * price
                commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                fee_tax = commission
                cash -= (trade_amount + fee_tax)
                position += trade_shares
            elif trade_shares < 0:
                # 卖出（部分）
                action = "卖出（50%仓）"
                trade_shares = abs(trade_shares)
                trade_amount = trade_shares * price
                commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                stamp_duty = trade_amount * STAMP_DUTY_RATE
                fee_tax = commission + stamp_duty
                cash += (trade_amount - fee_tax)
                position -= trade_shares
            else:
                action = ""
        elif empty_pos_flag:
            # 空仓：卖出全部持仓
            if position > 0:
                action = "卖出（空仓）"
                trade_shares = position
                trade_amount = trade_shares * price
                commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                stamp_duty = trade_amount * STAMP_DUTY_RATE
                fee_tax = commission + stamp_duty
                cash += (trade_amount - fee_tax)
                trade_shares = -trade_shares  # 标记为卖出
                position = 0
            else:
                action = ""
        else:
            action = ""

        # ---------- 3.5 更新总资产 ----------
        total_asset = cash + position * price  # 交易后总资产
        current_total_asset = cash + position * daily_data['close']  # 收盘总资产（用日线收盘价）

        # ---------- 3.6 记录5分钟明细 ----------
        min5_detail.append({
            '日期': current_date,
            '标的': STOCK_NAME,
            '时间': min5_data['time'],
            '开盘价': min5_data['open'],
            '收盘价': min5_data['close'],
            '最高价': min5_data['high'],
            '最低价': min5_data['low'],
            '实时MA3': round(real_time_ma3, 4),
            'MA6': round(ma6, 4),
            'MA20': round(ma20, 4),
            '买卖动作': action,
            '价格': price if action else np.nan,
            '交易数': trade_shares if action else 0,
            '交易金额': abs(trade_shares * price) if action else 0.0,
            '交易后持仓数': position,
            '佣金+税费': fee_tax if action else 0.0,
            '账户余额': cash,
            '交易后总资产': total_asset
        })

        # ---------- 3.7 记录交易明细（有交易时） ----------
        if action:
            trade_detail.append({
                '日期': current_date,
                '标的': STOCK_NAME,
                '时间': min5_data['time'],
                '买卖动作': action,
                '价格': price,
                '交易数': trade_shares,
                '交易金额': abs(trade_shares * price),
                '佣金+税费': fee_tax,
                '交易后持仓数': position,
                '账户余额': cash,
                '交易后总资产': total_asset
            })

        # ---------- 3.8 统计每日数据 ----------
        # 计算当日交易统计
        buy_count = 1 if "买入" in action else 0
        sell_count = 1 if "卖出" in action else 0
        buy_shares = trade_shares if "买入" in action else 0
        sell_shares = abs(trade_shares) if "卖出" in action else 0
        buy_price = price if "买入" in action else np.nan
        sell_price = price if "卖出" in action else np.nan
        buy_amount = trade_shares * price if "买入" in action else 0.0
        sell_amount = abs(trade_shares * price) if "卖出" in action else 0.0
        today_fee = fee_tax
        today_profit = current_total_asset - prev_total_asset  # 当日盈亏

        daily_stats.append({
            '日期': current_date,
            '标的': STOCK_NAME,
            '开盘价': daily_data['open'],
            '收盘价': daily_data['close'],
            '最高价': daily_data['high'],
            '最低价': daily_data['low'],
            '买入次数': buy_count,
            '卖出次数': sell_count,
            '买入股数': buy_shares,
            '卖出股数': sell_shares,
            '买入价格': buy_price,
            '卖出价格': sell_price,
            '买入总金额': buy_amount,
            '卖出总金额': sell_amount,
            '交易费用（佣金+税费）': today_fee,
            '收盘账户余额': cash,
            '收盘持仓数': position,
            '收盘总资产': current_total_asset,
            '今日盈亏': today_profit
        })

        # 更新昨日总资产
        prev_total_asset = current_total_asset

    # 4. 关闭baostock连接
    bs.logout()

    # 5. 转换为DataFrame
    df_min5_detail = pd.DataFrame(min5_detail)
    df_trade_detail = pd.DataFrame(trade_detail)
    df_daily_stats = pd.DataFrame(daily_stats)

    # ====================== 5. 策略指标计算（年/季度/月度） ======================
    def calculate_max_drawdown(asset_series):
        """计算最大回撤"""
        max_price = asset_series.expanding().max()
        drawdown = (asset_series - max_price) / max_price
        return drawdown.min() * 100  # 百分比

    def calculate_cumulative_return(asset_series):
        """计算累计收益率"""
        return (asset_series.iloc[-1] / asset_series.iloc[0] - 1) * 100  # 百分比

    # 处理日期格式
    df_daily_stats['日期'] = pd.to_datetime(df_daily_stats['日期'])
    df_stock_daily['date'] = pd.to_datetime(df_stock_daily['date'])
    df_hs300_daily['date'] = pd.to_datetime(df_hs300_daily['date'])

    # 合并数据（策略、标的、沪深300）
    df_merge = df_daily_stats[['日期', '收盘总资产']].rename(columns={'收盘总资产': '策略资产'})
    df_merge = pd.merge(df_merge, df_stock_daily[['date', 'close']], left_on='日期', right_on='date', how='left')
    df_merge = pd.merge(df_merge, df_hs300_daily[['date', 'close']], left_on='date', right_on='date', how='left',
                        suffixes=('_股票', '_沪深300'))
    df_merge = df_merge.drop('date', axis=1).fillna(method='ffill')

    # 计算标的和沪深300的累计资产（初始资金为INIT_CAPITAL）
    df_merge['股票资产'] = INIT_CAPITAL * (df_merge['close_股票'] / df_merge['close_股票'].iloc[0])
    df_merge['沪深300资产'] = INIT_CAPITAL * (df_merge['close_沪深300'] / df_merge['close_沪深300'].iloc[0])

    # 生成时间维度（年、季度、月度）
    df_merge['年'] = df_merge['日期'].dt.strftime('%Y年')
    df_merge['季度'] = df_merge['日期'].dt.to_period('Q').astype(str).str.replace('Q', 'Q')
    df_merge['月度'] = df_merge['日期'].dt.strftime('%Y年%m月')

    # 存储策略指标
    strategy_metrics = []

    # 按年统计
    for year in df_merge['年'].unique():
        df_year = df_merge[df_merge['年'] == year]
        # 计算指标
        strategy_return = calculate_cumulative_return(df_year['策略资产'])
        strategy_mdd = calculate_max_drawdown(df_year['策略资产'])
        stock_return = calculate_cumulative_return(df_year['股票资产'])
        stock_mdd = calculate_max_drawdown(df_year['股票资产'])
        hs300_return = calculate_cumulative_return(df_year['沪深300资产'])
        hs300_mdd = calculate_max_drawdown(df_year['沪深300资产'])
        strategy_metrics.append({
            '时间维度': year,
            '本策略累计收益率': round(strategy_return, 2),
            '本策略最大回撤': round(strategy_mdd, 2),
            '标的累计收益率': round(stock_return, 2),
            '标的最大回撤': round(stock_mdd, 2),
            '沪深300累计收益率': round(hs300_return, 2),
            '沪深300最大回撤': round(hs300_mdd, 2)
        })

    # 按季度统计
    for quarter in df_merge['季度'].unique():
        df_quarter = df_merge[df_merge['季度'] == quarter]
        strategy_return = calculate_cumulative_return(df_quarter['策略资产'])
        strategy_mdd = calculate_max_drawdown(df_quarter['策略资产'])
        stock_return = calculate_cumulative_return(df_quarter['股票资产'])
        stock_mdd = calculate_max_drawdown(df_quarter['股票资产'])
        hs300_return = calculate_cumulative_return(df_quarter['沪深300资产'])
        hs300_mdd = calculate_max_drawdown(df_quarter['沪深300资产'])
        strategy_metrics.append({
            '时间维度': quarter,
            '本策略累计收益率': round(strategy_return, 2),
            '本策略最大回撤': round(strategy_mdd, 2),
            '标的累计收益率': round(stock_return, 2),
            '标的最大回撤': round(stock_mdd, 2),
            '沪深300累计收益率': round(hs300_return, 2),
            '沪深300最大回撤': round(hs300_mdd, 2)
        })

    # 按月度统计
    for month in df_merge['月度'].unique():
        df_month = df_merge[df_merge['月度'] == month]
        strategy_return = calculate_cumulative_return(df_month['策略资产'])
        strategy_mdd = calculate_max_drawdown(df_month['策略资产'])
        stock_return = calculate_cumulative_return(df_month['股票资产'])
        stock_mdd = calculate_max_drawdown(df_month['股票资产'])
        hs300_return = calculate_cumulative_return(df_month['沪深300资产'])
        hs300_mdd = calculate_max_drawdown(df_month['沪深300资产'])
        strategy_metrics.append({
            '时间维度': month,
            '本策略累计收益率': round(strategy_return, 2),
            '本策略最大回撤': round(strategy_mdd, 2),
            '标的累计收益率': round(stock_return, 2),
            '标的最大回撤': round(stock_mdd, 2),
            '沪深300累计收益率': round(hs300_return, 2),
            '沪深300最大回撤': round(hs300_mdd, 2)
        })

    df_strategy_metrics = pd.DataFrame(strategy_metrics)

    # ====================== 6. 输出到Excel ======================
    # 生成时间戳
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    output_path = f"D:/回测数据{timestamp}.xlsx"

    # 写入Excel
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        df_min5_detail.to_excel(writer, sheet_name='5min线明细', index=False)
        df_trade_detail.to_excel(writer, sheet_name='交易明细', index=False)
        df_daily_stats.to_excel(writer, sheet_name='每日统计明细', index=False)
        df_strategy_metrics.to_excel(writer, sheet_name='策略回测指标明细', index=False)

    print(f"\n回测完成！结果已保存至：{output_path}")
    return df_min5_detail, df_trade_detail, df_daily_stats, df_strategy_metrics


# ====================== 执行回测 ======================
if __name__ == "__main__":
    min5_detail, trade_detail, daily_stats, strategy_metrics = backtest()