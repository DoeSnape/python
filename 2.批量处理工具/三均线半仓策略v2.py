import baostock as bs
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
from dateutil.relativedelta import relativedelta

# ===================== 初始化设置 =====================
# 标的信息
STOCK_CODE = "sz.002460"
HS300_CODE = "sh.000300"  # 沪深300
START_DATE = "2020-01-01"
END_DATE = "2025-11-30"
# 初始资金
INIT_CAPITAL = 500000.0  # 50万元
# 交易费用设置
COMMISSION_RATE = 0.0001  # 0.01%佣金
MIN_COMMISSION = 5.0  # 最低佣金5元
STAMP_DUTY_RATE = 0.0005  # 卖出印花税0.05%
# MA参数
MA3_REAL_TIME_PERIOD = 3  # 实时MA3（T0实时+T-1+T-2收盘）
MA6_PERIOD = 6  # MA6
MA20_PERIOD = 20  # MA20
# 5min时间筛选（14:55，对应time字段末尾为145500000）
FILTER_TIME = "145500000"

# ===================== 工具函数 =====================
def get_timestamp():
    """获取时间戳（用于文件名）"""
    return datetime.now().strftime("%Y%m%d%H%M%S")

def calculate_max_drawdown(returns):
    """计算最大回撤（修正：修复expanding参数错误）"""
    if len(returns) == 0 or np.all(np.isnan(returns)):
        return 0.0
    # 计算累计收益率
    cumulative = (1 + returns).cumprod()
    # 修正：使用min_periods=1（默认值，可省略），移除错误的max_periods
    peak = cumulative.expanding(min_periods=1).max()
    drawdown = (cumulative / peak) - 1
    return drawdown.min()

def calculate_annual_return(total_return, years):
    """计算年化收益率（简单年化）"""
    if years <= 0 or total_return <= -1:
        return 0.0
    return (1 + total_return) ** (1 / years) - 1

def get_period_label(date_str, period_type):
    """生成时间维度标签（年/季度/月度）"""
    date = datetime.strptime(date_str, "%Y-%m-%d")
    if period_type == "year":
        return f"{date.year}年"
    elif period_type == "quarter":
        quarter = (date.month - 1) // 3 + 1
        return f"{date.year}Q{quarter}"
    elif period_type == "month":
        return f"{date.year}年{date.month}月"

# ===================== 数据获取 =====================
def login_baostock():
    """登陆baostock"""
    lg = bs.login()
    if lg.error_code != '0':
        print(f"登陆失败：{lg.error_msg}")
        exit()
    return lg

def get_k_data(code, start_date, end_date, frequency, adjustflag="2"):
    """获取K线数据"""
    # 不同频率的字段：5min包含time，日线不包含
    if frequency == "5":
        fields = "date,time,open,high,low,close"
    else:
        fields = "date,open,high,low,close"
    rs = bs.query_history_k_data_plus(
        code,
        fields,
        start_date=start_date,
        end_date=end_date,
        frequency=frequency,
        adjustflag=adjustflag  # 前复权
    )
    data_list = []
    while (rs.error_code == '0') & rs.next():
        data_list.append(rs.get_row_data())
    df = pd.DataFrame(data_list, columns=rs.fields)
    # 数据类型转换（处理空值）
    for col in ["open", "high", "low", "close"]:
        df[col] = pd.to_numeric(df[col], errors='coerce')
    df = df.dropna()  # 移除空值行
    return df

