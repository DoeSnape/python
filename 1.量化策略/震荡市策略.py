import baostock as bs
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os

# ===================== 初始化配置 =====================
STOCK_CODE = "sz.000002"  # 宁德时代股票代码
START_DATE = "2024-01-01"
END_DATE = "2025-11-30"
INITIAL_CASH = 500000.0  # 初始账户资金50万
COMMISSION_RATE = 0.0001  # 佣金率0.01%
STAMP_DUTY_RATE = 0.0005  # 印花税0.05%（仅卖出）
MIN_COMMISSION = 5.0  # 最低佣金5元
STD_MULTIPLIER = 1.6  # 1.6个标准差
MA_PERIOD = 20  # 20日均线


# ===================== 工具函数 =====================
def get_baostock_data(code, start_date, end_date, frequency, adjustflag="2"):
    """
    从baostock获取指定频率的行情数据
    :param code: 股票代码
    :param start_date: 开始日期
    :param end_date: 结束日期
    :param frequency: 频率（d=日线，5=5分钟线）
    :param adjustflag: 复权类型（2=前复权）
    :return: 标准化后的DataFrame
    """
    # 登陆baostock
    lg = bs.login()
    if lg.error_code != '0':
        raise Exception(f"登陆失败：{lg.error_msg}")

    # 定义字段
    if frequency == "d":
        fields = "date,close"  # 日线仅取日期、收盘价
    elif frequency == "5":
        fields = "date,time,open,close"  # 5分钟线取日期、时间、开盘价、收盘价
    else:
        raise ValueError("仅支持d（日线）和5（5分钟线）频率")

    # 获取数据
    rs = bs.query_history_k_data_plus(
        code,
        fields,
        start_date=start_date,
        end_date=end_date,
        frequency=frequency,
        adjustflag=adjustflag
    )

    # 转换为DataFrame
    data_list = []
    while (rs.error_code == '0') & rs.next():
        data_list.append(rs.get_row_data())
    df = pd.DataFrame(data_list, columns=rs.fields)

    # 数据类型转换
    if frequency == "d":
        df["date"] = pd.to_datetime(df["date"])
        df["close"] = pd.to_numeric(df["close"], errors="coerce")
    elif frequency == "5":
        df["date"] = pd.to_datetime(df["date"])
        df["time"] = df["time"].str.slice(0, 12)  # 截取时间部分（如20240101095500000→202401010955）
        df["open"] = pd.to_numeric(df["open"], errors="coerce")
        df["close"] = pd.to_numeric(df["close"], errors="coerce")

    # 登出
    bs.logout()

    # 去重、排序
    df = df.dropna(subset=["close"]).sort_values(by=["date", "time"] if frequency == "5" else ["date"]).reset_index(
        drop=True)
    return df


def calculate_technical_indicators(daily_df):
    """
    计算日线技术指标：20日均线、1.6倍20日标准差、布林带上下轨、20天振幅、20天涨跌幅
    :param daily_df: 日线数据DataFrame
    :return: 新增指标后的日线DataFrame
    """
    df = daily_df.copy()

    # 20日均线
    df["ma20"] = df["close"].rolling(window=MA_PERIOD).mean()

    # 20日标准差 & 1.6倍标准差
    df["std20"] = df["close"].rolling(window=MA_PERIOD).std()
    df["1.6_std20"] = df["std20"] * STD_MULTIPLIER

    # 布林带上下轨
    df["boll_up"] = df["ma20"] + df["1.6_std20"]
    df["boll_down"] = df["ma20"] - df["1.6_std20"]

    # 20天振幅（T-19到T-1的振幅）
    df["20d_high"] = df["close"].rolling(window=MA_PERIOD).max().shift(1)  # 前20天最高价（不含当天）
    df["20d_low"] = df["close"].rolling(window=MA_PERIOD).min().shift(1)  # 前20天最低价（不含当天）
    df["20d_amplitude"] = (df["20d_high"] - df["20d_low"]) / df["20d_low"] * 100  # 振幅百分比

    # 20天涨跌幅（T-19到T-1的涨跌幅）
    df["20d_ago_close"] = df["close"].shift(MA_PERIOD)  # 20天前收盘价
    df["20d_return"] = (df["close"].shift(1) - df["20d_ago_close"]) / df["20d_ago_close"] * 100  # 涨跌幅百分比

    # T-1收盘价
    df["prev_close"] = df["close"].shift(1)

    # 前20天最高/最低收盘价（用于交易条件判断）
    df["20d_high_close"] = df["close"].rolling(window=MA_PERIOD).max().shift(1)
    df["20d_low_close"] = df["close"].rolling(window=MA_PERIOD).min().shift(1)

    return df


