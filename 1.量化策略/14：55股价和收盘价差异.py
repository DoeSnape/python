import baostock as bs
import pandas as pd
import warnings
from datetime import datetime
import re

warnings.filterwarnings('ignore')

def get_stock_data(code, start_date, end_date):
    """
    统一获取5分钟K线和日K线数据（共用一个登录会话）
    :param code: 股票代码
    :param start_date: 开始日期
    :param end_date: 结束日期
    :return: df_5min, df_daily
    """
    # 登陆baostock
    lg = bs.login()
    if lg.error_code != '0':
        print(f"【错误】登录失败：{lg.error_msg}")
        return None, None
    print("【成功】Baostock登录成功")

    # ========== 获取5分钟K线数据 ==========
    print(f"【开始】获取{code}的5分钟K线数据（{start_date}至{end_date}）")
    rs_5min = bs.query_history_k_data_plus(
        code,
        "date,time,open,high,low,close,volume",
        start_date=start_date,
        end_date=end_date,
        frequency="5",  # 5分钟线
        adjustflag="1"  # 前复权（保证数据连续性）
    )

    data_5min = []
    while (rs_5min.error_code == '0') & rs_5min.next():
        data_5min.append(rs_5min.get_row_data())
    df_5min = pd.DataFrame(data_5min, columns=rs_5min.fields) if data_5min else pd.DataFrame()
    print(f"【完成】5分钟K线数据原始条数：{len(df_5min)}")

    # 打印时间样本，确认格式
    if not df_5min.empty:
        time_samples = df_5min['time'].unique()[:3]
        print(f"【参考】5分钟数据时间样本：{list(time_samples)}")

    # ========== 获取日K线数据 ==========
    print(f"【开始】获取{code}的日K线数据（{start_date}至{end_date}）")
    rs_daily = bs.query_history_k_data_plus(
        code,
        "date,close,tradeStatus",
        start_date=start_date,
        end_date=end_date,
        frequency="d",  # 日线
        adjustflag="1"  # 与5分钟线复权一致
    )

    data_daily = []
    while (rs_daily.error_code == '0') & rs_daily.next():
        data_daily.append(rs_daily.get_row_data())
    df_daily = pd.DataFrame(data_daily, columns=rs_daily.fields) if data_daily else pd.DataFrame()
    print(f"【完成】日K线数据原始条数：{len(df_daily)}")

    # 登出
    bs.logout()
    print("【成功】Baostock登出成功")

    return df_5min, df_daily

def parse_baostock_time(time_str):
    """
    解析Baostock的时间字段（格式：YYYYMMDDHHMMSSSSS），返回：
    - date: 日期（date类型）
    - hour: 小时（int）
    - minute: 分钟（int）
    - time_hhmm: 小时分钟（如1455）
    """
    try:
        # 提取前12位：YYYYMMDDHHMM（忽略毫秒）
        time_core = time_str[:12]
        # 解析为datetime对象
        dt = datetime.strptime(time_core, '%Y%m%d%H%M')
        return dt.date(), dt.hour, dt.minute, dt.hour * 100 + dt.minute
    except (ValueError, IndexError):
        # 异常情况返回空值
        return None, None, None, None

def get_1455_price(df_5min):
    """
    筛选每个交易日14:55左右的股价（针对YYYYMMDDHHMMSSSSS格式的时间）
    """
    if df_5min.empty:
        return pd.DataFrame()

    # 复制数据避免修改原数据
    df = df_5min.copy()

    # 1. 类型转换：收盘价转为数值
    df['close'] = pd.to_numeric(df['close'], errors='coerce')

    # 2. 解析时间字段（核心步骤）
    print("【开始】解析5分钟数据的时间字段...")
    parse_results = df['time'].apply(lambda x: pd.Series(parse_baostock_time(x)))
    df[['data_date', 'hour', 'minute', 'time_hhmm']] = parse_results
    print("【完成】时间字段解析完成")

    # 过滤掉解析失败的数据
    df = df.dropna(subset=['data_date', 'hour', 'minute'])
    print(f"【过滤】解析成功的5分钟数据条数：{len(df)}")

    # 3. 筛选下午时段的数据（13:00之后）
    df_afternoon = df[df['hour'] >= 13].copy()
    print(f"【筛选】下午时段（13:00后）的5分钟数据条数：{len(df_afternoon)}")

    if df_afternoon.empty:
        return pd.DataFrame()

    # 4. 筛选14:55左右的时间（14:55、14:50、15:00，优先级从高到低）
    # 定义目标时间（1455=14:55，1500=15:00，1450=14:50）
    target_times = [1455, 1500, 1450]
    df_1455 = pd.DataFrame()

    for target in target_times:
        temp = df_afternoon[df_afternoon['time_hhmm'] == target].copy()
        if not temp.empty:
            df_1455 = pd.concat([df_1455, temp])
            print(f"【匹配】时间{target}（即{target//100}:{target%100:02d}）的数据条数：{len(temp)}")

    # 去重：同一日期保留第一条匹配的数据
    df_1455 = df_1455.drop_duplicates(subset=['data_date'], keep='first')

    # 5. 兜底：对于未匹配到的日期，取该日下午最后一条数据
    matched_dates = df_1455['data_date'].unique()
    unmatched_dates = [d for d in df_afternoon['data_date'].unique() if d not in matched_dates]

    if unmatched_dates:
        print(f"【兜底】{len(unmatched_dates)}个日期未匹配到目标时间，取下午最后一条数据")
        # 按日期分组，取每组最后一条数据（按时间排序后）
        df_afternoon_sorted = df_afternoon.sort_values(by=['data_date', 'hour', 'minute'])
        df_last = df_afternoon_sorted.groupby('data_date').last().reset_index()
        df_last = df_last[df_last['data_date'].isin(unmatched_dates)].copy()
        df_1455 = pd.concat([df_1455, df_last])

    # 6. 整理结果
    df_1455.rename(columns={'close': 'price_1455', 'time_hhmm': 'matched_time_hhmm'}, inplace=True)
    df_result = df_1455[['data_date', 'matched_time_hhmm', 'price_1455']].copy()
    # 重命名日期列，便于后续合并
    df_result.rename(columns={'data_date': 'date'}, inplace=True)
    print(f"【最终】14:55股价数据条数：{len(df_result)}")

    return df_result

