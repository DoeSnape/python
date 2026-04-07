
import baostock as bs
import pandas as pd
import numpy as np
from datetime import datetime, timedelta


# 股票信息配置
stock_code = "sz.300750"
stock_name = "宁德时代"
start_date = "2024-01-01"
end_date = "2025-09-30"
cash = 100000
commission_rate = 0.000086
buy_tax = 5
sell_tax = 5

# 程序1:登录baostock
def init_baostock():
    """初始化Baostock连接，失败则退出"""
    lg = bs.login()
    if lg.error_code != '0':
        print(f"Baostock连接失败：{lg.error_msg}")
        exit()
    print("Baostock连接成功")
    
# 程序2:获取标的日线数据
def get_date_data(stock_code,start_date,end_date):
    rs = bs.query_history_k_data_plus(
        code=stock_code,
        fields="date,open,high,low,close",
        start_date=start_date,
        end_date=end_date,
        frequency="d",  # 日线数据
        adjustflag="3"  # 不复权（如需复权可改为1或2）
    )
    # 转为DataFrame并处理数据类型
    df = rs.get_data()
    df[["open", "close", "high", "low"]] = df[["open", "close", "high", "low"]].astype(float)
    df["date"] = pd.to_datetime(df["date"])  # 日期转为datetime格式
    df = df.sort_values("date").reset_index(drop=True)  # 按日期排序
    # print(df)
    return df

def get_5min_data(stock_code,start_date,end_date):
    """获取股票日线数据（包含开盘、收盘、最高、最低）"""
    # 调用Baostock接口获取数据
    rs = bs.query_history_k_data_plus(
        code=stock_code,
        fields="date,time,open,high,low,close",
        start_date = start_date,
        end_date = end_date,
        frequency="5",  # 5min数据
        adjustflag="3"  # 不复权（如需复权可改为1或2）
    )
    # 转为DataFrame并处理数据类型
    df = rs.get_data()
    if not df.empty:  # 避免空数据报错
        df[["open", "close", "high", "low"]] = df[["open", "close", "high", "low"]].astype(float)
        df["date"] = pd.to_datetime(df["date"])  # 日期转为datetime格式
        df["time"] = pd.to_datetime(df["time"], format="%Y%m%d%H%M%S%f")
        df = df.sort_values("time").reset_index(drop=True)  # 按日期排序
        df["time"] = df["time"].dt.strftime("%H:%M:%S")
    return df

