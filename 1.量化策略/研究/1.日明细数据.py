import baostock as bs
import pandas as pd
from datetime import datetime
import os
import platform

# ====================== 基础参数配置 ======================
# 代码
stock_code = "sz.002716"
# 时间范围：起始设为2014-01-01，用于滚动计算前置数据
start_date = "2014-01-01"
end_date = "2025-12-31"
# 最终输出的起始日期
target_start_date = "2015-01-01"
# 前复权标识
adjustflag = "2"


# 新增：根据系统自动获取Downloads路径
def get_download_path():
    """根据系统类型返回对应的Downloads路径"""
    os_type = platform.system()
    if os_type == "Windows":
        return r"C:\Users\doe\Downloads"
    elif os_type == "Darwin":
        return r"/Users/doe/Downloads"
    else:
        return "./Downloads"

# 输出路径（自动适配系统）
output_path = get_download_path()
# 输出文件名
timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
output_filename = f"{stock_code}_{timestamp}.xlsx"


# ====================== 数据获取与处理 ======================
def get_stock_data():
    # 登录baostock
    lg = bs.login()
    if lg.error_code != '0':
        print(f"登录失败：{lg.error_msg}")
        return None

    # 获取日K线数据（前复权）- 新增amount（交易金额）字段
    rs = bs.query_history_k_data_plus(
        stock_code,
        "date,open,close,high,low,amount,peTTM",
        start_date=start_date,
        end_date=end_date,
        frequency="d",  # 日K线
        adjustflag=adjustflag  # 前复权
    )

    # 打印接口响应信息（便于调试）
    print('query_history_k_data_plus respond error_code:' + rs.error_code)
    print('query_history_k_data_plus respond  error_msg:' + rs.error_msg)

    # 将数据存入DataFrame
    data_list = []
    while (rs.error_code == '0') & rs.next():
        data_list.append(rs.get_row_data())
    df = pd.DataFrame(data_list, columns=rs.fields)

    # 登出baostock
    bs.logout()

    # 数据类型转换
    df['close'] = pd.to_numeric(df['close'], errors='coerce')
    df['high'] = pd.to_numeric(df['high'], errors='coerce')
    df['low'] = pd.to_numeric(df['low'], errors='coerce')
    df['open'] = pd.to_numeric(df['open'], errors='coerce')
    df['amount'] = pd.to_numeric(df['amount'], errors='coerce')  # 交易金额数据类型转换
    df['peTTM'] = pd.to_numeric(df['peTTM'], errors='coerce')  # peTTM数据类型转换

    # ====================== 基础字段计算 ======================
    # 先重命名date列为日期
    df.rename(columns={'date': 'date'}, inplace=True)
    # 转换日期格式为datetime，便于筛选
    df['date'] = pd.to_datetime(df['date'])
    # 从日期字段提取年份，转为整数类型
    df['year'] = df['date'].dt.year
    df['month'] = df['date'].dt.to_period('M').dt.start_time
    # T0收: 当日收盘价
    df['T0_close'] = df['close']
    df['T0_high'] = df['high']
    df['T0_low'] = df['low']
    df['T0_open'] = df['open']
    df['T-1_close'] = df['close'].shift(1)


    # ====================== 原有均线等指标计算 ======================
    # 近n天平均收盘价（不含当日）
    df['ma3'] = df['close'].shift(1).rolling(window=3).mean()
    df['ma6'] = df['close'].shift(1).rolling(window=6).mean()
    df['ma20'] = df['close'].shift(1).rolling(window=20).mean()

    # 近n天平均收盘价(包含当日)
    df['t0_ma3'] = df['close'].rolling(window=3).mean()
    df['t0_ma6'] = df['close'].rolling(window=6).mean()
    df['t0_ma20'] = df['close'].rolling(window=20).mean()
    df['t0_ma40'] = df['close'].rolling(window=40).mean()
    df['t0_ma80'] = df['close'].rolling(window=80).mean()
    # 近n天平均交易金额（不含当日）
    df['T0_amt'] = (df['amount']/100000000).round(2)
    df['amt_ma200'] = (df['amount']/ 100000000).shift(1).rolling(window=200).mean()
    df['T0_amt_ratio200'] = df['T0_amt']/df['amt_ma200']

    df['t0_amt_ma3'] = (df['amount']/ 100000000).rolling(window=3).mean()
    df['T0_amt_ratio3_200'] = df['t0_amt_ma3'] / df['amt_ma200']
    # BOLL上下限
    df['t0_2std20'] = df['close'].rolling(window=20).std()*2
    df['ma20-2std'] = df['t0_ma20'] - df['t0_2std20']
    df['ma20+2std'] = df['t0_ma20'] + df['t0_2std20']
    df['2std20/ma20'] = df['t0_2std20']/df['t0_ma20']
    # 均线斜率（含当日）
    df['t0_k3'] = df['t0_ma3'] / df['t0_ma3'].shift(1) - 1
    df['t0_k6'] = df['t0_ma6'] / df['t0_ma6'].shift(1) - 1
    df['t0_k20'] = df['t0_ma20'] / df['t0_ma20'].shift(1) - 1
    df['t0_k40'] = df['t0_ma40'] / df['t0_ma40'].shift(1) - 1
    # ====================== 中间指标计算 ======================
    df['delta_close'] = df['close']/df['T-1_close']-1
    df['delta_low'] = df['low'] / df['T-1_close'] - 1
    df['delta_open'] = df['open'] / df['T-1_close'] - 1
    df['gap3_20'] = df['t0_ma3']/df['t0_ma20']-1
    df['gap6_20'] = df['t0_ma6']/df['t0_ma20']-1
    df['gap3_80'] = df['t0_ma3']/df['t0_ma80']-1
    df['gap1_80'] = df['T0_close']/df['t0_ma80']-1
    df['delta3_20'] = df['gap3_20'] - df['gap3_20'].shift(1)
    df['delta3_80'] = df['gap3_80'] - df['gap3_80'].shift(1)
    df['delta1_80'] = df['gap1_80'] - df['gap1_80'].shift(1)
    # ====================== 相对位置计算 ======================
    # 定义周期列表
    periods = [240, 100, 50, 25]
    for period in periods:
        # 计算周期内最高价（含当日）
        df[f'{period}d_high'] = df['close'].rolling(window=period).max()
        # 计算周期内最低价（含当日）
        df[f'{period}d_low'] = df['close'].rolling(window=period).min()
        # 计算相对位置 = (当前收盘价 - 周期最低价) / (周期最高价 - 周期最低价)，加极小值防除零
        df[f'{period}d_position'] = (df['close'] - df[f'{period}d_low']) / (df[f'{period}d_high'] - df[f'{period}d_low'] + 1e-10)
        # 保留6位小数
        df[f'{period}d_position'] = df[f'{period}d_position'].round(6)
        # 删除中间计算列（高低价），只保留相对位置字段
        df.drop([f'{period}d_high', f'{period}d_low'], axis=1, inplace=True)

    # ====================== 输出数据整理 ======================
    # 添加标的代码列
    df['code'] = stock_code

    # 整理输出列顺序（将四个相对位置字段放在最后）
    output_columns = [
        'date', 'year','month', 'code', 'T0_close', 'T0_amt','delta_close'
        , 'T0_high', 'T0_low', 'T0_open','T-1_close'
        ,'T0_amt_ratio200','T0_amt_ratio3_200'
        ,'t0_ma3', 't0_ma6', 't0_ma20', 't0_ma40','t0_ma80'
        ,'t0_2std20','ma20-2std','ma20+2std','2std20/ma20'
        ,'t0_k3', 't0_k6', 't0_k20', 't0_k40'
        ,'240d_position', '100d_position', '50d_position', '25d_position'
        ,'delta_low','delta_open'
        ,'gap3_20','gap6_20','gap3_80','gap1_80','delta3_20','delta3_80','delta1_80'
    ]

    df_output = df[output_columns].copy()

    # 去除空值行（因滚动计算产生的前n行空值）
    df_output = df_output.dropna()

    # 筛选出2015-01-01及之后的数据
    df_output = df_output[df_output['date'] >= pd.to_datetime(target_start_date)]

    # 重置索引
    df_output.reset_index(drop=True, inplace=True)

    return df_output


# ====================== 数据导出 ======================
def export_to_excel(df):
    # 检查输出文件夹是否存在，不存在则创建
    if not os.path.exists(output_path):
        os.makedirs(output_path)

    # 拼接完整输出路径
    full_path = os.path.join(output_path, output_filename)

    # 导出到Excel
    df.to_excel(full_path, index=False, engine='openpyxl')
    print(f"数据已成功导出到：{full_path}")


# ====================== 主程序执行 ======================
if __name__ == "__main__":
    # 获取处理后的数据
    stock_df = get_stock_data()

    if stock_df is not None and not stock_df.empty:
        # 导出数据到Excel
        export_to_excel(stock_df)
    else:
        print("未获取到有效数据，请检查参数或网络连接")