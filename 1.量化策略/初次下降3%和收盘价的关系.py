import baostock as bs
import pandas as pd
from datetime import datetime, timedelta
import warnings

warnings.filterwarnings('ignore')


def get_baostock_data():
    """
    获取baostock的日K线和5min K线数据
    """
    # 初始化baostock
    lg = bs.login()
    if lg.error_code != '0':
        print(f"登录失败：{lg.error_msg}")
        return None, None

    # 股票代码和时间范围
    stock_code = "sz.300750"
    start_date = "2020-01-01"
    end_date = "2025-11-30"

    # ========== 获取日K线数据（前复权） ==========
    print("正在获取日K线数据...")
    rs_daily = bs.query_history_k_data_plus(
        stock_code,
        "date,open,close",
        start_date=start_date,
        end_date=end_date,
        frequency="d",
        adjustflag="2"  # 前复权
    )

    # 整理日K线数据
    daily_data = []
    while (rs_daily.error_code == '0') & rs_daily.next():
        daily_data.append(rs_daily.get_row_data())

    df_daily = pd.DataFrame(
        daily_data,
        columns=['date', 'open', 'close']
    )

    # 数据类型转换
    df_daily['open'] = pd.to_numeric(df_daily['open'], errors='coerce')
    df_daily['close'] = pd.to_numeric(df_daily['close'], errors='coerce')
    df_daily['date'] = pd.to_datetime(df_daily['date']).dt.date

    # 添加前日收盘价列
    df_daily['prev_close'] = df_daily['close'].shift(1)

    # ========== 获取5min K线数据（前复权） ==========
    print("正在获取5分钟K线数据...")
    rs_5min = bs.query_history_k_data_plus(
        stock_code,
        "time,close",
        start_date=start_date,
        end_date=end_date,
        frequency="5",
        adjustflag="2"  # 前复权
    )

    # 整理5min K线数据
    min5_data = []
    while (rs_5min.error_code == '0') & rs_5min.next():
        min5_data.append(rs_5min.get_row_data())

    df_5min = pd.DataFrame(
        min5_data,
        columns=['time', 'close']
    )

    # 数据预处理
    if not df_5min.empty:
        # 转换收盘价为数值型
        df_5min['close'] = pd.to_numeric(df_5min['close'], errors='coerce')

        # 提取自然日（time格式：20200102095500000 -> 2020-01-02）
        df_5min['date'] = pd.to_datetime(df_5min['time'].str[:8], format='%Y%m%d').dt.date

        # 提取时间部分（后9到14位：095500000 -> 截取第9-14位为 095500）
        df_5min['time_part'] = df_5min['time'].str[8:14]

        # 按日期和时间排序
        df_5min = df_5min.sort_values(['date', 'time']).reset_index(drop=True)

    # 登出baostock
    bs.logout()

    return df_daily, df_5min


def analyze_price_drop(df_daily, df_5min):
    """
    分析首次下跌3%的时间点
    """
    result_list = []

    # 遍历每个交易日
    for idx, row in df_daily.iterrows():
        trade_date = row['date']
        t0_open = row['open']
        t0_close = row['close']
        t_1_close = row['prev_close']

        # 跳过第一个交易日（无前日收盘价）
        if pd.isna(t_1_close) or pd.isna(t0_open):
            continue

        # 获取当日的5分钟数据
        daily_5min = df_5min[df_5min['date'] == trade_date].copy()
        if daily_5min.empty:
            continue

        # 计算阈值
        drop_3pct_from_prev_close = t_1_close * 0.95  # 较前日收盘价下跌3%
        drop_3pct_from_open = t0_open * 0.95  # 较当日开盘价下跌3%

        # 初始化结果变量
        first_drop_from_prev = None
        first_drop_from_open = None

        # 遍历当日5分钟数据，找首次满足条件的时间
        for _, min_row in daily_5min.iterrows():
            current_price = min_row['close']
            current_time = min_row['time_part']

            # 检查是否满足较前日收盘价下跌3%
            if first_drop_from_prev is None and current_price <= drop_3pct_from_prev_close:
                first_drop_from_prev = current_time

            # 检查是否满足较当日开盘价下跌3%
            if first_drop_from_open is None and current_price <= drop_3pct_from_open:
                first_drop_from_open = current_time

            # 两个条件都找到就提前退出
            if first_drop_from_prev is not None and first_drop_from_open is not None:
                break

        # 计算当日收盘的跌幅
        drop_pct_from_prev = ((t0_close - t_1_close) / t_1_close) * 100 if t_1_close != 0 else 0
        drop_pct_from_open = ((t0_close - t0_open) / t0_open) * 100 if t0_open != 0 else 0

        # 只保留有满足条件的记录
        if first_drop_from_prev is not None or first_drop_from_open is not None:
            result_list.append({
                '日期': trade_date,
                '当日第一次满足T0实时价较日线T-1收盘价下降5%的时间': first_drop_from_prev,
                '当日第一次满足5min数据收盘价小于日线T0开盘价的0.95倍的5min数据时间': first_drop_from_open,
                'T0收盘价相较于日线T-1收盘价的降幅(%)': round(drop_pct_from_prev, 2),
                'T0收盘价相较于日线T0开盘价的降幅(%)': round(drop_pct_from_open, 2)
            })

    # 转换为DataFrame
    df_result = pd.DataFrame(result_list)
    return df_result


def main():
    # 获取数据
    df_daily, df_5min = get_baostock_data()

    if df_daily.empty or df_5min.empty:
        print("获取数据失败或数据为空")
        return

    # 分析下跌数据
    print("正在分析下跌数据...")
    df_result = analyze_price_drop(df_daily, df_5min)

    # 输出到Excel
    output_file = "stock_drop_analysis.xlsx"
    df_result.to_excel(output_file, index=False, engine='openpyxl')
    print(f"分析完成！结果已保存到: {output_file}")
    print(f"共找到 {len(df_result)} 条满足条件的记录")

    # 显示前5条结果预览
    if not df_result.empty:
        print("\n结果预览：")
        print(df_result.head())


if __name__ == "__main__":
    # 安装依赖（首次运行时取消注释）
    # !pip install baostock pandas openpyxl

    main()