import baostock as bs
import  pandas as pd
import numpy as np
from datetime import datetime, timedelta
import warnings
import os
warnings.filterwarnings('ignore')

# ====================== 初始化参数 ======================
STOCK_CODE = "sz.300750"  # 宁德时代
START_DATE = "2024-01-01"
END_DATE = "2025-11-30"
INITIAL_CAPITAL = 100000.0  # 初始资金
COMMISSION_RATE = 0.0001  # 佣金率0.01%
MIN_COMMISSION = 5.0  # 最低佣金5元
STAMP_DUTY_RATE = 0.0005  # 印花税0.05%

# 策略名称
STRATEGY_NAME = "MA3-MA6-MA20策略"

# Excel输出路径（指定地址 + 文件名）
OUTPUT_DIR = r"C:\Users\doe\Desktop\output"
OUTPUT_FILENAME = "backtest_result.xlsx"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, OUTPUT_FILENAME)

# ====================== 工具函数 ======================
def get_baostock_data(code, start_date, end_date, data_type="d"):
    """
    获取baostock数据
    data_type: d-日线, 5-5分钟线（注意：5分钟线格式为'5m'，baostock的5分钟线需要指定周期）
    """
    lg = bs.login()
    if lg.error_code != '0':
        print(f"登录失败：{lg.error_msg}")
        return None

    try:
        if data_type == "d":
            # 日线数据
            rs = bs.query_history_k_data_plus(
                code,
                "date,code,open,close,high,low,volume",
                start_date=start_date,
                end_date=end_date,
                frequency="d",
                adjustflag="3"  # 不复权
            )
        elif data_type == "5m":
            # 5分钟线数据（baostock的5分钟线频率为5，且仅支持最近一定时间）
            rs = bs.query_history_k_data_plus(
                code,
                "date,time,code,open,close,high,low,volume",
                start_date=start_date,
                end_date=end_date,
                frequency="5",
                adjustflag="3"
            )
        else:
            print("不支持的数据类型")
            return None

        data_list = []
        while (rs.error_code == '0') & rs.next():
            data_list.append(rs.get_row_data())
        
        # 构造DataFrame
        if data_type == "d":
            columns = ["date", "code", "open", "close", "high", "low", "volume"]
        else:
            columns = ["date", "time", "code", "open", "close", "high", "low", "volume"]
        
        if not data_list:
            print(f"{data_type}数据为空")
            return pd.DataFrame(columns=columns)
        
        df = pd.DataFrame(data_list, columns=columns)
        
        # 数据类型转换
        for col in ["open", "close", "high", "low", "volume"]:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        
        # 处理5分钟线的时间格式（baostock返回的time可能是纯数字，如093000）
        if data_type == "5m":
            df["time"] = df["time"].apply(lambda x: f"{x[:2]}:{x[2:4]}:{x[4:]}" if len(x) == 6 else x)
        
        # 去重和排序
        sort_cols = ["date", "time"] if data_type == "5m" else ["date"]
        df = df.dropna().sort_values(by=sort_cols).reset_index(drop=True)
        return df

    finally:
        bs.logout()

def calculate_ma(df, ma_periods):
    """计算均线（日线）"""
    df = df.copy()
    for period in ma_periods:
        df[f"MA{period}"] = df["close"].rolling(window=period).mean()
    return df

def get_prev_trading_date(current_date, date_list):
    """获取前一个交易日的日期"""
    date_list = sorted([pd.to_datetime(d).date() for d in date_list])
    current_date_obj = pd.to_datetime(current_date).date()
    if current_date_obj not in date_list:
        return None
    idx = date_list.index(current_date_obj)
    return date_list[idx-1].strftime("%Y-%m-%d") if idx > 0 else None