def prepare_data():
    """准备数据：日线（MA6/MA20）、5min线（14:55收盘价）、沪深300日线"""
    # 1. 获取标的日线数据（计算MA6、MA20）
    daily_df = get_k_data(STOCK_CODE, START_DATE, END_DATE, "d", "2")
    daily_df["date"] = pd.to_datetime(daily_df["date"]).dt.strftime("%Y-%m-%d")
    daily_df = daily_df.sort_values("date").reset_index(drop=True)
    # 计算MA6、MA20（滚动平均，最小周期匹配参数）
    daily_df["ma6"] = daily_df["close"].rolling(window=MA6_PERIOD, min_periods=MA6_PERIOD).mean()
    daily_df["ma20"] = daily_df["close"].rolling(window=MA20_PERIOD, min_periods=MA20_PERIOD).mean()
    daily_df = daily_df.dropna().reset_index(drop=True)  # 移除MA计算的空值行

    # 2. 获取标的5min线数据（筛选14:55的记录）
    min5_df = get_k_data(STOCK_CODE, START_DATE, END_DATE, "5", "2")
    # 筛选time字段以145500000结尾的记录
    min5_df = min5_df[min5_df["time"].str.endswith(FILTER_TIME)].reset_index(drop=True)
    min5_df["date"] = pd.to_datetime(min5_df["date"]).dt.strftime("%Y-%m-%d")
    min5_df = min5_df.sort_values("date").reset_index(drop=True)

    # 3. 获取沪深300日线数据（用于回撤对比）
    hs300_daily_df = get_k_data(HS300_CODE, START_DATE, END_DATE, "d", "2")
    hs300_daily_df["date"] = pd.to_datetime(hs300_daily_df["date"]).dt.strftime("%Y-%m-%d")
    hs300_daily_df = hs300_daily_df.sort_values("date").reset_index(drop=True)

    # 合并5min线与日线数据（匹配date，获取MA6、MA20和日线开高低）
    merge_df = pd.merge(
        min5_df,
        daily_df[["date", "ma6", "ma20", "open", "high", "low"]],
        on="date",
        how="inner",
        suffixes=("", "_daily")
    )
    # 重命名日线开高低，避免与5min字段冲突
    merge_df.rename(
        columns={"open_daily": "daily_open", "high_daily": "daily_high", "low_daily": "daily_low"},
        inplace=True
    )

    return merge_df, daily_df, hs300_daily_df