def backtest_strategy(daily_df, min5_df):
    """
    执行回测策略（删除兜底信号，保留布林带主动信号+T+1+震荡市字段）
    :param daily_df: 带技术指标的日线数据
    :param min5_df: 5分钟线数据
    :return: 回测结果DataFrame
    """
    # 合并日线指标到5分钟数据（按日期匹配）
    daily_indicators = daily_df[["date", "1.6_std20", "boll_up", "boll_down",
                                 "20d_amplitude", "20d_return", "prev_close",
                                 "20d_high_close", "20d_low_close"]].copy()
    min5_df = min5_df.merge(daily_indicators, on="date", how="left")

    # 初始化回测变量
    cash = INITIAL_CASH  # 账户现金
    position = 0  # 持仓数量（股）
    trade_records = []  # 交易记录
    daily_traded = set()  # 记录当天是否已触发过买卖（限制每日最多一次主动交易）
    buy_date = None  # 记录最后一次买入的日期（用于T+1判断）

    # 遍历5分钟数据
    for idx, row in min5_df.iterrows():
        # 跳过无技术指标的行（如2024年1月前20天无MA20）
        if pd.isna(row["boll_up"]) or pd.isna(row["20d_amplitude"]):
            continue

        date = row["date"].date()  # 日期（datetime.date类型）
        t0_realtime = row["close"]  # T0实时价格（5分钟收盘价）
        prev_close = row["prev_close"]  # T-1收盘价

        # 初始化当前行交易信息
        action = ""
        signal = ""
        trade_price = 0.0
        trade_shares = 0
        trade_amount = 0.0
        commission_tax = 0.0

        # ========== 第一步：判断是否为震荡市（可交易） ==========
        # 先判断所有条件是否非空，避免NaN导致判断错误
        non_null_conditions = (
                not pd.isna(row["20d_amplitude"]) and
                not pd.isna(row["20d_return"]) and
                not pd.isna(row["boll_down"]) and
                not pd.isna(row["boll_up"]) and
                not pd.isna(prev_close) and
                not pd.isna(row["20d_high_close"]) and
                not pd.isna(row["20d_low_close"])
        )

        if non_null_conditions:
            is_shock_market = (
                    row["20d_amplitude"] < 20  # 近20天振幅<20%
                    and abs(row["20d_return"]) < 5  # 近20天涨跌幅<5%（绝对值）
                    and (row["boll_down"] < prev_close < row["boll_up"])  # T-1收盘价在布林带内
                    and (prev_close < row["20d_high_close"])  # T-1收盘价<近20天最高收盘价
                    and (prev_close > row["20d_low_close"])  # T-1收盘价>近20天最低收盘价
            )
        else:
            is_shock_market = False  # 指标不全时判定为非震荡市

        # 转换为易读的字符串（是/否）
        is_shock_market_str = "是" if is_shock_market else "否"

        # ========== 第二步：触发交易信号（仅保留布林带主动信号） ==========
        # 先判断是否满足T+1卖出条件：如果有持仓且买入日期≠当天，才允许卖出
        can_sell = (position > 0) and (buy_date is None or buy_date != date)

        # 仅保留震荡市+当日未交易的布林带主动信号
        if is_shock_market and date not in daily_traded:
            # 买入信号：T0实时 < 布林带下轨 且 空仓
            if t0_realtime < row["boll_down"] and position == 0:
                action = "买入"
                signal = "低于boll_down"
            # 卖出信号：T0实时 > 布林带上轨 且 可卖出
            elif t0_realtime > row["boll_up"] and can_sell:
                action = "卖出"
                signal = "高于boll_up"

        # ========== 第三步：执行交易 ==========
        if action == "买入" and position == 0:
            # 计算可买数量（100股整数倍，扣除佣金）
            max_shares = int((cash * (1 - COMMISSION_RATE)) / (t0_realtime * 100)) * 100
            if max_shares <= 0:
                action = ""
                signal = ""
            else:
                trade_shares = max_shares
                trade_price = t0_realtime
                trade_amount = trade_shares * trade_price

                # 计算佣金（最低5元）
                commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                commission_tax = commission  # 买入无印花税

                # 更新账户状态
                cash -= (trade_amount + commission_tax)
                position += trade_shares
                buy_date = date  # 记录买入日期（用于T+1判断）

                # 标记当日已交易
                daily_traded.add(date)

        elif action == "卖出" and can_sell:
            # 卖出全部持仓（100股整数倍）
            trade_shares = position
            trade_price = t0_realtime
            trade_amount = trade_shares * trade_price

            # 计算佣金+印花税
            commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
            stamp_duty = trade_amount * STAMP_DUTY_RATE
            commission_tax = commission + stamp_duty

            # 更新账户状态
            cash += (trade_amount - commission_tax)
            position = 0
            buy_date = None  # 清空买入日期

            # 主动卖出标记当日已交易
            daily_traded.add(date)

        # ========== 第四步：记录交易信息 ==========
        total_asset = cash + position * t0_realtime  # 交易后总资产
        trade_records.append({
            "日期": row["date"].strftime("%Y-%m-%d"),
            "标的": STOCK_CODE,
            "时间": row["time"],
            "T0实时": round(t0_realtime, 2),
            "1.6个标准差": round(row["1.6_std20"], 4) if not pd.isna(row["1.6_std20"]) else "",
            "boll_up": round(row["boll_up"], 2) if not pd.isna(row["boll_up"]) else "",
            "boll_down": round(row["boll_down"], 2) if not pd.isna(row["boll_down"]) else "",
            "20天振幅": round(row["20d_amplitude"], 2) if not pd.isna(row["20d_amplitude"]) else "",
            "近20天涨跌幅": round(row["20d_return"], 2) if not pd.isna(row["20d_return"]) else "",
            "T-1收盘价": round(prev_close, 2) if not pd.isna(prev_close) else "",
            "是否为震荡市": is_shock_market_str,
            "买卖动作": action,
            "信号名称": signal,
            "价格": round(trade_price, 2) if trade_price != 0 else "",
            "交易数": trade_shares,
            "交易金额": round(trade_amount, 2) if trade_amount != 0 else "",
            "交易后持仓数": position,
            "佣金+税费": round(commission_tax, 2) if commission_tax != 0 else "",
            "账户余额": round(cash, 2),
            "交易后总资产": round(total_asset, 2)
        })

    # 转换为DataFrame
    result_df = pd.DataFrame(trade_records)
    return result_df


