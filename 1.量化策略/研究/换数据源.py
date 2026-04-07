import tushare as ts
import pandas as pd
from datetime import datetime
import os

# -------------------------- 核心配置 --------------------------
# Tushare Token
TUSHARE_TOKEN = "39ba58358a1ab6edc768e0e8e4a2713a647e7aab4980c71d3ce81fce"
# 代码
STOCK_CODE = "002716.SZ"
# 时间范围
START_DATE = "2015-01-01"
END_DATE = "2025-12-31"
# CSV导出路径（固定为指定路径）
timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
EXPORT_PATH = r"C:\Users\doe\Downloads\{stock_code}_{timestamp}.csv"


# -------------------------- 初始化 Tushare --------------------------
def init_tushare(token):
    """初始化Tushare接口"""
    try:
        ts.set_token(token)
        pro = ts.pro_api()
        return pro
    except Exception as e:
        print(f"Tushare初始化失败：{e}")
        return None


# -------------------------- 获取前复权收盘价 --------------------------
def get_qfq_close_price(pro, stock_code, start_date, end_date):
    """
    获取前复权收盘价数据
    :param pro: Tushare pro接口实例
    :param stock_code: 股票代码
    :param start_date: 开始日期（YYYY-MM-DD）
    :param end_date: 结束日期（YYYY-MM-DD）
    :return: 包含日期和前复权收盘价的DataFrame
    """
    try:
        # 转换日期格式（Tushare要求无横线）
        start = start_date.replace("-", "")
        end = end_date.replace("-", "")

        # 获取前复权日线数据（adj='qfq'为前复权）
        df = ts.pro_bar(
            ts_code=stock_code,
            adj='qfq',
            start_date=start,
            end_date=end,
            fields="trade_date, close"  # 仅获取交易日期和前复权收盘价
        )

        if df.empty:
            print("未获取到任何数据，请检查时间范围或股票代码")
            return pd.DataFrame()

        # 数据格式化：日期转换、排序、列名汉化
        df["trade_date"] = pd.to_datetime(df["trade_date"])  # 转为标准日期格式
        df = df.sort_values("trade_date").reset_index(drop=True)  # 按日期升序排列
        df.rename(columns={"trade_date": "日期", "close": "前复权收盘价"}, inplace=True)

        return df

    except Exception as e:
        print(f"获取数据失败：{e}")
        return pd.DataFrame()


# -------------------------- 导出CSV文件 --------------------------
def export_to_csv(df, export_path):
    """
    将数据导出到指定路径的CSV文件
    :param df: 待导出的DataFrame
    :param export_path: CSV文件完整路径
    """
    try:
        # 检查目标文件夹是否存在（自动创建不存在的文件夹）
        folder = os.path.dirname(export_path)
        if not os.path.exists(folder):
            os.makedirs(folder)
            print(f"创建文件夹：{folder}")

        # 导出CSV（编码为utf-8-sig避免中文乱码）
        df.to_csv(export_path, index=False, encoding="utf-8-sig")
        print(f"数据已成功导出到：{export_path}")
    except Exception as e:
        print(f"导出CSV失败：{e}")


# -------------------------- 主函数执行 --------------------------
if __name__ == "__main__":
    # 1. 初始化Tushare
    pro_api = init_tushare(TUSHARE_TOKEN)
    if pro_api is None:
        exit(1)

    # 2. 获取前复权收盘价数据
    price_df = get_qfq_close_price(pro_api, STOCK_CODE, START_DATE, END_DATE)

    # 3. 导出数据（仅当数据非空时）
    if not price_df.empty:
        print(f"\n包钢股份 {START_DATE} 至 {END_DATE} 前复权收盘价（前10行）：")
        print(price_df.head(10))
        export_to_csv(price_df, EXPORT_PATH)
    else:
        print("无数据可导出")