def calculate_real_time_ma3(row, daily_close_dict):
    """计算实时MA3：T0实时（5min收盘价）+T-1收盘+T-2收盘 的平均值"""
    current_date = row["date"]
    t0_price = row["close"]  # 5min的收盘价
    
    # 获取所有交易日日期
    trade_dates = list(daily_close_dict.keys())
    # 转换为datetime便于比较
    trade_dates_dt = [pd.to_datetime(d) for d in trade_dates]
    current_date_dt = pd.to_datetime(current_date)
    
    # 找到T-1和T-2的交易日
    prev_dates = [d for d in trade_dates_dt if d < current_date_dt]
    if len(prev_dates) < 2:
        # 不足两个前交易日，返回NaN
        return np.nan
    t1_date = prev_dates[-1].strftime("%Y-%m-%d")
    t2_date = prev_dates[-2].strftime("%Y-%m-%d")
    
    # 获取T-1和T-2的收盘价
    t1_price = daily_close_dict.get(t1_date, np.nan)
    t2_price = daily_close_dict.get(t2_date, np.nan)
    
    # 计算实时MA3（过滤NaN）
    prices = [p for p in [t0_price, t1_price, t2_price] if not np.isnan(p)]
    if len(prices) < 3:
        return np.nan
    ma3 = np.mean(prices)
    return ma3

def calculate_max_consecutive_loss_days(returns):
    """计算最大连续亏损天数"""
    loss_days = 0
    max_loss_days = 0
    for ret in returns:
        if ret < 0:
            loss_days += 1
            max_loss_days = max(max_loss_days, loss_days)
        else:
            loss_days = 0
    return max_loss_days

