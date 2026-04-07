import baostock as bs
import pandas as pd
import numpy as np
from datetime import datetime
import os

# ===================== 1. 初始化参数 =====================
stock_code = "300750.SZ"  # 宁德时代股票代码
target_name = "宁德时代(300750.SZ)"  # 标的全称
start_date = "2010-01-01"
end_date = "2025-11-30"
adjustflag = "2"  # 前复权
# Mac下载路径（自动适配当前用户）
output_path = r"C:\Users\doe\Downloads\宁德时代指标计算结果.xlsx"

# ===================== 2. 登录baostock获取数据 =====================
lg = bs.login()
print(f"Baostock登录结果: {lg.error_msg}")

# 2.1 获取日线数据（日期、前复权收盘价）
print("开始获取日线数据...")
rs_daily = bs.query_history_k_data_plus(
    stock_code,
    "date,close",
    start_date=start_date,
    end_date=end_date,
    frequency="d",  # 日线
    adjustflag=adjustflag
)
daily_df = rs_daily.get_data()
# 数据类型转换
daily_df["close"] = pd.to_numeric(daily_df["close"], errors="coerce")
daily_df["date"] = pd.to_datetime(daily_df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
# 删除空值行
daily_df = daily_df.dropna(subset=["date", "close"]).reset_index(drop=True)
print(f"日线数据获取完成，共{len(daily_df)}条")

# 2.2 获取5分钟线数据（筛选14:55的收盘价）
print("开始获取5分钟数据...")


# 分批获取5分钟数据（避免单次请求超时）
def get_5min_data_batch(stock_code, start, end, adjustflag):
    """分批获取5分钟数据，兼容大时间范围"""
    date_range = pd.date_range(start=start, end=end, freq="ME")  # 按月分批
    if date_range[-1] < pd.to_datetime(end):
        # 修复append错误：用pd.concat替代DataFrame.append
        date_range = pd.concat([
            date_range,
            pd.DatetimeIndex([pd.to_datetime(end)])
        ])

    all_5min_data = []
    for i in range(len(date_range) - 1):
        seg_start = date_range[i].strftime("%Y-%m-%d")
        seg_end = date_range[i + 1].strftime("%Y-%m-%d")

        rs_5min = bs.query_history_k_data_plus(
            stock_code,
            "time,close",
            start_date=seg_start,
            end_date=seg_end,
            frequency="5",  # 5分钟线
            adjustflag=adjustflag
        )
        seg_df = rs_5min.get_data()
        if not seg_df.empty:
            seg_df["close"] = pd.to_numeric(seg_df["close"], errors="coerce")
            all_5min_data.append(seg_df)
    # 合并所有分批数据
    if all_5min_data:
        return pd.concat(all_5min_data, ignore_index=True)
    return pd.DataFrame()


min5_df = get_5min_data_batch(stock_code, start_date, end_date, adjustflag)

if min5_df.empty:
    print("未获取到5分钟数据！")
    bs.logout()
    exit()

# 筛选14:55的收盘价（time格式：20200102095500000 → 截取8-12位为1455）
min5_df["time_hhmm"] = min5_df["time"].str[8:12]  # 提取时分（如0955、1455）
t0_df = min5_df[min5_df["time_hhmm"] == "1455"].copy()

# 提取日期（time前8位为日期）
t0_df["date"] = pd.to_datetime(t0_df["time"].str[:8], errors="coerce").dt.strftime("%Y-%m-%d")
t0_df.rename(columns={"close": "T0实时"}, inplace=True)
t0_df = t0_df[["date", "T0实时"]].dropna().reset_index(drop=True)
print(f"5分钟数据筛选完成，14:55收盘价共{len(t0_df)}条")

# 登出baostock
bs.logout()

# ===================== 3. 数据合并与预处理 =====================
# 日线数据与T0实时数据合并（按日期匹配）
merge_df = pd.merge(
    daily_df,
    t0_df,
    on="date",
    how="left"
)
# 填充无5分钟数据的日期：用当日收盘价替代T0实时
merge_df["T0实时"].fillna(merge_df["close"], inplace=True)
# 按日期排序
merge_df.sort_values("date", inplace=True)
merge_df.reset_index(drop=True, inplace=True)

# ===================== 4. 计算指标 =====================
print("开始计算指标...")
# 初始化所有指标列
indicator_cols = [
    "ma3", "ma6", "ma20", "实时ma3", "实时ma6", "实时ma20",
    "k3", "k6", "k20", "max20", "min20", "delta20rate",
    "position20", "boll_up", "boll_down"
]
for col in indicator_cols:
    merge_df[col] = np.nan

# 遍历计算（从第20行开始，保证20日窗口数据充足）
for i in range(20, len(merge_df)):
    # 4.1 不含当天的均线（ma3/ma6/ma20：取T-1到T-n的收盘价均值）
    merge_df.loc[i, "ma3"] = merge_df.loc[i - 3:i - 1, "close"].mean()  # 近3日（T-1/T-2/T-3）
    merge_df.loc[i, "ma6"] = merge_df.loc[i - 6:i - 1, "close"].mean()  # 近6日
    merge_df.loc[i, "ma20"] = merge_df.loc[i - 20:i - 1, "close"].mean()  # 近20日

    # 4.2 实时均线（含T0实时）
    # 实时ma3 = (T0实时 + T-1收盘 + T-2收盘) / 3
    real_ma3 = [merge_df.loc[i, "T0实时"]] + merge_df.loc[i - 1:i - 2, "close"].tolist()
    # 实时ma6 = (T0实时 + T-1到T-5收盘) / 6
    real_ma6 = [merge_df.loc[i, "T0实时"]] + merge_df.loc[i - 1:i - 5, "close"].tolist()
    # 实时ma20 = (T0实时 + T-1到T-19收盘) / 20
    real_ma20 = [merge_df.loc[i, "T0实时"]] + merge_df.loc[i - 1:i - 19, "close"].tolist()

    merge_df.loc[i, "实时ma3"] = np.mean(real_ma3)
    merge_df.loc[i, "实时ma6"] = np.mean(real_ma6)
    merge_df.loc[i, "实时ma20"] = np.mean(real_ma20)

    # 4.3 变化率（k3/k6/k20 = 实时ma / 不含当天ma - 1）
    merge_df.loc[i, "k3"] = (merge_df.loc[i, "实时ma3"] / merge_df.loc[i, "ma3"]) - 1
    merge_df.loc[i, "k6"] = (merge_df.loc[i, "实时ma6"] / merge_df.loc[i, "ma6"]) - 1
    merge_df.loc[i, "k20"] = (merge_df.loc[i, "实时ma20"] / merge_df.loc[i, "ma20"]) - 1

    # 4.4 20日极值与波动幅度
    merge_df.loc[i, "max20"] = np.max(real_ma20)  # 20日窗口最大值
    merge_df.loc[i, "min20"] = np.min(real_ma20)  # 20日窗口最小值
    # delta20rate = (最大值-最小值)/实时ma20
    merge_df.loc[i, "delta20rate"] = (merge_df.loc[i, "max20"] - merge_df.loc[i, "min20"]) / merge_df.loc[i, "实时ma20"]

    # 4.5 位置偏移（position20 = T0实时 - ma20）
    merge_df.loc[i, "position20"] = merge_df.loc[i, "T0实时"] - merge_df.loc[i, "ma20"]

    # 4.6 布林带（ma20 ± 2倍20日标准差）
    std_20 = np.std(real_ma20, ddof=1)  # 样本标准差（除以n-1）
    merge_df.loc[i, "boll_up"] = merge_df.loc[i, "ma20"] + 2 * std_20  # 上轨
    merge_df.loc[i, "boll_down"] = merge_df.loc[i, "ma20"] - 2 * std_20  # 下轨

# ===================== 5. 整理输出格式 =====================
# 筛选输出列，插入标的列
output_cols = [
    "date", "标的", "close", "T0实时",
    "ma3", "ma6", "ma20", "实时ma3", "实时ma6", "实时ma20",
    "k3", "k6", "k20", "max20", "min20", "delta20rate",
    "position20", "boll_up", "boll_down"
]
output_df = merge_df.copy()
output_df["标的"] = target_name  # 补充标的全称
output_df = output_df[output_cols].rename(columns={"close": "收盘价"})

# 保留有效数据（删除指标为空的行）
output_df = output_df.dropna(subset=["ma20", "实时ma20"]).reset_index(drop=True)

# ===================== 6. 保存到Excel =====================
# 保留4位小数，提升可读性
output_df = output_df.round(4)
output_df.to_excel(output_path, index=False, engine="openpyxl")
print(f"指标计算完成！结果已保存至：{output_path}")
print(f"有效数据行数：{len(output_df)}")