def data_preprocess(df_daily):
    """
    日数据预处理：过滤停牌日、类型转换
    """
    if df_daily.empty:
        return pd.DataFrame()

    # 类型转换
    df_daily['close'] = pd.to_numeric(df_daily['close'], errors='coerce')
    df_daily['tradeStatus'] = pd.to_numeric(df_daily['tradeStatus'], errors='coerce')
    df_daily['date'] = pd.to_datetime(df_daily['date']).dt.date

    # 过滤停牌日（tradeStatus=1为交易日）
    df_daily = df_daily[df_daily['tradeStatus'] == 1].copy()
    df_daily.rename(columns={'close': 'close_daily'}, inplace=True)
    df_daily = df_daily[['date', 'close_daily']]
    print(f"【过滤】交易日的日K线数据条数：{len(df_daily)}")

    return df_daily

def calculate_price_diff():
    # 配置参数
    stock_code = "sz.300750"  # 宁德时代
    start_date = "2020-01-01"
    end_date = "2025-11-30"
    # 注意：若2025年数据不存在，可改为"2024-12-31"

    # 1. 获取数据
    df_5min, df_daily = get_stock_data(stock_code, start_date, end_date)
    if df_5min is None or df_daily is None:
        return None

    # 2. 获取14:55股价
    df_5min_1455 = get_1455_price(df_5min)
    if df_5min_1455.empty:
        print("【警告】未获取到14:55股价数据")
        return None

    # 3. 日数据预处理
    df_daily = data_preprocess(df_daily)
    if df_daily.empty:
        print("【警告】未获取到交易日的日K线数据")
        return None

    # 4. 合并数据（按日期匹配）
    df_result = pd.merge(df_5min_1455, df_daily, on='date', how='inner')
    print(f"【合并】匹配到的日期条数：{len(df_result)}")

    if df_result.empty:
        print("【警告】没有匹配到的日期数据")
        return None

    # 5. 计算差异：(14:55股价 - 收盘价) / 收盘价 * 100%，精度0.0001%
    df_result = df_result[df_result['close_daily'] != 0]  # 避免除零
    df_result['diff_ratio'] = (df_result['price_1455'] - df_result['close_daily']) / df_result['close_daily'] * 100
    df_result['diff_ratio'] = df_result['diff_ratio'].round(6)  # 保留6位小数（0.0001%精度）
    df_result['diff_ratio_str'] = df_result['diff_ratio'].apply(lambda x: f"{x:.6f}%")

    # 6. 整理结果（把匹配的时间格式化为HH:MM）
    df_result['matched_time'] = df_result['matched_time_hhmm'].apply(
        lambda x: f"{x//100}:{x%100:02d}" if pd.notna(x) else "未知"
    )
    df_result = df_result[['date', 'matched_time', 'price_1455', 'close_daily', 'diff_ratio', 'diff_ratio_str']]
    df_result.columns = ['日期', '匹配的时间', '14:55股价', '当日收盘价', '差异比例(%)', '差异比例(精度0.0001%)']

    return df_result

if __name__ == "__main__":
    # 执行主逻辑
    df_result = calculate_price_diff()

    if df_result is not None and not df_result.empty:
        # 输出结果
        print("\n========== 14:55股价与当日收盘价差异统计 ==========")
        print(df_result.head(10))
        if len(df_result) > 10:
            print(f"...（共{len(df_result)}条数据）")

        # 保存到Excel
        excel_path = f"300750_1455_price_diff_{datetime.now().strftime('%Y%m%d%H%M%S')}.xlsx"
        df_result.to_excel(excel_path, index=False, engine='openpyxl')
        print(f"\n【成功】结果已保存到：{excel_path}")