def backtest_strategy():
    """核心回测逻辑"""
    # 1. 获取数据
    print("获取日线数据...")
    daily_df = get_baostock_data(STOCK_CODE, START_DATE, END_DATE, data_type="d")
    if daily_df is None or daily_df.empty:
        print("日线数据获取失败或为空")
        return None
    
    print("获取5分钟线数据...")
    five_min_df = get_baostock_data(STOCK_CODE, START_DATE, END_DATE, data_type="5m")
    if five_min_df is None or five_min_df.empty:
        print("5分钟线数据获取失败或为空")
        return None
    
    # 2. 预处理日线数据：计算MA6、MA20
    daily_df = calculate_ma(daily_df, [6, 20])
    # 过滤掉均线未形成的行
    daily_df = daily_df.dropna(subset=["MA6", "MA20"]).reset_index(drop=True)
    # 构建日期到收盘价、MA6、MA20的映射（仅保留有效数据）
    daily_close_dict = dict(zip(daily_df["date"], daily_df["close"]))
    daily_ma6_dict = dict(zip(daily_df["date"], daily_df["MA6"]))
    daily_ma20_dict = dict(zip(daily_df["date"], daily_df["MA20"]))
    
    # 过滤5分钟数据，仅保留日线有数据的日期
    valid_dates = daily_df["date"].tolist()
    five_min_df = five_min_df[five_min_df["date"].isin(valid_dates)].reset_index(drop=True)
    if five_min_df.empty:
        print("5分钟线数据与日线数据无交集")
        return None
    
    # 3. 预处理5分钟数据：计算实时MA3、MA6、MA20
    print("计算技术指标...")
    five_min_df["实时MA3"] = five_min_df.apply(
        lambda x: calculate_real_time_ma3(x, daily_close_dict), axis=1
    )
    five_min_df["MA6"] = five_min_df["date"].map(daily_ma6_dict)
    five_min_df["MA20"] = five_min_df["date"].map(daily_ma20_dict)
    # 过滤掉指标为空的行
    five_min_df = five_min_df.dropna(subset=["实时MA3", "MA6", "MA20"]).reset_index(drop=True)
    if five_min_df.empty:
        print("5分钟线指标计算后无有效数据")
        return None
    
    # 4. 初始化交易参数
    cash = INITIAL_CAPITAL  # 账户余额
    position = 0  # 持仓数
    trade_count_per_day = {"buy": 0, "sell": 0}  # 每日交易次数
    last_trade_date = None  # 上一次交易日期
    five_min_results = []  # 5分钟明细结果
    
    # 5. 遍历5分钟数据执行交易逻辑
    print("执行交易逻辑...")
    for idx, row in five_min_df.iterrows():
        current_date = row["date"]
        current_time = row["time"]
        real_ma3 = row["实时MA3"]
        ma6 = row["MA6"]
        ma20 = row["MA20"]
        close_price = row["close"]
        
        # 初始化当前行的交易信息
        action = ""
        trade_price = 0.0
        trade_shares = 0
        trade_amount = 0.0
        commission_tax = 0.0
        new_position = position
        new_cash = cash
        total_asset = cash + position * close_price
        
        # 重置每日交易次数（日期变化时）
        if current_date != last_trade_date:
            trade_count_per_day = {"buy": 0, "sell": 0}
            last_trade_date = current_date
        
        # 买入信号：实时MA3>MA6>MA20，且当日未买入过，空仓状态
        if real_ma3 > ma6 and ma6 > ma20 and trade_count_per_day["buy"] == 0 and position == 0:
            action = "买入"
            trade_count_per_day["buy"] += 1
            
            # 计算可买股数（全仓，A股为100股的整数倍，考虑佣金）
            # 公式：可买金额 = cash / (1 + 佣金率)
            available_cash = cash / (1 + COMMISSION_RATE)
            max_shares = int(available_cash / close_price) // 100 * 100
            if max_shares <= 0:
                action = ""  # 资金不足，无法买入
            else:
                trade_shares = max_shares
                trade_amount = trade_shares * close_price
                # 计算买入佣金（最低5元）
                commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
                commission_tax = commission
                # 更新资金和持仓
                new_cash = cash - trade_amount - commission_tax
                new_position = position + trade_shares
                trade_price = close_price
        
        # 卖出信号：实时MA3<MA6，且当日未卖出过，有持仓状态
        elif real_ma3 < ma6 and trade_count_per_day["sell"] == 0 and position > 0:
            action = "卖出"
            trade_count_per_day["sell"] += 1
            
            trade_shares = position  # 全仓卖出
            trade_amount = trade_shares * close_price
            # 计算卖出佣金（最低5元）和印花税
            commission = max(trade_amount * COMMISSION_RATE, MIN_COMMISSION)
            stamp_duty = trade_amount * STAMP_DUTY_RATE
            commission_tax = commission + stamp_duty
            # 更新资金和持仓
            new_cash = cash + trade_amount - commission_tax
            new_position = 0
            trade_price = close_price
        
        # 更新总资产（使用最新的现金和持仓）
        total_asset = new_cash + new_position * close_price
        # 更新全局参数
        cash = new_cash
        position = new_position
        
        # 保存结果
        five_min_results.append([
            current_date, STOCK_CODE, current_time, row["open"], close_price, row["high"], row["low"],
            real_ma3, ma6, ma20, action, trade_price, trade_shares, trade_amount, new_position,
            commission_tax, cash, total_asset
        ])
    
    # 构建5分钟明细DataFrame
    five_min_columns = [
        "日期", "标的", "时间", "开盘价", "收盘价", "最高价", "最低价",
        "实时MA3", "MA6", "MA20", "买卖动作", "价格", "交易数", "交易金额",
        "交易后持仓数", "佣金+税费", "账户余额", "交易后总资产"
    ]
    five_min_df_result = pd.DataFrame(five_min_results, columns=five_min_columns)
    # 数据类型优化
    numeric_cols = ["开盘价", "收盘价", "最高价", "最低价", "实时MA3", "MA6", "MA20",
                    "价格", "交易数", "交易金额", "交易后持仓数", "佣金+税费", "账户余额", "交易后总资产"]
    for col in numeric_cols:
        five_min_df_result[col] = pd.to_numeric(five_min_df_result[col], errors='coerce')
    
    # 6. 生成交易明细（筛选有交易记录的行）
    trade_detail_df = five_min_df_result[five_min_df_result["买卖动作"].isin(["买入", "卖出"])].reset_index(drop=True)
    
    # 7. 生成每日统计明细
    print("生成每日统计...")
    daily_stats = []
    # 按日期分组
    date_groups = five_min_df_result.groupby("日期")
    # 获取前一日总资产（初始为初始资金）
    prev_total_asset = INITIAL_CAPITAL
    # 遍历每日数据
    for date, group in date_groups:
        # 获取当日日线数据
        daily_row = daily_df[daily_df["date"] == date]
        # 优先使用日线数据，无则使用5分钟数据
        open_price = daily_row["open"].iloc[0] if not daily_row.empty else group["开盘价"].iloc[0]
        close_price = daily_row["close"].iloc[0] if not daily_row.empty else group["收盘价"].iloc[-1]
        high_price = daily_row["high"].iloc[0] if not daily_row.empty else group["最高价"].max()
        low_price = daily_row["low"].iloc[0] if not daily_row.empty else group["最低价"].min()
        
        # 统计当日交易
        buy_trades = group[group["买卖动作"] == "买入"]
        sell_trades = group[group["买卖动作"] == "卖出"]
        buy_count = len(buy_trades)
        sell_count = len(sell_trades)
        buy_shares = buy_trades["交易数"].sum()
        sell_shares = sell_trades["交易数"].sum()
        # 平均价格（加权平均，若有多次交易）
        buy_price = (buy_trades["交易金额"].sum() / buy_shares) if buy_shares > 0 else 0.0
        sell_price = (sell_trades["交易金额"].sum() / sell_shares) if sell_shares > 0 else 0.0
        buy_amount = buy_trades["交易金额"].sum()
        sell_amount = sell_trades["交易金额"].sum()
        total_fee = group["佣金+税费"].sum()
        
        # 当日收盘时的账户状态（取最后一条记录）
        last_row = group.iloc[-1]
        close_cash = last_row["账户余额"]
        close_position = last_row["交易后持仓数"]
        # 收盘总资产 = 现金 + 持仓数 * 当日收盘价
        close_total_asset = close_cash + close_position * close_price
        # 当日盈亏
        daily_profit = close_total_asset - prev_total_asset
        # 更新前一日总资产
        prev_total_asset = close_total_asset
        
        daily_stats.append([
            date, STOCK_CODE, open_price, close_price, high_price, low_price,
            buy_count, sell_count, buy_shares, sell_shares, buy_price, sell_price,
            buy_amount, sell_amount, total_fee, close_cash, close_position,
            close_total_asset, daily_profit
        ])
    
    # 构建每日统计DataFrame
    daily_stats_columns = [
        "日期", "标的", "开盘价", "收盘价", "最高价", "最低价",
        "买入次数", "卖出次数", "买入股数", "卖出股数", "买入价格", "卖出价格",
        "买入总金额", "卖出总金额", "交易费用（佣金+税费）", "收盘账户余额", "收盘持仓数",
        "收盘总资产", "今日盈亏"
    ]
    daily_stats_df = pd.DataFrame(daily_stats, columns=daily_stats_columns)
    # 数据类型优化
    for col in daily_stats_columns[2:]:  # 除了日期、标的外的列
        daily_stats_df[col] = pd.to_numeric(daily_stats_df[col], errors='coerce')
    # 按日期排序
    daily_stats_df["日期"] = pd.to_datetime(daily_stats_df["日期"])
    daily_stats_df = daily_stats_df.sort_values("日期").reset_index(drop=True)
    
    # 8. 计算回测指标（年/季度/月度）
    print("计算回测指标...")
    def calculate_performance_metrics(asset_series, date_series, freq):
        """
        计算绩效指标
        asset_series: 资产序列
        date_series: 日期序列
        freq: 时间维度（Y-年, Q-季度, M-月）
        """
        # 构建DataFrame并设置索引
        df = pd.DataFrame({
            "date": pd.to_datetime(date_series),
            "asset": asset_series
        }).set_index("date")
        
        # 按频率重采样（取最后一个值）
        resampled = df["asset"].resample(freq).last()
        if len(resampled) < 2:
            return None
        
        # 计算收益率（简单收益率）
        returns = resampled.pct_change().dropna()
        if len(returns) == 0:
            return None
        
        # 计算每日收益率（用于最大连续亏损天数）
        daily_returns = df["asset"].pct_change().dropna()
        # 按频率分组计算每日收益率的连续亏损天数
        daily_df = df.reset_index()
        daily_df["period"] = daily_df["date"].dt.to_period(freq)
        period_loss_days = {}
        for period, p_group in daily_df.groupby("period"):
            p_returns = p_group["asset"].pct_change().dropna()
            period_loss_days[period] = calculate_max_consecutive_loss_days(p_returns)
        max_loss_days = max(period_loss_days.values()) if period_loss_days else 0
        
        # 累计收益率
        cumulative_return = (resampled.iloc[-1] / resampled.iloc[0]) - 1
        # 年化收益率（时间跨度：年）
        time_span = (resampled.index[-1] - resampled.index[0]).days / 365.25
        annual_return = (1 + cumulative_return) ** (1 / time_span) - 1 if time_span > 0 else 0
        # 年化波动率（假设每年252个交易日）
        annual_volatility = returns.std() * np.sqrt(252 / len(daily_returns) * len(resampled))
        # 夏普比率（无风险利率取0）
        sharpe_ratio = annual_return / annual_volatility if annual_volatility != 0 else 0
        # 信息比率（基准收益率取0，与夏普比率相同）
        info_ratio = sharpe_ratio
        # 最大回撤
        rolling_max = resampled.expanding().max()
        drawdown = (resampled / rolling_max) - 1
        max_drawdown = drawdown.min()
        
        return {
            "累计收益率": cumulative_return,
            "年化收益率": annual_return,
            "夏普比率": sharpe_ratio,
            "信息比率": info_ratio,
            "最大回撤": max_drawdown,
            "年化波动率": annual_volatility,
            "最大连续亏损天数": max_loss_days
        }
    
    # 准备资产数据和日期数据
    asset_series = daily_stats_df["收盘总资产"]
    date_series = daily_stats_df["日期"]
    
    # 时间维度配置
    freq_config = {
        "年": "Y",
        "季度": "Q",
        "月度": "M"
    }
    
    performance_metrics = []
    for dim, freq in freq_config.items():
        metrics = calculate_performance_metrics(asset_series, date_series, freq)
        if metrics is not None:
            performance_metrics.append([
                STRATEGY_NAME, dim, metrics["累计收益率"], metrics["年化收益率"],
                metrics["夏普比率"], metrics["信息比率"], metrics["最大回撤"],
                metrics["年化波动率"], metrics["最大连续亏损天数"]
            ])
    
    # 构建回测指标DataFrame
    metrics_columns = [
        "策略名称", "时间维度", "累计收益率", "年化收益率", "夏普比率",
        "信息比率", "最大回撤", "年化波动率", "最大连续亏损天数"
    ]
    metrics_df = pd.DataFrame(performance_metrics, columns=metrics_columns)
    # 数据类型优化
    for col in metrics_columns[2:]:
        metrics_df[col] = pd.to_numeric(metrics_df[col], errors='coerce')
    
    # 9. 输出到Excel（确保目录存在）
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print(f"输出到Excel：{OUTPUT_PATH}")
    with pd.ExcelWriter(OUTPUT_PATH, engine="openpyxl") as writer:
        five_min_df_result.to_excel(writer, sheet_name="5min线明细", index=False)
        trade_detail_df.to_excel(writer, sheet_name="交易明细", index=False)
        daily_stats_df.to_excel(writer, sheet_name="每日统计明细", index=False)
        metrics_df.to_excel(writer, sheet_name="策略回测指标", index=False)
    
    print("回测完成！")
    return {
        "5min_df": five_min_df_result,
        "trade_df": trade_detail_df,
        "daily_df": daily_stats_df,
        "metrics_df": metrics_df
    }

# ====================== 执行回测 ======================
if __name__ == "__main__":
    result = backtest_strategy()