# ===================== 主执行流程 =====================
if __name__ == "__main__":
    # 1. 获取数据
    print("正在获取日线数据...")
    daily_df = get_baostock_data(STOCK_CODE, START_DATE, END_DATE, "d", adjustflag="2")

    print("正在获取5分钟线数据...")
    min5_df = get_baostock_data(STOCK_CODE, START_DATE, END_DATE, "5", adjustflag="2")

    # 2. 计算技术指标
    print("正在计算技术指标...")
    daily_df = calculate_technical_indicators(daily_df)

    # 3. 执行回测
    print("正在执行回测...")
    result_df = backtest_strategy(daily_df, min5_df)

    # 4. 输出到Excel
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    filename = f"D:/数据{timestamp}.xlsx"

    # 检查D盘是否存在（Windows系统）
    if not os.path.exists("D:/"):
        raise Exception("D盘不存在，请检查路径！")

    # 保存Excel
    result_df.to_excel(filename, index=False, engine="openpyxl")
    print(f"回测完成！结果已保存至：{filename}")

    # 打印回测总结
    final_asset = result_df["交易后总资产"].iloc[-1] if len(result_df) > 0 else INITIAL_CASH
    total_return = (final_asset - INITIAL_CASH) / INITIAL_CASH * 100
    print(f"初始资金：{INITIAL_CASH:.2f} 元")
    print(f"最终总资产：{final_asset:.2f} 元")
    print(f"总收益率：{total_return:.2f}%")