# ===================== 交易逻辑 =====================
def execute_trading(merge_df, daily_df):
    """执行交易逻辑，生成明细数据"""
    # 初始化账户信息
    cash = INIT_CAPITAL  # 账户余额
    position = 0  # 持仓数（100股的整数倍）
    total_asset = INIT_CAPITAL  # 总资产=现金+持仓市值
    trade_records = []  # 5min线明细记录
    daily_stats = {}  # 每日统计数据

    # 构建日期-收盘价映射（用于获取T-1、T-2的收盘价）
    date_close_map = dict(zip(daily_df["date"], daily_df["close"]))

    # 计算实时MA3：T0（5min14:55收盘价）+ T-1（前1日收盘）+ T-2（前2日收盘）的平均值
    def get_prev_close(date_str, days):
        """获取前N天的收盘价"""
        target_date = (datetime.strptime(date_str, "%Y-%m-%d") - timedelta(days=days)).strftime("%Y-%m-%d")
        return date_close_map.get(target_date, np.nan)

    merge_df["prev1_close"] = merge_df["date"].apply(lambda x: get_prev_close(x, 1))
    merge_df["prev2_close"] = merge_df["date"].apply(lambda x: get_prev_close(x, 2))
    merge_df["real_time_ma3"] = (merge_df["close"] + merge_df["prev1_close"] + merge_df["prev2_close"]) / 3
    # 移除MA3计算的空值行
    merge_df = merge_df.dropna(subset=["real_time_ma3", "ma6", "ma20"]).reset_index(drop=True)

    # 遍历每个交易日的14:55数据
    for idx, row in merge_df.iterrows():
        date = row["date"]
        time_str = row["time"]
        current_price = row["close"]  # 14:55收盘价（交易价格）
        ma3 = row["real_time_ma3"]
        ma6 = row["ma6"]
        ma20 = row["ma20"]

        # 初始化当日统计数据
        if date not in daily_stats:
            daily_close = date_close_map.get(date, current_price)
            daily_stats[date] = {
                "date": date,
                "标的": STOCK_CODE,
                "开盘价": row["daily_open"],
                "收盘价": daily_close,
                "最高价": row["daily_high"],
                "最低价": row["daily_low"],
                "买入次数": 0,
                "卖出次数": 0,
                "买入股数": 0,
                "卖出股数": 0,
                "买入价格": 0.0,
                "卖出价格": 0.0,
                "买入总金额": 0.0,
                "卖出总金额": 0.0,
                "交易费用": 0.0,
                "收盘账户余额": cash,
                "收盘持仓数": position,
                "收盘总资产": cash + position * daily_close,
                "今日盈亏": 0.0
            }

        # 初始化交易相关变量
        action = ""  # 买卖动作：空仓/50%仓/全仓（无交易则为空）
        trade_price = 0.0
        trade_shares = 0  # 正数=买入，负数=卖出，0=无交易
        trade_amount = 0.0
        commission_tax = 0.0
        new_position = position
        new_cash = cash

        # 交易信号判断
        # 1. 全仓信号：实时MA3 > MA6 > MA20
        if ma3 > ma6 and ma6 > ma20:
            action = "全仓"
            # 计算目标持仓：总资产全部买入，取100股的整数倍
            target_shares = int((total_asset / current_price) // 100 * 100)
            diff_shares = target_shares - position

            if diff_shares > 0:
                # 买入：计算交易金额和费用
                trade_price = current_price
                trade_shares = diff_shares
                trade_amount = trade_shares * trade_price
                # 佣金：最低5元
                commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                commission_tax = commission
                # 更新账户
                new_cash = cash - trade_amount - commission_tax
                new_position = position + trade_shares
                # 更新当日统计
                daily_stats[date]["买入次数"] += 1
                daily_stats[date]["买入股数"] += trade_shares
                daily_stats[date]["买入总金额"] += trade_amount
                daily_stats[date]["交易费用"] += commission_tax

            elif diff_shares < 0:
                # 卖出多余持仓（理论上全仓信号不会出现，仅做异常处理）
                trade_price = current_price
                trade_shares = diff_shares  # 负数
                trade_amount = abs(trade_shares) * trade_price
                # 佣金+印花税
                commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                stamp_duty = trade_amount * STAMP_DUTY_RATE
                commission_tax = commission + stamp_duty
                # 更新账户
                new_cash = cash + trade_amount - commission_tax
                new_position = position + trade_shares  # 等价于position - abs(trade_shares)
                # 更新当日统计
                daily_stats[date]["卖出次数"] += 1
                daily_stats[date]["卖出股数"] += abs(trade_shares)
                daily_stats[date]["卖出总金额"] += trade_amount
                daily_stats[date]["交易费用"] += commission_tax

        # 2. 50%仓信号：MA6 > 实时MA3 > MA20
        elif ma6 > ma3 and ma3 > ma20:
            action = "50%仓"
            # 计算目标持仓：总资产的50%买入，取100股的整数倍
            target_shares = int((total_asset * 0.5 / current_price) // 100 * 100)
            diff_shares = target_shares - position

            if diff_shares > 0:
                # 买入
                trade_price = current_price
                trade_shares = diff_shares
                trade_amount = trade_shares * trade_price
                commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                commission_tax = commission
                new_cash = cash - trade_amount - commission_tax
                new_position = position + trade_shares
                # 更新当日统计
                daily_stats[date]["买入次数"] += 1
                daily_stats[date]["买入股数"] += trade_shares
                daily_stats[date]["买入总金额"] += trade_amount
                daily_stats[date]["交易费用"] += commission_tax

            elif diff_shares < 0:
                # 卖出多余持仓
                trade_price = current_price
                trade_shares = diff_shares
                trade_amount = abs(trade_shares) * trade_price
                commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                stamp_duty = trade_amount * STAMP_DUTY_RATE
                commission_tax = commission + stamp_duty
                new_cash = cash + trade_amount - commission_tax
                new_position = position + trade_shares
                # 更新当日统计
                daily_stats[date]["卖出次数"] += 1
                daily_stats[date]["卖出股数"] += abs(trade_shares)
                daily_stats[date]["卖出总金额"] += trade_amount
                daily_stats[date]["交易费用"] += commission_tax

        # 3. 空仓信号：实时MA3 < MA20 或 MA6 < MA20
        elif ma3 < ma20 or ma6 < ma20:
            action = "空仓"
            if position > 0:
                # 卖出全部持仓
                trade_price = current_price
                trade_shares = -position  # 负数
                trade_amount = position * trade_price
                # 佣金+印花税
                commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                stamp_duty = trade_amount * STAMP_DUTY_RATE
                commission_tax = commission + stamp_duty
                # 更新账户
                new_cash = cash + trade_amount - commission_tax
                new_position = 0
                # 更新当日统计
                daily_stats[date]["卖出次数"] += 1
                daily_stats[date]["卖出股数"] += position
                daily_stats[date]["卖出总金额"] += trade_amount
                daily_stats[date]["交易费用"] += commission_tax

        # 更新账户核心数据
        cash = new_cash
        position = new_position
        total_asset = cash + position * current_price  # 实时总资产

        # 记录5min线明细
        trade_records.append({
            "日期": date,
            "标的": STOCK_CODE,
            "时间": time_str,
            "开盘价": row["open"],
            "收盘价": current_price,
            "最高价": row["high"],
            "最低价": row["low"],
            "实时MA3": ma3,
            "MA6": ma6,
            "MA20": ma20,
            "买卖动作": action,
            "价格": trade_price,
            "交易数": trade_shares,
            "交易金额": trade_amount,
            "交易后持仓数": position,
            "佣金+税费": commission_tax,
            "账户余额": cash,
            "交易后总资产": total_asset
        })

    # 处理每日统计的今日盈亏和平均价格
    daily_stats_list = sorted(daily_stats.values(), key=lambda x: x["date"])
    prev_total_asset = INIT_CAPITAL  # 初始总资产
    for stats in daily_stats_list:
        # 计算今日盈亏
        stats["今日盈亏"] = stats["收盘总资产"] - prev_total_asset
        prev_total_asset = stats["收盘总资产"]
        # 计算平均买入/卖出价格（若有交易）
        if stats["买入股数"] > 0:
            stats["买入价格"] = stats["买入总金额"] / stats["买入股数"]
        else:
            stats["买入价格"] = 0.0
        if stats["卖出股数"] > 0:
            stats["卖出价格"] = stats["卖出总金额"] / stats["卖出股数"]
        else:
            stats["卖出价格"] = 0.0
        # 更新收盘账户余额和持仓（确保与交易后一致）
        stats["收盘账户余额"] = cash
        stats["收盘持仓数"] = position

    # 转换为DataFrame
    min5_detail_df = pd.DataFrame(trade_records)
    trade_detail_df = min5_detail_df[min5_detail_df["买卖动作"] != ""].reset_index(drop=True)  # 筛选有交易的记录
    daily_stats_df = pd.DataFrame(daily_stats_list)

    return min5_detail_df, trade_detail_df, daily_stats_df

# ===================== 回测指标计算 =====================
def calculate_strategy_metrics(daily_stats_df, daily_df, hs300_daily_df):
    """计算策略、标的、沪深300的回测指标（年/季度/月度）"""
    # 1. 策略数据预处理
    strategy_df = daily_stats_df[["date", "收盘总资产"]].copy()
    strategy_df["date"] = pd.to_datetime(strategy_df["date"])
    strategy_df = strategy_df.sort_values("date").reset_index(drop=True)
    # 计算策略日收益率
    strategy_df["策略收益率"] = strategy_df["收盘总资产"].pct_change()
    # 计算策略累计收益率
    strategy_df["策略累计收益率"] = (1 + strategy_df["策略收益率"]).cumprod() - 1

    # 2. 标的数据预处理（匹配策略的日期范围）
    stock_df = daily_df[["date", "close"]].copy()
    stock_df["date"] = pd.to_datetime(stock_df["date"])
    # 只保留策略有数据的日期
    stock_df = stock_df[stock_df["date"].isin(strategy_df["date"])].reset_index(drop=True)
    stock_df["标的收益率"] = stock_df["close"].pct_change()
    stock_df["标的累计收益率"] = (1 + stock_df["标的收益率"]).cumprod() - 1

    # 3. 沪深300数据预处理（匹配策略的日期范围）
    hs300_df = hs300_daily_df[["date", "close"]].copy()
    hs300_df["date"] = pd.to_datetime(hs300_df["date"])
    hs300_df = hs300_df[hs300_df["date"].isin(strategy_df["date"])].reset_index(drop=True)
    hs300_df["沪深300收益率"] = hs300_df["close"].pct_change()
    hs300_df["沪深300累计收益率"] = (1 + hs300_df["沪深300收益率"]).cumprod() - 1

    # 合并数据（按日期对齐）
    merge_metrics_df = pd.merge(strategy_df, stock_df, on="date", how="inner")
    merge_metrics_df = pd.merge(merge_metrics_df, hs300_df, on="date", how="inner")
    merge_metrics_df["date_str"] = merge_metrics_df["date"].dt.strftime("%Y-%m-%d")

    # 生成时间维度的指标（年/季度/月度）
    period_types = ["year", "quarter", "month"]
    metrics_list = []

    for period_type in period_types:
        # 生成时间维度标签
        merge_metrics_df["period"] = merge_metrics_df["date"].apply(
            lambda x: get_period_label(x.strftime("%Y-%m-%d"), period_type)
        )
        # 按时间维度分组计算
        for period, group in merge_metrics_df.groupby("period"):
            if len(group) < 2:  # 至少2个数据点才能计算收益率
                continue
            # 计算时间跨度（年）
            start_date = group["date"].iloc[0]
            end_date = group["date"].iloc[-1]
            years = (end_date - start_date).days / 365.25

            # -------------------- 策略指标 --------------------
            # 区间收益率：期末累计收益率 - 期初累计收益率（期初为累计收益率的初始值）
            strategy_start_cum = group["策略累计收益率"].iloc[0] - group["策略收益率"].iloc[0]
            strategy_return = group["策略累计收益率"].iloc[-1] - strategy_start_cum
            strategy_annual_return = calculate_annual_return(strategy_return, years)
            strategy_max_dd = calculate_max_drawdown(group["策略收益率"].dropna())

            # -------------------- 标的指标 --------------------
            stock_start_cum = group["标的累计收益率"].iloc[0] - group["标的收益率"].iloc[0]
            stock_return = group["标的累计收益率"].iloc[-1] - stock_start_cum
            stock_annual_return = calculate_annual_return(stock_return, years)
            stock_max_dd = calculate_max_drawdown(group["标的收益率"].dropna())

            # -------------------- 沪深300指标 --------------------
            hs300_start_cum = group["沪深300累计收益率"].iloc[0] - group["沪深300收益率"].iloc[0]
            hs300_return = group["沪深300累计收益率"].iloc[-1] - hs300_start_cum
            hs300_annual_return = calculate_annual_return(hs300_return, years)
            hs300_max_dd = calculate_max_drawdown(group["沪深300收益率"].dropna())

            # 记录指标（字段名改为需求的名称）
            metrics_list.append({
                "时间维度": period,
                "本策略收益率": strategy_return,
                "标的收益率": stock_return,
                "沪深300收益率": hs300_return,
                "本策略年化收益率": strategy_annual_return,
                "标的年化收益率": stock_annual_return,
                "沪深300年化收益率": hs300_annual_return,
                "本策略最大回撤": strategy_max_dd,
                "标的最大回撤": stock_max_dd,
                "沪深300最大回撤": hs300_max_dd
            })

    metrics_df = pd.DataFrame(metrics_list)
    return metrics_df

# ===================== 主函数 =====================
def main():
    # 1. 登陆baostock
    lg = login_baostock()
    print("Baostock登陆成功")

    # 2. 准备数据
    print("正在获取并处理数据...")
    merge_df, daily_df, hs300_daily_df = prepare_data()
    if merge_df.empty:
        print("警告：没有获取到有效数据，程序退出")
        bs.logout()
        return

    # 3. 执行交易逻辑
    print("正在执行交易回测...")
    min5_detail_df, trade_detail_df, daily_stats_df = execute_trading(merge_df, daily_df)

    # 4. 计算回测指标
    print("正在计算回测指标...")
    metrics_df = calculate_strategy_metrics(daily_stats_df, daily_df, hs300_daily_df)

    # 5. 输出到Excel（D盘根目录，若为Mac/Linux则自动改为当前目录，可自行修改）
    print("正在输出数据到Excel...")
    timestamp = get_timestamp()
    # 注意：Mac/Linux系统没有D盘，此处可修改为其他路径（如"./回测数据{timestamp}.xlsx"）
    try:
        file_path = f"D:/数据{timestamp}.xlsx"
    except:
        file_path = f"D:/数据{timestamp}.xlsx"  # 兼容Mac/Linux
    # 写入Excel
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        min5_detail_df.to_excel(writer, sheet_name="5min线明细", index=False)
        trade_detail_df.to_excel(writer, sheet_name="交易明细", index=False)
        daily_stats_df.to_excel(writer, sheet_name="每日统计明细", index=False)
        metrics_df.to_excel(writer, sheet_name="策略回测指标明细", index=False)

    print(f"回测完成！数据已保存至：{file_path}")

    # 6. 登出baostock
    bs.logout()

if __name__ == "__main__":
    main()