# 计算实时MA3和MA5
def calculate_real_time_ma(df1, df2, stock_name, stock_code):
    """
    计算实时均线nMA3和nMA5，修复原逻辑错误
    """
    # 1. 初始化每日结果DataFrame（修复：用DataFrame替代列表）
    daily_df = pd.DataFrame({
        "date": df1["date"] if not df1.empty else [],  # 关联日线日期
        "real_time_price": None,  # 当日收盘时的实时价
        "nMA3": None,             # 当日收盘时的nMA3
        "nMA5": None,             # 当日收盘时的nMA5
        "ma_diff": None           # nMA3 - nMA5
    })
    
    # 初始化明细数据列表
    detailed_data = []
    # 初始化回测变量
    shares = 0                              # 持有股数
    buy_price = 0.0                         # 买入价格
    trade_log = []                          # 交易记录（用于计算胜率）
    daily_assets = []                       # 每日总资产（用于计算最大回撤）
    prev_ma_diff = -100.0                   # 前一日最后时间点的ma_diff
    cash = 100000
    commission_rate = 0.000086
    min_commission = 5
    tax_rate = 0.0005
    stop_loss_rate = 0.03
    # 1. 按天循环（大循环）
    for day_idx in range(len(df1)):
        current_day = df1.iloc[day_idx]
        current_date = current_day["date"]  # 当日日期（datetime）
        date_str = current_date.strftime("%Y-%m-%d")
        current_open = current_day["open"]  # 当日开盘价（用于填充历史缺口）
        has_bought_today = False  # 每天开始时重置为“未买入”
        # 获取历史收盘价（T-1~T-4，修复：用数值填充，而非字符串）
        history_closes = []  # 结果：[T-1, T-2, T-3, T-4]
        for day_offset in [1, 2, 3, 4]:
            hist_idx = day_idx - day_offset  # 历史日线索引
            if hist_idx >= 0:
                history_closes.append(df1.iloc[hist_idx]["close"])  # 取历史收盘价
            else:
                history_closes.append(current_open)  # 数据不足用当日开盘价（数值）


        # 筛选当日的5分钟数据（修复：不覆盖df2，只取匹配日期的行）
        # 注意：df2的date是datetime，需提取date部分匹配
        df2_daily = df2[df2["date"].dt.date == current_date.date()].copy()
        if df2_daily.empty:
            print(f"警告：{date_str} 无5分钟数据，跳过")
            continue
        # 遍历当日每个5分钟时间点（小循环）
        total_t = len(df2_daily)  # 当日5分钟数据总行数
        for t_idx, (_, rt_row) in enumerate(df2_daily.iterrows()):
            # 实时时间和价格（修复：单一行数据）
            time_point = rt_row["time"]  # 单个时间点（如"09:30:00"）
            rt_price = rt_row[["open", "close"]].mean()  # 当前5分钟的均价

            # 计算nMA3和nMA5
            # nMA3 = (T-2 + T-1 + T0) / 3 → history_closes[1]=T-2, [0]=T-1
            ma3_data = [history_closes[1], history_closes[0], rt_price]
            nMA3 = np.mean(ma3_data)
            # nMA5 = (T-4 + T-3 + T-2 + T-1 + T0) /5 → history_closes[3]=T-4, [2]=T-3, [1]=T-2, [0]=T-1
            ma5_data = [history_closes[3], history_closes[2], history_closes[1], history_closes[0], rt_price]
            nMA5 = np.mean(ma5_data)
            ma_diff = nMA3 - nMA5
            # 计算当前总资产
            total_asset = cash + shares * rt_price
            # 修复：明细数据直接携带当前持仓股数和交易信息（初始为0）
            buy_amount = 0.0
            sell_amount = 0.0
            commission_tax = 0.0

            """
            买入条件：开盘后nMA3-nMA5第一次从负转正
            卖出条件：1. nMA3-nMA5从正转负；2. 14:30仍为负；3. 当日买入价下跌5%（兜底）
            同时更新明细数据中的买入卖出信息
            """
            # ---------------- 买入逻辑 ----------------
            if shares == 0 and not has_bought_today:  # 空仓时才判断买入
                # 条件：ma_diff第一次从负转正（prev_ma_diff<=0 且 ma_diff>0）
                if prev_ma_diff <= 0 and ma_diff > 0:
                    # 计算可买股数（扣除佣金，不超过现金）
                    max_buy_amount = cash * (1 - commission_rate)  # 扣除预估佣金
                    buyable_shares = int(max_buy_amount/rt_price/100)*100  # 整数股，向下取整
                    if buyable_shares <= 0:
                        prev_ma_diff = ma_diff
                        continue  # 现金不足，不买入 
                    # 计算实际佣金（取万0.8或5元的最大值）和税
                    commission = max(buyable_shares * rt_price * commission_rate, min_commission)
                    buy_amount = buyable_shares * rt_price
                    buy_tax = 0
                    commission_tax = commission + buy_tax
                    # 执行买入
                    cost = buy_amount + commission + buy_tax
                    cash -= cost
                    shares = buyable_shares
                    buy_price = rt_price
                    # 记录总资产
                    total_asset = cash + shares * buy_price
                    has_bought_today = True  # 后续当天不再触发买入
                    # 记录交易
                    trade_log.append({
                        "date": date_str,
                        "time": time_point,
                        "type": "buy", 
                        "price": rt_price, 
                        "shares": shares,
                        "amount": buy_amount,
                        "commission_tax": commission_tax
                    })
                    print(f"[{date_str} {time_point}] 买入：价格{rt_price:.2f}元，股数{shares}，金额{buy_amount:.2f}元，佣金{commission:.2f}元，印花税{buy_tax:.2f}元，现金{cash:.2f}元，总资产{total_asset:.2f}元")
                    
    
            # ---------------- 卖出逻辑 ----------------
            else:  # 持仓时判断卖出
                # 条件1：ma_diff从正转负（prev_ma_diff>0 且 ma_diff<=0）
                condition1 = prev_ma_diff > 0 and ma_diff <= 0
                
                # 条件2：兜底止损（实时价格较买入价下跌5%）
                condition2 = (rt_price - buy_price) / buy_price <= -stop_loss_rate

                if condition1 or condition2:
                    # 计算实际佣金
                    sell_amount = shares * rt_price
                    commission = max(sell_amount*commission_rate,min_commission)
                    sell_tax = sell_amount*tax_rate 
                    commission_tax = commission + sell_tax
                    # 执行卖出
                    revenue = sell_amount - commission - sell_tax
                    cash += revenue
                    shares -= shares
                    buy_price = 0.0
                    # 记录总资产
                    total_asset = cash + shares * buy_price
                    # 记录交易
                    trade_log.append({
                        "date": date_str,
                        "time": time_point,
                        "type": "sell", 
                        "price": rt_price, 
                        "shares": shares,
                        "amount": sell_amount,
                        "commission_tax": commission_tax
                    })
                    print(f"[{date_str} {time_point}] 卖出：价格{rt_price:.2f}元，股数{shares}，金额{sell_amount:.2f}元，佣金{commission:.2f}元，印花税{sell_tax:.2f}元，现金{cash:.2f}元，总资产{total_asset:.2f}元")
            # 修复：append当前时间点的完整明细数据
            detailed_data.append({
                "标的名称": stock_name,
                "标的代码": stock_code,
                "日期": date_str,
                "时间点": time_point,
                "实时股价": round(rt_price, 4),
                "nMA3": round(nMA3, 4),
                "nMA5": round(nMA5, 4),
                "nMA3-nMA5差值": round(ma_diff, 4),
                "买入金额": round(buy_amount, 2),
                "卖出金额": round(sell_amount, 2),
                "佣金+税": round(commission_tax, 2),
                "持仓股数": shares,  # 实时更新持仓股数
                "剩余现金": round(cash, 2),
                "总资产": round(total_asset, 2)
            })


            # 更新前一时间点的ma_diff
            prev_ma_diff = ma_diff
            


        

    
    
    # 10. 处理明细数据关联（修复：按日期匹配）
    detailed_df = pd.DataFrame(detailed_data)
    # 为每日数据关联对应的明细（通过日期）
    daily_df["detailed_data"] = daily_df["date"].apply(
        lambda x: detailed_df[detailed_df["日期"] == x.strftime("%Y-%m-%d")] 
        if not detailed_df.empty else pd.DataFrame()
    )
    
    print("\n每日均线数据：")
    print(daily_df[["date", "real_time_price", "nMA3", "nMA5", "ma_diff"]].dropna())
    print("\n前5条明细数据：")
    print(detailed_df.head())
    
    return daily_df, detailed_df



# ===================== 主程序（执行入口） =====================

# 程序1：接入数据源
init_baostock()
# 程序2
df1 = get_date_data(stock_code,start_date,end_date)
#print("\n标的日线数据:")
#print(df1)
# 程序3
df2 = get_5min_data(stock_code,start_date,end_date)
#print("\n标的5min线数据:")
#print(df2)
# 程序4:计算MA，按照每个时间点模拟交易，记录买卖
daily_ma, detailed_ma = calculate_real_time_ma(df1,df2,stock_name,stock_code)

# 程序：断开数据源
bs.logout()
print("\nBaostock连接已关闭，程序结束")






